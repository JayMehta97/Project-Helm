# Project Helm

See and answer the Claude Code chats running in iTerm2 on your Mac, from your phone.

<p>
<img src="docs/images/chats.png" width="32%" alt="The Chats screen: chats that need you first, then every open chat by iTerm2 window">
<img src="docs/images/question.png" width="32%" alt="A question from Claude with three options to choose from">
<img src="docs/images/permission.png" width="32%" alt="A permission request showing the command, with Yes and No buttons">
</p>

*The chats in these pictures are made up.*

Your Mac does all the work. `claude` runs in iTerm2 exactly as before: no wrapper and no tmux. Helm is a personal project and is not made by Anthropic.

**In a hurry?** Put this folder in your home folder, open Claude Code in it and say **"set up Helm"**. See [Set up](#set-up).

## What it does

| | |
|---|---|
| **Chats** | Every open chat. The ones waiting for you are at the top, and each shows how full its context is. |
| **Questions and permissions** | Answer with a tap. You see the exact command or question first. |
| **Messages** | Reply, run slash commands, send photos and files, or stop Claude. |
| **Notifications** | Hear when a chat needs you, finishes or stops with an error. |
| **New chats** | Start one in any project, or pick up an old one. |
| **Keep awake** | Stop the Mac from going to sleep for a while. |
| **Battery** | See your Mac's battery, with alerts at 10% and 2%. |

<p>
<img src="docs/images/chat.png" width="32%" alt="A chat with Claude's replies, the steps it ran and the message box">
<img src="docs/images/new-chat.png" width="32%" alt="The New chat screen with a list of projects">
<img src="docs/images/keep-awake.png" width="32%" alt="The Keep the Mac awake screen with times to choose from">
</p>

*Left: a chat. The button at the top right switches to the live terminal screen. Middle: pick a project to start a new chat. Right: tap the cup on the Chats screen to keep the Mac awake.*

## What you need

| | |
|---|---|
| **Mac** | with Xcode Command Line Tools (`xcode-select --install`) |
| **[Claude Code](https://code.claude.com/docs/en/setup)** | a recent version, used in the terminal |
| **[iTerm2](https://iterm2.com)** | chats in other terminals or VS Code don't show up |
| **[Tailscale](https://tailscale.com/download)** | on the Mac and the phone, signed in to the same account. It's the private link between the two. |
| **Python 3.10+ or [uv](https://docs.astral.sh/uv/)** | `brew install uv` is the easiest |
| **iPhone** (iOS 16.4 or newer) | Android with Chrome may work, but hasn't been tested |

Tailscale's free plan is for non-commercial use. On a work Mac, check your company's rules first: Helm lets your phone type into your terminal.

## Set up

First, put this folder somewhere it can stay, such as `~/Project-Helm`. Not in Desktop, Documents or Downloads: macOS blocks background programs there.

### With Claude Code (easiest)

1. In a terminal: `cd ~/Project-Helm && claude`
2. Say: **set up Helm**

Claude checks what's missing, shows you what it will change, and asks before changing anything. It then walks you through the clicks only you can do, in iTerm2 and on your phone. Its instructions are in `CLAUDE.md`.

### By hand

**On the Mac**

1. Run `./helm install`. It shows what it will change, then asks.
2. In iTerm2, open **Settings > General > Magic** and turn on **Enable Python API**.
3. In iTerm2's menu bar, pick **Scripts > Manage > Install Python Runtime**.
4. In the menu bar again, pick **Scripts > AutoLaunch > helm_iterm.py**. From then on it starts with iTerm2.
5. Run `./helm check`. It lists anything still missing, and shows your Helm address.

**On the phone**

<img src="docs/images/pair.png" width="30%" align="right" alt="The Pair this phone screen with a box for the code">

6. Install Tailscale, sign in to the same account as on the Mac, and turn it on.
7. Open your Helm address in Safari. Tap **Share > Add to Home Screen**.
8. Open Helm **from the Home Screen**. You'll see the screen on the right. Pairing in Safari itself doesn't carry over.
9. On the Mac, run `./helm pair`. Type the code on the phone within 2 minutes.
10. In Helm, tap the gear, then **Turn on notifications**, then **Send a test notification**.

Chats that were open before the install need a restart (`/exit`, then `claude --continue`) before they send notifications.

<br clear="right">

## Everyday commands

| | |
|---|---|
| `./helm check` | test every part, with a fix for each problem |
| `./helm pair` | pair another phone (`pair list`, `pair revoke ID`) |
| `./helm restart` | after changing the settings |
| `./helm install` | again after moving the folder, or after copying a newer version over it |
| `./helm uninstall` | undo everything (`--purge` also deletes Helm's data) |

## Settings

In `~/.helm/config.json`. Run `./helm restart` after a change.

| Setting | Default | |
|---|---|---|
| `accounts` | `false` | see "Account switching" |
| `allow_commands` | `[]` | allow slash commands Helm blocks by default, e.g. `["schedule"]` |
| `block_commands` | `[]` | block more slash commands |
| `port` | `47321` | local port. To change it: `./helm uninstall`, edit this, `./helm install` |

Helm blocks commands that move a chat to the cloud or out of its tab, such as `/remote-control`, `/background` and `/login`. The list is in `bridge/commands.py`.

New chats can start in any folder you've used Claude Code in. To add one or give it a nicer name, list it in `~/.helm/projects.txt`, one per line: `~/code/shop` or `My shop | ~/code/shop`.

## Privacy and safety

- The bridge listens only on your Mac itself. Your phone reaches it over your own Tailscale network, and only your Tailscale login is let in.
- Each phone must also be paired with a one-time code. Remove one in **Settings > Paired devices**.
- **A paired phone can run anything on your Mac that you can.** Lock your phone, and remove it from Helm if you lose it.
- Helm has no servers and no analytics. Claude Code talks to Anthropic as usual. Notifications go through Apple's or Google's push service, encrypted so only your phone can read them.
- Your Mac's Tailscale name appears in public certificate logs, so pick one you don't mind being seen.

## Account switching

Off by default. If you have several Claude subscriptions of your own, Helm can switch the Mac between them. It does this by changing Claude Code's saved login in your Keychain.

Read Anthropic's terms and decide for yourself before turning it on: they don't clearly say whether this is allowed, and they forbid sharing an account with other people. To turn it on, set `"accounts": true`.

## Good to know

- Helm reads Claude Code's screens, so a Claude Code update can break something. Helm notices most of these and tells you. The **Screen** view keeps working meanwhile.
- The Mac must be awake. Helm keeps it awake while a chat is working, and you can keep it awake longer with the cup button. Closing the lid still puts it to sleep.
- If you started the work on the Mac, Helm notifies you only once you've stepped away from it or locked it.

## If something doesn't work

Run `./helm check` and fix the first line marked `FIX`. Or open Claude Code in this folder and tell it what's wrong.

| What you see | What to do |
|---|---|
| The phone can't open the address | Turn on Tailscale on the phone, with the same account as the Mac. Check that the Mac is awake. |
| "Not connected to the Mac" | The Mac is asleep or offline, or Tailscale is off. |
| No chats in the list | In iTerm2: **Scripts > AutoLaunch > helm_iterm.py**. Only chats inside iTerm2 show up. |
| No notifications | In Helm: gear > **Send a test notification**. If they're off, turn them on there. |
| The pairing code doesn't work | It lasts 2 minutes and works once. Run `./helm pair` again. |

MIT licence, see `LICENSE`.
