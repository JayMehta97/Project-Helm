"""Names the user gives iTerm2 windows from the phone ("Work", "Personal"), so chats can be grouped
and new chats opened in a window by name rather than by "Window 2".

Kept in ~/.helm/window-labels.json, keyed by iTerm2's window id. The helper also stores the name on the
window itself (a user variable), so it can be read back if this file is lost.
"""
import json, os

from bridge import config

FILE = os.path.join(config.HELM_DIR, "window-labels.json")
MAX_LEN = 40


def labels():
    try:
        d = json.load(open(FILE))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def set_label(window_id, label):
    """Save (or with an empty label, clear) a window's name. Returns the cleaned name or None."""
    label = " ".join((label or "").split())[:MAX_LEN] or None
    d = labels()
    if label:
        d[window_id] = label
    else:
        d[window_id] = None   # cleared on purpose: don't fall back to the name kept on the window
    tmp = FILE + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, FILE)
    return label
