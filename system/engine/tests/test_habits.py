"""Tests for habits: creation, check-ins, stats from day pages, checks H001-H004.

Run from the brain root:  python -m unittest discover -s system/engine/tests -v
"""
import shutil
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "system" / "engine"))

from brain import cli, clicks, days, derive, habits, proposals, ui  # noqa: E402
from brain.classify import HeuristicClassifier  # noqa: E402
from brain.config import Brain  # noqa: E402
from brain.demo import build  # noqa: E402
from brain.journal import Journal  # noqa: E402
from brain.lint import lint  # noqa: E402
from brain.vault import Vault  # noqa: E402
from test_engine import NOW as DEMO_NOW  # noqa: E402
from test_organize import NOW, Base  # noqa: E402

TODAY = NOW.date().isoformat()


class Creating(Base):
    def test_habits_are_recognized(self):
        clf = HeuristicClassifier(Vault(self.brain))
        med = clf.classify("habit: meditate 10 min every morning at 7am")
        self.assertEqual((med.kind, med.title, med.recurrence), ("habit", "Meditate 10 min", "every day at 07:00"))
        gym = clf.classify("Gym 3 times a week")
        self.assertEqual((gym.kind, gym.title, gym.per_week), ("habit", "Gym", 3))
        read = clf.classify("Read 20 pages before bed every night")
        self.assertEqual((read.kind, read.title, read.cue), ("habit", "Read 20 pages", "before bed"))
        self.assertEqual(clf.classify("Yoga class every Tuesday and Thursday at 7pm").kind, "schedule")
        self.assertEqual(clf.classify("Team standup every weekday at 9:30").kind, "schedule")

    def test_new_habit_lands_on_todays_open_page(self):
        self.capture("Pay the electricity bill today")       # makes today's page
        self.capture("habit: meditate 10 min every morning after coffee")
        self.capture("Gym 3 times a week")
        _, vault = self.run_organize()
        med = self.fm("habits/meditate-10-min.md")
        self.assertEqual((med["status"], med["recurrence"], med["cue"], med["start"]),
                         ("building", "every day", "after coffee", TODAY))
        self.assertEqual(self.fm("habits/gym.md")["per_week"], 3)
        page = self.read(f"days/{TODAY}.md")
        self.assertIn("- [ ] [[habits/meditate-10-min|Meditate 10 min]]", page)
        self.assertIn("- [ ] [[habits/gym|Gym]] · 3 a week", page)


class Streaks(unittest.TestCase):
    """d done, m missed, s skipped, - no page or not due; the last letter is today."""
    def stats(self, marks, per_week=None):
        today = NOW.date()          # a Saturday
        names = {"d": "done", "m": "missed", "s": "skipped", "p": "pending"}
        recs = [habits.Record(today - timedelta(days=len(marks) - 1 - i), names[c]) for i, c in enumerate(marks) if c != "-"]
        return habits.Stats(node=None, records=recs, long=recs, per_week=per_week, timed=False, day_n=len(marks))

    def run_of(self, marks, per_week=None, done=None):
        r = habits.streak(self.stats(marks, per_week), NOW.date(), done)
        return r["now"], r["best"]

    def told(self, marks, per_week=None, done=None):
        return habits.history(self.stats(marks, per_week), NOW.date(), done)

    def test_days(self):
        self.assertEqual(self.run_of("dddp"), (3, 3))
        self.assertEqual(self.run_of("dddp", done=True), (4, 4))
        self.assertEqual(self.run_of("dddd", done=False), (3, 3))       # the tick taken back
        self.assertEqual(self.run_of("ddmddp"), (2, 2))
        self.assertEqual(self.run_of("dddddmp"), (0, 5))
        self.assertEqual(self.run_of("dds-dp"), (3, 3))                 # a skip, or a day with the computer off, only pauses it
        self.assertEqual(self.run_of("p"), (0, 0))

    def test_weeks(self):
        full, short = "dmdmdmd", "dmmmmmm"                              # 4 and 1 of 7, Monday to Sunday
        self.assertEqual(self.run_of(full + full + "dmdmmp", 4), (2, 2))
        self.assertEqual(self.run_of(full + full + "dmddmp", 4, True), (3, 3))      # this week counts once it is reached
        self.assertEqual(self.run_of(full + full + short + "mmmmmp", 4), (0, 2))
        self.assertEqual(self.run_of("mm" + full + "mmmmmp", 4), (1, 1))            # it began on a Saturday
        self.assertEqual(self.run_of(full + "sssssss" + full + "mmmmmp", 4), (2, 2))

    def test_the_longest_ones_with_their_dates(self):
        ago = lambda n: (NOW.date() - timedelta(days=n)).isoformat()
        h = self.told("ddddmddsdmdp")
        self.assertEqual(h["top"], [[4, ago(11), ago(8), False], [3, ago(6), ago(3), False], [1, ago(1), ago(1), True]])      # the skipped day is inside, not counted
        self.assertEqual(self.told("ddddmddsdmdp", done=True)["top"][2], [2, ago(1), ago(0), True])
        self.assertEqual(h["share"], 73)                    # 8 of 11: a skipped day counts as due here, as in "8 of last 11"
        self.assertIn("4 more days and this is your longest streak ever", h["say"])
        self.assertIn("4 days in a row before", self.told("ddddmp")["say"])
        self.assertIn("first day starts now", self.told("p")["say"])
        week = self.told("ddddddd" * 2 + "mmmmmmm" + "ddddddd" + "mmmmmp", 4)
        self.assertEqual([r[0] for r in week["top"]], [2, 1]); self.assertEqual(week["low"], None)

    def test_the_weekday_that_fails(self):
        h = self.told(("ddddddm" * 6)[:-1] + "p")           # ends on a Saturday: the last letter of each seven is one too
        self.assertEqual((h["low"], h["week"][5]), (5, 0))
        self.assertTrue(h["say"].startswith("Saturdays are the weak spot."), h["say"]); self.assertEqual(h["week"][0], 100)
        self.assertEqual(self.told("ddddddp")["week"], [])      # a week says nothing about weekdays yet

    def test_the_days_as_letters(self):
        self.assertEqual(habits.ribbon(self.stats("ddm-sdp"), NOW.date()), "ddm.sdp")
        self.assertEqual(len(habits.ribbon(self.stats("d" * 600), NOW.date())), 401)


