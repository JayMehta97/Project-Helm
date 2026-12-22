"""The project list for starting chats from the phone: every folder Claude Code has been used in on this Mac.

Folders can be added, or given a nicer name, in ~/.helm/projects.txt, one per line: `path` or `Name | path`.
The phone only ever sends a project ID; the path is looked up here and checked to exist.
"""
import hashlib, json, os, re

LIST = os.path.expanduser("~/.helm/projects.txt")
CLAUDE_JSON = os.path.expanduser("~/.claude.json")   # Claude Code keeps one "projects" entry per folder it ran in
CLAUDE_PROJECTS = os.path.expanduser("~/.claude/projects")


def branch_of(path):
    """The checked-out git branch of the repo `path` is in (its root or any folder below), or None.
    Follows a worktree's or submodule's `.git` file to its real git folder; a detached HEAD gives the short commit."""
    d = os.path.abspath(path or "")
    while d:
        g = os.path.join(d, ".git")
        if os.path.isdir(g):
            break
        if os.path.isfile(g):
            try:
                ref = open(g).read().strip()
            except OSError:
                return None
            if not ref.startswith("gitdir:"):
                return None
            g = os.path.normpath(os.path.join(d, ref[len("gitdir:"):].strip()))
            break
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent
    else:
        return None
    try:
        head = open(os.path.join(g, "HEAD")).read().strip()
    except OSError:
        return None
    return head[len("ref: refs/heads/"):] if head.startswith("ref: refs/heads/") else head[:8]


_branch = branch_of


def transcript_dir(path):
    """Claude Code keeps one transcript folder per working folder, named after its path."""
    return os.path.join(CLAUDE_PROJECTS, re.sub(r"[^A-Za-z0-9]", "-", path))


def _last_used(path):
    """When a Claude chat last ran in this folder."""
    d = transcript_dir(path)
    try:
        return max((e.stat().st_mtime for e in os.scandir(d) if e.name.endswith(".jsonl")), default=None)
    except OSError:
        return None


def pid(path):
    return hashlib.sha1(path.encode()).hexdigest()[:12]


def _own_list():
    """[(name, path)] from ~/.helm/projects.txt"""
    out = []
    try:
        lines = open(LIST).read().splitlines()
    except OSError:
        return out
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, path = line.rpartition("|") if "|" in line else ("", "", line)
        out.append((name.strip(), os.path.abspath(os.path.expanduser(path.strip()))))
    return out


_seen = {"mtime": None, "paths": []}


def _claude_folders():
    """Folders Claude Code has run in (read again only when its file changed)."""
    try:
        m = os.stat(CLAUDE_JSON).st_mtime
        if m != _seen["mtime"]:
            with open(CLAUDE_JSON) as f:
                d = json.load(f).get("projects")
            _seen.update(mtime=m, paths=[p for p in d if os.path.isabs(p)] if isinstance(d, dict) else [])
    except (OSError, ValueError, AttributeError):
        pass   # missing, or caught mid-write: keep the last good list
    return _seen["paths"]


def _temporary(path):
    return path.startswith(("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/"))


def load():
    home = os.path.expanduser("~")
    rows = _own_list()
    listed = {p for _, p in rows}
    rows += [("", p) for p in _claude_folders() if p not in listed and p != home and not _temporary(p)]
    out, done = [], set()
    for name, path in rows:
        if path in done or not os.path.isdir(path):
            continue
        done.add(path)
        out.append({"id": pid(path), "name": name or os.path.basename(path), "path": path,
                    "short": path.replace(home, "~", 1), "branch": _branch(path), "lastUsed": _last_used(path)})
    return sorted(out, key=lambda p: p["name"].lower())


def find(project_id):
    return next((p for p in load() if p["id"] == project_id), None)


SESSION_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_scan = {}   # transcript path -> {"offset","title","custom","first","msgs"}: read once, then only what was added


def _summary(fp):
    """Title (Claude's own, or the one you set) and first message of a transcript, read incrementally."""
    st = _scan.get(fp) or {"offset": 0, "title": None, "custom": False, "first": None, "msgs": 0}
    try:
        size = os.path.getsize(fp)
        if size < st["offset"]:
            st = {"offset": 0, "title": None, "custom": False, "first": None, "msgs": 0}
        with open(fp, "rb") as f:
            f.seek(st["offset"])
            data = f.read()
    except OSError:
        return None
    end = data.rfind(b"\n") + 1   # only complete lines
    for raw in data[:end].split(b"\n"):
        # cheap filters first: these files can be many MB
        if b'"title"' not in raw and b'Title"' not in raw and b'"type":"user"' not in raw:
            continue
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        t = e.get("type")
        if t in ("ai-title", "custom-title"):
            title = e.get("title") or e.get("aiTitle") or e.get("customTitle")
            if title and (t == "custom-title" or not st["custom"]):
                st["title"], st["custom"] = title, t == "custom-title"
        elif t == "user" and not e.get("isMeta") and not e.get("isSidechain"):
            c = (e.get("message") or {}).get("content")
            text = c if isinstance(c, str) else next((x.get("text") for x in c or [] if isinstance(x, dict) and x.get("type") == "text"), None)
            if text and not text.lstrip().startswith("<"):
                st["msgs"] += 1
                if not st["first"]:
                    st["first"] = " ".join(text.split())[:160]
    st["offset"] += end
    _scan[fp] = st
    return st


def history(path, open_sessions=(), limit=20):
    """Past chats in this folder, newest first, for picking one up again (`claude --resume`)."""
    d = transcript_dir(path)
    try:
        files = [e for e in os.scandir(d) if e.name.endswith(".jsonl") and SESSION_ID.match(e.name[:-6])]
    except OSError:
        return []
    files.sort(key=lambda e: e.stat().st_mtime, reverse=True)
    out = []
    for e in files:
        sid = e.name[:-6]
        if sid in open_sessions:
            continue
        st = _summary(e.path)
        if not st or not st["msgs"]:
            continue   # opened and left without a message: nothing to pick up
        out.append({"id": sid, "title": st["title"] or st["first"] or "Untitled chat", "first": st["first"],
                    "lastUsed": e.stat().st_mtime, "messages": st["msgs"]})
        if len(out) >= limit:
            break
    return out


def has_session(path, session_id):
    return bool(SESSION_ID.match(session_id or "")) and os.path.isfile(os.path.join(transcript_dir(path), session_id + ".jsonl"))
