-- claude_accounts.lua: choose where Claude runs and with which account; it opens in a pane on the right.
--   Cmd+Shift+A        choose the place, the account, and new or continue
--   Cmd+Shift+U        all subscriptions with their limits, and your sessions: continue one with another account
--   Cmd+Shift+Return   open Claude here with the account bound to this folder
-- Logins stay in ~/.claude-accounts on each machine. Nothing is copied between machines, and it never switches by itself.
local M = {}

-- Defaults; change them with require("claude_accounts").setup{ ... } in init.lua.
M.bin = os.getenv("HOME") .. "/.local/bin/claude-as"
M.remote_bin = "$HOME/.local/bin/claude-as"
M.panel_bin = os.getenv("HOME") .. "/.local/bin/claude-panel"
M.key, M.here_key, M.panel_key = "cmd+shift+a", "cmd+shift+enter", "cmd+shift+u"
-- Cloud places. list: a command that prints one name per line. ssh(name, tty): the command that reaches it; the
-- remote command line is added as the last argument.
-- secrets = { "instabox" } turns on the cloud login: one Claude subscription for all these machines, kept as an InstaBox
-- Secret; org = "NAME" when it isn't your default organization.
M.cloud = nil

local function quote(s) return "'" .. tostring(s):gsub("'", "'\\''") .. "'" end

local function local_dir(ctx)
  local r = rex.call("com.superlogical.terminal.pwd", { session_id = ctx.session_id, block_id = ctx.block_id, args = {} })
  local dir = r and (r.pwd or (r.result and r.result.pwd))
  if not dir or dir == "" then return os.getenv("HOME") end
  if dir:match("^file://") then
    dir = dir:gsub("^file://[^/]*", ""):gsub("%%(%x%x)", function(h) return string.char(tonumber(h, 16)) end)
  end
  return dir
end

local function open_right(ctx, command, label, cwd)
  local r, err = rex.call("session.new_split", {
    session_id = ctx.session_id, anchor_id = ctx.block_id, direction = "horizontal", side = "after", ratio = 0.5, focus = true,
    layout = rex.layout.block{ flavor = "com.superlogical.terminal.shell", label = label, options = { command = command, cwd = cwd } },
  })
  if not r then error(err or "Rex couldn't open the pane.") end
  return r
end

