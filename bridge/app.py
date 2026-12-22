"""Helm bridge: one process on 127.0.0.1, reached from the phone through `tailscale serve`.

Run:  .venv/bin/python -m bridge.app
"""
import asyncio, hmac, json, logging, logging.handlers, os, subprocess
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import time
from starlette.requests import ClientDisconnect

from bridge import accounts, commands, config, devices, localsock, projects, push, tailnet, windows
from bridge.health import Health
from bridge.battery import Battery
from bridge.keepawake import AwakeError, KeepAwake
from bridge.loginwatch import LoginWatch
from bridge.hub import Hub
from bridge.registry import Registry

WEB = os.path.join(config.ROOT, "web", "app")

config.ensure_dirs()
handler = logging.handlers.RotatingFileHandler(os.path.join(config.LOG_DIR, "bridge.log"), maxBytes=2_000_000, backupCount=3)
handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[handler])
log = logging.getLogger("helm")


try:
    OWNER, TS_HOST = tailnet.me()
except tailnet.TailscaleError as e:   # launchd tries again in a few seconds
    log.error("not started: %s", e)
    raise SystemExit(f"Helm can't start: {e}")
ALLOWED_HOSTS = {"127.0.0.1", "localhost", TS_HOST}
ALLOWED_ORIGINS = {f"https://{TS_HOST}", "http://127.0.0.1:%d" % config.PORT}

iterm = localsock.ITermLink()
registry = Registry(iterm, on_change=None)
hub = Hub(registry, iterm)
registry.on_change = hub.on_registry_change
iterm.on_event = hub.on_helper_event
health = Health()
registry.health = hub.health = health
health.on_change = lambda: hub.broadcast(hub.chats_payload())
battery = Battery(on_change=lambda: hub.broadcast(hub.chats_payload()))
hub.battery = battery
hub.keepawake = keepawake = KeepAwake()


async def _login_changed():
    _acct["at"] = 0
    await hub.broadcast({"t": "login_changed"})

loginwatch = LoginWatch(on_change=_login_changed) if config.ACCOUNTS else None
hub.loginwatch = loginwatch


@asynccontextmanager
async def lifespan(_app):
    if loginwatch:
        loginwatch.prime()
    server = await localsock.start(iterm, hub.on_hook)
    tasks = [asyncio.create_task(registry.loop()), asyncio.create_task(hub.transcript_loop()), asyncio.create_task(hub.health_loop()), asyncio.create_task(battery.loop()),
             asyncio.create_task(watch_sessions_dir())]
    log.info("bridge started; owner=%s host=%s", OWNER, TS_HOST)
    yield
    for t in tasks:
        t.cancel()
    server.close()


async def watch_sessions_dir():
    """Claude Code rewrites ~/.claude/sessions/<pid>.json on every status change: refresh then."""
    from watchfiles import awatch
    status_dir = os.path.join(config.HELM_DIR, "status")
    os.makedirs(status_dir, mode=0o700, exist_ok=True)
    async for _ in awatch(config.SESSIONS_DIR, status_dir, debounce=150, recursive=False):
        registry.kick()


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


def outsider(host, headers):
    """True for a request that came in over Tailscale from anyone but this Mac's owner. `tailscale serve` adds
    the forwarding headers, so a made-up Host can't pass a tailnet request off as a local one."""
    forwarded = "x-forwarded-for" in headers or "tailscale-user-login" in headers
    return (host == TS_HOST or forwarded) and headers.get("tailscale-user-login") != OWNER


@app.middleware("http")
async def guard(request: Request, call_next):
    host = (request.headers.get("host") or "").split(":")[0]
    if host not in ALLOWED_HOSTS:
        return JSONResponse({"error": "bad host"}, status_code=421)
    if outsider(host, request.headers):
        return JSONResponse({"error": "not allowed"}, status_code=403)
    resp = await call_next(request)
    if request.url.path.startswith("/static/"):
        # Always revalidate (ETag makes it cheap): without this Safari guesses a lifetime and keeps old app files.
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def device_from(request: Request):
    tok = (request.headers.get("authorization") or "").removeprefix("Bearer ").strip()
    d = devices.check(tok)
    if not d:
        raise HTTPException(401, "not paired")
    return d


