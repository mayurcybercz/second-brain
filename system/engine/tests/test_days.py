"""Tests for temporary day pages (Constitution, Article 12).

Run from the brain root:  python -m unittest discover -s system/engine/tests -v
"""
import contextlib
import io
import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "system" / "engine"))

from brain import cli, days, repair  # noqa: E402
from brain.classify import Corpus  # noqa: E402
from brain.config import Brain  # noqa: E402
from brain.journal import Journal  # noqa: E402
from brain.organize import describe  # noqa: E402
from brain.taxonomy import Taxonomy  # noqa: E402
from brain.vault import Vault  # noqa: E402
from test_organize import NOW, Base  # noqa: E402

TODAY = NOW.date().isoformat()          # 2026-12-12
YESTERDAY = (NOW.date() - timedelta(days=1)).isoformat()


class DayBase(Base):
    def page(self, d=TODAY):
        return self.read(f"days/{d}.md")

    def day_step(self, now=NOW):
        brain = Brain(self.root, now=now)
        vault = Vault(brain)
        vault.sync_registry(None)
        return days.day_step(vault, Journal(brain))

    def write_day(self, d, status, today="", log="", notes="", habits=""):
        (self.root / "days" / f"{d}.md").write_text(
            f"---\nid: day-{d}\ntype: day\ntitle: Day {d}\nstatus: {status}\ndate: {d}\n"
            f"created: {d}T07:00:00+00:00\nupdated: {d}T07:00:00+00:00\nauthor: human\n---\n\n# Day {d}\n\n"
            f"## Habits\n\n{habits}\n## Today\n\n{today}\n## Log\n\n{log}\n## Notes\n\n{notes}", encoding="utf-8")


class Routing(DayBase):
    def test_today_tasks_and_logs_go_to_the_day_page_and_the_rest_stays(self):
        self.capture("Pay the electricity bill today")
        self.capture("Met Tom at the cafe, he suggested trying Obsidian Canvas")
        self.capture("Money follows attention")                          # no cue: unsure, so permanent
        self.capture("Wild garlic is best picked in April by the river")  # a fact: permanent
        self.capture("Buy a new laptop bag")
        self.capture("Call the bank about the card replacement tomorrow")
        report, vault = self.run_organize()
        page = self.page()
        self.assertIn("- [ ] Pay the electricity bill #money", page)
        self.assertIn("Met Tom at the cafe, he suggested trying Obsidian Canvas", page.split("## Log")[1])
        self.assertNotIn("Money follows attention", page)
        self.assertNotIn("Wild garlic", page)
        todo = self.read("worklists/to-do.md")
        self.assertIn("- [ ] Buy a new laptop bag", todo)
        self.assertIn("due:2026-12-13", todo)
        kinds = {f["title"]: f["kind"] for f in report["filed"]}
        self.assertEqual(kinds["Money follows attention"], "note")
        self.assertTrue(any("Money follows attention" in l and "check it" in l for l in describe(report)))
        self.assertEqual(kinds["Wild garlic is best picked in April by the river"], "note")

    def test_facts_and_to_dos_never_land_in_the_log(self):
        for text in ("Blood group is O positive", "Landlord's number 555 0142", "Tom owes me 200 euros",
                     "Today I need to call the plumber", "Had to reschedule the dentist, call them tomorrow"):
            self.capture(text)
        report, _ = self.run_organize()
        self.assertEqual([f["kind"] for f in report["filed"]], ["note", "note", "note", "task", "task"])

    def send_unsure_to_the_day_page(self):
        cfg = self.root / "system/config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace("unsure_to: note", "unsure_to: day"), encoding="utf-8")
        self.brain = Brain(self.root, now=NOW)

    def test_unsure_captures_can_go_to_the_log_and_say_so(self):
        self.send_unsure_to_the_day_page()
        self.capture("Money follows attention")
        self.capture("Met Tom at the cafe, he suggested trying Obsidian Canvas")
        report, _ = self.run_organize()
        self.assertIn("Money follows attention", self.page().split("## Log")[1])
        said = [l for l in describe(report) if "temporary page" in l]   # only the unsure one says so
        self.assertEqual(len(said), 1)
        self.assertIn("Money follows attention", said[0])

    def test_long_unsure_capture_stays_a_note(self):
        self.send_unsure_to_the_day_page()
        text = ("Wild garlic is best picked in April by the river, where the old mill path meets the "
                "water, before the flowers open, a small basket at a time, leaving at least half of every "
                "patch standing so that it comes back the next spring.")
        self.capture(text)
        report, vault = self.run_organize()
        self.assertEqual(report["filed"][0]["kind"], "note")

    def test_imported_captures_never_go_to_the_log(self):
        self.send_unsure_to_the_day_page()
        cid = self.capture("Money follows attention")
        p = self.root / "inbox" / f"{cid}.md"
        p.write_text(p.read_text(encoding="utf-8").replace("author: human\n", "author: human\nchannel: import\n"),
                     encoding="utf-8")
        report, _ = self.run_organize()
        self.assertEqual(report["filed"][0]["kind"], "note")

    def test_day_pages_never_shape_the_permanent_brain(self):
        self.capture("Met Tom at the cafe, he suggested trying Obsidian Canvas")
        self.capture("Felt drained after the long planning meeting with the vendor")
        self.run_organize()
        report, vault = self.run_organize()  # a second pass: labelling, growth, healing
        day = next(n for n in vault.live() if n.type == "day")
        self.assertNotIn("category", day.fm)
        self.assertNotIn("tags", day.fm)
        tax = Taxonomy(self.brain)
        for word in ("obsidian", "canvas", "vendor"):
            self.assertNotIn(word, tax.tags)
            self.assertNotIn(word, tax.categories)
        self.assertNotIn(day.id, Corpus(vault).docs)


