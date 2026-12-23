"""Going live: what is due and when, what happens when something goes wrong, and what Windows is told."""
import os
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from unittest import mock

from test_organize import Base

from brain import ai, backup, cli, days, helper, live
from brain.config import Brain
from brain.lock import turn
from brain.vault import Vault

WORKS, BACKS_UP = live.works, live.backs_up     # the real ones: most tests here put others in their place
NS = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"


def at(day, hour, minute=0):                    # 14 Dec 2026 is a Monday, 19 Dec a Saturday
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


class Live(Base):
    def setUp(self):
        super().setUp()
        self.go_to(at(14, 17))
        for target, value in ((helper, "start"), (ai, "card_busy"), (live, "_step_back")):
            p = mock.patch.object(target, value, return_value={"start": "http://x/", "card_busy": False}.get(value))
            setattr(self, value.strip("_"), p.start())
            self.addCleanup(p.stop)
        self.made = []
        p = mock.patch.object(backup, "make", side_effect=lambda b, w: self.made.append(b.clock.now()))
        self.make = p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(live, "backs_up", return_value=True)
        self.backs_up = p.start()
        self.addCleanup(p.stop)
        backup.remember(self.brain, checked="2026-12-14T10:00:00+00:00")

    def go_to(self, now):
        self.now = now
        self.brain = Brain(self.root, now=now)

    def switch(self):
        live.remember(self.brain, on=self.now.isoformat())

    def look(self, now=None):
        if now:
            self.go_to(now)
        return live.run(lambda: Brain(self.root, now=self.now))


class Due(Live):
    def test_nothing_runs_until_it_is_switched_on(self):
        self.assertEqual(self.look(at(14, 22))["why"], "this brain is not live")
        self.assertEqual(live.start(self.brain), [])
        self.start.assert_not_called()
        self.assertEqual(self.made, [])

    def test_a_day_and_a_week(self):
        self.switch()
        self.assertEqual(self.look()["did"], ["today's page"])          # switched on at five: tonight is still to come
        self.assertEqual(self.look(at(14, 21, 0))["why"], "nothing is due")
        self.assertEqual(self.look(at(14, 21, 30))["did"], ["the upkeep", "the backup"])
        self.assertEqual(self.look(at(14, 22, 0))["why"], "nothing is due")
        self.assertEqual(self.look(at(15, 5, 30))["why"], "nothing is due")     # up late: the new day starts at six
        self.assertEqual(self.look(at(15, 6, 0))["did"], ["today's page"])
        self.assertIsNotNone(days.find_day(Vault(self.brain), self.now.date()))
        for d in (15, 16, 17, 18):
            self.assertIn("the upkeep", self.look(at(d, 21, 30))["did"])
        self.look(at(19, 6))
        self.assertEqual(self.look(at(19, 21, 30))["did"], ["the upkeep with the weekly review", "the backup"])
        self.assertTrue(list((self.root / "derived").glob("*eekly*")))
        self.assertEqual(self.look(at(19, 22))["why"], "nothing is due")

    def test_what_was_missed_is_made_up_for_once(self):
        self.switch()
        self.look()
        # off from Monday evening until Sunday noon: one upkeep, and it is the weekly one
        self.assertEqual(self.look(at(20, 12))["did"], ["today's page", "the upkeep with the weekly review", "the backup"])
        self.assertEqual(self.look(at(20, 12, 30))["why"], "nothing is due")
        self.assertEqual(self.look(at(20, 21, 30))["did"], ["the upkeep", "the backup"])

    def test_without_a_backup_nothing_is_missing(self):
        self.backs_up.side_effect = BACKS_UP
        self.switch()
        self.look()
        self.assertEqual(self.look(at(14, 21, 30)), {"did": ["the upkeep"], "failed": {}, "why": ""})
        self.assertEqual((self.made, live.status(self.brain)["problem"]), ([], False))
        self.assertEqual(self.look(at(14, 22))["why"], "nothing is due")

    def test_the_newest_backup_is_tested_once_a_month(self):
        self.switch()
        with mock.patch.object(backup, "check", return_value={"errors": 0, "name": "x"}) as check:
            self.look(at(14, 21, 30))
            check.assert_not_called()
            backup.remember(self.brain, checked="2026-11-10T10:00:00+00:00")
            self.assertIn("the test of the newest backup", self.look(at(15, 21, 30))["did"])
            self.assertEqual(len(self.made), 2)
            check.side_effect = backup.Trouble("the file is damaged")
            self.assertEqual(list(self.look(at(16, 21, 30))["failed"]), ["the test of the newest backup"])
            self.assertIsNone(backup.state(self.brain)["sig"])
            check.side_effect = None
            self.assertEqual(self.look(at(16, 22))["did"], ["the backup", "the test of the newest backup"])     # a new copy, tested again

    def test_times_in_the_settings(self):
        self.assertEqual([live.clock(v) for v in ("21:30", "6:05", 1290)], [(21, 30), (6, 5), (21, 30)])
        for bad in ("25:00", "half nine", "", None, -5):
            with self.assertRaises(ValueError):
                live.clock(bad)
        self.brain.config["live"] = {"weekly": "someday"}
        with self.assertRaises(ValueError):
            live.config(self.brain)


