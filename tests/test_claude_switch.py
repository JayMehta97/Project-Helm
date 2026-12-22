"""Sandbox tests for claude-switch. Uses fake Keychain items (helm-sandbox-*) and a temp folder.
Never touches the real 'Claude Code-credentials' item or ~/.claude.json.

Run: /usr/bin/python3 tests/test_claude_switch.py
"""
import json, os, shutil, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CS = os.path.join(ROOT, "bin", "claude-switch")
USER = os.environ["USER"]
SB = tempfile.mkdtemp(prefix="cs-sandbox-")
os.makedirs(os.path.join(SB, ".claude"))
ENV = dict(os.environ, HELM_CS_SANDBOX=SB)
LIVE = "helm-sandbox-live"
future = int((time.time() + 20 * 86400) * 1000)
past = int((time.time() - 86400) * 1000)
results = []


def kc_set(service, data):
    hexpw = json.dumps(data).encode().hex()
    subprocess.run(["/usr/bin/security", "-i"], input=f'add-generic-password -U -a "{USER}" -s "{service}" -X {hexpw}\n',
                   text=True, capture_output=True, check=True)


def kc_get(service):
    r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", service, "-a", USER, "-w"],
                       capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def acct(name, uuid, refresh, exp=future):
    return {"claudeAiOauth": {"accessToken": f"AT-{name}", "refreshToken": refresh, "expiresAt": exp,
                              "refreshTokenExpiresAt": exp, "accountUuid": uuid, "organizationUuid": f"org-{name}",
                              "subscriptionType": "max"}}


def cfg_set(email, uuid):
    path = os.path.join(SB, ".claude.json")
    cfg = json.load(open(path)) if os.path.exists(path) else {"theme": "dark", "projects": {"x": 1}}
    cfg["oauthAccount"] = {"emailAddress": email, "accountUuid": uuid, "planDisplayName": "Max"}
    json.dump(cfg, open(path, "w"))


def cfg():
    return json.load(open(os.path.join(SB, ".claude.json")))


def run(*args, extra=None):
    env = dict(ENV, **(extra or {}))
    r = subprocess.run(["/usr/bin/python3", CS, *args], env=env, capture_output=True, text=True, timeout=60)
    return r.returncode, (r.stdout + r.stderr).strip()


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


