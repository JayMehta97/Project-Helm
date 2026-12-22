"""Paths, settings and local secrets for the Helm bridge.

Your settings live in ~/.helm/config.json (never in this folder):
  accounts        false   show the Accounts screen and allow switching Claude logins (see README, "Account switching")
  allow_commands  []      slash commands to allow from the phone that Helm blocks by default, e.g. ["schedule"]
  block_commands  []      extra slash commands to block from the phone
  port            47321   local port of the bridge
Restart Helm after a change: ./helm restart
"""
import json, os, secrets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser("~")
HELM_DIR = os.path.join(HOME, ".helm")
LOG_DIR = os.path.join(HELM_DIR, "logs")
CONFIG_FILE = os.path.join(HELM_DIR, "config.json")
BRIDGE_SOCK = os.path.join(HELM_DIR, "bridge.sock")      # hooks + iTerm2 helper connect here
LOCAL_TOKEN_FILE = os.path.join(HELM_DIR, "local.token")  # shared secret for local clients
CLAUDE_DIR = os.path.join(HOME, ".claude")
SESSIONS_DIR = os.path.join(CLAUDE_DIR, "sessions")
PROJECTS_DIR = os.path.join(CLAUDE_DIR, "projects")
CLAUDE_SWITCH = os.path.join(ROOT, "bin", "claude-switch")

DEFAULTS = {"accounts": False, "allow_commands": [], "block_commands": [], "port": 47321}


def load_settings(path=CONFIG_FILE):
    """The settings file over the defaults. A missing file is fine; a broken one must not go unnoticed."""
    try:
        with open(path) as f:
            d = json.load(f)
    except FileNotFoundError:
        d = {}
    except ValueError as e:
        raise SystemExit(f"{path} isn't valid JSON: {e}")
    if not isinstance(d, dict):
        raise SystemExit(f"{path} must hold a JSON object")
    for k in DEFAULTS:
        if k in d and type(d[k]) is not type(DEFAULTS[k]):
            raise SystemExit(f"{path}: \"{k}\" must look like {json.dumps(DEFAULTS[k])}")
    return {**DEFAULTS, **d}


SETTINGS = load_settings()
ACCOUNTS = SETTINGS["accounts"]
PORT = SETTINGS["port"]  # behind `tailscale serve`


def ensure_dirs():
    os.makedirs(HELM_DIR, mode=0o700, exist_ok=True)
    os.makedirs(LOG_DIR, mode=0o700, exist_ok=True)
    os.chmod(HELM_DIR, 0o700)


def local_token() -> str:
    ensure_dirs()
    if not os.path.exists(LOCAL_TOKEN_FILE):
        tok = secrets.token_urlsafe(32)
        fd = os.open(LOCAL_TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(tok)
    return open(LOCAL_TOKEN_FILE).read().strip()
