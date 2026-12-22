"""Slash-command catalog for the phone's autocomplete.

Built-ins come from builtins.json. User/project commands, skills and plugin skills come from disk.
Commands that would sync anything to the cloud or move a chat out of its tab are not offered, unless allow_commands
in ~/.helm/config.json lists them.
"""
import glob, json, os

from bridge import config

BUILTINS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "builtins.json")
CLAUDE_DIR = os.path.expanduser("~/.claude")

# Keeps chats on this Mac and in their tab. Checked by the bridge on every send, aliases included.
BLOCKED = {
    "remote-control", "rc", "mobile", "ios", "android", "teleport", "tp", "schedule", "routines",
    "feedback", "bug", "share", "login", "logout", "ultraplan", "ultrareview", "desktop", "app",
    "web-setup", "autofix-pr", "background", "bg", "fork", "remote-env", "session", "remote",
    "install-github-app", "install-slack-app", "upgrade", "exit", "quit", "stop", "subtask",
    "workflow-launch-exec", "daemon", "design-login", "design-consent", "design-revoke", "cloud-plugins",
    "heapdump", "install", "terminal-setup", "ide", "pro-trial-expired", "rate-limit-options",
}
BLOCKED = (BLOCKED | set(config.SETTINGS["block_commands"])) - set(config.SETTINGS["allow_commands"])


def builtins():
    """Claude Code's own commands. The list is kept by hand in builtins.json ("panel": it opens a full-screen
    panel, which the phone shows on Screen). A command missing there still works when typed in full."""
    with open(BUILTINS, encoding="utf-8") as f:
        return [dict(c, kind="built-in") for c in json.load(f)]


def _frontmatter(path):
    try:
        text = open(path, encoding="utf-8", errors="replace").read(4000)
    except OSError:
        return {}
    if not text.startswith("---"):
        first = next((l.strip() for l in text.splitlines() if l.strip() and not l.startswith("#")), "")
        return {"description": first[:160]}
    end = text.find("\n---", 3)
    meta = {}
    for line in text[3:end].splitlines():
        if ":" in line and not line.startswith((" ", "\t")):
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta


def _commands_in(folder, kind):
    out = []
    for p in glob.glob(os.path.join(folder, "**", "*.md"), recursive=True):
        rel = os.path.relpath(p, folder)[:-3]
        name = rel.replace(os.sep, ":")
        fm = _frontmatter(p)
        out.append({"name": name, "desc": fm.get("description", ""), "aliases": [], "kind": kind, "panel": False})
    return out


def _skills_in(folder, kind, prefix=""):
    out = []
    for p in glob.glob(os.path.join(folder, "*", "SKILL.md")) + glob.glob(os.path.join(folder, "synced", "*", "SKILL.md")):
        fm = _frontmatter(p)
        if fm.get("user-invocable", "").lower() == "false":
            continue
        name = prefix + (fm.get("name") or os.path.basename(os.path.dirname(p)))
        out.append({"name": name, "desc": fm.get("description", "")[:200], "aliases": [], "kind": kind, "panel": False})
    return out


def _plugin_skills():
    out = []
    try:
        inst = json.load(open(os.path.join(CLAUDE_DIR, "plugins", "installed_plugins.json")))
    except Exception:
        return out
    plugins = inst.get("plugins", inst)
    for key, entries in (plugins.items() if isinstance(plugins, dict) else []):
        plugin = key.split("@")[0]
        for e in entries if isinstance(entries, list) else [entries]:
            path = isinstance(e, dict) and e.get("installPath")
            if path and os.path.isdir(path):
                out += _skills_in(os.path.join(path, "skills"), "plugin", prefix=plugin + ":")
                out += [dict(c, name=plugin + ":" + c["name"]) for c in _commands_in(os.path.join(path, "commands"), "plugin")]
    return out


def project_root(cwd):
    d = cwd
    while d and d != "/":
        if os.path.isdir(os.path.join(d, ".claude")) or os.path.isdir(os.path.join(d, ".git")):
            return d
        d = os.path.dirname(d)
    return cwd


def catalog(cwd=None):
    items = builtins()
    items += _commands_in(os.path.join(CLAUDE_DIR, "commands"), "yours")
    items += _skills_in(os.path.join(CLAUDE_DIR, "skills"), "skill")
    if cwd:
        root = project_root(cwd)
        items += _commands_in(os.path.join(root, ".claude", "commands"), "project")
        items += _skills_in(os.path.join(root, ".claude", "skills"), "project skill")
    items += _plugin_skills()
    seen, out = set(), []
    for c in items:
        if c["name"] in seen or c["name"].split(":")[-1] in BLOCKED and c["kind"] == "built-in":
            continue
        seen.add(c["name"])
        out.append(dict(c, aliases=[a for a in c["aliases"] if a not in BLOCKED]))
    return out


def blocked(text):
    """Return the blocked command name if `text` runs one, else None."""
    t = text.strip()
    if not t.startswith("/"):
        return None
    name = t[1:].split()[0].lower() if len(t) > 1 else ""
    return name if name in BLOCKED else None