class Trouble(Live):
    def test_a_game_goes_first_and_nothing_is_lost(self):
        self.switch()
        self.look()
        self.card_busy.return_value = True
        self.assertIn("game", self.look(at(14, 21, 30))["why"])
        self.assertEqual(self.made, [])
        self.assertTrue(self.start.called)                              # the phone can still reach the brain
        self.card_busy.return_value = False
        self.assertEqual(self.look(at(14, 23, 0))["did"], ["the upkeep", "the backup"])

    def test_one_that_fails_does_not_stop_the_others_and_is_tried_again(self):
        self.switch()
        self.look()
        with mock.patch.object(cli, "cycle", side_effect=RuntimeError("words from a private note")):
            r = self.look(at(14, 21, 30))
        self.assertEqual((list(r["failed"]), r["did"]), (["the upkeep"], ["the backup"]))
        said = live.status(self.brain)
        self.assertTrue(said["problem"])
        self.assertNotIn("private", repr(said))                         # the page and the phone get no reasons
        self.assertEqual(self.look(at(14, 22, 0))["did"], ["the upkeep"])
        self.assertFalse(live.status(self.brain)["problem"])

    def test_drive_closed_tonight(self):
        self.switch()
        self.look()
        self.make.side_effect = backup.Trouble("Google Drive is not running on this computer.")
        self.assertEqual(list(self.look(at(14, 21, 30))["failed"]), ["the backup"])
        self.make.side_effect = None
        self.assertEqual(self.look(at(14, 22, 0))["did"], ["the backup"])

    def test_two_looks_at_once(self):
        self.switch()
        ran = []
        with mock.patch.object(live, "turn", side_effect=TimeoutError):
            ran = self.look(at(14, 21, 30))
        self.assertEqual((ran["did"], ran["why"]), ([], "it is already at work"))
        with turn(self.brain, "live.lock", 0), turn(self.brain, "writer.lock", 0):
            pass                                                        # different locks never wait for each other


class Staying(Live):
    def test_the_helper_stays_while_live(self):
        s = helper.settings(self.brain)
        server = helper.Server((helper.HOST, 0), s["key"], helper.Keeper(lambda: self.brain))
        self.addCleanup(server.server_close)
        self.assertEqual(server.patience(), helper.IDLE_TICKS)
        self.switch()
        self.assertEqual(server.patience(), helper.ALWAYS)

    def test_the_state_stays_on_this_pc(self):
        self.assertIn("/".join(live.STATE), backup.SKIP_FILES)
        ignored = (self.root / ".gitignore")
        for text in ([ignored.read_text(encoding="utf-8")] if ignored.exists() else []):
            self.assertIn("system/state/live.json", text)


class Windows(Live):
    def test_the_two_tasks(self):
        for job, trigger in (("start", "LogonTrigger"), ("run", "TimeTrigger")):
            x = ET.fromstring(live.sheet(self.brain, job).split("\n", 1)[1])
            self.assertEqual([t.tag for t in x.find(NS + "Triggers")], [NS + trigger])
            words = x.find(f"{NS}Actions/{NS}Exec/{NS}Arguments").text
            self.assertTrue(words.endswith(f'--root "{self.root.resolve()}" live {job}'), words)
            say = lambda k: x.find(f"{NS}Settings/{NS}{k}").text
            self.assertEqual((say("StartWhenAvailable"), say("DisallowStartIfOnBatteries")), ("true", "false"))
            self.assertEqual(x.find(f"{NS}Principals/{NS}Principal/{NS}RunLevel").text, "LeastPrivilege")
        self.assertRegex(x.find(f"{NS}Triggers/{NS}TimeTrigger/{NS}StartBoundary").text, r"T21:30:00$")

    def test_each_brain_has_its_own(self):
        other = Brain(self.root, now=self.now)
        other.root = self.root.parent / "another"
        self.assertFalse(set(live.tasks(self.brain).values()) & set(live.tasks(other).values()))

    def test_elsewhere_it_says_so(self):
        with mock.patch.object(live, "WINDOWS", False), mock.patch.object(live, "schtasks") as asked, mock.patch.object(helper, "ask"):
            with self.assertRaisesRegex(ValueError, "Windows only.*crontab.*README"):
                live.switch_on(self.brain)
            self.assertFalse(live.switch_off(self.brain))
        self.assertEqual((asked.called, live.on(self.brain)), (False, False))

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_on_and_off(self):
        have = {}

        def windows(what, *a):
            name = a[a.index("/tn") + 1]
            if what == "/create":
                if self.refuse and have:
                    raise ValueError("Windows' Task Scheduler said: Access is denied.")
                have[name] = True
            elif name not in have:
                raise ValueError("no such task")
            elif what == "/delete":
                del have[name]
            return "ok"
        with mock.patch.object(live, "schtasks", side_effect=windows), mock.patch.object(helper, "ask"):
            self.refuse = True
            with self.assertRaises(ValueError):
                live.switch_on(self.brain)
            self.assertEqual((have, live.on(self.brain)), ({}, False))       # all of it or nothing
            self.refuse = False
            live.switch_on(self.brain)
            self.assertEqual((len(have), live.on(self.brain)), (2, True))
            since = live.state(self.brain)["on"]
            self.go_to(at(15, 12))
            live.switch_on(self.brain)                                       # again: repairs the tasks, forgets nothing
            self.assertEqual(live.state(self.brain)["on"], since)
            self.assertTrue(live.switch_off(self.brain))
            self.assertEqual((have, live.on(self.brain)), ({}, False))
            self.assertFalse(live.switch_off(self.brain))
            with self.assertRaises(ValueError):
                live.now(self.brain)



