"""Reading Claude Code's own input box from the live screen (the only place a laptop draft exists).

The box sits between the last two horizontal rules above the status line:
    ────────────
    ❯ typed text            <- faint text here is a placeholder or suggestion, not typed
      more typed lines
    ────────────
"""
RULE_MIN = 20


def _is_rule(line):
    s = line.strip()
    return len(s) >= RULE_MIN and set(s) <= {"─", "╌", "━"}


def _typed(line, ranges):
    """The line with faint (grey) spans removed."""
    out, pos = [], 0
    for a, b in sorted(ranges or []):
        out.append(line[pos:a])
        pos = max(pos, b)
    out.append(line[pos:])
    return "".join(out)


def prompt_draft(lines, faint=None):
    """Text typed in Claude Code's input box. "" when empty, None when no input box is on screen."""
    faint = faint or [[] for _ in lines]
    rules = [i for i, l in enumerate(lines) if _is_rule(l)]
    for k in range(len(rules) - 1, 0, -1):
        top, bottom = rules[k - 1], rules[k]
        box = list(range(top + 1, bottom))
        if not box or bottom - top > 30:
            continue
        first = _typed(lines[box[0]], faint[box[0]] if box[0] < len(faint) else [])
        if not first.lstrip().startswith("❯"):
            continue
        parts = [first.lstrip()[1:].strip()]
        for i in box[1:]:
            parts.append(_typed(lines[i], faint[i] if i < len(faint) else []).rstrip()[2:] if lines[i].startswith("  ") else _typed(lines[i], faint[i] if i < len(faint) else []).rstrip())
        return "\n".join(parts).strip()
    return None


# ---------------------------------------------------------------------------
# Dialogs (questions, permission prompts, plan approval, pickers).
#
# Claude Code draws them at the bottom of the screen, under a full-width rule, ending in a key-hint line:
#     ──────────────
#      Bash command                       <- head (what is being asked)
#      date > when.txt
#      Do you want to proceed?
#      ❯ 1. Yes                           <- numbered options; a number key picks one
#        2. Yes, and always allow access to …
#           from this project             <- wrapped / description lines belong to the option above
#        3. No
#      Esc to cancel · Tab to amend        <- hint
# ---------------------------------------------------------------------------
import re

HINT = re.compile(r"(Esc to (cancel|exit|go back|close)|Enter to (select|confirm|continue|submit)|↑/↓ to (navigate|select)|ctrl\+g to edit)", re.I)
OPTION = re.compile(r"^\s*(❯)?\s*(\d{1,2})[.)]\s+(?:\[([ ✔✓x×])\]\s+)?(.*?)\s*$")
QUESTION_OF = re.compile(r"Question (\d+) of (\d+)")
TAB = re.compile(r"([☐☒✔✓])\s+(.+?)(?=\s{2,}|\s*→|$)")
BOX_RIGHT = re.compile(r"\s{2,}[┌│└├]")
# A dialog's top edge: a full rule of ─, or ▔ (the usage-limit menu draws its edge with ▔).
SOLID = re.compile(r"^\s*(?:─{20,}|▔{20,})\s*$")
DASHED = re.compile(r"^\s*[╌┄─]{20,}\s*$")
# Claude Code 2.1.35x draws a question's tab line as "Ask · Header" (one question) or
# "Ask  Color ✔   Pets   Submit" (several; ✔ marks an answered one), and ends a multi-select list
# with an unnumbered "Submit" (or "Next") row that the → key highlights.
ASK_LINE = re.compile(r"^Ask(?:\s+·\s+(.+)|((?:\s{2,}\S.*?)+))\s*$")
# A dialog taller than the window loses its top edge, and Claude Code says how much is missing under the options.
CUT_ROW = re.compile(r"^\s*↑\s*(\d+) more lines?\s*$")
END_ROW = re.compile(r"^\s*(❯)?\s+(Submit|Next)\s*$")


def _clean(lines):
    return [(l or "").replace("\x00", " ").rstrip() for l in lines]


