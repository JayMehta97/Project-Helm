"""Keep awake: timing, restart, saved state, and what happens when something fails.
Uses a throwaway folder, and `sleep` in place of caffeinate except where it says otherwise.

Run: .venv/bin/python tests/test_keepawake.py
"""
import asyncio, logging, os, shutil, subprocess, sys, tempfile, time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
logging.disable(logging.CRITICAL)
from bridge import keepawake
from bridge.hub import Hub
from bridge.keepawake import AwakeError, KeepAwake

TMP = tempfile.mkdtemp()
F = os.path.join(TMP, "awake.json")
OFF = {"on": False, "until": None, "ok": True}
SLEEP = ("/bin/sh", "-c", "exec sleep 60", "x")     # takes and ignores the -t that Helm adds
results, made = [], []


def new(command=SLEEP, path=F):
    made.append(KeepAwake(path, command))
    return made[-1]


def check(name, ok):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name)


def raises(kind, f, *a):
    try:
        f(*a)
    except kind:
        return True
    return False


k = new()
check("off at first", k.public() == OFF and k.tick() is False and k.proc is None)
for bad in (0, -5, 7 * 24 * 60 + 1, "30", 1.5, True):
    check(f"refuses {bad!r}", raises(ValueError, k.start, bad) and not k.on)
k.start(30)
check("30 minutes", k.on and abs(k.until - time.time() - 1800) < 2 and k.running() and k.public()["ok"])
check("caffeinate gets the time left", k.proc.args[-2] == "-t" and 1800 <= int(k.proc.args[-1]) <= 1810)
first = k.proc
k.start(None)
check("changed to no end: new process without a limit, old one gone",
      k.until is None and k.running() and "-t" not in k.proc.args and first.poll() is not None)
k.proc.kill(); k.proc.wait(); k.started -= 60; dead = k.proc
check("started again when killed", k.tick() is False and k.proc is not dead and k.running())
r = new(); r.tick()
check("a restart carries on", r.on and r.until is None and r.running())
r._end(r.proc)
p = k.proc
k.stop()
check("stop ends the process", k.public() == OFF and p.poll() is not None and not new().on)
k.start(1); p = k.proc; k.until = time.time() - 1
check("past its end it isn't shown as on, even before tick", k.public() == OFF)
check("ends when the time is up", k.tick() is True and not k.on and p.poll() is not None and k.tick() is False)
k._save(True, time.time() - 1)
late = new()
check("time ran out while the bridge was down", late.tick() is True and not late.on and late.proc is None)

for text in ("{broken", '{"on":true,"until":NaN}', '{"on":true,"until":Infinity}', '{"on":true,"until":1e300}',
             '{"on":true,"until":true}', '{"on":true,"until":"5"}', "[]"):
    open(F, "w").write(text)
    check(f"bad file means off: {text}", new().public() == OFF)
os.unlink(F)

# caffeinate can't start
k = new(("/nonexistent/caffeinate",))
check("can't start: says so, stays off", raises(AwakeError, k.start, 30) and k.public() == OFF and not os.path.exists(F))
k = new(); k.start(30); good, until = k.proc, k.until
k.command = ["/nonexistent/caffeinate"]
check("can't change it: the earlier one carries on", raises(AwakeError, k.start, 60) and k.proc is good and k.running() and k.until == until)

# it ends straight away
k.command = ["/usr/bin/false"]; good.kill(); good.wait(); k.started -= 60
k.tick(); k.proc.wait()
seen = [k.tick() for _ in range(20)]
check("ends at once: the phone is told, once", seen.count(True) == 1 and k.public()["on"] and k.public()["ok"] is False)
check("ends at once: waits before trying again", k.proc is None and k.fails >= 1 and k.retry_at > time.monotonic() + 1)
k.command, k.retry_at = list(SLEEP), 0
check("recovers, and the phone is told", k.tick() is True and k.public()["ok"] is True)

# the choice can't be saved (as root these would not fail, but Helm doesn't run as root)
os.chmod(TMP, 0o500)
good, until = k.proc, k.until
check("can't save on: the earlier one carries on", raises(AwakeError, k.start, None) and k.proc is good and k.running() and k.until == until)
k.stop()
check("can't save off: still off", k.public() == OFF and good.poll() is not None)
os.chmod(TMP, 0o700)

real_replace = os.replace
def full(*a): raise OSError(28, "No space left on device")
k.start(30); os.replace = full; k.stop(); os.replace = real_replace
check("disk full while turning off: a restart doesn't turn it on", not new().on and os.listdir(TMP) == [])

# the real caffeinate
k = new(("/usr/bin/caffeinate", "-i", "-w", str(os.getpid())))
keepawake.SLACK = 0
k.proc = k._spawn(time.time() + 1); t = time.time()
try:
    code = k.proc.wait(timeout=5)
except subprocess.TimeoutExpired:
    code = None
check("the real caffeinate ends by itself at the end time", code == 0 and time.time() - t < 3)
keepawake.SLACK = 5
check("Helm's own command", KeepAwake(F).command == ["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])


# the loop that carries it: nothing that fails may stop it, or the live chat updates
class Reg:
    chats, windows, session_ids = {}, [], set()


class Link:
    connected = True


class Phone:
    subs = {"good"}

    def __init__(self):
        self.got = []

    async def send(self, msg):
        self.got.append(msg)


class Transcript:
    title, events = None, []

    def __init__(self, bad):
        self.bad, self.n = bad, 0

    def poll(self):
        self.n += 1
        if self.bad:
            raise OSError("unreadable")
        return [{"seq": self.n}]


class BrokenAwake:
    def tick(self):
        raise RuntimeError("broken")

    def public(self):
        return OFF


async def loop_for(awake, secs):
    hub, phone = Hub(Reg(), Link()), Phone()
    hub.transcripts, hub.sync_transcripts, hub.keepawake = {"bad": Transcript(True), "good": Transcript(False)}, lambda: [], awake
    hub.clients.add(phone)
    t = asyncio.create_task(hub.transcript_loop())
    await asyncio.sleep(secs)
    alive = not t.done()
    t.cancel()
    return alive, [m["t"] for m in phone.got], phone.got


async def loops():
    ending = new(); ending.start(1); ending.until = time.time() + 0.5; ending.shown = ending.public()
    return await asyncio.gather(loop_for(BrokenAwake(), 1.3), loop_for(ending, 1.3))

(alive, kinds, _), (alive2, _, got) = asyncio.run(loops())
check("keep awake failing doesn't stop chat updates", alive and kinds.count("events") >= 2)
last = [m for m in got if m["t"] == "chats"]
check("an unreadable transcript doesn't stop it ending on time", alive2 and len(last) == 1 and last[0]["awake"] == OFF)

for k in made:
    k._end(k.proc)
shutil.rmtree(TMP)
print(f"\n{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
