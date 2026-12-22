"""Turn a Claude Code transcript (.jsonl) into simple, stable chat events with sequence numbers.

All knowledge of the transcript format lives here. Unknown entry types are kept as {"k":"raw"}.
Only complete lines are read (the last line of a live file may be half-written).
"""
import json, os, re

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")

MAX_EVENTS = 4000          # kept in memory per chat; older ones are dropped (phone can page later)
TEXT_LIMIT = 20000         # per text block sent to the phone
RESULT_LIMIT = 2000        # per tool result preview


def _txt(s, n):
    s = s or ""
    return s if len(s) <= n else s[:n] + f"\n… ({len(s) - n} more characters)"


def _tool_summary(name, inp):
    inp = inp or {}
    for key in ("command", "file_path", "path", "pattern", "url", "query", "description", "prompt"):
        if key in inp and isinstance(inp[key], str):
            return _txt(inp[key], 300)
    return _txt(json.dumps(inp)[:300], 300)


def normalize(entry):
    """One transcript line -> list of events (may be empty)."""
    t = entry.get("type")
    ts = entry.get("timestamp")
    side = bool(entry.get("isSidechain"))
    out = []
    if t == "user":
        if entry.get("isMeta"):
            return out
        msg = entry.get("message") or {}
        content = msg.get("content")
        if isinstance(content, str) and content.lstrip().startswith("<task-notification>"):
            m = re.search(r"<summary>(.*?)</summary>", content, re.S)
            out.append({"k": "note", "text": _txt(m.group(1) if m else "A background task finished", 400), "ts": ts})
        elif isinstance(content, str):
            if content.startswith("<command-name>") or content.startswith("<local-command"):
                out.append({"k": "command", "text": _txt(content, 2000), "ts": ts})
            else:
                out.append({"k": "user", "text": _txt(content, TEXT_LIMIT), "ts": ts, "side": side})
        elif isinstance(content, list):
            for c in content:
                ct = c.get("type")
                if ct == "text" and (c.get("text") or "").lstrip().startswith("<task-notification>"):
                    m = re.search(r"<summary>(.*?)</summary>", c.get("text"), re.S)
                    out.append({"k": "note", "text": _txt(m.group(1) if m else "A background task finished", 400), "ts": ts})
                elif ct == "text":
                    out.append({"k": "user", "text": _txt(c.get("text"), TEXT_LIMIT), "ts": ts, "side": side})
                elif ct == "image":
                    out.append({"k": "user_image", "ts": ts})
                elif ct == "tool_result":
                    body = c.get("content")
                    if isinstance(body, list):
                        body = "\n".join(x.get("text", "") for x in body if isinstance(x, dict))
                    out.append({"k": "tool_result", "toolUseId": c.get("tool_use_id"),
                                "error": bool(c.get("is_error")), "text": _txt(str(body or ""), RESULT_LIMIT),
                                "ts": ts, "side": side})
        return out
    if t == "assistant":
        msg = entry.get("message") or {}
        for c in msg.get("content") or []:
            ct = c.get("type")
            if ct == "text" and (c.get("text") or "").strip():
                out.append({"k": "assistant", "text": _txt(c["text"], TEXT_LIMIT), "ts": ts, "side": side})
            elif ct == "thinking" and (c.get("thinking") or "").strip():
                out.append({"k": "thinking", "text": _txt(c["thinking"], TEXT_LIMIT), "ts": ts, "side": side})
            elif ct == "tool_use":
                ev = {"k": "tool", "id": c.get("id"), "name": c.get("name"),
                      "summary": _tool_summary(c.get("name"), c.get("input")), "ts": ts, "side": side}
                if c.get("name") in ("AskUserQuestion", "ExitPlanMode", "Edit", "Write", "MultiEdit", "TodoWrite"):
                    ev["input"] = c.get("input")  # full input needed for sheets / diffs / todos
                out.append(ev)
        return out
    if t == "system":
        st = entry.get("subtype")
        if st == "turn_duration":
            out.append({"k": "turn_done", "ms": entry.get("durationMs"), "ts": ts})
        elif st == "away_summary":
            out.append({"k": "recap", "text": _txt(entry.get("content"), 4000), "ts": ts})
        elif st == "compact_boundary":
            out.append({"k": "compact", "ts": ts})
        elif st == "local_command":
            text = ANSI.sub("", entry.get("content") or "")
            if text.strip():
                out.append({"k": "command", "text": _txt(text, 4000), "ts": ts})
        elif st in ("stop_hook_summary", "informational"):
            pass
        else:
            out.append({"k": "raw", "type": f"system/{st}", "ts": ts})
        return out
    if t in ("ai-title", "custom-title"):
        title = entry.get("title") or entry.get("aiTitle") or entry.get("customTitle")
        if title:
            out.append({"k": "title", "text": title, "custom": t == "custom-title"})
        return out
    if t == "queue-operation":
        out.append({"k": "queue", "op": entry.get("operation"), "text": _txt(entry.get("content") or "", 2000), "ts": ts})
        return out
    return out  # bookkeeping entries (mode, data-flow, api-request, …) are ignored


class Transcript:
    """Incrementally follows one transcript file."""

    def __init__(self, path):
        self.path = path
        self.offset = 0
        self.inode = None
        self.buf = b""
        self.events = []
        self.seq = 0
        self.title = None

    def poll(self):
        """Read any new complete lines; return the list of new events (with seq)."""
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            return []
        if self.inode is not None and (st.st_ino != self.inode or st.st_size < self.offset):
            self.offset, self.buf = 0, b""  # file replaced/truncated: re-read
        self.inode = st.st_ino
        if st.st_size == self.offset:
            return []
        with open(self.path, "rb") as f:
            f.seek(self.offset)
            data = f.read()
        self.offset += len(data)
        data = self.buf + data
        lines = data.split(b"\n")
        self.buf = lines.pop()  # incomplete tail
        new = []
        for raw in lines:
            if not raw.strip():
                continue
            try:
                entry = json.loads(raw)
            except json.JSONDecodeError:
                continue
            for ev in normalize(entry):
                if ev["k"] == "title":
                    if ev.get("custom") or not self.title:
                        self.title = ev["text"]
                    continue
                self.seq += 1
                ev["seq"] = self.seq
                new.append(ev)
        self.events.extend(new)
        if len(self.events) > MAX_EVENTS:
            self.events = self.events[-MAX_EVENTS:]
        return new

    def since(self, seq):
        return [e for e in self.events if e["seq"] > seq]
