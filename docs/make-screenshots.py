"""Remakes the README's screenshots: the real phone app, filled with made-up work chats. Nothing here is used by Helm.
Starts a small local server and headless Chrome with an empty throwaway profile; reads none of your chats.

Run: python3 docs/make-screenshots.py [name ...]
"""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(os.path.dirname(HERE), "web", "app")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SHOTS = {      # name -> (page, something to press or run once it has drawn)
    "pair": ("pair", ""), "chats": ("chats", ""), "chat": ("chat=shop", ""), "question": ("chat=site", ""),
    "permission": ("chat=api", ""), "new-chat": ("new", ""), "keep-awake": ("chats", "awakeSheet()"), "settings": ("settings", ""),
}

DEMO = r"""
(() => {
const now = Date.now(), ago = (m) => new Date(now - m * 60000).toISOString(), page = new URLSearchParams(location.search);
const still = document.createElement("style"); still.textContent = "*,*::before,*::after{animation:none!important;transition:none!important}"; document.head.append(still);   // no picture halfway through a slide
localStorage.clear(); if (page.get("shot") !== "pair") localStorage.setItem("helm.token", "demo");
const ask = { kind: "question", head: ["Which sign-in should the new site use?"], tabs: [{ label: "Sign-in", done: false }], q: null, multi: false, hint: "", end_row: null, preview: false,
  options: [["Email link", "No passwords to store or reset"], ["Google", "One tap for most people"], ["Password", "Works everywhere, more to look after"]].map(([label, d], i) => ({ n: i + 1, label, more: [d], sel: !i, check: null })) };
ask.tool = { name: "AskUserQuestion", input: { questions: [{ question: ask.head[0], header: "Sign-in", multiSelect: false, options: ask.options.map((o) => ({ label: o.label, description: o.more[0] })) }] } };
const perm = { kind: "permission", head: ["Bash command", "", "npm run migrate -- --env staging", "Run the database migration on staging", "", "Do you want to proceed?"], tabs: [], q: null, multi: false, hint: "", end_row: null, preview: false,
  tool: { name: "Bash", input: { command: "npm run migrate -- --env staging", description: "Run the database migration on staging" } },
  options: ["Yes", "Yes, and don't ask again for npm run migrate", "No"].map((label, i) => ({ n: i + 1, label, more: [], sel: !i, check: null })) };
const chat = (id, project, title, state, x) => ({ id, sessionId: id, cwd: "/Users/you/code/" + project, project, title, state, block: null, waitingFor: null, laptopTyping: false, ctx: 20, model: "Opus", mode: "default", rev: 1, tabIndex: 1, windowIndex: 1, windowId: "w1", branch: "main", prompt: null, lastDoneAt: null, ...x });
const chats = [
  chat("site", "website", "Add sign-in to the new site", "blocked", { block: "question", prompt: ask, activity: "Which sign-in should the new site use?", ctx: 31 }),
  chat("api", "orders-api", "Move orders to the new table", "blocked", { block: "permission", prompt: perm, activity: "Run npm run migrate", ctx: 58, branch: "new-orders-table", windowId: "w2", windowIndex: 2 }),
  chat("shop", "checkout", "Fix the checkout total", "working", { activity: "Running the tests", ctx: 42, branch: "fix-total" }),
  chat("dashboard", "dashboard", "Add filters to the orders page", "idle", { lastDoneAt: ago(12), ctx: 24 }),
  chat("search", "search-api", "Speed up product search", "idle", { lastDoneAt: ago(47), ctx: 83, windowId: "w2", windowIndex: 2 })];
const events = {
  shop: [{ k: "user", text: "The checkout total is wrong when a discount code is used. Find out why and fix it.", ts: ago(6) },
    { k: "assistant", text: "I'll look at how the total is worked out first.", ts: ago(6) },
    { k: "tool", id: "1", name: "Read", summary: "src/checkout/total.js", ts: ago(5) }, { k: "tool_result", toolUseId: "1", text: "ok", ts: ago(5) },
    { k: "assistant", text: "Found it. The discount is taken off **after** tax is added, so tax is charged on the full price.\n\nThe order should be:\n\n1. Add up the items\n2. Take off the discount\n3. Add tax to what's left\n\nI'll change that and add a test with a discount code.", ts: ago(4) },
    { k: "tool", id: "2", name: "Bash", summary: "npm test", ts: ago(1) }],
  site: [{ k: "user", text: "Add sign-in to the new site", ts: ago(3) }, { k: "assistant", text: "Before I start, I need one decision from you.", ts: ago(2) }],
  api: [{ k: "user", text: "Move orders to the new table, on staging first", ts: ago(9) }, { k: "assistant", text: "The migration is written and its tests pass. Next I'll run it on staging.", ts: ago(1) }] };
for (const l of Object.values(events)) l.forEach((e, i) => { e.seq = i + 1; });
window.WebSocket = class { constructor() { this.readyState = 1; setTimeout(() => this.onopen && this.onopen(), 5); }
  close() {} tell(m) { setTimeout(() => this.onmessage && this.onmessage({ data: JSON.stringify(m) }), 5); }
  send(s) { const m = JSON.parse(s);
    if (m.t === "auth") { this.tell({ t: "hello" }); this.tell({ t: "chats", chats, iterm: true, terminals: [], windows: [{ id: "w1", n: 1, label: "Frontend", tabs: 3 }, { id: "w2", n: 2, label: "Backend", tabs: 2 }], health: null, battery: { pct: 82, power: false, charging: false, draining: true, state: "discharging", left: 400 }, awake: { on: true, until: Math.ceil(now / 3600000) * 3600 + 7200, ok: true } }); }
    if (m.t === "sub") this.tell({ t: "events", id: m.id, items: events[m.id] || [], reset: true, more: false }); } };
const lists = { "/api/projects": { projects: ["checkout", "dashboard", "orders-api", "search-api", "website"].map((name, i) => ({ id: "p" + i, name, short: "~/code/" + name, branch: ({ checkout: "fix-total", "orders-api": "new-orders-table" })[name] || "main", open: chats.filter((c) => c.project === name).length })) },
  "/api/devices": { me: "a", devices: [{ id: "a", name: "iPhone", created: now / 1000 }] }, "/api/account": { enabled: false }, "/api/commands": { commands: [] } };
window.fetch = async (u) => new Response(JSON.stringify(lists[String(u).split("?")[0]] || {}), { headers: { "Content-Type": "application/json" } });
navigator.serviceWorker.register = () => Promise.resolve();
window.addEventListener("load", () => { window.checkPush = () => setPush("on"); setTimeout(() => { if (page.get("run")) (0, eval)(page.get("run")); }, 600); });
})();
"""
FRAME = """<!doctype html><meta charset=utf-8><style>html,body{margin:0;background:transparent}
.p{position:absolute;left:55px;top:12px;width:390px;height:844px;border:8px solid #05080d;border-radius:54px;overflow:hidden;background:#0F1621;box-shadow:0 0 0 1.5px #46505f}
.b{height:46px;color:#fff;font:600 16px system-ui;padding:15px 34px 0;box-sizing:border-box}iframe{border:0;width:390px;height:798px;display:block}</style>
<div class=p><div class=b>9:41</div><iframe src="%s"></iframe></div>"""


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path, _, query = self.path.partition("?")
        kind = "text/html; charset=utf-8"
        if path.startswith("/frame/"):
            page, run = SHOTS[path[7:]]
            from urllib.parse import quote
            body = (FRAME % f"/?shot={quote(path[7:])}&run={quote(run)}#{page}").encode()
        elif path == "/demo.js":
            body, kind = DEMO.encode(), "text/javascript"
        elif path == "/":
            html = open(os.path.join(APP, "index.html")).read()
            body = html.replace('<script src="/static/app.js">', '<script src="/demo.js"></script><script src="/static/app.js">').encode()
        else:
            f = os.path.join(APP, os.path.basename(path))
            if not path.startswith("/static/") or not os.path.isfile(f):
                self.send_error(404)
                return
            body, kind = open(f, "rb").read(), {"css": "text/css", "js": "text/javascript", "png": "image/png"}.get(f.rsplit(".")[-1], "application/json")
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def shoot(name, port, tmp):
    out = os.path.join(HERE, "images", name + ".png")
    # A made-up keychain: without these two flags Chrome can ask about the real one.
    cmd = [CHROME, "--headless=new", "--use-mock-keychain", "--password-store=basic", "--no-first-run", "--disable-extensions",
           "--disable-background-networking", f"--user-data-dir={tmp}/{name}", "--window-size=516,884", "--force-device-scale-factor=2",
           "--default-background-color=00000000", "--hide-scrollbars", "--virtual-time-budget=4000", f"--screenshot={out}", f"http://127.0.0.1:{port}/frame/{name}"]
    subprocess.run(cmd, capture_output=True, timeout=50)
    return f"{name}: {os.path.getsize(out) // 1024} KB" if os.path.exists(out) else f"{name}: FAILED"


if __name__ == "__main__":
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    tmp = tempfile.mkdtemp(prefix="helm-shots-")
    try:
        os.makedirs(os.path.join(HERE, "images"), exist_ok=True)
        with ThreadPoolExecutor(3) as pool:
            for line in pool.map(lambda n: shoot(n, server.server_port, tmp), sys.argv[1:] or SHOTS):
                print(line)
    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
