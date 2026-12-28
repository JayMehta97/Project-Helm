"""Chat registry: one record per live Claude chat in iTerm2, keyed by the iTerm2 session UUID.

Truth sources (in order): `claude agents --json` (status/sessionId/pid) + iTerm2 helper (tty/tab)
+ `ps` (pid -> tty). Hooks add instant hints and detail; they never override Claude's own status.
"""
import asyncio, glob, json, logging, os, subprocess, time

from bridge import config, projects, windows

log = logging.getLogger("helm.registry")


def claude_agents():
    try:
        out = subprocess.run(["claude", "agents", "--json"], capture_output=True, text=True, timeout=15).stdout
        data = json.loads(out)
        return data if isinstance(data, list) else data.get("sessions", [])
    except Exception as e:
        log.warning("claude agents failed: %s", e)
        return None


def pid_ttys():
    out = subprocess.run(["ps", "-axo", "pid=,tty="], capture_output=True, text=True).stdout
    m = {}
    for line in out.splitlines():
        p = line.split()
        if len(p) == 2 and p[1] != "??":
            m[int(p[0])] = "/dev/" + p[1]
    return m


STATUS_DIR = os.path.join(config.HELM_DIR, "status")


def read_status(session_id):
    """Data Claude Code gave the status line (saved by helm-statusline-tap). Same numbers as the laptop."""
    try:
        d = json.load(open(os.path.join(STATUS_DIR, f"{session_id}.json")))
    except Exception:
        return None
    cw = d.get("context_window") or {}
    # Same number as the laptop's status line: tokens in use over the model's full window
    # (used_percentage is measured against the auto-compact limit, so it reads higher).
    u = cw.get("current_usage") or {}
    used = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    size = cw.get("context_window_size") or 0
    pct = used * 100 / size if size and used else cw.get("used_percentage")
    return {"ctx": int(pct + 0.5) if isinstance(pct, (int, float)) else 0,
            "model": (d.get("model") or {}).get("display_name")}


def read_version(pid):
    """The Claude Code version a running chat was started with, from its own session file. (The process name was the
    version up to 2.1.353; since then it is just "claude".)"""
    try:
        with open(os.path.join(config.SESSIONS_DIR, f"{pid}.json")) as f:
            v = json.load(f).get("version")
        return v if isinstance(v, str) and v else None
    except (OSError, ValueError, AttributeError):
        return None


def find_transcript(session_id):
    hits = glob.glob(os.path.join(config.PROJECTS_DIR, "*", f"{session_id}.jsonl"))
    return hits[0] if hits else None


class Chat:
    def __init__(self, iterm_id):
        self.id = iterm_id
        self.pid = self.session_id = self.cwd = self.name = self.title = None
        self.status = "idle"; self.waiting_for = None
        self.state = "starting"; self.block_kind = None
        self.transcript = None
        self.tty = self.tab = self.window = None
        self.tab_index = None
        self.window_index = None   # 1-based, in iTerm2's window order
        self.laptop_typing_at = 0.0
        self.ctx = self.model = self.mode = None
        self.branch = None   # git branch of the chat's folder, read from the repo on every refresh
        self.version = None  # Claude Code version this chat runs (read_version)
        self.hook_at = 0.0   # last hook event from this chat
        self.working_since = None
        self.last_hook = None
        self.pending = None   # "question" / "plan" / "permission" while a hook says a dialog is open
        self.tool = None      # {"name","input"} of the tool the open dialog is about (from hooks)
        self.prompt = None    # the open dialog, read from the screen (bridge.screen.parse_dialog) + tool
        self.rev = 0

    def public(self):
        return {"id": self.id, "sessionId": self.session_id, "cwd": self.cwd,
                "project": os.path.basename(self.cwd or "") or None, "title": self.title or self.name,
                "state": self.state, "block": self.block_kind, "waitingFor": self.waiting_for,
                "laptopTyping": time.time() - self.laptop_typing_at < 5,
                "ctx": self.ctx, "model": self.model, "mode": self.mode, "rev": self.rev, "tabIndex": self.tab_index, "windowIndex": self.window_index, "windowId": self.window,
                "branch": self.branch,
                "prompt": self.prompt}


