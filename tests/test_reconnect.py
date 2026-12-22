"""iTerm2 connecting while the phone has a chat open: the bridge must go on listening while it asks for that screen.
Uses a stand-in helper on a throwaway socket.

Run: .venv/bin/python tests/test_reconnect.py
"""
import asyncio, json, os, shutil, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bridge import config, localsock
from bridge.hub import Hub

TMP = tempfile.mkdtemp(dir="/tmp")     # a socket path must be short
config.HELM_DIR, config.LOG_DIR = TMP, os.path.join(TMP, "logs")
config.BRIDGE_SOCK, config.LOCAL_TOKEN_FILE = os.path.join(TMP, "s"), os.path.join(TMP, "t")


class Reg:
    chats, windows, session_ids = {}, [], set()

    def kick(self):
        pass


class Phone:
    subs = {"chat1"}

    def __init__(self):
        self.got = []

    async def send(self, msg):
        self.got.append(msg["t"])


async def main():
    link = localsock.ITermLink()
    hub, phone = Hub(Reg(), link), Phone()
    link.on_event = hub.on_helper_event
    hub.clients.add(phone)
    server = await localsock.start(link, None)
    r, w = await asyncio.open_unix_connection(config.BRIDGE_SOCK)
    w.write((json.dumps({"t": "hello", "role": "iterm", "token": config.local_token()}) + "\n").encode())

    async def helper():
        while line := await r.readline():
            m = json.loads(line)
            res = {"lines": ["hi"], "faint": None, "cursor": [0, 0]} if m["op"] == "screen" else True
            w.write((json.dumps({"id": m["id"], "ok": True, "result": res}) + "\n").encode())

    t = asyncio.create_task(helper())
    await asyncio.sleep(1)
    ok = link.connected and "screen" in phone.got
    print(("PASS " if ok else "FAIL ") + "the open chat's screen arrives within a second of iTerm2 connecting")
    t.cancel(); w.close(); server.close()
    return ok

ok = asyncio.run(main())
shutil.rmtree(TMP)
sys.exit(0 if ok else 1)
