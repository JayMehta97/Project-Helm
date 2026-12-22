"""Notification sign-ups: one per phone, dead ones removed, none lost while sending. Nothing is really sent.

Run: .venv/bin/python tests/test_push.py
"""
import os, shutil, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bridge import push

TMP = tempfile.mkdtemp()
push.HELM_DIR, push.KEYS, push.SUBS = TMP, os.path.join(TMP, "vapid.json"), os.path.join(TMP, "subs.json")
results = []


def check(name, ok):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name)


def sub(n):
    return {"endpoint": f"https://web.push.apple.com/{n}", "keys": {}}


def have():
    return [(s["device"], s["sub"]["endpoint"][-1]) for s in push.subscriptions()]


push._write_private(push.SUBS, [{"sub": sub("0"), "device": "iphone", "added": 1}])
push.add_subscription(sub("1"), "dev1")
check("replaces one saved before sign-ups had a device", have() == [("dev1", "1")])
push.add_subscription(sub("2"), "dev1")
check("a phone's new sign-up replaces its old one", have() == [("dev1", "2")])
push.add_subscription(sub("3"), "dev2")
check("a second phone is kept too", have() == [("dev1", "2"), ("dev2", "3")] and push.has_device("dev2"))


class Gone(push.WebPushException):
    def __init__(self):
        super().__init__("gone")
        self.response = type("R", (), {"status_code": 410})()


def fake(subscription_info, **_):
    if subscription_info["endpoint"].endswith("2"):
        push.add_subscription(sub("4"), "dev3")     # another phone signs up while this is sending
        raise Gone()


push.webpush = fake
r = push.send("t", "b")
check("a dead one is removed, one added meanwhile is kept", r == {"sent": 1, "removed": 1, "errors": []} and have() == [("dev2", "3"), ("dev3", "4")])
push.remove_device("dev2")
check("removing a phone removes its sign-up", have() == [("dev3", "4")])

shutil.rmtree(TMP)
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
