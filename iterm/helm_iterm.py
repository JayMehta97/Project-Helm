#!/usr/bin/env python3
"""Helm iTerm2 helper (AutoLaunch). iTerm2 starts it and hands it an API cookie, so no macOS
Automation permission is needed. It connects to the Helm bridge at ~/.helm/bridge.sock and:
  * answers requests: list / windows / label_window / screen / send / keys / create_tab / close / watch / unwatch
  * pushes events: sessions_changed, screen (for watched sessions), typing (laptop keystrokes, no content)
Installed as a symlink in ~/Library/Application Support/iTerm2/Scripts/AutoLaunch/.
"""
import asyncio, json, os, re, shlex, time
import iterm2

HELM_DIR = os.path.expanduser("~/.helm")
SOCK = os.path.join(HELM_DIR, "bridge.sock")
TOKEN_FILE = os.path.join(HELM_DIR, "local.token")
LOG = os.path.join(HELM_DIR, "logs", "iterm-helper.log")

KEYS = {"enter": "\r", "esc": "\x1b", "tab": "\t", "stab": "\x1b[Z", "up": "\x1b[A", "down": "\x1b[B",
        "right": "\x1b[C", "left": "\x1b[D", "ctrl-c": "\x03", "ctrl-s": "\x13", "ctrl-u": "\x15",
        "space": " ", "bs": "\x7f", "ctrl-enter": "\x1b[13;5u",
        # Claude Code's fullscreen view scrolls inside the app: PgUp/PgDn = half a screen, Ctrl+End = latest,
        # and SGR mouse-wheel reports (it turns mouse reporting on) = a few lines, for smooth swipes.
        "pgup": "\x1b[5~", "pgdn": "\x1b[6~", "ctrl-end": "\x1b[1;5F",
        "wheel-up": "\x1b[<64;10;6M", "wheel-down": "\x1b[<65;10;6M"}
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")  # keep \t and \n only


def log(msg):
    try:
        with open(LOG, "a") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
    except OSError:
        pass