def parse_dialog(lines):
    """The dialog at the bottom of a Claude Code screen, or None when the screen shows no dialog."""
    lines = _clean(lines)
    filled = [i for i, l in enumerate(lines) if l.strip()]
    if not filled:
        return None
    hint_i = next((i for i in reversed(filled[-3:]) if HINT.search(lines[i])), None)
    hint = lines[hint_i].strip() if hint_i is not None else ""
    if hint_i is None:
        # Some pages (e.g. "Review your answers") draw no hint line: then the options must end the screen.
        last_opt = next((i for i in reversed(filled[-4:]) if OPTION.match(lines[i])), None)
        if last_opt is None:
            return None
        hint_i = filled[-1] + 1
        lines = lines + [""]

    # Options: the last run 1..N above the hint (numbered lines higher up, e.g. inside a plan, are body text).
    found = {}
    for i in range(hint_i - 1, max(-1, hint_i - 80), -1):
        m = OPTION.match(lines[i])
        if m:
            n = int(m.group(2))
            if n not in found:
                found[n] = i
            if n == 1:
                break
    opt_rows, n = [], 1
    while n in found and (not opt_rows or found[n] > opt_rows[-1]):
        opt_rows.append(found[n])
        n += 1
    first = opt_rows[0] if opt_rows else hint_i

    # With a hint line the dialog is certain, so its top edge may be any distance up (a long command).
    # cut: lines missing above the screen (0: none, None: some, number not known).
    cut_row = next((i for i in range(first, hint_i) if CUT_ROW.match(lines[i])), None)
    cut = 0
    if cut_row is not None:
        cut, top = int(CUT_ROW.match(lines[cut_row]).group(1)), -1
        lines[cut_row] = ""
    else:
        far = -1 if hint else max(-1, first - 60)
        top = next((i for i in range(first - 1, far, -1) if SOLID.match(lines[i])), None)
        if top is None:
            # No edge and no such row: a dialog only if it has a hint and options with exactly one highlighted.
            if not hint or len(opt_rows) < 2 or sum(bool(OPTION.match(lines[r]).group(1)) for r in opt_rows) != 1:
                return None
            cut, top = None, -1

    # Questions with previews draw a box to the right of the options: cut it off.
    preview = any(BOX_RIGHT.search(lines[r]) for r in opt_rows)
    options, end_row = [], None
    for k, row in enumerate(opt_rows):
        m = OPTION.match(BOX_RIGHT.split(lines[row])[0])
        end = opt_rows[k + 1] if k + 1 < len(opt_rows) else hint_i
        more = []
        for j in range(row + 1, end):
            er = END_ROW.match(lines[j]) if k == len(opt_rows) - 1 else None
            if er:
                end_row = {"label": er.group(2), "sel": bool(er.group(1))}
                continue
            if lines[j].strip() and not DASHED.match(lines[j]):
                more.append(BOX_RIGHT.split(lines[j])[0].strip())
        more = [x for x in more if x and not x[0] in "┌│└├" and not x.startswith("Notes:")]
        box, label = m.group(3), m.group(4)
        done = label.endswith(" ✔")   # the answer already chosen on a question you went back to
        options.append({"n": int(m.group(2)), "label": label[:-2].rstrip() if done else label, "more": more,
                        "sel": bool(m.group(1)), "check": None if box is None else box.strip() != "",
                        **({"done": True} if done else {})})

    head, tabs, q = [], [], None
    for j in range(top + 1, first):
        l = lines[j]
        if not l.strip():
            if head and head[-1] != "":
                head.append("")
            continue
        if DASHED.match(l):
            continue
        ask = ASK_LINE.match(l.strip()) if not head else None
        if ask:
            if ask.group(2):
                parts = [x.strip() for x in re.split(r"\s{2,}", ask.group(2).strip())]
                tabs = [{"label": x[:-1].strip() if x.endswith("✔") else x, "done": x.endswith("✔")}
                        for x in parts if x and x != "Submit"]
            continue
        if not head and ("☐" in l or "☒" in l or "Submit" in l and "✔" in l):
            tabs = [{"label": t.group(2).strip(), "done": t.group(1) != "☐"} for t in TAB.finditer(l.strip(" ←→"))]
            continue
        mq = QUESTION_OF.search(l)
        if mq:
            q = [int(mq.group(1)), int(mq.group(2))]   # recorded, but the text is kept: nothing on screen is hidden
        head.append(l.strip().strip("│").strip())
    while head and head[-1] == "":
        head.pop()

    text = " ".join(head).lower()
    opts = " ".join(o["label"] for o in options).lower()
    if q or tabs:
        kind = "review" if "review your answers" in text or any(o["label"].lower() == "submit answers" for o in options) else "question"
    elif "ready to code" in text or "would you like to proceed" in text or "plan" in text and options and "auto" in options[0]["label"].lower():
        kind = "plan"
    elif re.search(r"limit to reset|usage credits|extra usage", opts):
        kind = "dialog"   # the usage-limit menu ("What do you want to do?") is not a permission prompt
    elif "do you want to" in text or re.search(r"\bpermission\b", text):
        kind = "permission"
    else:
        kind = "dialog"
    if not options:
        return None
    return {"kind": kind, "head": head, "options": options, "tabs": tabs, "q": q,
            "multi": any(o["check"] is not None for o in options), "hint": hint, "end_row": end_row, "cut": cut,
            "preview": preview or "add notes" in hint.lower()}


# ---------------------------------------------------------------------------
# Mode line (Claude Code's own UI under the input box, never the status line):
#   ⏸ manual mode on · ⏵⏵ accept edits on · ⏸ plan mode on · ⏵⏵ auto mode on
# ---------------------------------------------------------------------------
MODE_LINE = re.compile(r"(?:⏸|⏵⏵|⏵)\s+(manual|accept edits|plan|auto|bypass permissions)(?: mode)? on")
MODE_IDS = {"manual": "default", "accept edits": "acceptEdits", "plan": "plan", "auto": "auto",
            "bypass permissions": "bypassPermissions"}


def screen_mode(lines):
    for l in reversed(_clean(lines)[-4:]):
        m = MODE_LINE.search(l)
        if m:
            return MODE_IDS[m.group(1)]
    return None


def prompt_suggestion(lines, faint=None):
    """Claude Code's grey suggestion in an empty input box (not the 'Try "…"' placeholder)."""
    lines = _clean(lines)
    faint = faint or [[] for _ in lines]
    rules = [i for i, l in enumerate(lines) if _is_rule(l)]
    for k in range(len(rules) - 1, 0, -1):
        top, bottom = rules[k - 1], rules[k]
        if bottom - top != 2:
            continue
        i = top + 1
        line = lines[i]
        if not line.lstrip().startswith("❯"):
            continue
        if _typed(line, faint[i] if i < len(faint) else []).lstrip()[1:].strip():
            return None   # something is typed
        grey = "".join(line[a:b] for a, b in sorted(faint[i] if i < len(faint) else [])).strip()
        if not grey or grey.startswith('Try "'):
            return None
        return grey
    return None
