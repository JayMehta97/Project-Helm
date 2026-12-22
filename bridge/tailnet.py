"""This Mac on Tailscale: whose it is and what its address is."""
import json, os, shutil, subprocess

APP_CLI = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"


class TailscaleError(Exception):
    pass


def cli():
    """The tailscale command: on PATH, or inside the Mac app when its command-line tool isn't installed."""
    return shutil.which("tailscale") or (APP_CLI if os.path.exists(APP_CLI) else None)


def run(*args, timeout=15):
    exe = cli()
    if not exe:
        raise TailscaleError("Tailscale isn't installed.")
    try:
        return subprocess.run([exe, *args], capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, "TAILSCALE_BE_CLI": "1"})
    except subprocess.TimeoutExpired:
        raise TailscaleError("Tailscale didn't answer.")


def me():
    """(login name of this Mac's owner, this Mac's full Tailscale name)"""
    r = run("status", "--json")
    try:
        d = json.loads(r.stdout)
    except ValueError:
        raise TailscaleError("Tailscale isn't running. Open the Tailscale app and sign in.")
    if d.get("BackendState") != "Running":
        raise TailscaleError(f"Tailscale isn't connected ({d.get('BackendState')}). Open the Tailscale app and connect.")
    s = d["Self"]
    host = (s.get("DNSName") or "").rstrip(".")
    if not host:
        raise TailscaleError("This Mac has no Tailscale name. Turn on MagicDNS in the Tailscale admin console.")
    login = (d.get("User") or {}).get(str(s.get("UserID")), {}).get("LoginName")
    if not login or s.get("Tags"):
        raise TailscaleError("This Mac is a tagged Tailscale device, so Helm can't tell who owns it. Sign in as yourself.")
    return login, host