class Registry:
    def __init__(self, iterm, on_change):
        self.iterm = iterm
        self.on_change = on_change   # async callback(list_changed: bool, chat_ids_changed: set)
        self.chats = {}              # iterm id -> Chat
        self.by_session = {}         # claude sessionId -> iterm id
        self._lock = asyncio.Lock()
        self._kick = asyncio.Event()
        self.session_ids = set()     # every iTerm2 session (for plain terminals opened from the phone)
        self.windows = []            # every iTerm2 window in order: {"id","n","label","tabs","projects"}
        self.health = None           # bridge.health.Health, set by the app
        self.agent_fails = 0

    def kick(self):
        self._kick.set()

    async def loop(self):
        while True:
            try:
                await self.refresh()
            except Exception as e:
                log.exception("refresh failed: %s", e)
            try:
                await asyncio.wait_for(self._kick.wait(), timeout=5.0)
                await asyncio.sleep(0.2)  # debounce bursts
            except asyncio.TimeoutError:
                pass
            self._kick.clear()

    async def refresh(self):
        async with self._lock:
            if not self.iterm.connected:
                if self.chats:
                    self.chats.clear(); self.by_session.clear()
                    await self.on_change(True, set())
                return
            sessions = await self.iterm.call("list")
            self.session_ids = {s.get("id") for s in sessions}
            wins_changed = await self.refresh_windows(sessions)
            agents = await asyncio.to_thread(claude_agents)
            if agents is None:
                self.agent_fails += 1
                if self.health and self.agent_fails >= 3:   # about 15 s of failures, not one slow call
                    await self.health.report("agents")
                return
            self.agent_fails = 0
            if self.health:
                await self.health.clear("agents")
            turns_done = []   # chats that just went from working to idle: (chat, when the turn started)
            ttys = await asyncio.to_thread(pid_ttys)
            by_tty = {}
            for a in agents:
                if a.get("kind", "interactive") != "interactive":
                    continue
                t = ttys.get(a.get("pid"))
                if t:
                    by_tty[t] = a
            win_order = {}
            for s in sessions:   # iTerm2 lists windows in order, and each window's tabs left to right
                win_order.setdefault(s.get("window"), len(win_order) + 1)
            seen, changed = set(), set()
            list_changed = False
            for s in sessions:
                a = by_tty.get(s.get("tty"))
                if not a:
                    continue
                cid = s["id"]
                seen.add(cid)
                c = self.chats.get(cid)
                if c is None:
                    c = self.chats[cid] = Chat(cid)
                    list_changed = True
                before = json.dumps(c.public(), sort_keys=True)
                c.tty, c.tab, c.window = s.get("tty"), s.get("tab"), s.get("window")
                c.tab_index = s.get("tabIndex")
                c.window_index = win_order.get(s.get("window"))
                if c.session_id != a.get("sessionId"):
                    c.session_id = a.get("sessionId")
                    c.transcript = find_transcript(c.session_id)
                if c.pid != a.get("pid"):   # new process in this tab: maybe another version
                    c.version = None
                c.pid, c.cwd, c.name = a.get("pid"), a.get("cwd"), a.get("name")
                c.branch = projects.branch_of(c.cwd) if c.cwd else None
                c.version = c.version or read_version(c.pid)
                c.status, c.waiting_for = a.get("status"), a.get("waitingFor")
                was = c.state
                c.state = {"busy": "working", "waiting": "blocked", "idle": "idle"}.get(c.status, "idle")
                if c.state == "working" and was != "working" and was != "blocked":
                    c.working_since = time.time() if was != "starting" else None   # unknown start for a chat found mid-turn
                elif c.state == "idle" and was in ("working", "blocked"):
                    turns_done.append((c, c.working_since))
                    c.working_since = None
                if c.status == "idle":
                    c.pending = None
                if c.state == "blocked":
                    c.block_kind = c.pending or (c.waiting_for or "input").split()[0]  # permission / input / dialog
                elif c.pending:
                    # Claude Code can still say "busy" while its question/plan dialog is open; the hook knows better.
                    c.state, c.block_kind = "blocked", c.pending
                else:
                    c.block_kind = None
                if c.state != "blocked":
                    c.prompt = None
                if not c.transcript and c.session_id:
                    c.transcript = find_transcript(c.session_id)
                st = read_status(c.session_id) if c.session_id else None
                if st:
                    c.ctx, c.model = st["ctx"], st["model"]
                if json.dumps(c.public(), sort_keys=True) != before:
                    c.rev += 1
                    changed.add(cid)
            for cid in list(self.chats):
                if cid not in seen:
                    del self.chats[cid]
                    list_changed = True
            self.by_session = {c.session_id: c.id for c in self.chats.values() if c.session_id}
            if self.health:
                await self.check_health(turns_done)
            if list_changed or changed or wins_changed:
                await self.on_change(list_changed or wins_changed, changed)

    async def check_health(self, turns_done):
        h = self.health
        h.versions = {c.version for c in self.chats.values() if c.version}
        for c, since in turns_done:
            if not since:
                continue
            if c.hook_at < since - 5:
                await h.report("hooks", where=os.path.basename(c.cwd or "") or None)
            else:
                await h.clear("hooks")
        lost = [c for c in self.chats.values() if c.state == "working" and c.working_since
                and time.time() - c.working_since > 45 and not (c.transcript and os.path.exists(c.transcript))]
        if lost:
            await h.report("transcript", where=os.path.basename(lost[0].cwd or "") or None)
        elif any(c.transcript for c in self.chats.values()):
            await h.clear("transcript")

    async def refresh_windows(self, sessions):
        """Window list for the phone's "open in which window" choice. True when it changed."""
        try:
            rows = await self.iterm.call("windows")
        except Exception:   # an older helper without the op: build the list from the sessions alone
            rows = []
            for s in sessions:
                if not any(r["id"] == s.get("window") for r in rows):
                    rows.append({"id": s.get("window"), "n": len(rows) + 1, "label": None})
        saved = windows.labels()
        out = []
        for r in rows:
            mine = [s for s in sessions if s.get("window") == r["id"]]
            names = []
            for s in mine:
                n = os.path.basename((s.get("path") or "").rstrip("/")) or "~"
                if n not in names:
                    names.append(n)
            # the Mac-side file wins; a label only on the window (set before a bridge reinstall) is adopted
            label = saved.get(r["id"]) if r["id"] in saved else r.get("label")
            out.append({"id": r["id"], "n": r["n"], "label": label or None, "tabs": len(mine), "projects": names})
        if out != self.windows:
            self.windows = out
            return True
        return False

    # ---------- hints ----------
    async def hook(self, iterm_env, payload):
        """Hook events: link instantly and refresh status right away."""
        iterm_id = (iterm_env or "").split(":")[-1] or None
        sid = payload.get("session_id")
        c = self.chats.get(iterm_id) or self.chats.get(self.by_session.get(sid))
        if c:
            c.hook_at = time.time()
            c.last_hook = payload.get("hook_event_name")
            if payload.get("transcript_path"):
                c.transcript = payload["transcript_path"]
            if payload.get("permission_mode"):
                c.mode = payload["permission_mode"]
            ev, tool = payload.get("hook_event_name"), payload.get("tool_name")
            if ev == "PreToolUse" and tool in ("AskUserQuestion", "ExitPlanMode"):
                c.pending = "question" if tool == "AskUserQuestion" else "plan"
                c.tool = {"name": tool, "input": payload.get("tool_input") or {}}
            elif ev == "PermissionRequest":
                c.pending = c.pending if tool in ("AskUserQuestion", "ExitPlanMode") else "permission"
                c.tool = {"name": tool, "input": payload.get("tool_input") or {}}
            elif ev in ("PostToolUse", "PostToolUseFailure", "Stop", "StopFailure", "UserPromptSubmit",
                        "PermissionDenied", "SessionStart", "SessionEnd"):
                c.pending = None
                c.tool = None
        self.kick()
        return c

    def typing(self, iterm_id):
        c = self.chats.get(iterm_id)
        if c:
            c.laptop_typing_at = time.time()
        return c
