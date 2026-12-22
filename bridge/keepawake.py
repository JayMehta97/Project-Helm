"""Keep the Mac awake because the phone asked: for a set time, or until it's turned off.

Runs `caffeinate -i` (no idle sleep; the display may still turn off). Closing the lid still puts the Mac to sleep.
The choice is kept in ~/.helm/awake.json, so a bridge restart carries on with it. The end time is a clock time,
so time the Mac spends asleep counts too. This is separate from the hold Helm takes while a chat is working.

caffeinate gets the time left as well (-t), so it ends by itself even if nothing calls tick() any more.
"""
import json, logging, math, os, subprocess, time

from bridge import config

log = logging.getLogger("helm.keepawake")
FILE = os.path.join(config.HELM_DIR, "awake.json")
MAX_MINUTES = 7 * 24 * 60
SLACK = 5            # seconds caffeinate outlives the end time, so that tick() normally ends it
HEALTHY = 5          # caffeinate that ran this long before ending is started again at once; sooner counts as a failure
MAX_WAIT = 60        # longest pause between tries when it won't run


class AwakeError(Exception):
    """Couldn't do it; the text is for the phone."""


class KeepAwake:
    def __init__(self, path=FILE, command=("/usr/bin/caffeinate", "-i", "-w", str(os.getpid()))):
        self.path, self.command = path, list(command)   # -w: caffeinate ends by itself if the bridge dies
        self.proc, self.started = None, 0
        self.fails, self.retry_at = 0, 0
        self.on, self.until = False, None    # until: epoch seconds, None = until turned off
        try:
            with open(path) as f:
                d = json.load(f)
            until = d.get("until")
            if d.get("on") is True and self._sane(until):
                self.on, self.until = True, until
        except (OSError, ValueError, AttributeError):
            pass
        self.shown = self.public()

    @staticmethod
    def _sane(until):
        return until is None or (type(until) in (int, float) and math.isfinite(until)
                                 and until <= time.time() + (MAX_MINUTES + 60) * 60)

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def public(self):
        """ok: False when it should be on but caffeinate isn't running."""
        on = self.on and (self.until is None or time.time() < self.until)
        return {"on": on, "until": self.until if on else None, "ok": not on or self.running()}

    def start(self, minutes=None):
        """minutes: 1 to 7 days, or None for no end. If it fails, what was set before stays as it was."""
        if minutes is not None and (type(minutes) is not int or not 1 <= minutes <= MAX_MINUTES):
            raise ValueError("Pick a time from 1 minute to 7 days")
        until = None if minutes is None else time.time() + minutes * 60
        try:
            proc = self._spawn(until)
        except OSError as e:
            log.warning("couldn't start caffeinate: %s", e)
            raise AwakeError("The Mac couldn't start keep awake")
        try:
            self._save(True, until)
        except OSError as e:
            self._end(proc)
            log.warning("couldn't save: %s", e)
            raise AwakeError("The Mac couldn't save keep awake. Its disk may be full.")
        old, self.proc, self.started = self.proc, proc, time.monotonic()
        self.on, self.until, self.fails, self.retry_at = True, until, 0, 0
        self._end(old)
        self.shown = self.public()
        log.info("on, %s", "no end" if minutes is None else f"{minutes} min")

    def stop(self, why="turned off"):
        """Always turns it off, even when that can't be saved."""
        self.on, self.until, self.fails, self.retry_at = False, None, 0, 0
        proc, self.proc = self.proc, None
        self._end(proc)
        try:
            self._save(False, None)
        except OSError as e:
            log.warning("couldn't save off: %s", e)
            try:
                os.unlink(self.path)      # no file also means off; otherwise a restart would turn it on again
            except OSError as e:
                log.warning("couldn't remove %s: %s", self.path, e)
        self.shown = self.public()
        log.info("off: %s", why)

    def tick(self):
        """Called often and cheap: end it when the time is up, start caffeinate again if it ended.
        Returns True when what the phone shows has changed."""
        if self.on:
            if self.until is not None and time.time() >= self.until:
                self.stop("time is up")
                return True
            if not self.running():
                self._restart()
        now = self.public()
        changed, self.shown = now != self.shown, now
        return changed

    def _restart(self):
        now = time.monotonic()
        if self.proc is not None:                  # it was running and has ended
            code, ran = self.proc.returncode, now - self.started
            self.proc = None
            if ran < HEALTHY:
                self._failed(f"caffeinate ended after {ran:.1f} s, code {code}")
            else:
                self.fails, self.retry_at = 0, 0
        if now < self.retry_at:
            return
        try:
            self.proc, self.started = self._spawn(self.until), now
        except OSError as e:
            self._failed(f"couldn't start caffeinate: {e}")

    def _failed(self, why):
        self.fails += 1
        wait = min(MAX_WAIT, 2 ** self.fails)
        self.retry_at = time.monotonic() + wait
        log.warning("%s; next try in %d s", why, wait)

    def _spawn(self, until):
        limit = [] if until is None else ["-t", str(max(1, math.ceil(until - time.time()) + SLACK))]
        return subprocess.Popen(self.command + limit)

    @staticmethod
    def _end(proc):
        if proc is None or proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

    def _save(self, on, until):
        tmp = self.path + ".tmp"
        try:
            with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                json.dump({"on": on, "until": until}, f)
            os.replace(tmp, self.path)
        except OSError:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
