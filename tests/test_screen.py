"""Dialog parsing on screens copied from Claude Code 2.1.353 (AskUserQuestion, single and multi-select).

Run: .venv/bin/python tests/test_screen.py
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bridge.screen import parse_dialog

RULE = "─" * 120
HINT_MULTI = "  ↑/↓ to navigate · space to toggle · esc to cancel"
HINT_TABS = "  ↑/↓ to navigate · ←/→ to switch · enter to select · esc to cancel"

SINGLE_MULTI = ["❯ earlier prompt", RULE,
    "  Ask · Snacks",
    "  Question 1 of 1: Which snacks do you want? Pick any.",
    "  ❯ 1. [ ] Chips", "           Salty and crunchy",
    "    2. [✔] Nuts", "           Protein-rich",
    "    3. [ ] Fruit", "           Fresh and sweet",
    "    4. [ ] Cookies", "           Baked treat",
    "    5. [ ] Type something else",
    "       Submit",
    HINT_MULTI]
SINGLE_MULTI_ON_SUBMIT = SINGLE_MULTI[:-3] + ["    5. [ ] Type something else", "  ❯    Submit",
    "  ↑/↓ to navigate · enter to confirm · esc to cancel"]
SINGLE_MULTI_ON_SUBMIT[4] = "    1. [ ] Chips"

Q1 = [RULE,
    "  Ask  Color   Pets   Submit",
    "",
    "  Question 1 of 2: Pick a color?",
    "  ❯ 1. Red", "       Warm and bold",
    "    2. Blue", "       Cool and calm",
    "    3. Type something else",
    HINT_TABS]
Q1_BACK = [RULE,
    "  Ask  Color ✔   Pets ✔   Submit",
    "  Question 1 of 2: Pick a color?",
    "  ❯ 1. Red ✔", "       Warm and bold",
    "    2. Blue", "       Cool and calm",
    "    3. Type something else",
    HINT_TABS]
Q2 = [RULE,
    "  Ask  Color ✔   Pets   Submit",
    "  Question 2 of 2: Which pets?",
    "  ❯ 1. [✔] Cat", "           Independent",
    "    2. [ ] Dog", "           Loyal",
    "    3. [✔] Fish", "           Low maintenance",
    "    4. [ ] Type something else",
    "       Next",
    "  ↑/↓ to navigate · ←/→ to switch · space to toggle · esc to cancel"]
REVIEW = [RULE,
    "  Ask  Color ✔   Pets ✔   Submit ",
    "  Color:  Red",
    "  Pets:   Cat, Fish",
    "  ❯ 1. Submit answers",
    "    2. Cancel",
    HINT_TABS]
PERMISSION = [RULE,
    " Bash command",
    "   ls -la",
    " Do you want to proceed?",
    " ❯ 1. Yes",
    "   2. No",
    " Esc to cancel · Tab to amend"]

results = []


def check(name, cond):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


d = parse_dialog(SINGLE_MULTI)
check("single multi: a question", d["kind"] == "question")
check("single multi: 'Ask · Snacks' is not part of the question text", d["head"] == ["Question 1 of 1: Which snacks do you want? Pick any."])
check("single multi: no tabs", d["tabs"] == [])
check("single multi: multi", d["multi"])
check("single multi: 5 options, checks read", [(o["label"], o["check"]) for o in d["options"]] ==
      [("Chips", False), ("Nuts", True), ("Fruit", False), ("Cookies", False), ("Type something else", False)])
check("single multi: 'Submit' row is not part of the last option", d["options"][-1]["more"] == [])
check("single multi: Submit row found, not highlighted", d["end_row"] == {"label": "Submit", "sel": False})
d = parse_dialog(SINGLE_MULTI_ON_SUBMIT)
check("single multi: Submit row highlighted after →", d["end_row"] == {"label": "Submit", "sel": True} and not any(o["sel"] for o in d["options"]))

d = parse_dialog(Q1)
check("q1: a question, page 1 of 2", d["kind"] == "question" and d["q"] == [1, 2])
check("q1: tab line read as tabs", d["tabs"] == [{"label": "Color", "done": False}, {"label": "Pets", "done": False}])
check("q1: head is just the question", d["head"] == ["Question 1 of 2: Pick a color?"])
check("q1: single-select", not d["multi"] and d["end_row"] is None)
d = parse_dialog(Q1_BACK)
check("q1 revisited: ✔ on the chosen answer is not in its label", d["options"][0]["label"] == "Red" and d["options"][0].get("done"))
check("q1 revisited: tabs done", [t["done"] for t in d["tabs"]] == [True, True])

d = parse_dialog(Q2)
check("q2: page 2 of 2, multi", d["q"] == [2, 2] and d["multi"])
check("q2: checks", [o["check"] for o in d["options"]] == [True, False, True, False])
check("q2: 'Next' row", d["end_row"] == {"label": "Next", "sel": False} and d["options"][-1]["more"] == [])

d = parse_dialog(REVIEW)
check("review: recognised as the review page", d["kind"] == "review")
check("review: head shows the answers", d["head"] == ["Color:  Red", "Pets:   Cat, Fish"])
check("review: Submit answers is option 1", d["options"][0]["label"] == "Submit answers")

d = parse_dialog(PERMISSION)
check("permission prompt unchanged", d["kind"] == "permission" and d["tabs"] == [] and d["end_row"] is None)

# Real screens (Claude Code 2.1.355): a 71-line command in a 50-row window (top edge gone) and in a 90-row one.
LONG = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "long_permission.json")))
labels = lambda d: [(o["label"][:16], o["more"]) for o in d["options"]]
WANT = [("Yes", []), ("Yes, and always a", []), ("Yes, and switch t", []), ("No", [])]
WANT = [(a[:16], b) for a, b in WANT]
d = parse_dialog(LONG["50"])
check("cut box: read, as a permission", d and d["kind"] == "permission")
check("cut box: says 35 lines are missing", d and d["cut"] == 35)
check("cut box: '↑ 35 more lines' is not part of an option", d and labels(d) == WANT)
check("cut box: all visible lines kept", d and d["head"][0].startswith("echo line 31 ") and "touch made_by_test" in d["head"])
d = parse_dialog(LONG["90"])
check("long box, edge 75 lines up: read whole", d and d["kind"] == "permission" and d["cut"] == 0 and labels(d) == WANT)
check("long box: starts at its title", d and d["head"][0] == "Bash command" and "echo line 1 of a long harmless test command" in d["head"])
d = parse_dialog([l for l in LONG["50"] if "more lines" not in l])
check("cut box without that row: read, number not known", d and d["cut"] is None and labels(d) == WANT)
check("short box: nothing missing", parse_dialog(PERMISSION)["cut"] == 0)
check("a numbered list in a reply is not a dialog", parse_dialog(["Steps:", "1. Build", "2. Ship", "", "Esc to cancel stops it"]) is None)
check("a numbered list above the message box is not a dialog",
      parse_dialog(["Steps:", "1. Build", "2. Ship", RULE, "❯ ", RULE, "  ⏵⏵ auto mode on"]) is None)

failed = [n for n, ok in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
sys.exit(1 if failed else 0)
