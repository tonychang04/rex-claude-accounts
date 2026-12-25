# rex-claude-accounts

Use several Claude Code accounts in [Rex](https://www.superlogical.com/rex), on this computer and on your cloud machines.

- **Every subscription is a card**: its plan, how much is left, when it resets, and whether it lasts until then. Each has its own color, and your sessions carry the color of the one they run on.
- **Switch all cloud machines with one key**: press `c`, pick a subscription, press Enter. Agents go on with their conversations.
- **Move one session with one key**: mark it and press the number of the card. On this computer that opens a copy there, and the panel asks first.
- **See what needs you**: sessions that wait for an answer stand on top, then each machine with what's working and what's ready.
- **Works at any width**, down to a phone.
- **See remote agents in your tabs**: an agent inside tmux on another machine shows as working, needing you or done, like a local one.
- **Bind an account to a folder**, so work projects always open with the work account.

You choose the account every time. Nothing switches by itself, and no login is copied between machines.

## Install

```sh
git clone https://github.com/tonychang04/rex-claude-accounts
cd rex-claude-accounts
mkdir -p ~/.local/bin ~/.config/rex
cp claude-as claude-panel cloud-login agent-tab ~/.local/bin/
cp claude_accounts.lua ~/.config/rex/
```

Add this line to `~/.config/rex/init.lua`, then run `rex config reload`:

```lua
require("claude_accounts").setup{}
```

You need Claude Code, Rex and Python 3.

![Four subscriptions as cards, below them the sessions that run on each](panel.png)

## Keys

In Rex:

| Key | What it does |
|---|---|
| Cmd+Shift+U | Your subscriptions with their limits, and your sessions |
| Cmd+Shift+A | Choose the place, the account, and new or continue |
| Cmd+Shift+Return | Claude with the account bound to this folder |

In the panel:

| Key | What it does |
|---|---|
| 1-9 | Open a copy of the marked session on that subscription, or continue an earlier one there. A session on a cloud machine changes together with its machine. The panel asks first |
| Enter | The same, with a list to choose from |
| c | Switch all cloud machines to another subscription |
| a | All accounts of this computer: start a new session, or name the normal login with `n` |
| / | Search sessions |
| e | Show or hide earlier conversations |
| r | Read the limits and sessions again |
| q | Close the panel |

A click or tap works too.

To change one, pass `panel_key`, `key` or `here_key` to `setup`.

## Add an account

Press Cmd+Shift+A and choose **Add an account**, or run:

```sh
claude-as work auth login
```

Each account gets its own folder in `~/.claude-accounts`. Settings, skills and past conversations stay shared with `~/.claude`, so any account can continue any conversation.

## Show the limits

The panel asks Claude Code itself: it runs `claude -p "/usage"` for each account of this computer. That takes some seconds, uses no tokens and starts no conversation. It happens while the panel is open and a number is older than 30 minutes, or when you press `r`. The Claude Code docs don't describe `/usage` in print mode, so an update may change it. If the answer can't be read, the card says so and keeps the last number with its age. Where Claude Code gives no number for the 5 hours, the card says "not reported".

For numbers from every answer, and for cloud machines, let `claude-panel` also save what Claude Code passes to your status line. In the script your `statusLine` setting runs, add the second line:

```sh
in=$(cat)
printf '%s' "$in" | ~/.local/bin/claude-panel --record
```

The panel says how old a reading is when it's more than an hour old. Two names for the same subscription make one card.

The forecast uses the pace of the last day, or of the last 90 minutes for the 5 hours. It only knows what was recorded on that machine: use elsewhere counts from the next answer on.

## Cloud machines

Tell the picker how to list your machines and how to reach one. Copy `claude-as` to `~/.local/bin` on each machine. This example uses two hosts from your SSH config:

```lua
require("claude_accounts").setup{
  cloud = {
    list = { "/bin/sh", "-c", "printf 'box-1\\nbox-2\\n'" },
    ssh = function(name, tty) return { "ssh", tty and "-t" or "-T", name } end,
  },
}
```

## One login for all cloud machines

For [InstaBox](https://instabox.sh) machines with Python 3 and tmux. Each subscription is saved once, as an InstaBox Secret. The machines only get a placeholder, and InstaBox puts in the real token on the way to Anthropic.

1. Copy `claude-panel`, `cloud-login` and `agent-tab` to `~/.local/bin` on each machine.
2. Add `secrets = { "instabox" }` to `cloud` in the setup above. Add `org = "NAME"` if it isn't your default organization.
3. Open the panel and press `c`. Give the subscription a name, sign in in the browser, and paste the token once.

To change all machines, press `c`, pick a subscription and press Enter. To change only one, mark a session on it, press Enter, pick a subscription and press Enter. `A` there changes all. The panel shows how far the agents are:

- An agent that's ready closes with `/exit` and starts again with the same conversation, folder and options.
- A working agent does that after its turn. One that asks you something waits for your answer.
- An agent with unsent text in its input line waits until you send or delete it.
- No agent is ever killed. One that the tool can't restart, for example outside tmux, says so.

New sessions on the machines use the chosen login too: `cloud-login` writes the placeholder to `env` in `~/.claude/settings.json`. The limits come from the machines' status line, so set up `--record` there as well.

The panel never sees the token. You paste it into the `instabox secrets set` prompt, and the screen is cleared afterwards. A token is valid for one year. A Secret named `CLAUDE_CODE_OAUTH_TOKEN` that you saved earlier shows as `shared`.

A machine in another InstaBox organization keeps its login, and the panel says so.

## Agents in your tabs

Claude Code tells the terminal its state, but not inside tmux. On a machine where agents run in tmux, turn it on once:

```sh
~/.local/bin/agent-tab install
```

This adds hooks to `~/.claude/settings.json`; `agent-tab uninstall` removes them. It needs tmux 3.3 or newer; from 3.4 on, a pane you aren't looking at reports too. A tab has one state, so with several agents in one tmux session it shows the last one that changed.

## Good to know

- A session that's still open keeps running. The other account gets a copy, so two programs never write the same conversation. Close the first one, or both may work on the same thing.
- A session has the name of its Rex tab. The panel asks Rex for that; without a tab it shows the name Claude Code gives it.
- The panel never shows or saves your email address or a login. From Claude Code's account file it takes only the plan and a fingerprint of the account IDs, to tell whether two names mean the same subscription.
- If `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY` is set, `claude-as` ignores it, because it would win over the account you picked.

## Tests

```sh
python3 -m unittest
```

## License

MIT