def accounts_device(request: Request):
    """Account switching is off unless ~/.helm/config.json turns it on."""
    device_from(request)
    if not config.ACCOUNTS:
        raise HTTPException(404, "Account switching is off")


@app.post("/api/pair")
async def pair(request: Request):
    body = await request.json()
    tok = devices.redeem(body.get("code", ""), body.get("name", "iPhone"))
    if not tok:
        raise HTTPException(403, "wrong or expired code")
    return {"token": tok}


@app.get("/api/push/key")
def push_key():
    return {"key": push.keys()["public_b64u"]}


@app.post("/api/push/subscribe")
async def push_subscribe(request: Request):
    dev = device_from(request)
    sub = await request.json()
    if not isinstance(sub, dict) or "endpoint" not in sub or "keys" not in sub:
        raise HTTPException(400, "bad subscription")
    if not sub["endpoint"].split("/")[2].endswith(("push.apple.com", "googleapis.com", "mozilla.com")):
        raise HTTPException(400, "unknown push service")
    push.add_subscription(sub, dev["id"])
    log.info("push: %s (%s) signed up", dev["name"], dev["id"])
    return {"ok": True}


@app.post("/api/push/test")
def push_test(request: Request):
    if not push.has_device(device_from(request)["id"]):
        raise HTTPException(409, "This phone isn't signed up for notifications")
    return push.send("Helm", "Test notification from your Mac ✓", url="/", tag="test")


@app.get("/api/commands")
def api_commands(request: Request, chat: str = ""):
    device_from(request)
    c = registry.chats.get(chat)
    return {"commands": commands.catalog(c.cwd if c else None)}


_acct = {"at": 0, "data": None}


@app.get("/api/account")
def api_account(request: Request):
    device_from(request)
    if not config.ACCOUNTS:
        return {"enabled": False}
    if time.time() - _acct["at"] > 30:
        try:
            out = subprocess.run([config.CLAUDE_SWITCH, "status", "--json"], capture_output=True, text=True, timeout=20).stdout
            _acct["data"], _acct["at"] = json.loads(out), time.time()
        except Exception:
            pass
    return {"enabled": True, **(_acct["data"] or {})}


@app.get("/api/accounts")
async def api_accounts(request: Request):
    accounts_device(request)
    try:
        rows = await accounts.list_accounts()
    except ValueError as e:
        raise HTTPException(500, str(e))
    return {"accounts": rows, "login": accounts.login.public()}


@app.get("/api/accounts/usage")
async def api_accounts_usage(request: Request):
    accounts_device(request)
    return {"usage": await accounts.usage(max_age=0 if request.query_params.get("fresh") else 60)}


@app.post("/api/accounts/switch")
async def api_accounts_switch(request: Request):
    accounts_device(request)
    body = await request.json()
    try:
        r = await accounts.switch(body.get("label"), bool(body.get("force")))
    except ValueError as e:
        msg = str(e)
        return JSONResponse({"ok": False, "error": msg, "busy": "mid-reply" in msg, "code": getattr(e, "code", None)},
                            status_code=409)
    _acct["at"] = 0
    return {"ok": True, **(r if isinstance(r, dict) else {})}