try:
    MCP = {"mcpOAuth": {"server1": {"accessToken": "MCP-SECRET"}}, "pluginSecrets": {"p": {"k": "v"}}}
    # Account A live, save as A
    kc_set(LIVE, {**acct("A", "uuid-A", "RT-A1"), **MCP}); cfg_set("a@x.com", "uuid-A")
    code, out = run("save", "A"); check("save A", code == 0, out)
    # Account B live (simulates a manual login), save as B
    kc_set(LIVE, {**acct("B", "uuid-B", "RT-B1"), **MCP}); cfg_set("b@x.com", "uuid-B")
    code, out = run("save", "B"); check("save B", code == 0, out)
    code, out = run("save", "B2"); check("same account under 2nd label refused", code == 1 and "already saved as 'B'" in out, out)
    # A becomes live again with a REFRESHED token (as if it rotated while in use)
    kc_set(LIVE, {**acct("A", "uuid-A", "RT-A2"), **MCP}); cfg_set("a@x.com", "uuid-A")

    code, out = run("B"); live = kc_get(LIVE)
    check("switch A->B succeeds", code == 0, out)
    check("live now holds B", live["claudeAiOauth"]["accountUuid"] == "uuid-B")
    check("MCP logins + plugin secrets kept", live.get("mcpOAuth") == MCP["mcpOAuth"] and live.get("pluginSecrets") == MCP["pluginSecrets"])
    check(".claude.json oauthAccount = B", cfg()["oauthAccount"]["emailAddress"] == "b@x.com")
    check(".claude.json other keys kept", cfg().get("theme") == "dark" and cfg().get("projects") == {"x": 1})
    check("A's saved copy got the refreshed token", kc_get("helm-sandbox-account-A")["sections"]["claudeAiOauth"]["refreshToken"] == "RT-A2")
    check(".claude.json mode 600", oct(os.stat(os.path.join(SB, ".claude.json")).st_mode & 0o777) == "0o600")
    check("no locks left behind", not any(os.path.exists(p) for p in [
        os.path.join(SB, ".claude", ".oauth_refresh.lock"), os.path.join(SB, ".claude", ".storage-write.lock"),
        os.path.join(SB, ".claude.lock"), os.path.join(SB, ".claude.json.lock")]))
    check("output never shows tokens", "RT-" not in out and "AT-" not in out and "MCP-SECRET" not in out)

    code, out = run("A"); check("switch B->A succeeds", code == 0 and kc_get(LIVE)["claudeAiOauth"]["accountUuid"] == "uuid-A", out)
    code, out = run("A"); check("switch to active = no-op", code == 0 and "already active" in out, out)

    # Rollback: failure after the Keychain write restores everything
    before_live, before_cfg = kc_get(LIVE), cfg()["oauthAccount"]
    code, out = run("B", extra={"HELM_CS_FAIL_AFTER_KEYCHAIN": "1"})
    check("injected failure reported", code == 1 and "injected failure" in out, out)
    check("rollback restored live login", kc_get(LIVE) == before_live)
    check("rollback kept .claude.json", cfg()["oauthAccount"] == before_cfg)

    # Unknown current login (e.g. /login by hand) -> refuse
    kc_set(LIVE, acct("C", "uuid-C", "RT-C1"))
    code, out = run("B"); check("unknown current login refused", code == 1 and "isn't saved" in out, out)
    check("…and live untouched", kc_get(LIVE)["claudeAiOauth"]["accountUuid"] == "uuid-C")
    kc_set(LIVE, {**acct("A", "uuid-A", "RT-A2"), **MCP})

    # Expired target -> refuse
    stored_b = kc_get("helm-sandbox-account-B")
    kc_set("helm-sandbox-account-B", {**stored_b, "sections": acct("B", "uuid-B", "RT-B1", exp=past)})
    code, out = run("B"); check("expired target refused", code == 1 and "expired" in out, out)
    kc_set("helm-sandbox-account-B", stored_b)

    # Overflow -> refuse
    kc_set(LIVE, {**acct("A", "uuid-A", "RT-A2"), "keychainOverflow": {"slot": "a"}})
    code, out = run("B"); check("overflow storage refused", code == 1 and "overflow" in out, out)
    kc_set(LIVE, {**acct("A", "uuid-A", "RT-A2"), **MCP})

    # Saved key whose short-lived part expired: the switch has it renewed first, and refuses if Anthropic says no.
    stored_b = kc_get("helm-sandbox-account-B")
    stale_b = acct("B", "uuid-B", "RT-B1", exp=past); stale_b["claudeAiOauth"]["refreshTokenExpiresAt"] = future
    kc_set("helm-sandbox-account-B", {**stored_b, "sections": stale_b})
    live_before = kc_get(LIVE)
    code, out = run("B", "--json", extra={"HELM_CS_FAKE_RENEW": "needs_signin"})
    check("dead sign-in: switch refused", code == 1 and "no longer works" in out and '"code": "needs_signin"' in out, out)
    check("dead sign-in: live login untouched", kc_get(LIVE) == live_before)
    code, out = run("list", "--json")
    check("dead sign-in shown in list", any(r["label"] == "B" and r["signin"] == "needs_signin" for r in json.loads(out)), out)
    code, out = run("B", "--json", extra={"HELM_CS_FAKE_RENEW": "unreachable"})
    check("can't reach Anthropic: switch refused", code == 1 and "Couldn't reach" in out and kc_get(LIVE) == live_before, out)
    code, out = run("usage", "--json", extra={"HELM_CS_FAKE_RENEW": "ok"})
    rows = {r["label"]: r for r in json.loads(out)}
    check("usage renews a saved key and saves it", rows["B"]["signin"] == "ok"
          and kc_get("helm-sandbox-account-B")["sections"]["claudeAiOauth"]["refreshToken"] == "RT-B1+", out)
    check("usage never renews the live login", rows["A"]["signin"] == "in_use" and kc_get(LIVE) == live_before, out)
    code, out = run("list", "--json")
    check("working again after renewal", any(r["label"] == "B" and r["signin"] == "ok" for r in json.loads(out)), out)
    kc_set("helm-sandbox-account-B", {**stored_b, "sections": stale_b})
    code, out = run("B", extra={"HELM_CS_FAKE_RENEW": "ok"})
    check("renewed sign-in: switch OK with the new key", code == 0 and kc_get(LIVE)["claudeAiOauth"]["refreshToken"] == "RT-B1+", out)
    log = open(os.path.join(SB, ".helm", "logs", "accounts.log")).read()
    check("accounts.log records refusal, renewal and switch", "switch-refused to=B" in log and "renewed label=B" in log
          and "switch frm=A to=B" in log, log)
    check("accounts.log has no tokens", "RT-" not in log and "AT-" not in log)
    run("A"); kc_set("helm-sandbox-account-B", stored_b)

    # A held lock (fresh) -> waits then gives up; stale lock -> taken over
    lock = os.path.join(SB, ".claude", ".storage-write.lock"); os.mkdir(lock)
    t0 = time.time(); code, out = run("B")
    check("fresh lock: waits, then refuses", code == 1 and "Try again" in out and time.time() - t0 > 10, out)
    old = time.time() - 30; os.utime(lock, (old, old))
    code, out = run("B"); check("stale lock taken over, switch OK", code == 0 and kc_get(LIVE)["claudeAiOauth"]["accountUuid"] == "uuid-B", out)

    code, out = run("list"); check("list shows both", "a@x.com" in out and "b@x.com" in out, out)
    code, out = run("remove", "B"); check("remove", code == 0 and kc_get("helm-sandbox-account-B") is None, out)
finally:
    for s in (LIVE, "helm-sandbox-account-A", "helm-sandbox-account-B"):
        subprocess.run(["/usr/bin/security", "delete-generic-password", "-s", s, "-a", USER], capture_output=True)
    shutil.rmtree(SB, ignore_errors=True)

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
sys.exit(1 if failed else 0)
