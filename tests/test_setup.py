"""Tests for ./helm (settings merge and undo) and the bridge's own settings, in a throwaway home folder.
Never touches your real settings, launchd or Tailscale.

Run: /usr/bin/python3 tests/test_setup.py
"""
import importlib.machinery, importlib.util, json, os, shutil, sys, tempfile

REAL_HOME = os.environ.get("HOME")
TMP = os.path.realpath(tempfile.mkdtemp(prefix="helm-setup-test-"))
os.environ["HOME"] = TMP
sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
loader = importlib.machinery.SourceFileLoader("helmcli", os.path.join(ROOT, "helm"))
helm = importlib.util.module_from_spec(importlib.util.spec_from_loader("helmcli", loader))
loader.exec_module(helm)
sys.path.insert(0, ROOT)
from bridge import config, projects

results = []


def check(name, ok):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name)


mine = {"model": "x", "hooks": {"Stop": [{"matcher": "", "hooks": [{"type": "command", "command": "say done"}]}], "SubagentStop": []},
        "statusLine": {"type": "command", "command": "bash ~/line.sh", "padding": 0}}
before = json.dumps(mine)
new, old = helm.with_helm(mine)
check("input is not modified", json.dumps(mine) == before)
check("a hook on every event", all(any(h["command"] == helm.HOOK and h["async"] for g in new["hooks"][e] for h in g["hooks"]) for e in helm.EVENTS))
check("own hook kept", new["hooks"]["Stop"][0]["hooks"][0]["command"] == "say done")
check("status line wrapped, options kept", new["statusLine"] == {"type": "command", "command": helm.TAP, "padding": 0} and old == mine["statusLine"])
check("second install changes nothing", helm.with_helm(new)[0] == new)
check("uninstall gives the same settings back", helm.without_helm(new, {"command": old["command"]}) == mine)
empty, none = helm.with_helm({})
check("from empty settings and back", none is None and helm.without_helm(empty, {"command": None}) == {})
moved = json.loads(json.dumps(new).replace(ROOT, "/gone/helm"))
check("a moved folder is repaired", helm.with_helm(moved)[0] == new)
check("a missing old folder doesn't block install", helm.other_install(moved) is None)
os.makedirs(os.path.join(TMP, "other", "bin"))
there = json.loads(json.dumps(new).replace(ROOT, os.path.join(TMP, "other")))
check("another Helm on this Mac blocks install", helm.other_install(there) == os.path.join(TMP, "other"))

real = os.path.join(TMP, "dotfiles.json")
os.makedirs(os.path.join(TMP, ".claude"))
open(real, "w").write("{}")
os.symlink(real, helm.SETTINGS)
helm.write_json(helm.SETTINGS, {"a": 1})
check("a linked settings file stays linked", os.path.islink(helm.SETTINGS) and json.load(open(real)) == {"a": 1})

p = os.path.join(TMP, "config.json")
check("defaults without a config file", config.load_settings(p) == config.DEFAULTS and config.DEFAULTS["accounts"] is False)
check("setup and bridge share the same defaults", helm.DEFAULT_CONFIG == config.DEFAULTS)
open(p, "w").write('{"accounts": "yes"}')
try:
    config.load_settings(p); check("a wrong setting is refused", False)
except SystemExit:
    check("a wrong setting is refused", True)

a, b = os.path.join(TMP, "work", "alpha"), os.path.join(TMP, "beta")
os.makedirs(a); os.makedirs(b)
projects._temporary = lambda path: False     # this test's own home is a temporary folder
json.dump({"projects": {a: {}, b: {}, TMP: {}, os.path.join(TMP, "deleted"): {}}}, open(projects.CLAUDE_JSON, "w"))
check("projects come from Claude Code's folders", [x["path"] for x in projects.load()] == [a, b])
os.makedirs(os.path.dirname(projects.LIST), exist_ok=True)
open(projects.LIST, "w").write("# mine\nMy Beta | ~/beta\n")
check("projects.txt can rename one", [x["name"] for x in projects.load()] == ["alpha", "My Beta"])

shutil.rmtree(TMP)
print("\n%d/%d passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
