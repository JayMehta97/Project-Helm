"""The Mac's battery, for the phone: charge, whether it's on power, time left, and battery health
(macOS's Maximum Capacity, Condition and cycle count).

Notifies the phone when the battery is draining (on battery, or on a charger too weak to keep up) and drops
to 10%, and again at 2%. Each alert fires once per discharge: it re-arms only once the battery has charged
back 3 points above its line, so a loose cable doesn't repeat it. What was sent is kept in ~/.helm/battery.json,
so a bridge restart doesn't repeat it either, and one level never alerts more than once in 30 minutes.
"""
import asyncio, json, logging, os, re, subprocess, time

from bridge import config, push

log = logging.getLogger("helm.battery")
POLL = 30            # seconds between charge reads
HEALTH_EVERY = 600   # seconds between health reads (it changes over weeks)
ALERTS = (10, 2)     # percent, highest first
REARM = 3            # points above a line the battery must charge back to before that alert can fire again
MIN_GAP = 1800       # seconds: never the same level twice within this, whatever else happens
FILE = os.path.join(config.HELM_DIR, "battery.json")


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout


def read_charge():
    """{'pct','power','charging','state','left'} from `pmset -g batt`, or None on a Mac without a battery."""
    out = _run(["pmset", "-g", "batt"])
    m = re.search(r"InternalBattery[^\t]*\t\s*(\d+)%;\s*([^;]+);\s*([^\n]*)", out)
    if not m:
        return None
    state = m.group(2).strip()                       # charging, discharging, charged, AC attached, finishing charge
    rest = m.group(3)
    t = re.search(r"(\d+):(\d\d) remaining", rest)
    left = int(t.group(1)) * 60 + int(t.group(2)) if t and (t.group(1), t.group(2)) != ("0", "00") else None
    # draining: the charge is going down, also when a charger is attached but can't keep up
    return {"pct": int(m.group(1)), "power": "'AC Power'" in out, "charging": state in ("charging", "finishing charge"),
            "draining": state == "discharging", "state": state, "left": left}


def read_health():
    """{'max','condition','cycles'} from System Information's Power section (fields may be missing)."""
    out = _run(["system_profiler", "SPPowerDataType"])
    h = {}
    if m := re.search(r"Maximum Capacity:\s*(\d+)%", out):
        h["max"] = int(m.group(1))
    if m := re.search(r"Condition:\s*(.+)", out):
        h["condition"] = m.group(1).strip()
    if m := re.search(r"Cycle Count:\s*(\d+)", out):
        h["cycles"] = int(m.group(1))
    return h


class Battery:
    def __init__(self, on_change=None):
        self.on_change = on_change   # async callback() when what the phone shows changes
        self.info = None             # charge + health, for the phone
        self.health = {}
        self.health_at = 0
        try:                         # alert level -> when it was sent, for levels not re-armed yet
            d = json.load(open(FILE))
            self.fired = {int(k): v for k, v in d.get("fired", {}).items()}
            self.sent = {int(k): v for k, v in d.get("sent", {}).items()}   # level -> last time it was sent
        except (OSError, ValueError, AttributeError):
            self.fired, self.sent = {}, {}

    def public(self):
        return self.info

    async def loop(self):
        while True:
            try:
                await self.tick()
            except Exception as e:
                log.info("battery: %s", e)
            await asyncio.sleep(POLL)

    async def tick(self):
        c = await asyncio.to_thread(read_charge)
        if c is None:
            if self.info is not None:
                self.info = None
                await self._changed()
            return
        if time.time() - self.health_at > HEALTH_EVERY:
            try:
                self.health = await asyncio.to_thread(read_health)
                self.health_at = time.time()
            except Exception as e:
                log.info("battery health: %s", e)
        info = {**c, **self.health}
        if info != self.info:       # update the phone first: the alert below can take a few seconds to send
            self.info = info
            await self._changed()
        await self.check_alerts(c)

    async def check_alerts(self, c):
        pct, now = c["pct"], time.time()
        rearm = {a for a in self.fired if pct >= a + REARM}
        if rearm:
            for a in rearm:
                del self.fired[a]
            self._save()
        if not c["draining"]:
            return
        due = [a for a in ALERTS if pct <= a and a not in self.fired and now - self.sent.get(a, 0) > MIN_GAP]
        if not due:
            return
        for a in due:                          # at 2% straight away: send only the 2% alert, not both
            self.fired[a] = self.sent[a] = now
        self._save()
        level = min(due)
        left = f" About {c['left'] // 60}:{c['left'] % 60:02d} left." if c.get("left") else ""
        what = (f"The Mac is at {pct}% and draining: its charger is plugged in but can't keep up." if c["power"]
                else f"The Mac is at {pct}% and not charging.")
        ask = "Use a stronger charger" if c["power"] else "Plug it in"
        body = (f"{what} It will go to sleep soon and your chats will stop.{left}" if level <= 2
                else f"{what}{left} {ask} to keep your chats running.")
        log.warning("battery alert: %s%% (level %s)", pct, level)
        try:
            await asyncio.to_thread(push.send, f"Mac battery {pct}%", body, "/", "battery")
        except Exception as e:
            log.warning("battery push failed: %s", e)

    def _save(self):
        try:
            tmp = FILE + ".tmp"
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                json.dump({"fired": {str(k): v for k, v in self.fired.items()},
                           "sent": {str(k): v for k, v in self.sent.items()}}, f)
            os.replace(tmp, FILE)
        except OSError as e:
            log.info("battery state not saved: %s", e)

    async def _changed(self):
        if self.on_change:
            await self.on_change()
