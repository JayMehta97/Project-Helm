"""Is someone at the Mac? Seconds since the last keyboard/mouse input anywhere, and whether the screen is locked."""
import re, subprocess


def _ioreg(*args):
    try:
        return subprocess.run(["/usr/sbin/ioreg", *args], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return ""


def idle_seconds():
    """Seconds since the last input on the Mac, or None if it can't be read."""
    m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', _ioreg("-c", "IOHIDSystem", "-d", "4", "-r", "-k", "HIDIdleTime"))
    return int(m.group(1)) / 1e9 if m else None


def screen_locked():
    return '"CGSSessionScreenIsLocked"=Yes' in _ioreg("-n", "Root", "-d1")


def away_for(seconds):
    """True when the Mac is locked or has had no input for at least `seconds`. Unknown idle counts as away."""
    if screen_locked():
        return True
    idle = idle_seconds()
    return idle is None or idle >= seconds
