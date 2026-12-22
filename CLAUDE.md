# Project Helm

A phone app and a Mac bridge for the Claude Code chats running in iTerm2. `README.md` explains it to users, with pictures of each phone screen in `docs/images/`.

## When the user asks to set up Helm

The user may not be technical. Do everything you can yourself. Give them one manual step at a time, in plain words, say what they should see, and wait for them to say it's done. Then verify it with `./helm check`, which is safe to run at any time. Exit code 1 from `check` only means something is left to do.

Before you start, tell them in two or three sentences what will happen: about 10 minutes if the programs are already installed, a few clicks in iTerm2, then the phone. Also say that **a paired phone can run anything on this Mac that they can**, and that on a work Mac they should check their company's rules.

### 1. Look first (changes nothing)

Run `./helm install --dry-run`.

| It says | Do this |
|---|---|
| Claude Code is needed | They are using it, so its folder isn't in this shell's PATH. Find it (`which -a claude`, `~/.local/bin`) and fix the PATH. |
| iTerm2 is needed | `brew install --cask iterm2`, or https://iterm2.com. Ask first. |
| Python or uv is needed | `brew install uv`, or https://docs.astral.sh/uv/. Ask first. |
| Tailscale is needed or not connected | `brew install --cask tailscale-app`, or https://tailscale.com/download. Ask first. The user opens it, signs in and allows its VPN prompt. |
| macOS stops background programs from reading this folder | Offer to move the folder to `~/Project-Helm`. This chat's folder disappears with it, so the user must then start `claude` in the new place and say "set up Helm" again. |
| Helm is already set up from another folder | Stop, and ask which one they want to keep. |
| Tailscale already serves something else | Show `tailscale serve status`, explain, and let the user decide. |

If this chat isn't running in iTerm2 (`echo $TERM_PROGRAM` isn't `iTerm.app`), setup still works, but tell the user that only chats inside iTerm2 show up in Helm.

### 2. Ask, then install

Show the user what the dry run said it will change. In short: it adds hooks to `~/.claude/settings.json` (with a backup), a login item, an iTerm2 script, and an address only their own Tailscale devices can open. Only after a clear yes, run `./helm install --yes`. It can take a minute or two.

If Tailscale answers with a link to allow HTTPS, the user opens the link and allows it. Then run `./helm install --yes` again; that is safe to repeat.

### 3. iTerm2 (the user clicks)

One at a time:

1. **iTerm2 > Settings > General > Magic**: turn on **Enable Python API**, and allow it if iTerm2 asks.
2. Menu bar: **Scripts > Manage > Install Python Runtime**. If it isn't in the menu, it may already be installed: `./helm check` knows.
3. Menu bar: **Scripts > AutoLaunch > helm_iterm.py**. Nothing visible happens. It starts by itself from then on.

### 4. Check the Mac side

Run `./helm check`. Everything except "Phones paired" and "Notifications are on" should say `ok`. Otherwise fix the first `FIX` line, and check again: it often fixes the others.

### 5. The phone (the user)

1. Install **Tailscale** from the App Store, sign in to **the same account** as on the Mac, and turn it on.
2. Open the `https://…` address from `./helm check` in **Safari**. They should see "Pair this phone" (`docs/images/pair.png`). The first load can take up to a minute.
3. **Don't pair yet.** Tap Share > **Add to Home Screen**, then open Helm from the Home Screen. Pairing in the Safari tab doesn't carry over.

### 6. Pair

When the pairing screen is open in the Home Screen app, run `./helm pair` and give the user the code. It lasts 2 minutes and works once. If it runs out, make a new one. They should then see their chats (`docs/images/chats.png`).

### 7. Notifications (the user)

In Helm: gear > **Turn on notifications** > Allow > **Send a test notification**. Ask whether it arrived.

### 8. Finish

Run `./helm check` again. It should end with "Everything works." Then tell the user:

- Chats opened before the install need `/exit` and `claude --continue` before they send notifications. This chat is one of them.
- The Mac must be awake. The cup button on the Chats screen keeps it awake; closing the lid still puts it to sleep.
- To remove everything: `./helm uninstall`.

### Rules for setup

- Don't edit `~/.claude/settings.json`, the login item or the AutoLaunch folder by hand. `./helm install` does it safely.
- Never quit or restart iTerm2 for the user: this chat probably runs in it, and quitting closes every tab.
- Don't run `tailscale serve reset` or change an existing Tailscale share without asking.
- Leave account switching off. If asked about it, point to that section of the README and let the user decide.
- Never print the contents of `~/.helm/local.token`, `vapid.json` or `devices.json`.
- Don't say a step worked until `./helm check` or the user confirms it.

## If something doesn't work

`./helm check` comes first, then the table in the README's section of the same name. Logs are in `~/.helm/logs/`: `bridge.out` (won't start), `bridge.log` (running), `iterm-helper.log` (iTerm2 side).

## How it fits together

- `bridge/`: the background program (FastAPI, started by launchd as `com.helm.bridge`). `registry.py` lists the chats, `hub.py` talks to the phone, `screen.py` reads Claude Code's dialogs off the screen.
- `iterm/helm_iterm.py`: runs inside iTerm2, reads screens and types. Connects to the bridge over `~/.helm/bridge.sock`.
- `bin/helm-hook`, `bin/helm-statusline-tap`: called by Claude Code. They must never slow it down or fail it.
- `web/app/`: the phone app, plain JavaScript with no build step. Raise the `SHELL` version in `sw.js` when its files change.
- `docs/make-screenshots.py`: remakes the README's pictures from made-up chats. Never use real chats in them.
- `bridge/keepawake.py`: the cup button. Runs `caffeinate` with an end time.
- `helm`: setup. Must run on macOS's own Python 3.9 with no packages.

Rules for changes:
- The phone app may restyle or fold what Claude Code shows, but must never leave any of it out.
- No analytics and no outside servers, fonts or scripts.
- Prefer reacting to hooks and file changes over timers.

Tests (none of them touch real settings or logins):

```
.venv/bin/python tests/test_screen.py
.venv/bin/python tests/test_keepawake.py
.venv/bin/python tests/test_push.py
.venv/bin/python tests/test_notify.py
.venv/bin/python tests/test_reconnect.py
/usr/bin/python3 tests/test_setup.py
/usr/bin/python3 tests/test_claude_switch.py
```

`tests/e2e_local.py` checks a running Helm without typing anything.
