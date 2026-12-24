# rex-claude-accounts

Use several Claude Code accounts in [Rex](https://www.superlogical.com/rex), on this computer and on your cloud machines.

- **See every account's limits** as bars, next to your sessions, in a pane on the right.
- **See what needs you**: sessions are grouped by needs you, working, ready and earlier.
- **Cloud sessions in the same list**: with `cloud` set up, sessions on your other machines show next to the local ones. Install both tools in `~/.local/bin` there too.
- **Swap the subscription**: pick a session, then an account. The one with the most room is on top, and you can sign in to a new one right there. You always choose; it never switches by itself.
- **Continue a session with another account.** Pick the session, pick the account, press Enter.
- **Choose where Claude runs**: this computer or a cloud machine, each with its own accounts.
- **Bind an account to a folder**, so work projects always open with the work account.

You choose the account every time. Nothing switches by itself, and no login is copied between machines.

## Install

```sh
git clone https://github.com/tonychang04/rex-claude-accounts
cd rex-claude-accounts
mkdir -p ~/.local/bin ~/.config/rex
cp claude-as claude-panel ~/.local/bin/
cp claude_accounts.lua ~/.config/rex/
```

Add this line to `~/.config/rex/init.lua`, then run `rex config reload`:

```lua
require("claude_accounts").setup{}
```

You need Claude Code, Rex and Python 3.

```
ACCOUNTS
normal login         5h ━━━━━━━━━  38%  2h    week ━━━━━━━━━  61%  4d
work                 5h ━━━━━━━━━   0%        week ━━━━━━━━━  12%  6d

NEEDS YOU  1
? Fix the login redirect                          web-app   2m

WORKING  2
⠹ Add retry to the uploader                       api       1m
⠹ Update the pricing page                         web-app   4m

↵ continue    / search    r refresh    q close
```

## Keys

| Key | What it does |
|---|---|
| Cmd+Shift+U | Accounts with their limits, and your sessions |
| Cmd+Shift+A | Choose the place, the account, and new or continue |
| Cmd+Shift+Return | Claude with the account bound to this folder |

To change one, pass `panel_key`, `key` or `here_key` to `setup`.

## Add an account

Press Cmd+Shift+A and choose **Add an account**, or run:

```sh
claude-as work auth login
```

Each account gets its own folder in `~/.claude-accounts`. Settings, skills and past conversations stay shared with `~/.claude`, so any account can continue any conversation.

## Show the limits

Claude Code passes the limits to your status line. Let `claude-panel` save them: in the script your `statusLine` setting runs, add the second line.

```sh
in=$(cat)
printf '%s' "$in" | ~/.local/bin/claude-panel --record
```

An account shows its limits after its first answer. The panel says how old each reading is.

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

## Good to know

- A session that's still open keeps running. The other account gets a copy, so two programs never write the same conversation.
- If `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY` is set, `claude-as` ignores it, because it would win over the account you picked.

## License

MIT
