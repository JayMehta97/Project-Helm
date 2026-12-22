"""Who gets notified: phone or Mac turns, answers given on either, and health warnings held while the Mac is in use.
Nothing is really sent, and nothing in ~/.helm is touched.

Run: .venv/bin/python tests/test_notify.py
"""
import asyncio, logging, os, shutil, sys, tempfile, types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.disable(logging.CRITICAL)
from bridge import health, hub as hubmod, presence, push
from bridge.health import Health
from bridge.hub import Hub
from bridge.registry import Chat, Registry

TMP = tempfile.mkdtemp()
health.FILE = os.path.join(TMP, "health.json")
health.RETRY_GAP_S = 0
sent, away, results = [], [False], []
push.send = lambda title, body, url="/", tag=None: sent.append(tag) or {"sent": 1}
presence.away_for = lambda s: away[0]


def check(name, ok):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name)


class ITerm:
    connected = True
    screen = []

    async def call(self, op, **k):
        return {"lines": self.screen} if op == "screen" else True


def make():
    it = ITerm()
    h = Hub(Registry(it, None), it)
    c = Chat("CHAT0001")
    c.session_id, c.state, c.cwd = "s1", "working", "/tmp/project"
    h.reg.chats[c.id], h.reg.by_session["s1"] = c, c.id
    h.health = Health()
    return h, c


async def ev(h, name, tool=None):
    await h.on_hook(None, {"hook_event_name": name, "session_id": "s1", "tool_name": tool, "tool_input": {}})


async def notified(h, c, kind="blocked"):
    n = len(sent)
    h.last_push.clear()
    await h._push(c.id, kind, "t", "b", "/")
    return len(sent) > n


async def main():
    h, c = make()
    await ev(h, "UserPromptSubmit")
    check("Mac message, Mac in use: no notification", not await notified(h, c))
    away[0] = True
    check("Mac message, Mac left alone: notification", await notified(h, c))
    away[0] = False

    await ev(h, "PreToolUse", "AskUserQuestion")
    h.mark_phone(c.id, "answer")
    await ev(h, "PostToolUse", "AskUserQuestion")
    check("question answered on the phone: next one notifies", await notified(h, c))
    await ev(h, "PreToolUse", "AskUserQuestion")
    await asyncio.sleep(0.01)
    await ev(h, "PostToolUse", "AskUserQuestion")
    check("next question answered on the Mac: no more notifications", not await notified(h, c))

    h.mark_phone(c.id, "message")
    await ev(h, "PermissionRequest", "Bash")
    await ev(h, "PostToolUse", "Bash")
    check("permission nobody pressed a key for: still follows the phone", await notified(h, c))
    await h.on_helper_event({"ev": "typing", "sid": c.id})
    check("Mac key while Claude works: still follows the phone", await notified(h, c))
    await ev(h, "PermissionRequest", "Bash")
    await h.on_helper_event({"ev": "typing", "sid": c.id})
    check("Mac key while a permission waits: follows the Mac", not await notified(h, c))
    c.state = "blocked"
    await h.do_keys(None, {"id": c.id, "keys": ["1"]})
    check("answered from the phone's Screen view: follows the phone", await notified(h, c))

    sent.clear()
    h, c = make()
    await h.health.report("dialog")
    check("health warning, Mac in use: held, but shown in the app",
          not sent and h.health.public()["problems"][0]["kind"] == "dialog")
    await ev(h, "PostToolUse", "Bash")
    check("still in use at the next hook: still held", not sent)
    away[0] = True
    await ev(h, "PostToolUse", "Bash")
    check("Mac left alone: sent at the next hook", sent == ["health:dialog"])
    await ev(h, "PostToolUse", "Bash")
    await h.health.clear("dialog"); await h.health.report("dialog")
    check("sent once per version", sent == ["health:dialog"])
    away[0] = False
    await h.health.report("hooks"); await h.health.clear("hooks")
    away[0] = True
    await h.health.retry()
    check("fixed before you left: never sent", sent == ["health:dialog"])

    real = asyncio.sleep
    hubmod.asyncio = types.SimpleNamespace(**{**vars(asyncio), "sleep": lambda s: real(0)})
    try:
        for name, screen, want in (
                ("dialog gone, message box back: no warning", ["─" * 80, "❯ ", "─" * 80], False),
                ("unreadable dialog: warning", ["something new"], True)):
            h, c = make()
            c.state, c.block_kind, h.iterm.screen = "blocked", "permission", screen
            await h.read_prompt(c.id)
            check(name, ("dialog" in h.health.problems) == want)
    finally:
        hubmod.asyncio = asyncio


try:
    asyncio.run(main())
finally:
    shutil.rmtree(TMP)
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
