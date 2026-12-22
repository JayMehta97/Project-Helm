"""Self-check: notice when Helm stops reading Claude Code correctly (usually right after a Claude Code update)
and say so, instead of the user finding out mid-task.

Each check reports a problem kind when it fails and clears it when the same thing works again:
  agents      `claude agents --json` keeps failing, so chat states (working / needs you / idle) are unknown
  dialog      a chat waits on a question, plan or permission, but its dialog can't be read off the screen
  input_box   no idle chat shows an input box Helm can find, so sending from the phone is refused
  hooks       a turn ran from start to finish with no hook event from that chat (helm-hook not running)
  transcript  a chat has been working for a while but its transcript file can't be found

The phone app shows open problems in a strip and in Settings right away. A new one also sends a notification, once
per Claude Code version (remembered in ~/.helm/health.json), but only when nobody is at the Mac. Until then it
waits: later Claude Code hooks try again, and it is dropped if the problem goes away first.
"""
import asyncio, json, logging, os, time

from bridge import config, presence, push

log = logging.getLogger("helm.health")
FILE = os.path.join(config.HELM_DIR, "health.json")
AWAY_S = 3 * 60      # the Mac counts as left alone after this long without input (or when locked)
RETRY_GAP_S = 60     # hooks come in bursts: look again at most this often

TEXT = {
    "agents": ("Can't read chat states",
               "`claude agents --json` is failing, so Helm can't tell which chats are working, waiting or idle."),
    "dialog": ("Can't read Claude's dialogs",
               "A chat is waiting on a question, plan or permission, but Helm couldn't read it off the screen. "
               "Answer it from the Screen view for now."),
    "input_box": ("Can't find the message box",
                  "Helm can't find Claude Code's input box on the screen, so it refuses to send messages "
                  "(it can't check whether you're typing on the Mac). The Screen view still works."),
    "hooks": ("Hooks aren't arriving",
              "A turn ran with no hook event from Claude Code. Notifications and quick status updates may be late. "
              "Check that helm-hook is still in ~/.claude/settings.json."),
    "transcript": ("Can't find a chat's transcript",
                   "A chat is working but its transcript file wasn't found, so its messages won't show on the phone."),
}


class Health:
    def __init__(self, on_change=None):
        self.on_change = on_change     # async callback() when the list of problems changes
        self.problems = {}             # kind -> {"kind","title","detail","version","since","where"}
        self.waiting = {}              # kind -> (key, title, body): notifications held while the Mac is in use
        self.tried_at = 0.0
        self.versions = set()          # Claude Code versions running now
        try:
            self.notified = set(json.load(open(FILE)).get("notified", []))
        except (OSError, ValueError):
            self.notified = set()

    def version(self):
        """The newest Claude Code version among the open chats (the one most likely to be new)."""
        def key(v):
            return tuple(int(x) if x.isdigit() else 0 for x in v.split("."))
        return max(self.versions, key=key) if self.versions else None

    def public(self):
        return {"version": self.version(), "problems": sorted(self.problems.values(), key=lambda p: p["since"])}

    async def report(self, kind, where=None, extra=None):
        if kind in self.problems:
            return
        title, detail = TEXT[kind]
        ver = self.version()
        self.problems[kind] = {"kind": kind, "title": title, "detail": detail + (f" {extra}" if extra else ""),
                               "version": ver, "since": time.time(), "where": where}
        log.warning("health: %s (Claude Code %s, %s) %s", kind, ver, where, extra or "")
        key = f"{kind}@{ver}"
        if key not in self.notified:
            body = f"Claude Code {ver}: {detail}" if ver else detail
            self.waiting[kind] = (key, f"Helm · {title}", body[:180])
            await self.deliver()
        if self.on_change:
            await self.on_change()

    async def retry(self):
        """Called when a hook arrives: send what was held, if the Mac has been left alone since."""
        if self.waiting and time.monotonic() - self.tried_at >= RETRY_GAP_S:
            await self.deliver()

    async def deliver(self):
        self.tried_at = time.monotonic()
        if not await asyncio.to_thread(presence.away_for, AWAY_S):
            log.info("health notification held, Mac in use: %s", ", ".join(self.waiting))
            return
        while self.waiting:
            kind, (key, title, body) = self.waiting.popitem()
            self.notified.add(key)
            self._save()
            try:
                await asyncio.to_thread(push.send, title, body, "/#settings", f"health:{kind}")
            except Exception as e:
                log.warning("health push failed: %s", e)

    async def clear(self, kind):
        self.waiting.pop(kind, None)
        if self.problems.pop(kind, None):
            log.info("health: %s works again", kind)
            if self.on_change:
                await self.on_change()

    def _save(self):
        tmp = FILE + ".tmp"
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump({"notified": sorted(self.notified)[-200:]}, f)
        os.replace(tmp, FILE)