class Helper:
    def __init__(self, connection, app):
        self.conn, self.app = connection, app
        self.writer = None
        self.watches = {}       # sid -> task
        self.last_typing = {}   # sid -> time

    # ---------- outgoing ----------
    async def emit(self, msg):
        if self.writer:
            try:
                self.writer.write((json.dumps(msg) + "\n").encode())
                await self.writer.drain()
            except Exception:
                pass

    # ---------- helpers ----------
    def session(self, sid):
        s = self.app.get_session_by_id(sid)
        if not s:
            raise KeyError(f"session {sid} not found")
        return s

    async def snapshot(self, s, styled=True):
        sc = await s.async_get_screen_contents()
        lines, faint = [], []
        for i in range(sc.number_of_lines):
            ln = sc.line(i)
            text = ln.string.replace("\x00", " ")
            lines.append(text)
            if styled:
                ranges, start = [], None
                for x in range(len(text)):
                    # style_at is None past the line's cells (wide characters make the text longer than its cells)
                    st = ln.style_at(x)
                    f = bool(st and st.faint)
                    if f and start is None:
                        start = x
                    elif not f and start is not None:
                        ranges.append([start, x]); start = None
                if start is not None:
                    ranges.append([start, len(text)])
                faint.append(ranges)
        cur = sc.cursor_coord
        return {"lines": lines, "faint": faint if styled else None, "cursor": [cur.x, cur.y]}

    async def list_sessions(self):
        out = []
        for w in self.app.terminal_windows:
            for ti, t in enumerate(w.tabs, 1):
                for s in t.sessions:
                    out.append({"id": s.session_id, "window": w.window_id, "tab": t.tab_id, "tabIndex": ti,
                                "tty": await s.async_get_variable("tty"),
                                "path": await s.async_get_variable("path"),
                                "job": await s.async_get_variable("jobName"),
                                "jobPid": await s.async_get_variable("jobPid"),
                                "title": await s.async_get_variable("autoName")})
        return out

    async def list_windows(self):
        """Every iTerm2 window in order, with the label the phone gave it (kept as a window variable)."""
        out = []
        for n, w in enumerate(self.app.terminal_windows, 1):
            try:
                label = await w.async_get_variable("user.helmLabel")
            except Exception:
                label = None
            out.append({"id": w.window_id, "n": n, "label": label or None})
        return out

    async def pick_window(self):
        best, best_n = None, -1
        for w in self.app.terminal_windows:
            n = 0
            for t in w.tabs:
                for s in t.sessions:
                    job = await s.async_get_variable("jobName") or ""
                    n += job == "claude" or job[:1].isdigit()  # up to 2.1.353 the process name was the version
            if n > best_n:
                best, best_n = w, n
        return best

    # ---------- ops ----------
    async def op(self, msg):
        op = msg["op"]
        if op == "list":
            return await self.list_sessions()
        if op == "windows":
            return await self.list_windows()
        if op == "label_window":
            w = self.app.get_window_by_id(msg["window"])
            if not w:
                raise KeyError(f"window {msg['window']} not found")
            await w.async_set_variable("user.helmLabel", msg.get("label") or "")
            return True
        if op == "screen":
            return await self.snapshot(self.session(msg["sid"]), msg.get("styled", True))
        if op == "send":
            s = self.session(msg["sid"])
            text = CONTROL.sub("", msg["text"])
            data = ("\x1b[200~" + text + "\x1b[201~") if msg.get("paste", True) else text
            await s.async_send_text(data, suppress_broadcast=True)
            return True
        if op == "keys":
            s = self.session(msg["sid"])
            for k in msg["keys"]:
                seq = KEYS.get(k) or (k if len(k) == 1 and k.isprintable() else None)
                if seq is None:
                    raise ValueError(f"unknown key {k!r}")
                await s.async_send_text(seq, suppress_broadcast=True)
                await asyncio.sleep(msg.get("gap", 0.12))
            return True
        if op == "create_tab":
            # "window": an iTerm2 window id, or "new" for a new window; missing = the window with the most chats
            want = msg.get("window")
            if want == "new":
                w = None
            elif want:
                w = self.app.get_window_by_id(want)
                if not w:
                    raise KeyError("That iTerm2 window is closed")
            else:
                w = await self.pick_window()
            if w is None:
                w = await iterm2.Window.async_create(self.conn)
                tab = w.current_tab
            else:
                tab = await w.async_create_tab(select=False)
            s = tab.current_session
            # wait for the login shell to be ready (jobName = shell) before typing
            for _ in range(40):
                job = await s.async_get_variable("jobName") or ""
                if job in ("zsh", "bash", "fish", "-zsh"):
                    break
                await asyncio.sleep(0.15)
            await asyncio.sleep(0.4)
            cmd = f"cd -- {shlex.quote(msg['cwd'])}"
            if msg.get("command"):
                cmd += " && " + msg["command"]
            await s.async_send_text(cmd + "\r", suppress_broadcast=True)
            return {"id": s.session_id}
        if op == "close":
            await self.session(msg["sid"]).async_close(force=True)
            return True
        if op == "watch":
            sid = msg["sid"]
            if sid not in self.watches:
                self.watches[sid] = asyncio.create_task(self.watch(sid))
            return True
        if op == "unwatch":
            t = self.watches.pop(msg["sid"], None)
            if t:
                t.cancel()
            return True
        raise ValueError(f"unknown op {op}")

    async def watch(self, sid):
        try:
            s = self.session(sid)
            async with s.get_screen_streamer() as streamer:
                while True:
                    await streamer.async_get()
                    await asyncio.sleep(0.12)  # coalesce bursts (spinner redraws constantly)
                    snap = await self.snapshot(s)
                    await self.emit({"ev": "screen", "sid": sid, **snap})
        except asyncio.CancelledError:
            pass
        except Exception as e:
            log(f"watch {sid} ended: {e}")
            self.watches.pop(sid, None)
            await self.emit({"ev": "watch_ended", "sid": sid})

    # ---------- monitors ----------
    async def monitor_layout(self):
        async with iterm2.LayoutChangeMonitor(self.conn) as mon:
            while True:
                await mon.async_get()
                await self.emit({"ev": "sessions_changed"})

    async def monitor_new(self):
        async with iterm2.NewSessionMonitor(self.conn) as mon:
            while True:
                await mon.async_get()
                await self.emit({"ev": "sessions_changed"})

    async def monitor_typing(self):
        """Laptop keystrokes (Helm's own sends are not reported by iTerm2). Content is never sent."""
        # The high-level Keystroke object drops the session id, so subscribe to the raw notification.
        async def on_key(_conn, note):
            sid = note.session or ""
            now = time.time()
            if now - self.last_typing.get(sid, 0) > 1.0:
                self.last_typing[sid] = now
                await self.emit({"ev": "typing", "sid": sid})

        await iterm2.notifications.async_subscribe_to_keystroke_notification(self.conn, on_key, session=None)
        await asyncio.Event().wait()

    # ---------- bridge connection ----------
    async def run(self):
        for mon in (self.monitor_layout, self.monitor_new, self.monitor_typing):
            asyncio.create_task(mon())
        while True:
            try:
                token = open(TOKEN_FILE).read().strip()
                reader, writer = await asyncio.open_unix_connection(SOCK, limit=8 * 1024 * 1024)
                writer.write((json.dumps({"t": "hello", "role": "iterm", "token": token}) + "\n").encode())
                await writer.drain()
                self.writer = writer
                log("connected to bridge")
                while line := await reader.readline():
                    msg = json.loads(line)
                    asyncio.create_task(self.reply(msg))
                log("bridge closed connection")
            except (FileNotFoundError, ConnectionRefusedError):
                pass  # bridge not running yet
            except Exception as e:
                log(f"bridge link error: {e}")
            self.writer = None
            for t in self.watches.values():
                t.cancel()
            self.watches.clear()
            await asyncio.sleep(2)

    async def reply(self, msg):
        try:
            res = await self.op(msg)
            await self.emit({"id": msg["id"], "ok": True, "result": res})
        except Exception as e:
            await self.emit({"id": msg.get("id"), "ok": False, "error": str(e)})


async def main(connection):
    os.makedirs(os.path.join(HELM_DIR, "logs"), exist_ok=True)
    app = await iterm2.async_get_app(connection)
    log("helper started")
    await Helper(connection, app).run()

iterm2.run_forever(main)
