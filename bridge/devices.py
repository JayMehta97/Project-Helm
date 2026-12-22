"""Phone pairing and device tokens.

Pairing: `python -m bridge.pair` (on the Mac) creates a one-time code valid for 2 minutes and shows a QR.
The phone exchanges the code for a device token. Only SHA-256 hashes of tokens/codes are stored.
"""
import hashlib, hmac, json, os, secrets, time

from bridge import config

DEVICES = os.path.join(config.HELM_DIR, "devices.json")
PAIRING = os.path.join(config.HELM_DIR, "pairing.json")
PAIR_TTL = 120
UNUSED_EXPIRY_DAYS = 60


def _h(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def _load(path, default):
    try:
        return json.load(open(path))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _save(path, data):
    config.ensure_dirs()
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O/1/I/L
MAX_TRIES = 5


def _norm(code: str) -> str:
    return "".join(ch for ch in (code or "").upper() if ch in ALPHABET)


def new_pairing_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(8))
    _save(PAIRING, {"hash": _h(raw), "expires": time.time() + PAIR_TTL, "tries": 0})
    return raw[:4] + "-" + raw[4:]


def redeem(code: str, name: str) -> str | None:
    p = _load(PAIRING, {})
    if not p or time.time() > p.get("expires", 0):
        return None
    if not hmac.compare_digest(p.get("hash", ""), _h(_norm(code))):
        p["tries"] = p.get("tries", 0) + 1
        if p["tries"] >= MAX_TRIES:
            os.unlink(PAIRING)  # too many wrong guesses: code is dead
        else:
            _save(PAIRING, p)
        return None
    os.unlink(PAIRING)  # single use
    token = secrets.token_urlsafe(32)
    devs = _load(DEVICES, [])
    devs.append({"id": secrets.token_hex(4), "name": (name or "phone")[:40], "hash": _h(token),
                 "created": int(time.time()), "lastUsed": int(time.time())})
    _save(DEVICES, devs)
    return token


def check(token: str):
    if not token:
        return None
    th = _h(token)
    devs = _load(DEVICES, [])
    now = time.time()
    for d in devs:
        if hmac.compare_digest(d["hash"], th):
            if now - d.get("lastUsed", d["created"]) > UNUSED_EXPIRY_DAYS * 86400:
                return None
            if now - d.get("lastUsed", 0) > 3600:  # don't rewrite the file on every request
                d["lastUsed"] = int(now)
                _save(DEVICES, devs)
            return d
    return None


def list_devices():
    return [{k: d[k] for k in ("id", "name", "created", "lastUsed")} for d in _load(DEVICES, [])]


def revoke(dev_id: str) -> bool:
    devs = _load(DEVICES, [])
    keep = [d for d in devs if d["id"] != dev_id]
    _save(DEVICES, keep)
    return len(keep) != len(devs)
