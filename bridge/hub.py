"""Phone-facing hub: WebSocket protocol, transcript following, screen relay, guarded input, push.

client -> server
  {"t":"auth","token":..}                      first message, required
  {"t":"sub","id":chat,"since":seq}            follow a chat (events after seq + live screen)
  {"t":"unsub","id":chat}
  {"t":"send","req":..,"id":chat,"text":..,"force":bool}   type a message / slash command + Enter
  {"t":"keys","req":..,"id":chat,"keys":[..],"confirm":bool}
  {"t":"visible","on":bool,"chat":id|null}     app in foreground (suppresses push for that chat)
  {"t":"answer","req":..,"id":chat,"choice":n,"label":..,"text":..}   pick option n of the open dialog
  {"t":"mode","req":..,"id":chat,"mode":"default|acceptEdits|plan|auto"}   cycle Shift+Tab until the mode shows
  {"t":"answer","req":..,"id":chat,"answers":[{"pick":n}|{"picks":[n..],"text"?:..}|{"text":..}, ..]}   a question dialog
  {"t":"answer","req":..,"id":chat,"picks":[n..],"head":[..]}   tick these on the multi-select page shown, then go on
server -> client
  {"t":"hello",..} {"t":"chats","chats":[..],"iterm":bool} {"t":"state","chat":{..}}
  {"t":"events","id":..,"items":[..],"title":..} {"t":"screen","id":..,"lines":[..],"faint":[..],"cursor":[x,y]}
  {"t":"ack","req":..,"ok":bool,"error":..}
"""
import asyncio, json, logging, re, time

import os

from bridge import commands, devices, presence, push
from bridge.screen import parse_dialog, prompt_draft, prompt_suggestion, screen_mode
from bridge.localsock import ITermError, ITermUnavailable
from bridge.logreader import Transcript

log = logging.getLogger("helm.hub")
TYPING_GUARD_S = 5.0
# A turn the Mac started notifies the phone only when the Mac has been left alone this long (or is locked).
AWAY_S = {"done": 15 * 60, "blocked": 3 * 60, "error": 3 * 60}
PHONE_PROMPT_S = 15   # a UserPromptSubmit this soon after a phone send is the phone's message
PAGE = 300


def _squash(t):
    return re.sub(r"\s+", "", re.sub(r"Question \d+ of \d+:?", "", t or "")).lower()


def _same_q(head, text):
    """True when the dialog's head shows this question (wrapped lines joined, page numbering ignored)."""
    shown, want = _squash(" ".join(head or [])), _squash(text)
    return bool(shown) and want.startswith(shown[:60])


def _short(s, n=60):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


CD_PREFIX = re.compile(r'''^\s*cd\s+("[^"]*"|'[^']*'|\S+)\s*&&\s*''')


def describe_tool(name, summary, asking=False):
    if name == "Bash":
        summary = CD_PREFIX.sub("", summary or "")
    base = os.path.basename(summary or "") if name in ("Edit", "Write", "MultiEdit", "Read", "NotebookEdit") else _short(summary, 48)
    if asking:
        return {"Bash": f"Run {base}?", "Edit": f"Edit {base}?", "MultiEdit": f"Edit {base}?", "Write": f"Write {base}?",
                "WebFetch": f"Fetch {base}?", "AskUserQuestion": "Asked a question", "ExitPlanMode": "Plan ready for you",
                }.get(name, f"Use {name}?")
    return {"Bash": f"Running {base}", "Edit": f"Editing {base}", "MultiEdit": f"Editing {base}", "Write": f"Writing {base}",
            "Read": f"Reading {base}", "Grep": "Searching the code", "Glob": "Finding files", "WebFetch": "Reading the web",
            "WebSearch": "Searching the web", "Task": "Running agents", "Agent": "Running agents",
            "TodoWrite": "Updating tasks", "AskUserQuestion": "Asking a question"}.get(name, f"Using {name}")
ESC_GAP_S = 1.0


def prompt_summary(p):
    """One line saying what an open dialog asks, for notifications."""
    if not p:
        return None
    tool = p.get("tool") or {}
    name, inp = tool.get("name"), tool.get("input") or {}
    if p["kind"] == "question":
        qs = inp.get("questions") or []
        q = (qs[0].get("question") if qs else None) or (p["head"][-1] if p["head"] else "")
        return re.sub(r"^Question \d+ of \d+:\s*", "", q) or "Claude has a question"
    if p["kind"] == "plan":
        return "Plan ready for approval"
    if p["kind"] == "permission":
        if name == "Bash":
            return f"Run {CD_PREFIX.sub('', inp.get('command') or '').strip()[:80]}?"
        if name in ("Edit", "MultiEdit", "Write"):
            return f"Edit {os.path.basename(inp.get('file_path') or '')}?"
        return p["head"][-1] if p["head"] else "Needs permission"
    return p["head"][0] if p["head"] else None


class DraftError(ValueError):
    def __init__(self, draft):
        super().__init__("mac_draft")
        self.draft = draft


class Client:
    def __init__(self, ws, device):
        self.ws, self.device = ws, device
        self.subs = set()
        self.visible = False
        self.focus = None

    async def send(self, msg):
        try:
            await self.ws.send_text(json.dumps(msg))
        except Exception:
            pass


