"""Notice when the Mac's Claude login changes without Helm (a /login or /logout by hand).

No timer: Claude Code's hooks already reach the bridge on every prompt, so each hook costs one stat() of
~/.claude.json, and the file is read only when it changed. Claude Code keeps the signed-in account in it
(oauthAccount). A change Helm made itself is recognised from claude-switch's ~/.helm/logs/accounts.log.
"""
import asyncio, json, logging, os, time

from bridge import config, push

log = logging.getLogger("helm.login")
CLAUDE_JSON = os.path.join(config.HOME, ".claude.json")
ACTLOG = os.path.join(config.LOG_DIR, "accounts.log")
OURS_S = 300   # a switch logged this recently explains the change


def read_login(path=CLAUDE_JSON):
    """(accountUuid, email) of the signed-in account, ("", "") when signed out, None when unreadable."""
    try:
        with open(path) as f:
            raw = f.read()
    except OSError:
        return None
    i = raw.find('"oauthAccount"')
    if i < 0:
        try:
            json.loads(raw)          # whole file parses and has no account: signed out
        except ValueError:
            return None              # caught mid-write
        return ("", "")
    try:
        j = raw.index(":", i) + 1
        while raw[j] in " \t\r\n":
            j += 1
        acct, _ = json.JSONDecoder().raw_decode(raw, j)
    except (ValueError, IndexError):
        return None
    if not isinstance(acct, dict):
        return ("", "")
    return (acct.get("accountUuid") or "", acct.get("emailAddress") or "")


def recent_switch_to(uuid, now=None):
    """True when claude-switch logged a switch to this account in the last few minutes."""
    now = now or time.time()
    try:
        with open(ACTLOG, "rb") as f:
            f.seek(max(0, os.path.getsize(ACTLOG) - 4096))
            lines = f.read().decode(errors="ignore").splitlines()
    except OSError:
        return False
    for line in reversed(lines):
        parts = line.split(" ")
        if len(parts) < 3 or parts[2] != "switch":
            continue
        try:
            at = time.mktime(time.strptime(parts[0] + " " + parts[1], "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
        if now - at > OURS_S:
            return False
        if f"uuid={uuid}" in line:
            return True
    return False


def saved_label(uuid):
    try:
        with open(os.path.join(config.HELM_DIR, "accounts.json")) as f:
            accts = json.load(f).get("accounts", {})
    except (OSError, ValueError):
        return None
    return next((k for k, a in accts.items() if a.get("accountUuid") == uuid), None)


def actlog(line):
    try:
        os.makedirs(config.LOG_DIR, mode=0o700, exist_ok=True)
        with open(ACTLOG, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}\n")
    except OSError:
        pass


class LoginWatch:
    def __init__(self, on_change=None):
        self.mtime = None
        self.login = None
        self.on_change = on_change   # async callback() after any change (to refresh the phone)

    def prime(self):
        try:
            self.mtime = os.stat(CLAUDE_JSON).st_mtime
        except OSError:
            self.mtime = None
        self.login = read_login()

    async def check(self):
        try:
            m = os.stat(CLAUDE_JSON).st_mtime
        except OSError:
            return
        if m == self.mtime:
            return
        self.mtime = m
        now = await asyncio.to_thread(read_login)
        if now is None or now == self.login:
            return
        prev, self.login = self.login, now
        if prev is None:
            return
        await self.changed(prev, now)

    async def changed(self, prev, now):
        uuid, email = now
        before = prev[1] or "signed out"
        if uuid and recent_switch_to(uuid):
            log.info("login now %s (Helm switch)", email)
            if self.on_change:
                await self.on_change()
            return
        label = saved_label(uuid) if uuid else None
        if not uuid:
            actlog(f"outside-signout was={prev[1] or '-'}")
            title, body = "The Mac's Claude login was signed out", f"{before} was signed out, not through Helm."
        else:
            actlog(f"outside-login email={email} label={label or '-'} was={prev[1] or '-'}")
            title = f"The Mac is now signed in to {label or email}"
            body = (f"Changed from {before}, not through Helm. "
                    + ("" if label else "This account isn't saved in Helm: open Accounts to save it."))
        log.warning("login changed outside Helm: %s -> %s", prev[1] or "-", email or "signed out")
        try:
            await asyncio.to_thread(push.send, title, body, "/#accounts", "login-change")
        except Exception as e:
            log.info("login push failed: %s", e)
        if self.on_change:
            await self.on_change()
