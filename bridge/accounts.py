"""Claude accounts for the phone, through `claude-switch --json` (the only code that touches Claude logins).

The bridge never sees a token: for a sign-in it only relays the sign-in link (out) and the one-time code
the sign-in page shows (in). Neither is logged.
"""
import asyncio, json, logging, re, secrets, time

from bridge import config

log = logging.getLogger("helm.accounts")
LABEL = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
CS = config.CLAUDE_SWITCH


class AccountError(ValueError):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code   # e.g. "needs_signin": the saved sign-in no longer works


async def _run(*args, timeout=90):
    proc = await asyncio.create_subprocess_exec(CS, *args, "--json", stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.PIPE)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        raise ValueError("claude-switch took too long")
    lines = [l for l in out.decode().splitlines() if l.strip()]
    data = json.loads(lines[-1]) if lines else {}
    if isinstance(data, dict) and data.get("error"):
        raise AccountError(data["error"], data.get("code"))
    if proc.returncode:
        raise ValueError("claude-switch failed")
    return data


async def list_accounts():
    rows = await _run("list")
    return rows if isinstance(rows, list) else []


async def switch(label, force=False):
    if not LABEL.match(label or ""):
        raise ValueError("Unknown account")
    try:
        return await _run(label, *(["--force"] if force else []))
    finally:
        _usage["at"] = 0


async def save(label):
    if not LABEL.match(label or "") or label.lower() in ("list", "save", "login", "remove", "status", "usage"):
        raise ValueError("Use 1–24 letters, digits, - or _ for the name (e.g. home, work).")
    return await _run("save", label)


_usage = {"at": 0, "rows": {}}


async def usage(max_age=60):
    """Per-account limits via `claude-switch usage` (numbers only). Keeps the last known numbers for an
    account whose saved login can't be read right now, marked with when they were read."""
    now = time.time()
    if now - _usage["at"] > max_age:
        _usage["at"] = now
        try:
            rows = await _run("usage", timeout=40)
        except ValueError as e:
            log.info("usage: %s", e)
            rows = []
        for r in rows if isinstance(rows, list) else []:
            if not r.get("error"):
                _usage["rows"][r["label"]] = {**r, "at": now}
            elif r["label"] in _usage["rows"]:
                _usage["rows"][r["label"]].update(old=True, signin=r.get("signin"))
            else:
                _usage["rows"][r["label"]] = {"label": r["label"], "signin": r.get("signin"), "error": r["error"], "at": now}
    return _usage["rows"]


class Login:
    """One sign-in at a time, driven from the phone."""

    def __init__(self):
        self.cur = None

    def public(self):
        c = self.cur
        if not c:
            return None
        return {k: c[k] for k in ("id", "label", "state", "url", "email", "daysLeft", "error", "note")}

    async def start(self, label):
        if not LABEL.match(label or "") or label.lower() in ("list", "save", "login", "remove", "status", "usage"):
            raise ValueError("Use 1–24 letters, digits, - or _ for the name (e.g. home, work).")
        await self.cancel()
        proc = await asyncio.create_subprocess_exec(CS, "login", label, "--json", stdin=asyncio.subprocess.PIPE,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        self.cur = {"id": secrets.token_hex(6), "label": label, "state": "starting", "url": None, "email": None,
                    "daysLeft": None, "error": None, "note": None, "proc": proc, "at": time.time()}
        self.cur["task"] = asyncio.create_task(self._read(self.cur))
        for _ in range(60):   # wait for the link (normally under 2 s)
            if self.cur["state"] != "starting":
                break
            await asyncio.sleep(0.25)
        return self.public()

    async def _read(self, c):
        proc = c["proc"]
        try:
            async for raw in proc.stdout:
                try:
                    d = json.loads(raw)
                except ValueError:
                    continue
                ev = d.get("event")
                if ev == "url":
                    c["url"], c["state"] = d["url"], "waiting"
                elif ev == "code_sent":
                    c["state"], c["note"] = "checking", None
                elif ev == "bad_code":
                    c["note"] = "That doesn't look like a sign-in code."
                elif ev == "saved":
                    c.update(state="saved", email=d.get("email"), daysLeft=d.get("daysLeft"))
                    _usage["at"] = 0   # a new sign-in: check it again rather than show the old verdict
                elif d.get("error"):
                    c.update(state="error", error=d["error"])
            await proc.wait()
            if c["state"] not in ("saved", "error"):
                c.update(state="error", error="The sign-in ended before it finished.")
        finally:
            log.info("login %s -> %s", c["label"], c["state"])

    async def code(self, code):
        c = self.cur
        if not c or c["state"] not in ("waiting", "checking") or not c["proc"].stdin:
            raise ValueError("No sign-in is waiting for a code")
        code = (code or "").strip()
        if not code:
            raise ValueError("Paste the code first")
        c["proc"].stdin.write((json.dumps({"code": code}) + "\n").encode())
        await c["proc"].stdin.drain()
        c["state"] = "checking"
        for _ in range(80):   # up to 20 s for Claude Code to finish and claude-switch to save
            if c["state"] in ("saved", "error") or c.get("note"):
                break
            await asyncio.sleep(0.25)
        return self.public()

    async def cancel(self):
        c, self.cur = self.cur, None
        if not c:
            return
        proc = c["proc"]
        if proc.returncode is None:
            try:
                proc.stdin.close()      # claude-switch cancels and cleans up its temporary login
                await asyncio.wait_for(proc.wait(), 5)
            except Exception:
                proc.kill()


login = Login()