class InFocus(Base):
    def test_a_star_shows_the_streak_everywhere(self):
        self.capture("habit: meditate 10 min every morning")
        self.run_organize()
        vault = Vault(self.brain)
        med = next(n for n in vault.live() if n.type == "habit")
        clicks.record(self.brain, {"do": "focus", "node": med.id, "state": "on"})
        clicks.record(self.brain, {"do": "habit", "node": med.id, "date": TODAY, "state": "done"})
        clicks.record(self.brain, {"do": "focus", "node": med.id, "state": "maybe"})
        report = clicks.consume(vault, Journal(self.brain))
        self.assertEqual((report["applied"], len(report["failed"])), (2, 1))
        vault = Vault(self.brain)
        self.assertEqual([f for f in lint(vault) if f.node_id == med.id and f.severity != "info"], [])
        d = derive.Deriver(vault, [], Journal(self.brain))
        row = ui.Page(d).habits()[0]
        self.assertEqual((row["star"], row["run"][0]["now"], row["run"][1]["now"], len(row["dots"])), (True, 0, 1, 36))
        derive.generate(vault, [], Journal(self.brain))
        self.assertIn("1 day in a row (best 1)", self.read("derived/habits.md"))
        clicks.record(self.brain, {"do": "focus", "node": med.id, "state": "off"})
        clicks.consume(vault, Journal(self.brain))
        self.assertNotIn("focus", self.fm(str(Vault(self.brain).by_id[med.id].path)))


class CheckingIn(Base):
    def setUp(self):
        super().setUp()
        self.capture("habit: meditate 10 min every morning")
        self.capture("Gym 3 times a week")
        self.run_organize()

    def test_done_and_skipped_are_ticked_on_todays_page(self):
        self.capture("meditated")
        self.capture("skipped gym, late meeting at work")
        report, _ = self.run_organize()
        self.assertEqual([(c["habit"], c["state"]) for c in report["checked"]],
                         [("Meditate 10 min", "done"), ("Gym", "skipped")])
        self.assertEqual(report["filed"], [])
        page = self.read(f"days/{TODAY}.md")
        self.assertIn("- [x] [[habits/meditate-10-min|Meditate 10 min]]", page)
        self.assertIn("- [-] [[habits/gym|Gym]] · 3 a week — skipped gym, late meeting at work", page)
        stats = {s.node.title: s for s in habits.compute(Vault(self.brain))}
        self.assertEqual(stats["Meditate 10 min"].today, "done")
        self.assertEqual(stats["Gym"].today, "skipped")

    def test_captures_that_only_mention_a_habit_are_filed_not_ticked(self):
        self.capture("habit: read 20 pages every night")
        self.capture("Book: Deep Work by Cal Newport")
        self.run_organize()
        self.capture("finished reading Deep Work")          # news about the book
        self.capture("Read the lease agreement today")      # a task
        self.capture("Fixed the gym membership issue")      # something else entirely
        report, _ = self.run_organize()
        self.assertEqual(report["checked"], [])
        self.assertIn("- [x] Deep Work by Cal Newport", self.read("collections/books-to-read.md"))
        self.assertIn("- [ ] Read the lease agreement", self.read(f"days/{TODAY}.md"))

    def test_natural_check_ins(self):
        vault = Vault(self.brain)
        for text, want in {"went to the gym": ("Gym", "done"), "gym done": ("Gym", "done"),
                           "had a great gym session with Ana": ("Gym", "done"),
                           "I didn't meditate today": ("Meditate 10 min", "skipped"),
                           "missed the gym because of rain": ("Gym", "skipped")}.items():
            hit = days.match_checkin(vault, text)
            self.assertEqual((hit[0].title, hit[1]) if hit else None, want, text)

    def test_skip_reasons_group_however_they_were_written(self):
        for text in ("late meeting", "skipped gym, late meeting", "didn't go to the gym because of late meeting"):
            self.assertEqual(habits.skip_reason(text), "late meeting", text)
        self.assertEqual(habits.skip_reason("skipped gym"), "")

    def test_progress_words_are_not_check_ins(self):
        self.capture("paused meditating for now")
        report, vault = self.run_organize()
        self.assertEqual(report["checked"], [])
        self.assertEqual(vault.by_id[self.fm("habits/meditate-10-min.md")["id"]].status, "paused")


