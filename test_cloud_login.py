"""Tests for cloud-login and agent-tab, with a pretend claude in a tmux of its own: python3 -m unittest"""
import base64, glob, hashlib, json, os, pty, re, select, shutil, signal, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ID = "00000000-0000-4000-8000-00000000000%d"

# Behaves like claude as far as cloud-login can see it: a session file, an input line, /exit, --resume.
CLAUDE = r'''#!%s
import json, os, sys, termios, tty, time, select
a, home = sys.argv[1:], os.environ["HOME"]
sid = a[a.index("--resume") + 1] if "--resume" in a else a[a.index("--session-id") + 1]
box = home + "/say/" + sid
settings = home + "/.claude/settings.json"
env = json.load(open(settings)).get("env", {}) if os.path.exists(settings) else {}
with open(home + "/starts", "a") as f:
    f.write(json.dumps({"id": sid, "args": a, "cwd": os.getcwd(), "login": env.get("CLAUDE_CODE_OAUTH_TOKEN"),
                        "quiet": os.environ.get("CLAUDE_CODE_DISABLE_ACCOUNT_DIALOG")}) + "\n")
me = home + "/.claude/sessions/%%d.json" %% os.getpid()
old = termios.tcgetattr(0); tty.setraw(0)
text, last = "", None
def say():
    try: return open(box).read().strip()
    except OSError: return "idle"
while True:
    now = say()
    if now != last:
        json.dump({"sessionId": sid, "pid": os.getpid(), "cwd": os.getcwd(), "name": "Agent " + sid[-1], "kind": "interactive",
                   "status": now if now in ("busy", "waiting") else "idle", "statusUpdatedAt": (time.time() - 60) * 1000}, open(me + ".t", "w"))
        os.replace(me + ".t", me)
        last = now
    hint = "" if text else "\x1b[7mT\x1b[27m\x1b[2mry a suggestion\x1b[22m"
    sys.stdout.write("\x1b[H\x1b[2J\x1b[38;5;248m\u276f\u00a0\x1b[39m" + text + hint + "\r\n  status line")
    sys.stdout.flush()
    if not select.select([0], [], [], .2)[0]:
        continue
    for c in os.read(0, 100).decode():
        if c == "\r" and text == "/exit":
            if now == "slow": time.sleep(3)
            termios.tcsetattr(0, termios.TCSADRAIN, old); os.unlink(me); print("\nbye"); sys.exit()
        text = "" if c == "\r" else text[:-1] if c == "\x7f" else text + c
''' % sys.executable


def placeholder(name):
    return "ibsec_" + hashlib.sha256(name.encode()).hexdigest()


