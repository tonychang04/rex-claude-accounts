"""python3 -m unittest: the forecast, widths and long names of claude-panel, all with made-up data"""
import importlib.machinery, importlib.util, io, json, os, sys, tempfile, time, unittest
from unittest import mock

sys.dont_write_bytecode = True
os.environ.pop("CLAUDE_PANEL_CLOUD", None)
_l = importlib.machinery.SourceFileLoader("claude_panel", os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude-panel"))
cp = importlib.util.module_from_spec(importlib.util.spec_from_loader("claude_panel", _l))
_l.exec_module(cp)

H, D = 3600, 86400
NOW = 1767963600.0   # Fri 9 Jan 2026 13:00 UTC


def pt(ago, p, end, sid="a"):
    return NOW - ago, float(p), end, sid


def text(row):
    return "".join(t for t, _ in row)


def account(week, five=(10, 2 * H), read=60, **more):
    def win(w):
        p, left, empty = (tuple(w) + (None,))[:3]
        return {"p": p, "end": NOW + left if left else None, "empty": NOW + empty if empty is not None else None}
    return dict({"id": "work", "name": "work", "five": win(five), "week": win(week), "read": NOW - read if read is not None else None,
                 "in": True, "guess": False, "plan": "Max", "sub": None, "also": [], "fresh": 0}, **more)


class Utc(unittest.TestCase):
    def setUp(self):
        old = os.environ.get("TZ")
        os.environ["TZ"] = "UTC"
        time.tzset()

        def back():
            os.environ.pop("TZ") if old is None else os.environ.update(TZ=old)
            time.tzset()
        self.addCleanup(back)
        p = mock.patch.object(cp.time, "time", lambda: NOW)
        p.start()
        self.addCleanup(p.stop)


class Forecast(Utc):
    end = NOW + 4 * D   # the week began three days ago

    def test_no_reading(self):
        self.assertEqual(cp.window([], cp.WEEK, NOW), {"p": None, "end": None, "empty": None})
        self.assertEqual(cp.window(None, cp.WEEK, NOW)["empty"], None)

    def test_one_reading_uses_the_time_since_the_week_began(self):
        w = cp.window([pt(0, 60, self.end)], cp.WEEK, NOW)
        self.assertAlmostEqual(w["empty"], NOW + 2 * D, delta=1)   # 60% in 3 days: 40% more takes 2

    def test_one_reading_that_lasts(self):
        w = cp.window([pt(0, 30, self.end)], cp.WEEK, NOW)
        self.assertEqual(w["empty"], self.end)
        self.assertFalse(cp.short_of(w))

    def test_the_last_day_counts_more_than_the_days_before(self):
        w = cp.window([pt(D, 10, self.end), pt(0, 58, self.end)], cp.WEEK, NOW)
        self.assertAlmostEqual(w["empty"], NOW + 21 * H, delta=1)   # 48% a day

    def test_a_quiet_day_lasts(self):
        w = cp.window([pt(2 * D, 58, self.end), pt(0, 58, self.end)], cp.WEEK, NOW)
        self.assertEqual(w["empty"], self.end)

    def test_reset_in_between(self):
        begin = self.end - 7 * D
        old = [(begin - H, 95.0, begin, "a"), (begin - 60, 99.0, begin, "a")]
        self.assertEqual(cp.window(old + [pt(0, 30, self.end)], cp.WEEK, NOW), cp.window([pt(0, 30, self.end)], cp.WEEK, NOW))

    def test_a_window_that_ended_counts_as_nothing_used(self):
        self.assertEqual(cp.window([pt(8 * D, 90, NOW - D)], cp.WEEK, NOW), {"p": 0.0, "end": None, "empty": None})

    def test_an_older_number_from_another_session_is_ignored(self):
        w = cp.window([pt(D, 50, self.end), pt(H, 70, self.end), pt(60, 55, self.end, "idle")], cp.WEEK, NOW)
        self.assertEqual(w["p"], 70)
        self.assertEqual(w["empty"], cp.window([pt(D, 50, self.end), pt(H, 70, self.end)], cp.WEEK, NOW)["empty"])

    def test_a_drop_within_one_session_is_a_new_limit(self):
        w = cp.window([pt(2 * D, 80, self.end), pt(D, 20, self.end), pt(0, 26, self.end)], cp.WEEK, NOW)
        self.assertEqual(w["p"], 26)
        self.assertEqual(w["empty"], self.end)

    def test_too_early_and_empty(self):
        self.assertIsNone(cp.window([pt(0, 2, NOW + 7 * D - 1800)], cp.WEEK, NOW)["empty"])
        self.assertEqual(cp.window([pt(0, 100, self.end)], cp.WEEK, NOW)["empty"], NOW)

    def test_a_clock_that_is_ahead_or_a_missing_reset_does_not_break_it(self):
        cp.window([pt(-300, 60, self.end)], cp.WEEK, NOW)
        self.assertEqual(cp.window([pt(0, 60, 0)], cp.WEEK, NOW), {"p": 60.0, "end": None, "empty": None})


class Words(Utc):
    def test_clock(self):
        for after, want in ((2 * H, "today ~15:00"), (9.5 * H, "tonight ~22:30"), (13 * H, "tonight ~02:00"), (20 * H, "tomorrow ~09:00"), (3 * D, "Mon ~13:00")):
            self.assertEqual(cp.clock(NOW + after, NOW, True), want)
        self.assertEqual(cp.clock(NOW + 2 * H, NOW), "15:00")
        self.assertEqual(cp.clock(NOW + 7 * D, NOW), "next Fri 13:00")

    def card(self, a, w=74, where="This Mac 3", full=True):
        return [text(r) for r in cp.card(1, a, cp.COLORS[0], where, w, NOW, full)]

    def test_the_card_says_what_is_left_and_until_when(self):
        rows = self.card(account((72, 3.75 * D, 9.5 * H)))
        self.assertTrue(rows[0].startswith("1 ● work  Max ") and rows[0].endswith(" 28% left"))
        self.assertEqual(rows[1].count("━"), 20)
        self.assertTrue(rows[2].strip().startswith("Empty tonight ~22:30 at this pace · resets Tue 07:00") and rows[2].endswith("This Mac 3"), rows[2])
        self.assertIn("Lasts until it resets Tue 07:00", self.card(account((20, 3.75 * D, 3.75 * D)))[2])
        rows = self.card(account((100, 3.75 * D, 0)))
        self.assertTrue(rows[0].endswith(" 0% left"))
        self.assertEqual(rows[1].count("━"), 0)
        self.assertIn("Empty now · back Tue 07:00", rows[2])

    def test_a_card_on_one_line(self):
        rows = self.card(account((25, 3 * D, 3 * D)), 100, "", False)
        self.assertEqual(len(rows), 1)
        self.assertTrue("━" in rows[0] and "resets Mon 13:00" in rows[0] and rows[0].endswith("75% left"), rows)

    def test_a_limit_that_cannot_be_read_says_so_and_keeps_the_old_number(self):
        a = dict(account((40, 3 * D, 3 * D), read=5 * H), fail=True)
        for w in (100, 74, 38):
            rows = self.card(a, w)
            self.assertTrue(rows[0].endswith("60% left"))
            self.assertRegex(rows[2], "Can't read.* 5h old")
        self.assertIn("can't read, 5h old", self.card(a, 100, "", False)[0])
        old = dict(account((40, 3 * D, 3 * D), read=5 * D), fail=True, guess=True)
        self.assertTrue(self.card(old)[0].endswith("can't read the limits · 60% left 5d ago"))
        self.assertTrue(self.card(dict(account((None, None), (None, None)), fail=True))[0].endswith("can't read the limits"))

    def test_only_little_left_is_yellow(self):
        def colors(p):
            a = account((p, 3.75 * D, 9.5 * H))
            head, bar, say = cp.card(1, a, cp.COLORS[0], "", 90, NOW)
            return head[-1][1], bar[1][1], say[1][1]
        self.assertEqual(colors(26), (cp.PLAIN, cp.COLORS[0], cp.AMBER))
        self.assertEqual(colors(80), (cp.AMBER, cp.AMBER, cp.AMBER))

    def test_both_limits_are_named(self):
        self.assertIn("5 hours 40% left", text(cp.outlook(account((72, 4 * D, 4 * D), (60, 2 * H)), NOW, 90)))
        self.assertIn("5 hours not reported", text(cp.outlook(account((72, 4 * D, 4 * D), (None, None)), NOW, 90)))

    def test_left_is_never_rounded_to_nothing_or_all(self):
        self.assertEqual([cp.left({"p": p}) for p in (0, 0.2, 50, 99.8, 100, 103)], [100, 99, 50, 1, 0, 0])

    def test_a_login_can_get_a_name(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(cp, ROOT=d, NAMES=d + "/names.json"):
            self.assertEqual(cp.called("main"), "normal login")
            cp.call("main", "personal")
            self.assertEqual((cp.called("main"), cp.called("cloud", "own login")), ("personal", "own login"))

    def test_the_limit_that_stops_you_first_is_the_bar(self):
        self.assertEqual(cp.tight(account((40, 4 * D, 4 * D), (90, 2 * H, H)))[0], "five")
        self.assertEqual(cp.tight(account((60, 4 * D, 9 * H), (80, 600, 600)))[0], "week")

    def test_accounts_without_a_number(self):
        none = account((None, None), (None, None), None)
        self.assertIn("signed in, no number yet", text(cp.account_text(none, 60)))
        self.assertIn("not signed in", text(cp.account_text(dict(none, **{"in": False}), 60)))
        guess = account((0, None), (0, None), 13 * D, guess=True)
        self.assertIn("likely 100% left · last used 13d ago", text(cp.account_text(guess, 50)))
        self.assertEqual(len(cp.card(1, guess, 0, "", 56, NOW)), 1)
        self.assertIsNone(cp.roomiest([guess, account((5, D), id="b")]))

    def test_the_account_on_top_stays(self):
        acc = [account((1, D), id="a"), account((1, D), id="b")]
        ses = [{"state": "idle", "acct": "a", "t": NOW - 600}, {"state": "work", "acct": "b", "t": NOW}]
        self.assertEqual(cp.in_use(acc, ses), "b")
        self.assertEqual(cp.in_use(acc, ses, "a"), "a")
        ses[0]["t"] = NOW - 2 * H
        self.assertEqual(cp.in_use(acc, ses, "a"), "b")


class Names(unittest.TestCase):
    def test_the_part_that_differs_stays(self):
        names = ["Branched session from the billing rewrite (Branch %d)" % i for i in range(1, 12)]
        for n in (20, 26, 40):
            short = [cp.shorten(x, n, names) for x in names]
            self.assertEqual(len(set(short)), len(names), short)
            self.assertTrue(all(cp.wide(x) <= n for x in short))

    def test_names_that_differ_in_the_middle(self):
        names = ["Compare the numbers of %s with the ones from the last run" % x for x in ("March", "April")]
        short = [cp.shorten(x, 24, names) for x in names]
        self.assertTrue("March" in short[0] and "April" in short[1], short)

    def test_any_width(self):
        for s in ("", "a", "日本語の設定を片付ける作業の続き", "e\u0301" * 30, "x" * 90, "👩 " * 20, "a b " * 20):
            for n in range(0, 40):
                self.assertLessEqual(cp.wide(cp.shorten(s, n, [s + "1", s])), n, (s, n))


class Widths(Utc):
    def world(self):
        ses = [{"id": str(i), "cwd": "/code/" + ("a-very-long-project-name" if i % 2 else "api"), "name": "Review the 設定 of the uploader and its tests %d" % i,
                "acct": "side-account-long" if i % 3 else "work", "state": st, "t": NOW - i * 4000, "place": pl}
               for i, (st, pl) in enumerate((s, p) for s in cp.MARKS for p in (None, None, "box-1"))]
        acc = [account((72, 3 * D, 9 * H)), account((97, 3 * D, 1800), (99, H, 60)), account((3, 6 * D), read=5 * H), account((100, D, 0)),
               account((None, None), (None, None), None), account((0, None), (0, None), 13 * D, guess=True), account((5, None), (None, None))]
        return ses, [dict(a, id="n%d" % i, name="account-%d-with-a-name" % i) for i, a in enumerate(acc)]

    def test_no_line_is_wider_than_the_pane(self):
        ses, acc = self.world()
        for w in range(30, 107):
            rows = [r for a in acc for f in (True, False) for r in cp.card(1, a, 5, "This Mac 3 · Cloud 22", w, NOW, f)] + [r for r, _ in cp.account_list(acc, w, "n1")]
            subs = [dict(a, n=i + 1, color=5, here=1, on=["box-1"] if not i else []) for i, a in enumerate(acc)]
            rows += [r for r, _ in cp.lines(ses, "", w, 3, subs, [("box-1", acc[0], ""), ("box-2", acc[1], ""), ("box-3", None, "no answer")], True)]
            for r in rows:
                self.assertLessEqual(cp.size(r), w, (w, text(r)))

    def test_session_lines_end_at_the_same_column(self):
        ses, _ = self.world()
        for w in (34, 56, 100):
            self.assertEqual({cp.size(r) for r, s in cp.lines(ses, "", w, 0, (), (), True) if s and s["id"] != "earlier"}, {w})

    def test_the_folder_shows_only_when_it_differs(self):
        ses = [dict(s, cwd="/code/api", place=None) for s in self.world()[0]]
        self.assertNotIn(" api ", " ".join(text(r) for r, _ in cp.lines(ses, "", 100)))
        ses[0]["cwd"] = "/code/web"
        self.assertIn(" web ", " ".join(text(r) for r, _ in cp.lines(ses, "", 100)))

    def test_earlier_is_closed_and_search_opens_it(self):
        ses = self.world()[0]
        ids = lambda *a, **k: [s["id"] for _, s in cp.lines(ses, *a, **k) if s]
        self.assertEqual(len(ids("", 56, machines=[("box-1", None, "")])), 12 + 1)
        self.assertEqual(len(ids("", 56, machines=[("box-1", None, "")], earlier=True)), 15 + 1)
        self.assertEqual(len(ids("review", 56, machines=[("box-1", None, "")])), 15)
        self.assertEqual([text(r) for r, _ in cp.lines(ses, "zebra", 56)], ["", "Nothing matches."])

    def test_footer_leaves_out_what_does_not_fit(self):
        keys = [("↵", "continue", 1), ("/", "search", 3), ("e", "earlier", 4), ("r", "refresh", 5), ("q", "close", 2)]
        self.assertEqual(text(cp.footer(keys, 34)), "↵ continue   / search   q close")
        self.assertEqual(text(cp.footer(keys, 56)).count("   "), 4)


class Files(Utc):
    def record(self, sid, acct, five, week):
        env = {"CLAUDE_CONFIG_DIR": "" if acct == "default" else "/x/" + acct}
        data = {"session_id": sid, "rate_limits": {"five_hour": {"used_percentage": five, "resets_at": NOW + H}, "seven_day": {"used_percentage": week, "resets_at": NOW + 3 * D}}}
        with mock.patch.dict(os.environ, env), mock.patch.object(sys, "stdin", io.StringIO(json.dumps(data))):
            cp.record()

    def test_record_keeps_a_log_and_the_reading_of_the_account_before(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(cp, USAGE=d + "/usage", ROOT=d + "/accounts", HOME=d):
            os.makedirs(d + "/accounts/work")
            os.makedirs(d + "/usage")
            with open(d + "/usage/s.json", "w") as f:   # as written before there was a log
                json.dump({"t": NOW - H, "acct": "default", "five": None, "week": {"used_percentage": 90, "resets_at": NOW + 3 * D}}, f)
            self.record("s", "default", 5, 95)
            self.record("s", "default", 5, 95)
            self.record("s", "work", 1, 7)
            self.assertEqual([x["week"]["used_percentage"] for x in cp.load(d + "/usage/s.json")["log"]], [90, 95, 7])
            acc = {a["id"]: a for a in cp.accounts()}
            self.assertEqual((acc["main"]["week"]["p"], acc["work"]["week"]["p"]), (95, 7))

    def test_from_another_machine(self):
        a = account((72, 3 * D, 9 * H))
        self.assertEqual(cp.unpack(json.loads(json.dumps(cp.pack(a)))), a)
        old = {"id": "x", "name": "x", "five": [38, 60], "week": ["no", None], "age": 5, "in": True, "guess": False}   # no forecast yet
        self.assertEqual((cp.unpack(old)["five"]["empty"], cp.unpack(old)["week"]["p"]), (None, None))
        cp.account_text(cp.unpack(old), 40)


class Usage(Utc):
    SAID = """You are currently using your subscription to power your Claude Code usage

Current session: 11%% used · resets 4:30pm (Asia/Tokyo)
Current week (all models): 81%% used · day 4 of 7 · resets Jan 13 at 7am (Asia/Tokyo)
Current week (Other): 3%% used · resets Jan 13 at 7am (Asia/Tokyo)
""".replace("%%", "%")

    def test_what_claude_code_prints(self):
        got = cp.read_usage(self.SAID, NOW)
        self.assertEqual({k: v["used_percentage"] for k, v in got.items()}, {"five": 11, "week": 81})
        self.assertEqual(time.strftime("%d %H:%M", time.gmtime(got["week"]["resets_at"])), "12 22:00")
        self.assertEqual(time.strftime("%d %H:%M", time.gmtime(got["five"]["resets_at"])), "10 07:30")
        self.assertEqual(cp.read_usage("Unknown command", NOW), {})
        self.assertIsNone(cp.read_usage("Current session: 0% used\n", NOW)["five"]["resets_at"])

    def test_dates(self):
        for t, want in (("Jan 1, 2027 at 7am", "2027-01-01 07:00"), ("Dec 31 at 12am", "2026-12-31 00:00"), ("12pm", "2026-01-10 12:00"), ("soon", None)):
            got = cp.moment(t, "UTC", NOW)
            self.assertEqual(got and time.strftime("%Y-%m-%d %H:%M", time.gmtime(got)), want)
        self.assertIsNone(cp.moment("7am", "Nowhere/Land", NOW))

    def test_two_names_for_one_subscription_make_one_card_and_a_stray_folder_none(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(cp, USAGE=d + "/usage", ROOT=d + "/acc", HOME=d, NAMES=d + "/n.json"):
            me = {"oauthAccount": {"accountUuid": "a", "organizationUuid": "o", "planDisplayName": "Ultra", "emailAddress": "x"}}
            for p, x in ((d, me), (d + "/acc/home", me), (d + "/acc/team", {"oauthAccount": {"accountUuid": "a", "organizationUuid": "p", "organizationType": "claude_team"}}), (d + "/acc/stray", None)):
                os.makedirs(p, exist_ok=True)
                if x:
                    with open(p + "/.claude.json", "w") as f:
                        json.dump(x, f)
            cp.keep("limits-main", "default", None, {"used_percentage": 40, "resets_at": NOW + D})
            acc = cp.accounts()
            self.assertEqual([(a["id"], a["name"], a["plan"], a["week"]["p"], a["five"]["p"]) for a in acc], [("main", "home", "Ultra", 40, None), ("team", "team", "Team", None, None)])
            self.assertEqual(cp._same["home"], "main")
            self.assertNotIn("emailAddress", json.dumps(acc))


class CloudLogin(Utc):
    def cloud(self, saved, **machines):
        c = cp.Cloud()
        c.conf, c.saved, c.names, c.t = {"secrets": ["instabox"]}, saved, sorted(machines), NOW
        for name, (login, agents, logins) in machines.items():
            c.data[name] = {"sessions": [], "accounts": [], "logins": logins, "login": cp.login_from(
                {"name": login, "since": NOW - 60, "warning": None, "agents": [{"id": n, "name": n, "step": s, "why": ""} for n, s in agents]})}
        return c

    def rows(self, c, w=60):
        out = [text(r).rstrip() for r in cp.progress(c, w)]
        for r in out:
            self.assertLessEqual(cp.wide(r), w, r)
        return out

    def test_without_cloud(self):
        c = cp.Cloud()
        subs = cp.subscriptions([account((1, D)), account((2, D), id="b", name="b")], [{"acct": "b", "state": "idle"}], c)
        self.assertEqual([(a["id"], a["n"]) for a in subs], [("b", 1), ("work", 2)])   # the one in use stands first
        self.assertEqual(len(cp.overview(subs, [], c, cp.Limits(), 60, 40)), 6)

    def test_a_cloud_machine_and_this_computer_on_one_subscription_make_one_card(self):
        c = self.cloud([], a=(None, [], []), b=(None, [], []))
        for n, end in (("a", 3 * D), ("b", 5 * D)):
            c.data[n]["accounts"] = [account((26, end), id="main", name="normal login", read=5)]
        subs = cp.subscriptions([account((25, 3 * D + 60), read=900), account((26, 2 * D), id="x", name="x")], [], c)
        self.assertEqual([(a["name"], a["on"], a["week"]["p"]) for a in subs], [("work", ["a"], 26), ("own login", ["b"], 26), ("x", [], 26)])

    def test_progress(self):
        c = self.cloud(["work"], a=("work", [("one", "done"), ("two", "turn"), ("three", "typed")], []), b=("side", [], []))
        for w in (38, 60, 110):
            got = self.rows(c, w)
            self.assertIn("1 of 3 agents have changed", got[0])
            self.assertTrue(got[1].startswith("? three") and got[1].endswith("unsent text in it"), got)
        self.assertTrue(c.moving())
        c.said = {"b": "not changed"}
        self.assertEqual(self.rows(c)[-1], "? b  not changed")

    def test_many_problems_stay_short(self):
        c = self.cloud(["work"], a=("work", [(str(i), "typed") for i in range(9)], []))
        self.assertEqual((len(self.rows(c)), self.rows(c)[-1]), (5, "  and 6 more"))

    def test_machines_on_the_same_subscription_stand_together(self):
        c = self.cloud([], a=(None, [], []), b=(None, [], []), d=(None, [], []))
        for n, end, p in (("a", 3 * D, 26), ("b", 3 * D + 20, 27), ("d", 5 * D, 4)):
            c.data[n]["accounts"] = [account((p, end), id="main", name="normal login", read=60 if n == "a" else 5)]
        self.assertEqual([(ms, a["week"]["p"]) for ms, a in c.groups()], [(["a", "b"], 27), (["d"], 4)])

    def test_only_one_machine_changes(self):
        c, told = self.cloud(["work"], a=(None, [], []), b=(None, [], [])), []
        with mock.patch.object(c, "change_one", lambda m, n: told.append((m, n))):
            c.change("work", ["b"])
            time.sleep(.1)
        self.assertEqual(told, [("b", "work")])

    def test_the_newest_choice_wins(self):
        c, told = self.cloud(["one", "two"], a=(None, [], [])), []
        def slow(m, n):
            time.sleep(.2 if n == "one" else 0)
            told.append(n)
        with mock.patch.object(c, "change_one", slow):
            c.change("one")
            time.sleep(.05)
            c.change("one")
            c.change("two")
            time.sleep(.5)
        self.assertEqual(told, ["one", "two"])

    def test_a_workspace_without_the_subscription_is_not_asked_to_change(self):
        c, ran = self.cloud(["work"], a=(None, [], [])), []
        c.jobs = 1
        with mock.patch.object(c, "out", lambda argv: json.dumps({"secrets": ["DB_URL"]})), mock.patch.object(
                cp.subprocess, "run", lambda argv, **k: ran.append(argv) or mock.Mock(returncode=1)):
            c.change_one("a", "work")
        self.assertEqual((c.said["a"], len(ran), c.jobs), ("not changed: its workspace doesn't have work", 1, 0))
        self.assertIn('["CLAUDE_LOGIN_WORK", "DB_URL"]', ran[0])   # what was selected before stays selected

    def test_the_login_from_before_there_were_names(self):
        c = self.cloud([])
        with mock.patch.object(c, "out", lambda argv: json.dumps({"items": [{"name": "CLAUDE_CODE_OAUTH_TOKEN", "delivery": "proxy", "size": 108}]})):
            c.read_saved()
        self.assertEqual(c.saved, ["shared"])

    def test_the_newest_reading_of_any_machine_counts(self):
        old, new = account((10, 3 * D), read=9000, id="work"), account((55, 3 * D), read=60, id="work")
        c = self.cloud(["side", "work"], a=("work", [], [old]), b=("work", [], [new]))
        self.assertEqual([(a["id"], a["week"]["p"]) for a in c.subscriptions()], [("side", None), ("work", 55)])

    def test_a_token_that_was_cut_off_and_other_secrets_are_not_offered(self):
        c = self.cloud([])
        items = [{"name": n, "delivery": d, "size": s} for n, d, s in (("CLAUDE_LOGIN_WORK_2", "proxy", 108), ("CLAUDE_LOGIN_CUT", "proxy", 78),
                                                                     ("CLAUDE_LOGIN_OPEN", "direct", 108), ("DB_URL", "proxy", 108))]
        with mock.patch.object(c, "out", lambda argv: json.dumps({"items": items})):
            c.read_saved()
        self.assertEqual(c.saved, ["work-2"])

    def test_an_answer_from_another_machine_is_not_trusted(self):
        got = cp.login_from({"name": "x; rm", "agents": [{"id": 1, "name": "a\x1b[2Jb", "step": "closing"}, {"step": "evil"}, 5]})
        self.assertEqual((got["name"], [a["name"] for a in got["agents"]]), (None, ["a[2Jb"]))


class Cards(Utc):
    """which readings and machines belong to which card"""
    def cloud(self, **machines):
        c = cp.Cloud()
        c.names, c.saved = list(machines), []
        c.data = {n: {"sessions": s, "accounts": [a], "logins": [], "login": None} for n, (a, s) in machines.items()}
        return c

    def own(self, p, read=60, end=3 * D, **more):
        return account((p, end), id="main", name="normal login", read=read, **more)

    def test_two_subscriptions_never_share_a_card(self):
        a, b = "a" * 12, "b" * 12
        for x, y, cards in ((self.own(20, sub=a), self.own(20, sub=b), 2), (self.own(20, sub=a), self.own(90, sub=a), 1), (self.own(20), self.own(60), 2),
                            (self.own(20, 5 * H), self.own(40), 1), (self.own(40, 5 * H), self.own(20), 2), (self.own(20), self.own(None, None, None), 2)):
            self.assertEqual(len(cp.subscriptions([], [], self.cloud(m1=(x, []), m2=(y, [])))), cards, (x["week"], y["week"]))
        here = account((20, 3 * D), id="own login", name="own login", sub=a)
        self.assertEqual(len(cp.subscriptions([here], [], self.cloud(m1=(self.own(20, sub=b), [])))), 2)

    def test_without_a_fingerprint_a_guess_stays_careful(self):
        far = account((80, 3 * D + 1200), id="main", name="normal login")
        self.assertFalse(cp.same(account((10, 3 * D), read=9 * H), far))
        self.assertFalse(cp.same(account((10, 3 * D), read=9 * H), account((80, 3 * D))))
        c = self.cloud(m1=(self.own(80, end=6 * D), []))
        c.data["m1"]["login"] = {"name": "team", "since": 1, "agents": []}
        self.assertEqual(len(cp.subscriptions([account((10, 3 * D), id="team", name="team")], [], c)), 2)

    def test_a_card_knows_what_the_cloud_calls_it(self):
        c = self.cloud(m1=(self.own(20), []))
        c.data["m1"]["login"] = {"name": "team", "since": 1, "agents": []}
        got = cp.subscriptions([account((20, 3 * D), id="side", name="side")], [], c)
        self.assertEqual([(a["name"], a["login"], a["on"]) for a in got], [("side", "team", ["m1"])])
        sc, c.saved, seen = mock.Mock(), ["studio", "team"], []
        sc.width.return_value = 80
        def choose(sc, head, options, foot, on_key, tick, want):
            seen.append((want, " ".join(text(r) for r in head())))
        with mock.patch.object(cp, "choose", choose):
            cp.choose_login(sc, c, "m1", got[0])
        self.assertEqual(seen[0][0], "team")
        self.assertNotIn("isn't saved", seen[0][1])

    def test_a_number_stays_with_its_card(self):
        first, second, numbers, c = account((1, D)), account((2, D), id="b", name="b"), {}, cp.Cloud()
        self.assertEqual([(a["id"], a["n"]) for a in cp.subscriptions([first, second], [], c, numbers)], [("work", 1), ("b", 2)])
        busy = [{"acct": "b", "state": "work"}]
        self.assertEqual([(a["id"], a["n"]) for a in cp.subscriptions([first, second], busy, c, numbers)], [("work", 1), ("b", 2)])
        got = cp.subscriptions([first, second], busy, self.cloud(m1=(self.own(50), [])), numbers)
        self.assertEqual([(a["name"], a["n"]) for a in got], [("work", 1), ("b", 2), ("own login", 3)])

    def test_the_count_leaves_out_sessions_on_another_account(self):
        c = self.cloud(m1=(self.own(50), [{"state": "work", "acct": "main", "t": 0}, {"state": "work", "acct": "other", "t": 0}]))
        rows = [text(r) for r in cp.overview(cp.subscriptions([], [], c), [], c, cp.Limits(), 90, 40)]
        self.assertTrue(any(r.endswith("Cloud 1") for r in rows), rows)

    def test_another_subscription_in_the_same_folder_starts_empty(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(cp, USAGE=d + "/usage", ROOT=d + "/acc", HOME=d, NAMES=d + "/n.json"):
            def sign_in(who, t):
                with open(d + "/.claude.json", "w") as f:
                    json.dump({"oauthAccount": {"accountUuid": who, "organizationUuid": "o"}}, f)
                os.utime(d + "/.claude.json", (t, t))
            sign_in("old", 1000)
            cp.keep("s1", "default", None, {"used_percentage": 95, "resets_at": NOW + 6 * D})
            self.assertEqual(cp.accounts()[0]["week"]["p"], 95)
            sign_in("new", 2000)
            self.assertIsNone(cp.accounts()[0]["week"]["p"])
            sign_in("old", 3000)
            cp.keep("limits-main", "default", None, {"used_percentage": 95, "resets_at": NOW + 6 * D})
            self.assertTrue(cp.accounts()[0]["fresh"])
            sign_in("new", 4000)
            self.assertFalse(cp.accounts()[0]["fresh"])   # so its limits are read right away
            cp.keep("s2", "default", None, {"used_percentage": 5, "resets_at": NOW + 2 * D})
            self.assertEqual(cp.accounts()[0]["week"]["p"], 5)

    def test_an_idle_session_of_the_old_login_changes_nothing(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.multiple(cp, USAGE=d + "/usage", ROOT=d + "/acc", HOME=d, NAMES=d + "/n.json"):
            def sign_in(who, t):
                with open(d + "/.claude.json", "w") as f:
                    json.dump({"oauthAccount": {"accountUuid": who, "organizationUuid": "o"}}, f)
                os.utime(d + "/.claude.json", (t, t))

            def script(sid, p, end):   # a status line script that doesn't say whose number it is
                with open(d + "/usage/%s.json" % sid, "w") as f:
                    json.dump({"t": NOW, "acct": "default", "session_id": sid, "five": None, "week": {"used_percentage": p, "resets_at": end}}, f)
            week = lambda: cp.accounts()[0]["week"]["p"]
            old, new = {"used_percentage": 95, "resets_at": NOW + 6 * D}, {"used_percentage": 5, "resets_at": NOW + 2 * D}
            sign_in("old", 1000)
            cp.keep("idle", "default", None, old)
            cp.keep("limits-main", "default", None, old)
            script("plain", 95, NOW + 6 * D)
            self.assertEqual(week(), 95)
            sign_in("new", 2000)
            cp.keep("idle", "default", None, old)   # it repeats what it knew
            self.assertIsNone(week())
            cp.keep("limits-main", "default", None, new)
            self.assertEqual(week(), 5)
            script("moved", 7, NOW + 2 * D + 1)
            self.assertEqual(week(), 7)

    def folder(self):
        """a home folder: (sign_in(who), script(session, percent, end, five)), with a status line script that doesn't say whose number it is"""
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.multiple(cp, USAGE=d.name + "/usage", ROOT=d.name + "/acc", HOME=d.name, NAMES=d.name + "/n.json")
        p.start()
        self.addCleanup(p.stop)
        os.makedirs(d.name + "/usage")
        times = iter(range(1000, 9000, 1000))

        def sign_in(who):
            with open(d.name + "/.claude.json", "w") as f:
                json.dump({"oauthAccount": {"accountUuid": who, "organizationUuid": "o"}}, f)
            t = next(times)
            os.utime(d.name + "/.claude.json", (t, t))

        def script(sid, p, end, five=None, t=NOW):
            with open(d.name + "/usage/%s.json" % sid, "w") as f:
                json.dump({"t": t, "acct": "default", "session_id": sid, "five": five, "week": {"used_percentage": p, "resets_at": end}}, f)
        return sign_in, script

    def test_a_login_change_during_a_reading(self):
        sign_in, _ = self.folder()
        sign_in("a")
        limits = cp.Limits()

        def run(*args, **more):
            sign_in("b")
            return mock.Mock(stdout=json.dumps({"result": "Current week (all models): 95% used \u00b7 resets Jan 16 at 7am (UTC)"}).encode())
        with mock.patch.object(cp.subprocess, "run", run):
            limits.read("main")
            self.assertEqual(limits.said["main"], "the login changed")
            self.assertIsNone(cp.accounts()[0]["week"]["p"])
            limits.read("main")   # the next one counts
        self.assertEqual((limits.said["main"], cp.accounts()[0]["week"]["p"]), ("", 95))

    def test_an_idle_session_does_not_hide_the_five_hours(self):
        sign_in, script = self.folder()
        sign_in("b")
        cp.keep("limits-main", "default", {"used_percentage": 80, "resets_at": NOW + 2 * H}, {"used_percentage": 5, "resets_at": NOW + 2 * D})
        script("idle", 95, NOW + 6 * D, t=NOW + 5)
        self.assertEqual([cp.accounts()[0][k]["p"] for k in ("five", "week")], [80, 5])

    def test_back_on_the_first_login_after_its_week_ended(self):
        sign_in, script = self.folder()
        sign_in("a")
        with mock.patch.object(cp.time, "time", lambda: NOW - 2 * D):
            cp.keep("limits-main", "default", None, {"used_percentage": 40, "resets_at": NOW - D})
        sign_in("b")
        with mock.patch.object(cp.time, "time", lambda: NOW - D / 2):
            cp.keep("s", "default", None, {"used_percentage": 90, "resets_at": NOW + 5 * D})
        script("plain", 90, NOW + 5 * D)
        sign_in("a")
        got = cp.accounts()[0]
        self.assertEqual((got["week"]["p"], got["guess"]), (0, True))

    def test_a_new_login_is_read_at_once(self):
        limits, a, ran = cp.Limits(), dict(account((5, D)), fresh=0), []
        with mock.patch.object(limits, "read", ran.append):
            for sub in ("a" * 12, "a" * 12, "b" * 12):
                limits.refresh([dict(a, sub=sub)])
                time.sleep(.05)
                limits.busy.clear()
        self.assertEqual(len(ran), 2)

    def test_a_late_fingerprint_leaves_no_gap(self):
        x, y, numbers, c = "a" * 12, "b" * 12, {}, cp.Cloud()
        one = lambda i, s: account((5, D), id=i, name=i, sub=s)
        cp.subscriptions([one("main", None), one("side", x)], [], c, numbers)
        self.assertEqual([a["n"] for a in cp.subscriptions([one("main", x), one("new", y)], [], c, numbers)], [1, 2])

    def test_a_failed_reading_is_tried_again_soon(self):
        limits, a, ran = cp.Limits(), dict(account((5, D)), fresh=NOW - 2 * H), []
        with mock.patch.object(limits, "read", ran.append), mock.patch.object(cp.time, "time", lambda: at[0]):
            for at, said, want in (([NOW], "", 1), ([NOW + 60], "no answer", 1), ([NOW + 130], "no answer", 2), ([NOW + 300], "", 2)):
                limits.said["work"] = said
                limits.refresh([a])
                time.sleep(.05)
                limits.busy.clear()
                self.assertEqual(len(ran), want, at)

    def test_a_number_goes_with_the_subscription_to_another_folder(self):
        a, b, numbers, c = "a" * 12, "b" * 12, {}, cp.Cloud()
        one = lambda i, s: account((5, D), id=i, name=i, sub=s)
        cp.subscriptions([one("main", a), one("side", b)], [], c, numbers)
        got = cp.subscriptions([one("main", b), one("home", a)], [], c, numbers)
        self.assertEqual([(x["id"], x["n"]) for x in got], [("home", 1), ("main", 2)])

    def test_a_missed_change_is_not_forgotten_when_the_machine_answers(self):
        c = self.cloud(m1=(self.own(5), []))
        c.conf = {"ssh": ["x"]}
        for login, want in (("team", {}), ("studio", {"m1": "not switched"})):
            c.said, c.newest = {"m1": "no answer"}, {"m1": "team"}
            with mock.patch.object(c, "out", lambda argv: json.dumps({"sessions": [], "accounts": []})), mock.patch.object(cp, "login_from", lambda d: {"name": login, "since": 1, "agents": []}):
                c.data["m1"]["login"] = None
                c.one("m1")
            self.assertEqual(c.said, want)

    def test_an_odd_answer_from_a_machine(self):
        a = cp.unpack({"id": "main", "name": "x", "five": [None, 5], "week": [None, 7], "age": 3})
        self.assertIsNone(a["week"]["end"])
        self.assertFalse(cp.same(a, self.own(5)))

    def test_one_line_says_which_limit_resets(self):
        a = account((0, 6 * D), (30, 2 * H))
        self.assertIn("5h resets", text(cp.card(1, a, 5, "", 76, NOW, False)[0]))

    def test_where_it_waits_is_always_there(self):
        s = {"id": "x", "name": "Compare two backups", "cwd": "/x", "acct": "main", "state": "wait", "t": NOW, "place": "box-1"}
        for w in (34, 60, 100):
            self.assertIn("box-1", text(next(r for r, e in cp.lines([s], "", w) if e)))


class TabNames(unittest.TestCase):
    def test_tab_names_come_from_the_program_in_the_pane(self):
        t = cp.Tabs()
        pane = lambda i: {"block_id": "b%d" % i}
        said = {"ls": {"sessions": [{"session_id": "s"}]}, "inspect": {"windows": [{"label": "uploader", "layers": [{"blocks": [pane(1), pane(2)]}]}, {"label": "Window ab12cd34", "layers": [{"blocks": [pane(1)]}]}, {"label": "", "layers": [{"blocks": [pane(3)]}]}]}}
        def ask(*a):
            return {"foreground": {"pid": 7} if a[3] == "b1" else None} if a[0] == "block" else said[a[1]]
        with mock.patch.object(t, "ask", ask):
            t.read()
        self.assertEqual(t.names, {7: "uploader"})
        with mock.patch.object(t, "ask", mock.Mock(side_effect=ValueError)):
            t.read()
        self.assertEqual(t.names, {7: "uploader"})

    def test_a_branch_says_what_it_is_about(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cp, "MAIN", d):
            os.makedirs(d + "/projects/x")
            with open(d + "/projects/x/abc.jsonl", "w") as f:
                f.write(json.dumps({"type": "custom-title", "customTitle": "Branched session (Branch 9)"}) + "\n" + json.dumps({"type": "user", "message": {"content": "Fix the login redirect"}}))
            self.assertEqual(cp.told("abc", "Branched session (Branch 9)"), "Fix the login redirect (Branch 9)")
            self.assertEqual(cp.told("abc", "My own name"), "My own name")
            self.assertEqual(cp.told("gone", "Branched session (Branch 2)"), "Branched session (Branch 2)")


class Mark(unittest.TestCase):
    def pick(self, shown, keys, want=None):
        """what choose() returns when these IDs are on the screen one after the other, and these keys come"""
        sc, shown, keys = mock.Mock(rows={}), iter(shown), iter(keys)
        sc.scr.getch = lambda: next(keys)
        at = {}
        return cp.choose(sc, list, lambda n: [([], {"id": i}) for i in next(shown)], lambda want: at.update(want=want),
                         lambda k: {"id": "to", "of": at["want"]} if k == ord("1") else False, want=want, esc=False)

    def test_no_key_acts_on_a_session_the_mark_went_to_by_itself(self):
        for key in (ord("1"), 10):
            self.assertIsNone(self.pick(["ab", "b", "b"], [-1, key, ord("q")]))             # the first one ended, no key pressed yet
            self.assertIsNone(self.pick(["abc", "abc", "ac", "ac"], [ord("j"), -1, key, ord("q")]))   # the marked one ended
            self.assertIsNone(self.pick(["bc", "bc"], [key, ord("q")], "a"))   # it ended while another screen was open
            got = self.pick(["abc", "abc", "abc"], [ord("j"), key])
            self.assertEqual(got.get("of") or got["id"], "b")


if __name__ == "__main__":
    unittest.main()
