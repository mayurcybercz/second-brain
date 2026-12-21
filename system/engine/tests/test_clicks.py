"""Tests for clicks made on the visual page (system/page/events.jsonl)."""
import unittest
from datetime import timedelta

from test_organize import NOW, Base

from brain import clicks, days, habits
from brain.cli import cycle
from brain.config import Brain
from brain.journal import Journal
from brain.vault import Vault

TODAY = NOW.date().isoformat()


class Clicks(Base):
    def setUp(self):
        super().setUp()
        self.capture("habit: meditate 10 min every morning")
        self.capture("Gym 3 times a week")
        self.run_organize()
        self.ids = {n.title: n.id for n in Vault(self.brain).live()}
        self.k = 0

    def click(self, **ev):
        self.k += 1
        ev = {"id": f"e{self.k}", "at": f"{TODAY}T21:00:00+00:00", "date": TODAY, **ev}
        clicks.record(self.brain, ev)

    def consume(self):
        vault = Vault(self.brain)
        return clicks.consume(vault, Journal(self.brain)), vault

    def page(self, day=TODAY):
        return self.read(f"days/{day}.md")

    def test_tick_undo_and_only_once(self):
        med = self.ids["Meditate 10 min"]
        self.click(do="habit", node=med, state="done")
        report, vault = self.consume()
        self.assertEqual((report["applied"], report["failed"]), (1, []))
        self.assertIn("- [x] [[habits/meditate-10-min|Meditate 10 min]]", self.page())
        self.assertEqual(self.consume()[0]["applied"], 0)       # never applied twice
        self.click(do="habit", node=med, state="open")
        self.consume()
        self.assertIn("- [ ] [[habits/meditate-10-min|Meditate 10 min]]", self.page())

    def test_a_flexible_habit_counts_up_in_the_week(self):
        gym = self.ids["Gym"]
        for back in (1, 0):     # yesterday, then today
            self.click(do="habit", node=gym, state="done", date=(NOW.date() - timedelta(days=back)).isoformat())
        _, vault = self.consume()
        stats = {s.node.id: s for s in habits.compute(vault)}
        self.assertEqual(stats[gym].this_week, 2)

    def test_add_tasks(self):
        self.click(do="add", text="Call the plumber")
        self.click(do="add", text="Pay rent on 25 December")
        self.consume()
        self.assertIn("- [ ] Call the plumber", self.page())
        self.assertNotIn("Pay rent", self.page())
        todo = self.read("worklists/to-do.md")
        self.assertIn("- [ ] Pay rent on 25 December due:2026-12-25", todo)
        wl = next(n.id for n in Vault(self.brain).live() if n.type == "worklist")
        self.click(do="add", node=wl, text="Oat\nmilk")           # a line break cannot add a second line
        self.click(do="tick", node=wl, text="Oat milk", state="done")
        self.click(do="tick", text="Call the plumber", state="done")
        self.assertEqual(self.consume()[0]["failed"], [])
        self.assertIn(f"- [x] Oat milk done:{TODAY}", self.read("worklists/to-do.md"))
        self.assertIn("- [x] Call the plumber", self.page())
        self.click(do="tick", node=wl, text="Oat milk", state="open")
        self.consume()
        self.assertIn("- [ ] Oat milk\n", self.read("worklists/to-do.md"))

    def test_a_click_from_a_day_without_the_engine_still_counts(self):
        med = self.ids["Meditate 10 min"]
        self.click(do="habit", node=med, state="done")
        self.click(do="add", text="Return the books")
        later = Brain(self.root, now=NOW + timedelta(days=1))
        cycle(later, "daily", quiet=True)
        self.assertIn("- [x] [[habits/meditate-10-min", self.page())
        tomorrow = self.page((NOW.date() + timedelta(days=1)).isoformat())
        self.assertIn("- [ ] Return the books ↻1", tomorrow)

    def test_yesterday_still_closes_when_a_click_opened_today(self):
        self.click(do="add", text="Return the books")
        self.consume()
        later = Brain(self.root, now=NOW + timedelta(days=1))
        tomorrow = (NOW.date() + timedelta(days=1)).isoformat()
        self.click(do="habit", node=self.ids["Gym"], state="done", date=tomorrow)
        vault = Vault(later)
        clicks.consume(vault, Journal(later))
        self.assertTrue(days.open_today(vault, Journal(later)))
        self.assertIn("status: closed", self.page())
        self.assertIn("- [ ] Return the books ↻1", self.page(tomorrow))
        self.assertIn("- [x] [[habits/gym|Gym]]", self.page(tomorrow))
        self.assertFalse(days.open_today(Vault(later), Journal(later)))

    def test_bad_lines_are_passed_over(self):
        clicks.record(self.brain, {"do": "add"})      # no text
        with open(clicks.path(self.brain), "a", encoding="utf-8") as f:
            f.write('not json\n[1]\n{"id":"x","do":"delete","node":"y"}\n{"id":"z","do":"habit","node":"nope","date":"2026-12-12","state":"done"}\n')
        self.click(do="tick", text="No such task", state="done")
        self.click(do="habit", node=self.ids["Gym"], state="done", date="2020-01-01")
        self.click(do="add", text="Still works")
        report, _ = self.consume()
        self.assertEqual((report["applied"], len(report["failed"])), (1, 7))
        self.assertIn("- [ ] Still works", self.page())
        self.assertEqual(self.consume()[0]["applied"], 0)


if __name__ == "__main__":
    unittest.main()