class Programs(Live):
    """Tailscale and Google Drive, on a computer that has only just been started."""
    def setUp(self):
        super().setUp()
        p = self.root / "system/config.yaml"
        p.write_text(p.read_text(encoding="utf-8").replace("  open: []", "  open: [tailscale, google drive]"), encoding="utf-8")
        self.go_to(self.now)
        self.switch()
        self.open, self.there, self.sound = set(), True, True       # what is open, is there a taskbar, does Tailscale work when it is open
        name = lambda found: found[0].rsplit("\\", 1)[-1].rsplit("/", 1)[-1][:-4]
        self.go = mock.Mock(side_effect=lambda found, **k: (self.open.add(name(found)), mock.Mock(**{"poll.return_value": None}))[1])
        for target, value, new in (
                (live, "program", lambda n: [f"C:/p/{n}.exe", "-x"]), (live, "running", lambda exe: exe[:-4] in self.open),
                (live, "works", lambda n, found: n in self.open and (self.sound or n != "tailscale")),
                (live, "taskbar", lambda: self.there), (live.time, "sleep", mock.Mock()), (live.subprocess, "Popen", self.go)):
            p = mock.patch.object(target, value, new)
            p.start()
            self.addCleanup(p.stop)

    def test_only_what_is_not_open_yet_is_opened(self):
        self.open = {"google drive"}
        self.assertEqual(live.start(self.brain), ["tailscale"])
        self.assertEqual(live.start(self.brain), [])
        self.assertEqual(self.go.call_count, 1)

    def test_it_waits_for_the_taskbar(self):
        """It happened: Windows started this in the same second in which it signed somebody in, and Tailscale gave up without a taskbar."""
        answers = iter([False] * 20)
        with mock.patch.object(live, "taskbar", side_effect=lambda: next(answers, True)) as asked:
            self.go.side_effect = lambda found, **k: (self.assertEqual(asked.call_count, 21), self.open.update(("tailscale", "google drive")), mock.Mock())[2]
            live.start(self.brain)
        self.assertTrue(self.go.called)
        self.assertFalse(live.status(self.brain)["problem"])

    def test_what_did_not_come_up_is_tried_again_and_the_page_says_so(self):
        self.there = False
        self.assertEqual(live.start(self.brain), [])
        self.go.assert_not_called()
        self.assertTrue(live.status(self.brain)["problem"])
        self.there = True
        self.look(at(14, 5))                                                # nothing else is due that early
        self.assertEqual(self.open, {"tailscale", "google drive"})
        self.assertFalse(live.status(self.brain)["problem"])

    def test_one_that_only_shows_an_error_is_closed_again(self):
        self.sound = False
        made = []
        opens = self.go.side_effect
        self.go.side_effect = lambda found, **k: (made.append(opens(found, **k)), made[-1])[1]
        self.assertEqual(live.start(self.brain), ["google drive"])
        self.assertTrue(made[0].terminate.called)
        self.assertEqual(live.state(self.brain)["missing"], ["tailscale"])

    def test_tailscale_works_only_when_it_is_open_and_connected(self):
        for is_open, says, ok in ((True, b'{"BackendState": "Running"}', True), (True, b'{"BackendState": "NoState"}', False),
                                  (False, b'{"BackendState": "Running"}', False), (True, b"", False)):
            with mock.patch.object(live, "running", return_value=is_open), \
                    mock.patch.object(live.subprocess, "run", return_value=mock.Mock(stdout=says)):
                self.assertEqual(WORKS("tailscale", ["C:/p/tailscale-ipn.exe"]), ok, says)

    def test_it_opens_nothing_unless_you_ask(self):
        self.brain.config["live"]["open"] = []
        self.assertEqual(live.start(self.brain), [])
        self.go.assert_not_called()

    def test_what_you_close_stays_closed(self):
        live.start(self.brain)
        self.open.clear()
        self.look(at(14, 22))
        self.assertEqual((self.open, self.go.call_count), (set(), 2))


if __name__ == "__main__":
    unittest.main()