class Hub:
    def __init__(self, registry, iterm):
        self.reg, self.iterm = registry, iterm
        self.clients = set()
        self.transcripts = {}     # chat id -> Transcript
        self.last_state = {}      # chat id -> state (for push transitions)
        self.last_push = {}       # (chat id, kind) -> time
        self.turn_origin = {}     # chat id -> "phone" | "mac": where the last message or answer came from
        self.phone_input_at = {}  # chat id -> time the phone last sent a message or answered
        self.question_at = {}     # chat id -> time its open question or plan appeared
        self.last_esc = {}
        self.prompt_tasks = {}    # chat id -> task reading its dialog
        self.loginwatch = None    # bridge.loginwatch.LoginWatch
        self.terminals = {}       # iTerm2 session id -> tab opened from the phone, until Claude runs in it
        self.awake = None         # caffeinate process while any chat works
        self.answer_locks = {}
        self.health = None        # bridge.health.Health, set by the app
        self.box_fails = 0
        self.battery = None       # bridge.battery.Battery, set by the app
        self.awake_retry = 0      # when to try again after caffeinate couldn't start
        self.loop_errors = {}     # what failed in transcript_loop -> when it was last logged
        self.keepawake = None     # bridge.keepawake.KeepAwake, set by the app

    # ---------- broadcast ----------
    def chats_payload(self):
        out = []
        for c in self.reg.chats.values():
            p = c.public()
            tr = self.transcripts.get(c.id)
            if tr and tr.title:
                p["title"] = tr.title
            p.update(self.activity(c, tr))
            if c.state == "blocked" and c.prompt:
                p["activity"] = prompt_summary(c.prompt) or p.get("activity")
            out.append(p)
        for tid in list(self.terminals):   # drop closed tabs and ones that became Claude chats
            if tid in self.reg.chats or (self.reg.session_ids and tid not in self.reg.session_ids
                                         and time.time() - self.terminals[tid]["created"] > 15):
                del self.terminals[tid]
        return {"t": "chats", "chats": out, "iterm": self.iterm.connected, "terminals": list(self.terminals.values()),
                "windows": self.reg.windows, "health": self.health.public() if self.health else None,
                "battery": self.battery.public() if self.battery else None,
                "awake": self.keepawake.public() if self.keepawake else None}

    async def new_tab(self, cwd, claude, window=None, resume=None):
        cmd = (f"claude --resume {resume}" if resume else "claude") if claude else None   # resume: a checked session UUID
        r = await self.iterm.call("create_tab", cwd=cwd, command=cmd, window=window)
        tid = r["id"]
        self.terminals[tid] = {"id": tid, "cwd": cwd, "project": os.path.basename(cwd.rstrip("/")) or "~",
                               "kind": "claude" if claude else "terminal", "created": time.time()}
        await self.broadcast(self.chats_payload())
        self.reg.kick()
        return tid

    def update_awake(self):
        """Keep the Mac awake only while a chat is working (caffeinate ends by itself if the bridge dies)."""
        busy = any(c.state == "working" for c in self.reg.chats.values())
        running = self.awake and self.awake.poll() is None
        if busy and not running:
            import subprocess
            if time.monotonic() < self.awake_retry:
                return
            try:
                self.awake = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
            except OSError as e:
                self.awake_retry = time.monotonic() + 30
                log.warning("awake: couldn't start caffeinate: %s", e)
                return
            self.idle_since = None
            log.info("awake: on")
        elif not busy and running:
            now = time.time()
            self.idle_since = getattr(self, "idle_since", None) or now
            if now - self.idle_since > 60:   # a short grace, so back-to-back turns don't flap
                self.awake.terminate()
                self.awake = None
                self.idle_since = None
                log.info("awake: off")
        elif busy:
            self.idle_since = None

    def activity(self, c, tr):
        """One short line for the list: what it's doing, what it's asking, or when it finished."""
        last_tool = last_done = last_say = None
        turn_over = False   # tools before the last user message / finished turn belong to an older turn
        for e in reversed(tr.events if tr else []):
            if e.get("side"):
                continue
            if e["k"] == "turn_done" and not last_done:
                last_done = e.get("ts")
            if e["k"] in ("turn_done", "user", "command"):
                turn_over = True
            if e["k"] == "tool" and not last_tool and not turn_over:
                last_tool = e
            if e["k"] == "assistant" and not last_say:
                last_say = e
            if turn_over and last_done:
                break
        out = {"lastDoneAt": last_done}
        if c.state == "blocked":
            out["activity"] = describe_tool(last_tool["name"], last_tool.get("summary"), asking=True) if last_tool \
                else (c.waiting_for or "Needs you")
        elif c.state == "working":
            out["activity"] = describe_tool(last_tool["name"], last_tool.get("summary")) if last_tool else "Thinking"
        return out

    async def broadcast(self, msg, chat=None):
        for cl in list(self.clients):
            if chat is None or chat in cl.subs:
                await cl.send(msg)

    async def on_registry_change(self, list_changed, changed):
        for cid in changed:
            c = self.reg.chats.get(cid)
            if c:
                await self.maybe_push(c)
        for cid in self.sync_transcripts():
            await self.send_reset(cid)
        self.update_awake()
        for c in self.reg.chats.values():
            if c.state == "blocked" and not c.prompt and c.id not in self.prompt_tasks:
                self.prompt_tasks[c.id] = asyncio.create_task(self.read_prompt(c.id))
        await self.broadcast(self.chats_payload())

    def sync_transcripts(self):
        """Follow each chat's transcript. Returns chat ids whose transcript was (re)opened."""
        fresh = []
        for c in self.reg.chats.values():
            tr = self.transcripts.get(c.id)
            if c.transcript and os.path.exists(c.transcript) and (tr is None or tr.path != c.transcript):
                tr = self.transcripts[c.id] = Transcript(c.transcript)
                tr.poll()
                fresh.append(c.id)
        for cid in list(self.transcripts):
            if cid not in self.reg.chats:
                del self.transcripts[cid]
        return fresh

    async def send_reset(self, cid, clients=None):
        tr = self.transcripts.get(cid)
        items = tr.events[-PAGE:] if tr else []
        msg = {"t": "events", "id": cid, "items": items, "title": tr.title if tr else None, "reset": True,
               "more": bool(tr and tr.events and items and items[0]["seq"] > tr.events[0]["seq"])}
        for cl in clients or [cl for cl in self.clients if cid in cl.subs]:
            await cl.send(msg)

    async def transcript_loop(self):
        """Each step is guarded on its own: one that keeps failing must not stop the others, or this loop."""
        while True:
            await self.guarded("keep awake", self.awake_step)
            await self.guarded("new transcripts", self.sync_step)
            for cid, tr in list(self.transcripts.items()):
                await self.guarded(f"transcript {cid[:8]}", self.poll_step, cid, tr)
            await asyncio.sleep(0.4)

    async def guarded(self, what, step, *args):
        try:
            await step(*args)
        except Exception:
            now = time.monotonic()
            if now - self.loop_errors.get(what, -60) >= 60:   # the loop runs 2.5 times a second
                self.loop_errors[what] = now
                log.exception("%s failed", what)

    async def awake_step(self):
        self.update_awake()
        if self.keepawake and self.keepawake.tick():   # its time is up, or caffeinate stopped or came back
            await self.broadcast(self.chats_payload())

    async def sync_step(self):
        for cid in self.sync_transcripts():   # a new chat's transcript appears after its first message
            await self.send_reset(cid)

    async def poll_step(self, cid, tr):
        new = await asyncio.to_thread(tr.poll)
        if new:
            await self.broadcast({"t": "events", "id": cid, "items": new, "title": tr.title}, chat=cid)

    async def health_loop(self):
        """Every minute: can Helm still find the input box on idle chats? (Sending depends on it.)"""
        while True:
            await asyncio.sleep(60)
            try:
                idle = [c for c in self.reg.chats.values() if c.state == "idle" and not c.pending]
                if not idle or not self.iterm.connected or not self.health:
                    continue
                found = False
                for c in idle[:4]:
                    snap = await self.iterm.call("screen", sid=c.id)
                    if prompt_draft(snap.get("lines", []), snap.get("faint")) is not None:
                        found = True
                        break
                if found:
                    self.box_fails = 0
                    await self.health.clear("input_box")
                else:
                    self.box_fails += 1
                    if self.box_fails >= 3:   # 3 minutes in a row, so an open menu on the Mac isn't mistaken for it
                        await self.health.report("input_box", where=os.path.basename(idle[0].cwd or "") or None)
            except Exception as e:
                log.info("health loop: %s", e)

    async def watch_open_chats(self):
        """iTerm2 is back: follow again every chat a phone has open."""
        for cid in {cid for cl in self.clients for cid in cl.subs}:
            try:
                await self.watch(cid)
            except (TimeoutError, asyncio.TimeoutError):
                log.info("watch %s: iTerm2 timed out", cid[:8])

    async def on_helper_event(self, msg):
        ev = msg.get("ev")
        if ev in ("sessions_changed", "helper_connected", "helper_disconnected"):
            self.reg.kick()
            if ev == "helper_connected":
                # Not awaited: the answers arrive on this connection, which is read only after this returns.
                self.rewatch = asyncio.create_task(self.watch_open_chats())
            await self.broadcast(self.chats_payload())
        elif ev == "screen":
            c = self.reg.chats.get(msg["sid"])
            changed = False
            if c and c.state == "blocked":
                changed = self.set_prompt(c, parse_dialog(msg["lines"]))
                if changed and c.prompt and self.health:
                    await self.health.clear("dialog")
            mode = screen_mode(msg["lines"])
            if c and mode and mode != c.mode:
                c.mode, changed = mode, True
            if changed:
                c.rev += 1
                await self.broadcast({"t": "state", "chat": c.public()})
            await self.broadcast({"t": "screen", "id": msg["sid"], **self.screen_extras(msg)}, chat=msg["sid"])
        elif ev == "typing":
            c = self.reg.typing(msg.get("sid"))
            if c:
                if c.state == "blocked" or c.pending:
                    self.mark_mac(c.id, "key pressed on the Mac while it waits")
                await self.broadcast({"t": "state", "chat": c.public()}, chat=c.id)

    # ---------- push ----------
    def chat_label(self, c):
        tr = self.transcripts.get(c.id)
        return (c.cwd or "").rstrip("/").split("/")[-1] or "Claude", (tr.title if tr else None)

    def last_assistant_text(self, cid):
        tr = self.transcripts.get(cid)
        if tr:
            tr.poll()
            for e in reversed(tr.events):
                if e["k"] == "assistant":
                    return e["text"].strip().replace("\n", " ")
        return ""

    async def maybe_push(self, c):
        prev = self.last_state.get(c.id)
        self.last_state[c.id] = c.state
        if prev is None or prev == c.state:
            return
        if any(cl.visible and cl.focus == c.id for cl in self.clients):
            return  # you're looking at it
        project, title = self.chat_label(c)
        url = f"/#chat={c.id}"
        if c.state == "blocked":
            asyncio.create_task(self.push_blocked(c.id, project, title, url))
        elif prev == "working" and c.state == "idle":
            await asyncio.sleep(1.0)  # let the final transcript lines land
            done = time.strftime("%-I:%M %p")
            await self._push(c.id, "done", f"{project} · Done at {done}", self.last_assistant_text(c.id)[:180], url)

    async def push_blocked(self, cid, project, title, url):
        """Wait briefly for the dialog to be read so the notification can say what is being asked."""
        for _ in range(10):
            c = self.reg.chats.get(cid)
            if not c or c.state != "blocked" or c.prompt:
                break
            await asyncio.sleep(0.4)
        c = self.reg.chats.get(cid)
        if not c or c.state != "blocked":
            return
        what = prompt_summary(c.prompt) or {"permission": "Needs permission", "input": "Needs your input"}.get(c.block_kind, "Needs you")
        await self._push(cid, "blocked", f"{project} · {what}"[:110], title or "", url)

    def mark_phone(self, cid, why):
        self.phone_input_at[cid] = time.time()
        self.set_origin(cid, "phone", why)

    def mark_mac(self, cid, why):
        self.phone_input_at.pop(cid, None)
        self.set_origin(cid, "mac", why)

    def set_origin(self, cid, origin, why):
        if self.turn_origin.get(cid) != origin:
            self.turn_origin[cid] = origin
            log.info("chat %s now follows the %s: %s", cid[:8], origin, why)

    async def _push(self, cid, kind, title, body, url, min_gap=15):
        key = (cid, kind)
        if time.time() - self.last_push.get(key, 0) < min_gap:
            return
        why = "phone turn"
        if self.turn_origin.get(cid) != "phone":
            why = "Mac turn, Mac left alone"
            away = AWAY_S.get(kind, AWAY_S["blocked"])
            if not await asyncio.to_thread(presence.away_for, away):
                log.info("push %s %s skipped: Mac turn and Mac in use", kind, cid[:8])
                return
        self.last_push[key] = time.time()
        res = await asyncio.to_thread(push.send, title, body, url, f"{cid}:{kind}")
        log.info("push %s %s (%s) -> %s", kind, cid[:8], why, res)

    async def on_hook(self, iterm_env, payload):
        if self.loginwatch:
            try:
                await self.loginwatch.check()   # one stat(); reads ~/.claude.json only when it changed
            except Exception as e:
                log.info("login check: %s", e)
        c = await self.reg.hook(iterm_env, payload)
        log.info("hook %s %s -> %s", payload.get("hook_event_name"), (payload.get("session_id") or "")[:8],
                 c.id[:8] if c else "unlinked")
        ev = payload.get("hook_event_name")
        if c and ev == "UserPromptSubmit" and time.time() - self.phone_input_at.get(c.id, 0) > PHONE_PROMPT_S:
            self.mark_mac(c.id, "message")
        if c and payload.get("tool_name") in ("AskUserQuestion", "ExitPlanMode"):
            if ev == "PreToolUse":
                self.question_at[c.id] = time.time()
            elif ev in ("PostToolUse", "PostToolUseFailure"):
                # Answered, and not by the phone: so on the Mac (this also catches a mouse click).
                asked = self.question_at.pop(c.id, None)
                if asked and self.phone_input_at.get(c.id, 0) < asked:
                    self.mark_mac(c.id, "answer")
        if c and payload.get("hook_event_name") == "StopFailure":
            project, _ = self.chat_label(c)
            await self._push(c.id, "error", f"{project} · stopped with an error",
                             str(payload.get("error") or payload.get("reason") or "")[:180], f"/#chat={c.id}")
        if self.health:
            await self.health.retry()

    @staticmethod
    def screen_extras(snap):
        lines, faint = snap.get("lines", []), snap.get("faint")
        return {"lines": lines, "faint": faint, "cursor": snap.get("cursor"), "draft": prompt_draft(lines, faint),
                "suggestion": prompt_suggestion(lines, faint)}

    async def do_mode(self, msg):
        c = self.reg.chats.get(msg.get("id"))
        if not c:
            raise ValueError("chat not found")
        target = msg.get("mode")
        if target not in ("default", "acceptEdits", "plan", "auto"):
            raise ValueError("Unknown mode")
        if c.state == "blocked":
            raise ValueError("Answer the open prompt first (Shift+Tab would act on it)")
        lock = self.answer_locks.setdefault(c.id, asyncio.Lock())
        async with lock:
            seen = []
            for _ in range(6):
                snap = await self.iterm.call("screen", sid=c.id)
                now = screen_mode(snap.get("lines", []))
                if now == target:
                    c.mode = now
                    c.rev += 1
                    await self.broadcast({"t": "state", "chat": c.public()})
                    return
                if now is None:
                    raise ValueError("Couldn't see the mode line on the Mac")
                if now in seen and seen.count(now) > 1:
                    break
                seen.append(now)
                await self.press(c, "stab")
                end = time.time() + 2.5
                while time.time() < end:   # wait for the mode line to change
                    await asyncio.sleep(0.2)
                    if screen_mode((await self.iterm.call("screen", sid=c.id)).get("lines", [])) != now:
                        break
            raise ValueError(f"This chat doesn't offer that mode (it went through: {', '.join(dict.fromkeys(seen))})")

    # ---------- dialogs ----------
    def set_prompt(self, c, d):
        """Store the dialog read from the screen. Returns True when it changed."""
        p = None
        if d and d.get("options"):
            tool = c.tool
            want = {"question": "AskUserQuestion", "plan": "ExitPlanMode"}.get(d["kind"])
            if want and not (tool and tool.get("name") == want):
                tool = self.open_tool(c.id, want) or tool
            p = dict(d, tool=tool)
        if p == c.prompt:
            return False
        c.prompt = p
        c.rev += 1
        return True

    def open_tool(self, cid, name):
        """The latest call of tool `name` in the transcript that has no result yet (its dialog is open)."""
        tr = self.transcripts.get(cid)
        if not tr:
            return None
        done = {e.get("toolUseId") for e in tr.events if e["k"] == "tool_result"}
        for e in reversed(tr.events):
            if e["k"] == "tool" and e.get("name") == name:
                return None if e.get("id") in done else {"name": name, "input": e.get("input") or {}}
        return None

    async def read_prompt(self, cid):
        """A chat just became blocked: read its dialog off the screen (it can take a moment to draw)."""
        lines = []
        try:
            for _ in range(20):
                c = self.reg.chats.get(cid)
                if not c or c.state != "blocked" or c.prompt:
                    return
                try:
                    snap = await self.iterm.call("screen", sid=cid)
                    lines = snap.get("lines", [])
                    if self.set_prompt(c, parse_dialog(lines)):
                        await self.broadcast({"t": "state", "chat": c.public()})
                        if c.prompt and self.health:
                            await self.health.clear("dialog")
                        return
                except (ITermError, ITermUnavailable):
                    pass
                await asyncio.sleep(0.4)
            c = self.reg.chats.get(cid)
            # ~8 s of tries and still a waiting chat with no readable dialog: the screen layout probably changed
            if c and c.state == "blocked" and not c.prompt and c.block_kind in ("question", "plan", "permission") \
                    and self.iterm.connected and self.health \
                    and prompt_draft(lines) is None:   # the message box is back: it was answered meanwhile
                await self.health.report("dialog", where=os.path.basename(c.cwd or "") or None,
                                         extra=f"(It was a {c.block_kind} dialog.)")
        finally:
            self.prompt_tasks.pop(cid, None)

    async def dialog_now(self, c):
        snap = await self.iterm.call("screen", sid=c.id)
        return parse_dialog(snap.get("lines", []))

    async def wait_dialog(self, c, ok, timeout=4.0):
        """Poll the screen until ok(dialog) is true. Returns the dialog, or raises ValueError('not_landed')."""
        end = time.time() + timeout
        while True:
            d = await self.dialog_now(c)
            if ok(d):
                await asyncio.sleep(0.3)   # a page that has just drawn can drop keys pressed at once
                return d
            if time.time() > end:
                raise ValueError("not_landed")
            await asyncio.sleep(0.25)

    async def press(self, c, *keys):
        await self.iterm.call("keys", sid=c.id, keys=list(keys))
        await asyncio.sleep(0.15)

    async def pick(self, c, d, n):
        """Choose option n. In the preview layout a number only moves the highlight; Enter confirms it,
        but only once the screen shows that option highlighted (never press Enter on a guess)."""
        await self.press(c, str(n))
        if not d.get("preview"):
            return
        x = await self.wait_dialog(c, lambda x: x and any(o["n"] == n and o["sel"] for o in x["options"]), timeout=3)
        await self.press(c, "enter")

    async def type_text(self, c, text):
        await self.iterm.call("send", sid=c.id, text=text, paste=True)
        await asyncio.sleep(0.25)
        await self.press(c, "enter")

    async def do_answer(self, cl, msg):
        c = self.reg.chats.get(msg.get("id"))
        if not c:
            raise ValueError("chat not found")
        lock = self.answer_locks.setdefault(c.id, asyncio.Lock())
        if lock.locked():
            raise ValueError("Already answering this chat")
        async with lock:
            d = await self.dialog_now(c)
            if not d or not d["options"]:
                raise ValueError("answered_elsewhere")
            self.mark_phone(c.id, "answer")
            if "answers" in msg:
                await self.answer_questions(c, d, msg["answers"])
            elif "picks" in msg:
                # A multi-select read off the screen alone (no AskUserQuestion details): this page only.
                if not d["multi"] or (msg.get("head") is not None and msg["head"] != d["head"]):
                    raise ValueError("dialog_changed")
                head = d["head"]
                here = lambda x: bool(x) and x["head"] == head
                await self.set_picks(c, d, set(int(n) for n in msg["picks"]), here, msg.get("text"))
                await self.wait_dialog(c, lambda x: not here(x))
            else:
                n = int(msg["choice"])
                opt = next((o for o in d["options"] if o["n"] == n), None)
                if not opt or (msg.get("label") and opt["label"] != msg["label"]):
                    raise ValueError("dialog_changed")
                before = (d["head"], [o["label"] for o in d["options"]], [o["sel"] for o in d["options"]])
                if d.get("preview") and not msg.get("text"):
                    await self.pick(c, d, n)
                else:
                    await self.press(c, str(n))
                if msg.get("text"):
                    await asyncio.sleep(0.5)       # the option turns into a text box
                    await self.type_text(c, msg["text"])
                await self.wait_dialog(c, lambda x: not x or (x["head"], [o["label"] for o in x["options"]]) != before[:2])
            self.reg.kick()

    async def set_picks(self, c, d, want, here, text=None):
        """Tick exactly the options in want on a multi-select page, wait until the Mac shows them ticked
        (never move on with a wrong set), then move on: → goes to the next page, or, on the last page of a
        single question, to its Submit row, where Enter sends.
        With text: also fill the 'Type something else' row. Claude Code takes typing there once that row is
        highlighted (the text replaces its label and ticks it), and Enter then goes to the Submit/Next row."""
        text = " ".join((text or "").split())   # one line: a newline in that row would act as Enter
        other = None
        if text:
            boxes = [o for o in d["options"] if o["check"] is not None]
            other = next((o for o in boxes if o["label"].lower().startswith("type something")), None)
            if not other:
                raise ValueError("No 'Type something else' row on the Mac (or text is already typed there)")
        for o in d["options"]:
            if o is not other and o["check"] is not None and (o["n"] in want) != bool(o["check"]):
                await self.press(c, str(o["n"]))   # a number key toggles that box
        ticked = lambda x: here(x) and all((o["n"] in want) == bool(o["check"])
                                           for o in x["options"] if o["check"] is not None and (not other or o["n"] != other["n"]))
        x = await self.wait_dialog(c, ticked, timeout=4)
        on_submit = lambda x: x and here(x) and (x.get("end_row") or {}).get("sel")
        if other:
            ns = [o["n"] for o in x["options"]]
            cur = next((o["n"] for o in x["options"] if o["sel"]), ns[0])
            step = ns.index(other["n"]) - ns.index(cur)
            if step:
                await self.iterm.call("keys", sid=c.id, keys=["down" if step > 0 else "up"] * abs(step))
            await self.wait_dialog(c, lambda x: here(x) and any(o["n"] == other["n"] and o["sel"] for o in x["options"]), timeout=3)
            await self.iterm.call("send", sid=c.id, text=text, paste=True)
            typed = lambda x: here(x) and any(o["n"] == other["n"] and o["check"] and
                                              "".join(text.split()).startswith("".join(o["label"].split())[:20]) for o in x["options"])
            await self.wait_dialog(c, typed, timeout=4)
            await self.press(c, "enter")
            x = await self.wait_dialog(c, lambda x: not here(x) or on_submit(x), timeout=3)
            if on_submit(x):
                await self.press(c, "enter")
            return
        await self.press(c, "right")
        x = await self.wait_dialog(c, lambda x: not here(x) or on_submit(x), timeout=3)
        if on_submit(x):
            await self.press(c, "enter")

    async def answer_questions(self, c, d, answers):
        total = len(answers)
        tool = (c.prompt or {}).get("tool") or c.tool or {}
        qs = ((tool.get("input") or {}).get("questions") or []) if tool.get("name") == "AskUserQuestion" else []
        texts = [q.get("question", "") for q in qs] if len(qs) == total else []

        def on(i):
            # Know which question the Mac shows by its words. A "Question X of Y" inside the text is the
            # asker's own numbering, not Claude Code's page, so the page number is used only as a fallback.
            if texts:
                return lambda x: x and x["kind"] == "question" and _same_q(x["head"], texts[i])
            return lambda x: x and x["kind"] == "question" and (x["q"] or [1, 1])[0] == i + 1

        for i, a in enumerate(answers):
            d = await self.wait_dialog(c, on(i))
            if "picks" in a:
                await self.set_picks(c, d, set(int(n) for n in a["picks"]), on(i), a.get("text"))
            elif "text" in a:
                other = next((o for o in d["options"] if o["label"].lower().startswith("type something")), None)
                if not other:
                    raise ValueError("No 'Type something' option on the Mac")
                await self.press(c, str(other["n"]))
                await asyncio.sleep(0.5)
                await self.type_text(c, a["text"])
            else:
                await self.pick(c, d, int(a["pick"]))
        # Several questions end on a review page: "1. Submit answers".
        if texts:
            done = lambda x: not x or x["kind"] != "question" or not _same_q(x["head"], texts[-1])
        else:
            done = lambda x: not x or x["kind"] not in ("question", "review") or x["kind"] == "review" or (x["q"] or [1, 1])[0] > total
        d = await self.wait_dialog(c, done, timeout=6)
        if d and d["kind"] == "review":
            await self.submit_review(c, d)

    async def submit_review(self, c, d):
        sub = next((o for o in d["options"] if o["label"].lower().startswith("submit")), None)
        if not sub:
            raise ValueError("No Submit option on the Mac")
        for attempt in range(2):
            await self.press(c, str(sub["n"]))
            try:
                await self.wait_dialog(c, lambda x: not x or x["kind"] not in ("question", "review"), timeout=2.5)
                return
            except ValueError:
                # Only press again while the review page is really still there (never type a stray "1").
                if attempt or not ((await self.dialog_now(c)) or {}).get("kind") == "review":
                    raise

    # ---------- screen ----------
    async def watch(self, cid):
        try:
            await self.iterm.call("watch", sid=cid)
            snap = await self.iterm.call("screen", sid=cid)
            c = self.reg.chats.get(cid)
            mode = screen_mode(snap.get("lines", []))
            if c and mode and mode != c.mode:
                c.mode = mode
                c.rev += 1
                await self.broadcast({"t": "state", "chat": c.public()})
            await self.broadcast({"t": "screen", "id": cid, **self.screen_extras(snap)}, chat=cid)
        except (ITermUnavailable, ITermError) as e:
            log.info("watch %s: %s", cid[:8], e)

    async def unwatch_if_unused(self, cid):
        if not any(cid in cl.subs for cl in self.clients):
            try:
                await self.iterm.call("unwatch", sid=cid)
            except (ITermUnavailable, ITermError):
                pass

    # ---------- input (guarded) ----------
    async def do_send(self, cl, msg):
        c = self.reg.chats.get(msg.get("id"))
        text = (msg.get("text") or "").strip("\n")
        if not c and msg.get("id") in self.terminals:
            # a plain terminal (or a new tab before Claude is linked): type the line and press Enter
            await self.iterm.call("send", sid=msg["id"], text=text, paste=False)
            await asyncio.sleep(0.1)
            await self.iterm.call("keys", sid=msg["id"], keys=["enter"])
            self.reg.kick()
            return
        if not c:
            raise ValueError("chat not found")
        if not text:
            raise ValueError("empty message")
        if c.state == "blocked" and not msg.get("force"):
            raise ValueError("dialog_open")
        bad = commands.blocked(text)
        if bad:
            raise ValueError(f"/{bad} is turned off in Helm (allow_commands in ~/.helm/config.json turns it on)")
        if not msg.get("force") and time.time() - c.laptop_typing_at < TYPING_GUARD_S:
            raise ValueError("laptop_typing")
        snap = await self.iterm.call("screen", sid=c.id)
        draft = prompt_draft(snap.get("lines", []), snap.get("faint"))
        if draft and msg.get("draft") not in ("stash", "append"):
            raise DraftError(draft)
        if draft and msg.get("draft") == "stash":
            # Claude Code's own stash (Ctrl+S): the draft comes back in the box after this message is sent.
            await self.iterm.call("keys", sid=c.id, keys=["ctrl-s"])
            for _ in range(40):   # Claude Code takes ~2-3 s to clear the box after Ctrl+S
                await asyncio.sleep(0.15)
                snap = await self.iterm.call("screen", sid=c.id)
                if not prompt_draft(snap.get("lines", []), snap.get("faint")):
                    break
            else:
                raise ValueError("Couldn't set the Mac's draft aside. Nothing was sent.")
        self.mark_phone(c.id, "message")
        await self.iterm.call("send", sid=c.id, text=text, paste=True)
        await asyncio.sleep(0.25 if "\n" in text or len(text) > 200 else 0.12)
        await self.iterm.call("keys", sid=c.id, keys=["enter"])
        self.reg.kick()

    async def do_keys(self, cl, msg):
        c = self.reg.chats.get(msg.get("id"))
        keys = msg.get("keys") or []
        if not c and msg.get("id") in self.terminals:
            await self.iterm.call("keys", sid=msg["id"], keys=keys)
            return
        if not c:
            raise ValueError("chat not found")
        for k in keys:
            if k == "left" and c.state != "blocked" and not msg.get("confirm"):
                raise ValueError("← is only sent while a dialog is open (it would move the chat out of its tab)")
            if k in ("1", "2", "3", "4", "5", "6", "7", "8", "9") and c.state != "blocked" and not msg.get("confirm"):
                raise ValueError("No question or permission is open, so a number key would just type into the message box")
            if k == "ctrl-c" and not msg.get("confirm"):
                raise ValueError("confirm_ctrl_c")
        if "esc" in keys:
            if time.time() - self.last_esc.get(c.id, 0) < ESC_GAP_S:
                raise ValueError("Esc was just sent; wait a second (two quick Esc presses open rewind)")
            self.last_esc[c.id] = time.time()
        if c.state == "blocked":
            self.mark_phone(c.id, "answer by keys")
        await self.iterm.call("keys", sid=c.id, keys=keys)
        self.reg.kick()

    async def do_scroll(self, msg):
        """Scroll Claude Code's own fullscreen view on the Mac (the phone mirrors it)."""
        c = self.reg.chats.get(msg.get("id"))
        if not c:
            raise ValueError("Scrolling works in Claude chats only")
        how = msg.get("how")
        if how in ("pgup", "pgdn", "ctrl-end"):
            await self.iterm.call("keys", sid=c.id, keys=[how], gap=0)
            return
        if how not in ("wheel-up", "wheel-down"):
            raise ValueError("Unknown scroll")
        n = max(1, min(12, int(msg.get("n") or 1)))
        await self.iterm.call("keys", sid=c.id, keys=[how] * n, gap=0.008)

    async def answer_task(self, cl, msg):
        try:
            await self.do_answer(cl, msg)
            await cl.send({"t": "ack", "req": msg.get("req"), "ok": True})
        except (ValueError, KeyError, ITermError, ITermUnavailable) as e:
            log.info("answer %s -> %s", (msg.get("id") or "")[:8], e)
            await cl.send({"t": "ack", "req": msg.get("req"), "ok": False, "error": str(e)})
        except Exception as e:
            log.exception("answer failed")
            await cl.send({"t": "ack", "req": msg.get("req"), "ok": False, "error": f"Something went wrong: {e}"})

    # ---------- connection ----------
    async def serve(self, ws):
        await ws.accept()
        try:
            first = json.loads(await asyncio.wait_for(ws.receive_text(), 10))
        except Exception:
            await ws.close(code=4401)
            return
        dev = devices.check(first.get("token")) if first.get("t") == "auth" else None
        if not dev:
            await ws.send_text(json.dumps({"t": "auth_failed"}))
            await ws.close(code=4401)
            return
        cl = Client(ws, dev)
        self.clients.add(cl)
        await cl.send({"t": "hello", "device": dev["name"], "time": time.time()})
        await cl.send(self.chats_payload())
        try:
            while True:
                msg = json.loads(await ws.receive_text())
                t = msg.get("t")
                try:
                    if t == "sub":
                        cid = msg["id"]
                        cl.subs.add(cid)
                        tr = self.transcripts.get(cid)
                        since = int(msg.get("since") or 0)
                        if tr and since:
                            await cl.send({"t": "events", "id": cid, "items": tr.since(since), "title": tr.title})
                        else:
                            await self.send_reset(cid, [cl])
                        await self.watch(cid)
                    elif t == "more":
                        tr = self.transcripts.get(msg["id"])
                        if tr:
                            before = int(msg.get("before") or 0)
                            older = [e for e in tr.events if e["seq"] < before][-PAGE:]
                            await cl.send({"t": "older", "id": msg["id"], "items": older,
                                           "more": bool(older and older[0]["seq"] > tr.events[0]["seq"])})
                    elif t == "unsub":
                        cl.subs.discard(msg["id"])
                        await self.unwatch_if_unused(msg["id"])
                    elif t == "diag":
                        log.info("diag %s: %s", dev["name"], json.dumps(msg.get("d"))[:600])
                    elif t == "ping":
                        await cl.send({"t": "pong"})
                    elif t == "visible":
                        cl.visible, cl.focus = bool(msg.get("on")), msg.get("chat")
                    elif t == "send":
                        await self.do_send(cl, msg)
                        await cl.send({"t": "ack", "req": msg.get("req"), "ok": True})
                    elif t == "mode":
                        await self.do_mode(msg)
                        await cl.send({"t": "ack", "req": msg.get("req"), "ok": True})
                    elif t == "answer":
                        asyncio.create_task(self.answer_task(cl, msg))
                    elif t == "scroll":
                        await self.do_scroll(msg)
                    elif t == "keys":
                        await self.do_keys(cl, msg)
                        await cl.send({"t": "ack", "req": msg.get("req"), "ok": True})
                except DraftError as e:
                    log.info("%s %s -> mac_draft", t, (msg.get("id") or "")[:8])
                    await cl.send({"t": "ack", "req": msg.get("req"), "ok": False, "error": "mac_draft", "draft": e.draft})
                except (ValueError, KeyError, ITermError, ITermUnavailable) as e:
                    log.info("%s %s -> %s", t, (msg.get("id") or "")[:8], e)
                    await cl.send({"t": "ack", "req": msg.get("req"), "ok": False, "error": str(e)})
                except (TimeoutError, asyncio.TimeoutError):
                    # One slow iTerm2 call must not drop the phone's whole connection.
                    log.info("%s %s -> iTerm2 timed out", t, (msg.get("id") or "")[:8])
                    await cl.send({"t": "ack", "req": msg.get("req"), "ok": False,
                                   "error": "The Mac's iTerm2 didn't answer in time. Try again."})
        except Exception:
            pass
        finally:
            self.clients.discard(cl)
            for cid in cl.subs:
                await self.unwatch_if_unused(cid)