class FromTheDemo(unittest.TestCase):
    """The demo brain has a month of day pages with a pattern for each habit."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = build(self.tmp / "brain", ROOT, now=DEMO_NOW, git=False)
        self.brain = Brain(self.root, now=DEMO_NOW)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def stats(self):
        return {s.node.id: s for s in habits.compute(Vault(self.brain))}

    def test_stats_read_from_day_pages(self):
        s = self.stats()
        med, read, stretch, gym = s["d-h-med"], s["d-h-read"], s["d-h-str"], s["d-h-gym"]
        self.assertGreaterEqual(med.adherence(30), 0.9)
        self.assertTrue(med.ready)
        self.assertGreaterEqual(read.misses_in_row, 2)
        self.assertEqual(read.weak_day[0], "Mondays")
        self.assertIn("late meeting", read.reasons)
        self.assertTrue(stretch.struggling)
        self.assertEqual(gym.per_week, 3)
        self.assertEqual(gym.misses_in_row, 1)
        self.assertEqual([x.node.id for x in habits.focus(list(s.values()), self.brain)][0], "d-h-str")
        self.assertTrue(med.timed and read.timed and not stretch.timed)
        # advice is specific to the habit, not "you missed it"
        self.assertIn("late meeting", read.suggestion)
        self.assertIn("minimum:", stretch.suggestion)

    def test_habit_checks(self):
        found = {(f.code, f.node_id) for f in lint(Vault(self.brain))}
        self.assertIn(("H001", "d-h-read"), found)
        self.assertIn(("H003", "d-h-str"), found)
        self.assertIn(("H004", "d-h-med"), found)
        self.assertEqual([n for c, n in found if c == "H002"], ["d-h-gym"])  # the newest of four

    def test_established_is_proposed_once_and_needs_you(self):
        vault = Vault(self.brain)
        vault.sync_registry(None)
        made = habits.propose_established(vault, Journal(self.brain))
        self.assertEqual(len(made), 1)
        self.assertEqual(habits.propose_established(Vault(self.brain), Journal(self.brain)), [])
        summary = proposals.process(Vault(self.brain), Journal(self.brain))
        self.assertIn(made[0], [p for p, _ in summary["held"]])  # habits are human-owned
        self.assertEqual(Vault(self.brain).by_id["d-h-med"].status, "building")

    def test_renamed_habit_keeps_its_history(self):
        before = self.stats()["d-h-str"].windows[30]
        vault = Vault(self.brain)
        vault.sync_registry(None)
        (self.root / "habits/stretch.md").rename(self.root / "habits/morning-stretch.md")
        vault = Vault(self.brain)
        vault.sync_registry(None)
        self.assertEqual(self.stats()["d-h-str"].windows[30], before)

    def test_weekly_cycle_closes_the_day_and_writes_the_views(self):
        result = cli.cycle(self.brain, "weekly", quiet=True)
        day = result["day"]
        self.assertEqual(day["carried"], ["Call the plumber about the leak"])
        self.assertEqual(day["moved"], ["Return the library books"])
        self.assertEqual(len(day["proposed"]), 1)
        self.assertIn("Deep Work", (self.root / "collections/books-to-read.md").read_text(encoding="utf-8"))
        today = (self.root / "derived/today.md").read_text(encoding="utf-8")
        self.assertIn("Meditate 10 min", today)
        self.assertIn("Call the plumber about the leak ↻1", today)
        hab = (self.root / "derived/habits.md").read_text(encoding="utf-8")
        self.assertIn("## Focus here", hab)
        self.assertIn("Stretch", hab.split("## All habits")[0])
        self.assertIn("4 habits at once", hab)
        review = (self.root / "derived/weekly-review.md").read_text(encoding="utf-8")
        for heading in ("### Habits", "### Carried too many times", "### This week's log"):
            self.assertIn(heading, review)
        now = (self.root / "derived/now.md").read_text(encoding="utf-8")
        self.assertIn("## Habits: focus here", now)
        snapshot = {p: p.read_bytes() for p in (self.root / "days").rglob("*.md")}
        cli.cycle(Brain(self.root, now=DEMO_NOW), "daily", quiet=True)
        self.assertEqual(snapshot, {p: p.read_bytes() for p in (self.root / "days").rglob("*.md")})


if __name__ == "__main__":
    unittest.main()
