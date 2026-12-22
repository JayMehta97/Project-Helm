"""Web Push (VAPID) for Helm. Keys live in ~/.helm/vapid.json (mode 600); subscriptions in ~/.helm/push-subs.json."""
import base64, json, logging, os, time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import WebPushException, webpush

log = logging.getLogger("helm.push")
HELM_DIR = os.path.expanduser("~/.helm")
KEYS = os.path.join(HELM_DIR, "vapid.json")
SUBS = os.path.join(HELM_DIR, "push-subs.json")
# VAPID "sub" claim must be a mailto:/https: URI. Deliberately generic: never put a real email here.
VAPID_SUB = "mailto:helm@example.com"


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _write_private(path, data):
    os.makedirs(HELM_DIR, mode=0o700, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def keys():
    if os.path.exists(KEYS):
        return json.load(open(KEYS))
    priv = ec.generate_private_key(ec.SECP256R1())
    pem = priv.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()
    pub = priv.public_key().public_bytes(serialization.Encoding.X962,
                                         serialization.PublicFormat.UncompressedPoint)
    data = {"private_pem": pem, "public_b64u": _b64u(pub)}
    _write_private(KEYS, data)
    return data


def subscriptions():
    return json.load(open(SUBS)) if os.path.exists(SUBS) else []


def add_subscription(sub: dict, device: str):
    """One subscription per paired device (its id). Apple goes on accepting messages for one the phone has dropped,
    so an old one must not stay beside the new one. "iphone" marks those saved before they were tied to a device."""
    subs = [s for s in subscriptions() if s["sub"]["endpoint"] != sub["endpoint"] and s["device"] not in (device, "iphone")]
    subs.append({"sub": sub, "device": device, "added": int(time.time())})
    _write_private(SUBS, subs)


def has_device(device: str) -> bool:
    return any(s["device"] == device for s in subscriptions())


def remove_device(device: str):
    _write_private(SUBS, [s for s in subscriptions() if s["device"] != device])


def send(title: str, body: str, url: str = "/", tag: str = None) -> dict:
    """Send to every subscription. Removes dead ones (404/410). Returns counts.
    Every notification goes through here, so the "SENT" log lines are the full list of what the phone was sent."""
    k = keys()
    payload = json.dumps({"title": title, "body": body[:300], "url": url, "tag": tag})
    ok, dead, errors = 0, set(), []
    for s in subscriptions():
        try:
            webpush(subscription_info=s["sub"], data=payload, vapid_private_key=_pem_to_vapid(k["private_pem"]),
                    vapid_claims={"sub": VAPID_SUB}, ttl=3600, timeout=10)
            ok += 1
        except WebPushException as e:
            code = getattr(e.response, "status_code", None)
            if code in (404, 410):
                dead.add(s["sub"]["endpoint"])
            else:
                errors.append(f"{code}: {str(e)[:120]}")
    if dead:   # read again: a phone may have signed up while this was sending
        _write_private(SUBS, [s for s in subscriptions() if s["sub"]["endpoint"] not in dead])
    log.info("SENT [%s] %r -> %s ok, %s removed, errors %s", tag or "-", title[:110], ok, len(dead), errors)
    return {"sent": ok, "removed": len(dead), "errors": errors}


def _pem_to_vapid(pem: str):
    from py_vapid import Vapid
    return Vapid.from_pem(pem.encode())