@app.post("/api/accounts/save")
async def api_accounts_save(request: Request):
    """Save the Mac's current login under a name (e.g. after a /login by hand)."""
    accounts_device(request)
    try:
        await accounts.save((await request.json()).get("label"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    _acct["at"] = 0
    return {"ok": True}


@app.post("/api/accounts/login")
async def api_accounts_login(request: Request):
    accounts_device(request)
    try:
        return await accounts.login.start((await request.json()).get("label"))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/accounts/login/code")
async def api_accounts_code(request: Request):
    accounts_device(request)
    try:
        r = await accounts.login.code((await request.json()).get("code"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    _acct["at"] = 0
    return r


@app.post("/api/accounts/login/cancel")
async def api_accounts_cancel(request: Request):
    accounts_device(request)
    await accounts.login.cancel()
    return {"ok": True}


@app.get("/api/projects")
def api_projects(request: Request):
    device_from(request)
    rows = projects.load()
    for p in rows:
        p["open"] = sum(1 for c in registry.chats.values() if (c.cwd or "").rstrip("/") == p["path"])
    return {"projects": rows}


@app.get("/api/projects/{project_id}/history")
async def api_history(request: Request, project_id: str):
    device_from(request)
    p = projects.find(project_id)
    if not p:
        raise HTTPException(404, "That project isn't in your list any more")
    rows = await asyncio.to_thread(projects.history, p["path"], set(registry.by_session))
    return {"history": rows}


@app.post("/api/new")
async def api_new(request: Request):
    device_from(request)
    body = await request.json()
    if body.get("project"):
        p = projects.find(body["project"])
        if not p:
            raise HTTPException(404, "That project isn't in your list any more")
        cwd = p["path"]
    else:
        if body.get("resume"):
            raise HTTPException(400, "Pick a project to pick up a chat from")
        cwd = os.path.expanduser("~")
    resume = body.get("resume") or None
    if resume:
        if resume in registry.by_session:   # already open: just go there
            return {"open": registry.by_session[resume]}
        if not projects.has_session(cwd, resume):
            raise HTTPException(404, "That chat's transcript isn't there any more")
    window = body.get("window") or None   # an iTerm2 window id, or "new"
    if window and window != "new" and not any(w["id"] == window for w in registry.windows):
        raise HTTPException(404, "That iTerm2 window is closed. Pick another one.")
    try:
        tid = await hub.new_tab(cwd, claude=not body.get("terminal"), window=window, resume=resume)
    except Exception as e:
        raise HTTPException(503, f"Couldn't open a tab in iTerm2: {e}")
    return {"id": tid}


@app.post("/api/awake")
async def api_awake(request: Request):
    """Keep the Mac awake: {"on": true, "minutes": 60}, {"on": true, "minutes": null} for no end, {"on": false}."""
    device_from(request)
    body = await request.json()
    if not isinstance(body, dict) or type(body.get("on")) is not bool:
        raise HTTPException(400, "on must be true or false")
    if body["on"] and "minutes" not in body:      # never "no end" by accident
        raise HTTPException(400, "Pick how long to keep the Mac awake")
    try:
        if body["on"]:
            keepawake.start(body["minutes"])
        else:
            keepawake.stop()
    except ValueError as e:
        raise HTTPException(400, str(e))
    except AwakeError as e:
        await hub.broadcast(hub.chats_payload())
        raise HTTPException(500, str(e))
    await hub.broadcast(hub.chats_payload())
    return keepawake.public()


@app.post("/api/close")
async def api_close(request: Request):
    """Close a chat's iTerm2 tab (Claude stops; its transcript stays, so it can be picked up again)."""
    device_from(request)
    sid = (await request.json()).get("id")
    if sid not in registry.chats and sid not in hub.terminals:   # only tabs Helm shows, never any other session
        raise HTTPException(404, "That chat is already closed")
    c = registry.chats.get(sid)
    log.info("close %s (%s, %s)", (sid or "")[:8], c.cwd if c else "terminal", c.state if c else "-")
    try:
        await iterm.call("close", sid=sid)
    except Exception as e:
        raise HTTPException(503, f"Couldn't close the tab: {e}")
    hub.terminals.pop(sid, None)
    registry.kick()
    return {"ok": True}


@app.post("/api/windows/label")
async def api_window_label(request: Request):
    device_from(request)
    body = await request.json()
    wid = body.get("id")
    if not any(w["id"] == wid for w in registry.windows):
        raise HTTPException(404, "That iTerm2 window is closed")
    label = windows.set_label(wid, body.get("label"))
    try:
        await iterm.call("label_window", window=wid, label=label or "")
    except Exception as e:   # older helper: the Mac-side file alone is enough
        log.info("label_window on the helper failed: %s", e)
    registry.kick()
    return {"ok": True, "label": label}


UPLOADS = os.path.expanduser("~/.helm/uploads")
MAX_UPLOAD = 30 * 1024 * 1024


@app.post("/api/upload")
async def api_upload(request: Request, chat: str = ""):
    device_from(request)
    c = registry.chats.get(chat)
    if not c:
        raise HTTPException(404, "chat not found")
    t0 = time.time()
    try:
        data = await request.body()
    except ClientDisconnect:
        log.info("upload %s: the phone dropped the connection mid-upload (%s bytes expected)", chat[:8], request.headers.get("content-length"))
        raise HTTPException(400, "upload interrupted")
    if not data:
        raise HTTPException(400, "empty file")
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Files up to 30 MB")
    import re as _re, secrets as _secrets
    name = request.headers.get("x-filename") or "file"
    ext = os.path.splitext(name)[1].lower()
    ext = ext if _re.fullmatch(r"\.[a-z0-9]{1,8}", ext or "") else ""
    os.makedirs(UPLOADS, mode=0o700, exist_ok=True)
    path = os.path.join(UPLOADS, time.strftime("%Y%m%d-") + _secrets.token_hex(6) + ext)
    if os.path.dirname(os.path.realpath(path)) != os.path.realpath(UPLOADS):
        raise HTTPException(400, "bad name")
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(data)
    if ext in (".heic", ".heif"):   # Claude reads JPEG/PNG; convert iPhone photos
        jpg = path[: -len(ext)] + ".jpg"
        r = await asyncio.to_thread(subprocess.run, ["/usr/bin/sips", "-s", "format", "jpeg", path, "--out", jpg],
                                    capture_output=True, timeout=60)
        if r.returncode == 0:
            os.remove(path)
            path = jpg
    log.info("upload %s: %s (%s bytes, body took %.1fs) -> %s", chat[:8], name, len(data), time.time() - t0, os.path.basename(path))
    return {"path": path, "name": name, "size": os.path.getsize(path)}


@app.get("/api/status")
def api_status(request: Request):
    """For `./helm check` on this Mac only (it sends the local secret, never a phone's token)."""
    tok = (request.headers.get("authorization") or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(tok.encode(), config.local_token().encode()):
        raise HTTPException(401, "not allowed")
    return {"iterm": iterm.connected, "chats": len(registry.chats), "devices": len(devices.list_devices()),
            "push": len(push.subscriptions()), "problems": health.public()["problems"], "folder": config.ROOT}


@app.get("/api/devices")
def api_devices(request: Request):
    me = device_from(request)
    return {"devices": devices.list_devices(), "me": me["id"]}


@app.post("/api/devices/revoke")
async def api_revoke(request: Request):
    device_from(request)
    dev_id = (await request.json()).get("id", "")
    ok = devices.revoke(dev_id)
    if ok:
        push.remove_device(dev_id)
    return {"ok": ok}


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    host = (websocket.headers.get("host") or "").split(":")[0]
    origin = websocket.headers.get("origin")
    if host not in ALLOWED_HOSTS or (origin and origin not in ALLOWED_ORIGINS) or outsider(host, websocket.headers):
        await websocket.close(code=4403)
        return
    await hub.serve(websocket)


@app.get("/sw.js")
def sw():
    return FileResponse(os.path.join(WEB, "sw.js"), media_type="application/javascript",
                        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"})


@app.get("/")
def index():
    # Each release gets new file addresses (?v=<change time>), so no cached old copy can be used.
    html = open(os.path.join(WEB, "index.html")).read()
    for f in ("app.css", "app.js"):
        v = int(os.path.getmtime(os.path.join(WEB, f)))
        html = html.replace(f'"/static/{f}"', f'"/static/{f}?v={v}"')
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=WEB), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=config.PORT, log_level="warning", ws_ping_interval=20)
