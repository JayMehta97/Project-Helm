"""Local end-to-end check of the bridge, acting like the phone (read-only: never sends input).
Pairs a temporary device, lists chats, follows one chat, then revokes the device.
Run: .venv/bin/python tests/e2e_local.py [project-name-to-follow]
"""
import asyncio, json, sys, time, urllib.request
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import websockets
from bridge import config, devices

HOST = f"127.0.0.1:{config.PORT}"
BASE = "http://" + HOST


def pair():
    code = devices.new_pairing_code()
    req = urllib.request.Request(BASE + "/api/pair", data=json.dumps({"code": code, "name": "e2e-test"}).encode(),
                                 headers={"Content-Type": "application/json", "Host": "127.0.0.1"})
    return json.load(urllib.request.urlopen(req))["token"]


async def main():
    want = sys.argv[1] if len(sys.argv) > 1 else "Helm"
    token = pair()
    try:
        async with websockets.connect(f"ws://{HOST}/ws", origin=BASE) as ws:
            await ws.send(json.dumps({"t": "auth", "token": token}))
            chats = None
            while chats is None:
                m = json.loads(await ws.recv())
                if m["t"] == "chats":
                    chats = m
            print(f"iterm connected: {chats['iterm']}; {len(chats['chats'])} chats")
            for c in chats["chats"]:
                print(f"  {c['state']:8} {str(c.get('block') or ''):10} {c['project']:18} {str(c.get('title'))[:50]}")
            target = next((c for c in chats["chats"] if c["project"] == want), None)
            if not target:
                return
            await ws.send(json.dumps({"t": "sub", "id": target["id"], "since": 0}))
            got_events = got_screen = None
            t0 = time.time()
            while time.time() - t0 < 8 and not (got_events is not None and got_screen):
                m = json.loads(await asyncio.wait_for(ws.recv(), 8))
                if m["t"] == "events" and m["id"] == target["id"] and got_events is None:
                    kinds = {}
                    for e in m["items"]:
                        kinds[e["k"]] = kinds.get(e["k"], 0) + 1
                    got_events = len(m["items"])
                    print(f"followed '{want}': {got_events} events, title={m.get('title')!r}, kinds={kinds}")
                if m["t"] == "screen" and m["id"] == target["id"]:
                    got_screen = True
                    nonblank = [l for l in m["lines"] if l.strip()]
                    print(f"live screen: {len(m['lines'])} rows, {len(nonblank)} non-blank, cursor={m.get('cursor')}")
            # guard checks (no input actually typed)
            await ws.send(json.dumps({"t": "keys", "req": 1, "id": target["id"], "keys": ["ctrl-c"]}))
            await ws.send(json.dumps({"t": "keys", "req": 2, "id": target["id"], "keys": ["left"]}))
            acks = {}
            while len(acks) < 2:
                m = json.loads(await asyncio.wait_for(ws.recv(), 5))
                if m["t"] == "ack":
                    acks[m["req"]] = m
            print("guard ctrl-c without confirm ->", acks[1].get("error"))
            print("guard ← while not in a dialog ->", (acks[2].get("error") or "")[:60])
    finally:
        d = devices.check(token)
        if d:
            devices.revoke(d["id"])
    # bad token / bad origin must be refused
    try:
        async with websockets.connect(f"ws://{HOST}/ws", origin="https://evil.example") as ws:
            await ws.send(json.dumps({"t": "auth", "token": "x"}))
            await ws.recv()
            print("bad origin: NOT refused")
    except Exception as e:
        print("bad origin refused ✓")
    async with websockets.connect(f"ws://{HOST}/ws", origin=BASE) as ws:
        await ws.send(json.dumps({"t": "auth", "token": token}))
        print("revoked token ->", json.loads(await ws.recv())["t"])

asyncio.run(main())