local function with(argv, last) local t = {}; for i, v in ipairs(argv) do t[i] = v end; t[#t + 1] = last; return t end

local function json_list(t)
  local out = {}
  for i, v in ipairs(t) do
    out[i] = '"' .. v:gsub('[%c"\\]', function(c) return string.format("\\u%04x", c:byte()) end) .. '"'
  end
  return "[" .. table.concat(out, ",") .. "]"
end

-- the panel shows the cloud's sessions too; "{name}" stands for the machine
local function panel_command()
  if not M.cloud then return { M.panel_bin } end
  return { "/usr/bin/env", "CLAUDE_PANEL_CLOUD={\"list\":" .. json_list(M.cloud.list) .. ",\"ssh\":" .. json_list(M.cloud.ssh("{name}", false)) ..
    ",\"tty\":" .. json_list(M.cloud.ssh("{name}", true)) .. (M.cloud.secrets and ",\"secrets\":" .. json_list(M.cloud.secrets) or "") ..
    (M.cloud.org and ",\"org\":" .. json_list({ M.cloud.org }):sub(2, -2) or "") .. "}", M.panel_bin }
end

local function places()
  local items = { { id = "local", title = "This computer" } }
  if M.cloud then
    local r = rex.exec(M.cloud.list, { timeout = 12 })
    for name in ((r and r.ok and r.stdout) or ""):gmatch("[^\n]+") do
      items[#items + 1] = { id = "cloud:" .. name, title = name, subtitle = "cloud" }
    end
  end
  return items
end

-- one command line on the chosen machine
local function line(place, dir, rest)
  if place == "local" then return "cd " .. quote(dir) .. " && " .. quote(M.bin) .. " " .. rest end
  return M.remote_bin .. " " .. rest
end

local function run(place, text)
  local argv = place == "local" and { "/bin/zsh", "-lc", text } or with(M.cloud.ssh(place:sub(7), false), text)
  return rex.exec(argv, { timeout = 20 })
end

local function start(ctx, place, dir, rest, label)
  if place == "local" then return open_right(ctx, { "/bin/zsh", "-lc", line(place, dir, rest) }, label, dir) end
  return open_right(ctx, with(M.cloud.ssh(place:sub(7), true), line(place, dir, rest)), label)
end

function M.choose(ctx)
  local all, place = places(), "local"
  if #all > 1 then place = rex.ui.pick{ title = "Where should Claude run?", items = all } end
  if not place then return end
  local dir, where = local_dir(ctx), place == "local" and "this computer" or place:sub(7)
  local r = run(place, line(place, dir, "list"))
  if not (r and r.ok) then error("No answer from " .. where .. ". Is claude-as installed there?") end
  local items = {}
  for l in r.stdout:gmatch("[^\n]+") do
    local name, who = l:match("^([%w_-]+): (.+)$")
    if name then
      local item = { id = "a:" .. name, title = name, subtitle = who }
      if who:find("(bound here)", 1, true) then table.insert(items, 1, item) else items[#items + 1] = item end
    end
  end
  items[#items + 1] = { id = "a:main", title = "Normal login", subtitle = "the one " .. where .. " uses without this picker" }
  items[#items + 1] = { id = "add", title = "Add an account", subtitle = "sign in once on " .. where }
  local id = rex.ui.pick{ title = "Which account on " .. where .. "?", items = items }
  if not id then return end
  local label = place == "local" and "Claude: " or "Claude on " .. where .. ": "
  if id == "add" then
    local name = rex.ui.input{ title = "Short name for this account, for example work" }
    if not name or name == "" then return end
    if not name:match("^[%w_][%w_-]*$") then error("Use only letters, digits, - and _ in the name.") end
    return start(ctx, place, dir, name .. " auth login && " .. line(place, dir, name), label .. name)
  end
  local name = id:sub(3)
  local how = rex.ui.pick{ title = "Claude with " .. name, items = {
    { id = "new", title = "New conversation" },
    { id = "continue", title = "Continue the last conversation", subtitle = "also one started with another account" },
    { id = "bind", title = "Bind and start", subtitle = "always use this account in this folder" } } }
  if not how then return end
  if how == "bind" then
    local b = run(place, line(place, dir, "bind " .. name))
    if not (b and b.ok) then error("Couldn't save the binding: " .. ((b and b.stdout) or "")) end
  end
  return start(ctx, place, dir, name .. (how == "continue" and " --continue" or ""), label .. name)
end

function M.setup(opts)
  for k, v in pairs(opts or {}) do M[k] = v end
  rex.action{ name = "claude_account", title = "Claude: choose account", category = "Claude", keywords = "login switch subscription cloud",
    description = "Choose where Claude runs and with which account.", run = M.choose }
  rex.action{ name = "claude_here", title = "Claude: open with the account bound here", category = "Claude", keywords = "login bound",
    description = "Open Claude on the right with the account bound to this folder.",
    run = function(ctx) return start(ctx, "local", local_dir(ctx), "here", "Claude") end }
  rex.action{ name = "claude_panel", title = "Claude: subscriptions and sessions", category = "Claude", keywords = "limits usage account switch panel",
    description = "Show every account's limits and continue a session with another account.",
    run = function(ctx) return open_right(ctx, panel_command(), "Claude accounts", os.getenv("HOME")) end }
  if M.key then rex.bind(M.key, "claude_account") end
  if M.here_key then rex.bind(M.here_key, "claude_here") end
  if M.panel_key then rex.bind(M.panel_key, "claude_panel") end
end

return M