class Opening(DayBase):
    def test_any_capture_on_a_new_day_closes_yesterday_and_opens_today(self):
        self.write_day(YESTERDAY, "open", today="- [ ] Call the plumber\n")
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["--root", str(self.root), "--now", NOW.isoformat(), "add", "Idea: a tiny sauna on the roof"])
        self.assertIn("- [ ] Call the plumber ↻1", self.page())
        self.assertIn("status: closed", self.page(YESTERDAY))


class Closing(DayBase):
    def test_open_tasks_carry_forward_then_move_to_a_worklist(self):
        self.write_day(YESTERDAY, "open", today="- [ ] Call the plumber\n- [ ] Return the library books ↻2\n"
                                                "- [x] Pay rent\n")
        report = self.day_step()
        self.assertEqual(report["carried"], ["Call the plumber"])
        self.assertEqual(report["moved"], ["Return the library books"])
        old = self.page(YESTERDAY)
        self.assertIn("status: closed", old)
        self.assertIn("- [>] Call the plumber\n", old)
        self.assertIn("- [>] Return the library books ↻2 → [[worklists/to-do|To do]]", old)
        self.assertIn("- [x] Pay rent", old)
        self.assertIn("- [ ] Call the plumber ↻1", self.page())
        self.assertIn("- [ ] Return the library books", self.read("worklists/to-do.md"))
        log = (self.root / "system/log").glob("*.jsonl")
        events = [json.loads(l) for f in log for l in f.read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(e["op"] == "carried_out" and "Y001" in e["detail"] for e in events))

    def test_day_step_is_idempotent(self):
        self.write_day(YESTERDAY, "open", today="- [ ] Call the plumber\n")
        self.day_step()
        snapshot = {p: p.read_bytes() for p in self.root.rglob("*.md")}
        report = self.day_step()
        self.assertEqual((report["closed"], report["carried"], report["moved"]), ([], [], []))
        self.assertEqual(snapshot, {p: p.read_bytes() for p in self.root.rglob("*.md")})

    def test_closed_pages_are_archived_after_30_days(self):
        old = (NOW.date() - timedelta(days=40)).isoformat()
        self.write_day(old, "closed", log="- 09:00 an old day\n")
        vault = Vault(self.brain)
        vault.sync_registry(None)
        vault.registry["nodes"][f"day-{old}"]["status_since"] = (NOW - timedelta(days=35)).isoformat()
        vault.save_registry()
        repair.run(Vault(self.brain), Journal(self.brain))
        self.assertTrue((self.root / "archive" / "days" / f"{old}.md").exists())
        self.assertFalse((self.root / "days" / f"{old}.md").exists())


class Keeping(DayBase):
    def test_keep_tag_files_a_line_into_the_permanent_brain_once(self):
        self.write_day(TODAY, "open", log="- 09:10 Met Ana, she recommended reading Deep Work by Cal Newport #keep\n"
                                          "- 18:30 Felt drained after the meeting\n")
        report, vault = self.run_organize()
        self.assertEqual(len(report["kept"]), 1)
        books = self.read("collections/books-to-read.md")
        self.assertIn("Deep Work", books)
        cap = next(n for n in vault.live() if n.type == "capture")
        self.assertEqual(cap.fm["channel"], "day page")
        self.assertNotIn("#keep", cap.body)
        report, _ = self.run_organize()
        self.assertEqual(report["kept"], [])
        self.assertEqual(sum(1 for n in Vault(self.brain).live() if n.type == "capture"), 1)
        self.assertIn("#keep", self.page())  # the owner's line is left as written


if __name__ == "__main__":
    unittest.main()