class Machine(unittest.TestCase):
    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp())
        for d in (".local/bin", ".claude/sessions", "say", "work", "t"):
            os.makedirs(self.home + "/" + d)
        with open(self.home + "/.local/bin/claude", "w") as f:
            f.write(CLAUDE)
        os.chmod(self.home + "/.local/bin/claude", 0o755)
        self.deliver("one", "two")
        # its own HOME and its own tmux server: nothing here can reach a real session
        self.env = {"HOME": self.home, "PATH": self.home + "/.local/bin:" + os.environ["PATH"], "TMUX_TMPDIR": self.home + "/t", "TERM": "xterm-256color",
                    "LANG": "C.UTF-8", "CLOUD_LOGIN_ENV": self.home + "/secrets", "SHELL": "/bin/bash"}
        self.tmux("-f", "/dev/null", "new-session", "-d", "-s", "base", "-x", "90", "-y", "12")

    def tearDown(self):
        self.tmux("kill-server")
        for p in glob.glob("/proc/[0-9]*/environ"):   # a worker of this test that still waits for something
            try:
                with open(p, "rb") as f:
                    mine = b"HOME=" + self.home.encode() + b"\0" in f.read()
                if mine:
                    os.kill(int(p.split("/")[2]), signal.SIGTERM)
            except OSError:
                pass
        time.sleep(.2)
        shutil.rmtree(self.home, ignore_errors=True)

    def deliver(self, *names):
        with open(self.home + "/secrets", "w") as f:
            f.write("".join("export CLAUDE_LOGIN_%s='%s'\n" % (n.upper(), placeholder(n)) for n in names))

    def tmux(self, *a):
        return subprocess.run(("tmux",) + a, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode()

    def agent(self, n, *options, direct=False, status="idle"):
        self.say(n, status)
        line = "claude --session-id %s %s" % (ID % n, " ".join(options))
        if direct:
            self.tmux("new-window", "-d", "-n", "a%d" % n, "-c", self.home + "/work", "exec " + line)
        else:
            self.tmux("new-window", "-d", "-n", "a%d" % n, "-c", self.home + "/work")
            time.sleep(.3)
            self.tmux("send-keys", "-t", "base:a%d" % n, line, "Enter")
        self.until(lambda: len(self.starts(n)) == 1)

    def say(self, n, what):
        with open(self.home + "/say/" + ID % n, "w") as f:
            f.write(what)

    def starts(self, n):
        try:
            with open(self.home + "/starts") as f:
                return [d for d in map(json.loads, f) if d["id"] == ID % n]
        except OSError:
            return []

    def until(self, ok, seconds=20):
        end = time.time() + seconds
        while not ok():
            self.assertLess(time.time(), end, "waited too long; " + json.dumps(self.status()))
            time.sleep(.1)

    def run_(self, *a):
        return subprocess.run([HERE + "/cloud-login"] + list(a), env=self.env, stdout=subprocess.PIPE).stdout.decode()

    def status(self):
        return json.loads(self.run_("status"))

    def step(self, n):
        return next((a["step"] for a in self.status()["agents"] if a["id"] == ID % n), None)

    # ---- the login

    def test_an_idle_agent_goes_on_with_its_conversation_and_options(self):
        self.agent(1, "--model", "opus", "--dangerously-skip-permissions", "'write the tests'")
        self.run_("use", "one")
        self.until(lambda: self.step(1) == "done")
        new = self.starts(1)[-1]
        self.assertEqual(new["args"], ["--model", "opus", "--dangerously-skip-permissions", "--resume", ID % 1])
        self.assertEqual((new["login"], new["cwd"], new["quiet"]), (placeholder("one"), self.home + "/work", "1"))
        self.assertEqual(len(self.starts(1)), 2)

    def test_a_working_agent_is_left_alone_until_its_turn_ends(self):
        self.agent(1, status="busy")
        self.agent(2, status="waiting")
        self.run_("use", "one")
        time.sleep(5)
        self.assertEqual((self.step(1), self.step(2), len(self.starts(1)), len(self.starts(2))), ("turn", "asks", 1, 1))
        self.say(1, "idle")
        self.say(2, "idle")
        self.until(lambda: (self.step(1), self.step(2)) == ("done", "done"))

    def test_unsent_text_is_never_touched(self):
        self.agent(1)
        self.tmux("send-keys", "-t", "base:a1", "-l", "half a thought")
        time.sleep(.5)
        self.run_("use", "one")
        self.until(lambda: self.step(1) == "typed")
        time.sleep(3)
        self.assertIn("half a thought", self.tmux("capture-pane", "-p", "-t", "base:a1"))
        self.assertEqual(len(self.starts(1)), 1)
        self.tmux("send-keys", "-t", "base:a1", "Enter")
        self.until(lambda: self.step(1) == "done")

    def test_a_pane_without_a_shell_stays_open(self):
        self.agent(1, direct=True)
        pane = self.tmux("display-message", "-p", "-t", "base:a1", "#{pane_id}")
        self.run_("use", "one")
        self.until(lambda: self.step(1) == "done")
        self.assertEqual(self.tmux("display-message", "-p", "-t", "base:a1", "#{pane_id}"), pane)
        self.assertNotIn("remain-on-exit", self.tmux("show-options", "-p", "-t", "base:a1"))

    def test_an_unknown_option_is_left_to_the_person(self):
        self.agent(1, "--something-new")
        self.run_("use", "one")
        self.until(lambda: self.step(1) == "hand")
        time.sleep(2)
        self.assertEqual(len(self.starts(1)), 1)

    def test_a_slow_one_is_waited_for_and_a_second_change_wins(self):
        self.agent(1, status="slow")
        self.agent(2, status="busy")
        self.run_("use", "one")
        self.until(lambda: self.step(1) == "closing")
        self.run_("use", "two")
        self.say(1, "idle")
        self.say(2, "idle")
        self.until(lambda: (self.step(1), self.step(2)) == ("done", "done"))
        self.assertEqual([self.starts(n)[-1]["login"] for n in (1, 2)], [placeholder("two")] * 2)
        self.assertEqual(len(self.starts(2)), 2)

    def test_using_the_same_login_again_restarts_nothing(self):
        self.agent(1)
        self.run_("use", "one")
        self.until(lambda: self.step(1) == "done")
        self.run_("use", "one")
        time.sleep(3)
        self.assertEqual(len(self.starts(1)), 2)

    def test_settings_keep_everything_else(self):
        path = self.home + "/.claude/settings.json"
        with open(path, "w") as f:
            json.dump({"model": "opus", "env": {"A": "1"}}, f)
        self.run_("use", "one")
        with open(path) as f:
            self.assertEqual(json.load(f), {"model": "opus", "env": {"A": "1", "CLAUDE_CODE_OAUTH_TOKEN": placeholder("one")}})
        with open(path, "w") as f:
            f.write("{broken")
        self.assertIn("can't be read", self.run_("use", "two"))
        with open(path) as f:
            self.assertEqual(f.read(), "{broken")

    def test_a_real_token_is_refused(self):
        with open(self.home + "/secrets", "w") as f:
            f.write("export CLAUDE_LOGIN_ONE='not-a-placeholder'\n")
        said = self.run_("use", "one")
        self.assertIn("--direct", said)
        self.assertNotIn("not-a-placeholder", said)
        self.assertFalse(os.path.exists(self.home + "/.claude/settings.json"))

    # ---- the tab

    def hook(self, event, **data):
        env = dict(self.env, TMUX=self.home + "/t/tmux-%d/default,1,0" % os.getuid(), TMUX_PANE=self.tmux("display-message", "-p", "-t", "base:0", "#{pane_id}").strip())
        subprocess.run([HERE + "/agent-tab", event], env=env, input=json.dumps(dict(data, hook_event_name=event)).encode(), check=True)

    def attach(self):
        pid, fd = pty.fork()
        if not pid:
            os.execvpe("tmux", ["tmux", "attach", "-t", "base"], self.env)
        self.addCleanup(os.close, fd)
        return fd

    def seen(self, fd, seconds=1.2):
        end, out = time.time() + seconds, b""
        while time.time() < end:
            if select.select([fd], [], [], .1)[0]:
                out += os.read(fd, 65536)
        return [re.sub(r"msg=(\S+)", lambda m: "msg=" + base64.b64decode(m[1]).decode(), x.decode()) for x in re.findall(rb"\x1b\]7501;(.*?)\x1b\\", out)]

    def test_the_terminal_gets_every_state_once(self):
        fd = self.attach()
        self.seen(fd)
        for event, data in (("SessionStart", {}), ("UserPromptSubmit", {"prompt": "x"}), ("PostToolUse", {"tool_name": "Bash"}), ("PermissionRequest", {"tool_name": "Bash"}),
                            ("PostToolUse", {}), ("Stop", {"background_tasks": [{"id": "1"}]}), ("Stop", {"background_tasks": []}),
                            ("StopFailure", {"error": "authentication_failed"}), ("StopFailure", {"error": "rate_limit"}), ("Interrupt", {}), ("SessionEnd", {})):
            self.hook(event, **data)
        app = ":app=claude-code"
        self.assertEqual(self.seen(fd), ["state=idle" + app, "state=working" + app, "state=blocked%s:kind=permission:msg=Claude wants to use Bash" % app, "state=working" + app,
                                         "state=done" + app, "state=blocked%s:kind=auth:msg=Claude needs a login" % app,
                                         "state=error%s:msg=Claude stopped with an error" % app, "state=idle" + app, "state=clear" + app])

    def test_a_terminal_that_comes_later_is_told(self):
        self.hook("SessionStart")
        self.hook("PermissionRequest", tool_name="AskUserQuestion")
        self.assertIn("state=blocked:app=claude-code:kind=question:msg=Claude has a question", self.seen(self.attach(), 2))

    def test_install_and_uninstall_keep_other_hooks(self):
        path, mine = self.home + "/.claude/settings.json", {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "beep"}]}]}, "model": "opus"}
        with open(path, "w") as f:
            json.dump(mine, f)
        for what in ("install", "install", "uninstall"):
            subprocess.run([HERE + "/agent-tab", what], env=self.env, check=True, stdout=subprocess.DEVNULL)
            with open(path) as f:
                d = json.load(f)
            if what == "install":
                self.assertEqual((len(d["hooks"]["Stop"]), len(d["hooks"])), (2, 11))
        self.assertEqual(d, mine)


if __name__ == "__main__":
    unittest.main()
