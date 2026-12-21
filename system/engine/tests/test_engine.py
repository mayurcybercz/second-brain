"""End-to-end tests for the maintenance engine.

Run from the brain root:  python3 -m unittest discover -s system/engine/tests -v
"""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "system" / "engine"))

from brain import brief, derive, proposals, repair  # noqa: E402
from brain.config import Brain  # noqa: E402
from brain.demo import build  # noqa: E402
from brain.journal import Journal  # noqa: E402
from brain.lint import lint  # noqa: E402
from brain.model import parse_markdown, render_markdown  # noqa: E402
from brain.util import Clock  # noqa: E402
from brain.schedule import RecurrenceError, expand, parse_rule  # noqa: E402
from brain.vault import Vault  # noqa: E402
from brain.worklist import parse_items, sweep_done  # noqa: E402

NOW = datetime(2026, 12, 12, 21, 46, tzinfo=ZoneInfo("Europe/Lisbon"))


class TimeZones(unittest.TestCase):
    def test_no_zone_named_means_the_one_of_this_computer(self):
        clock = Clock("")
        for month in (1, 7):                                    # winter and summer
            here = datetime(2026, month, 15, 12, 0, tzinfo=clock.tz)
            self.assertEqual(here.utcoffset(), datetime(2026, month, 15, 12, 0).astimezone().utcoffset())
            self.assertEqual(here.astimezone(timezone.utc).astimezone(clock.tz), here)
            self.assertEqual(datetime(2026, month, 15, 12, 0, tzinfo=timezone.utc).astimezone(clock.tz).replace(tzinfo=None),
                             datetime(2026, month, 15, 12, 0, tzinfo=timezone.utc).astimezone().replace(tzinfo=None))
        self.assertLess(abs(clock.now() - datetime.now(timezone.utc)), timedelta(seconds=5))
        self.assertEqual(clock.today(), date.today())

    def test_a_named_zone_is_used(self):
        self.assertEqual(Clock("Asia/Tokyo", fixed=NOW).now().isoformat(), "2026-12-13T06:46:00+09:00")
        with self.assertRaises(SystemExit):
            Clock("Middle/Earth")


class DemoBrain(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = build(self.tmp / "brain", ROOT, now=NOW, git=False)
        self.brain = Brain(self.root, now=NOW)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def codes(self, findings, cls=None):
        return sorted({f.code for f in findings if cls is None or f.cls == cls})

    # ------------------------------------------------------------ detection
    def test_lint_finds_every_planted_defect(self):
        found = self.codes(lint(Vault(self.brain)))
        for code in ["F002", "F003", "F004", "F007", "F009", "L001", "L003", "L006", "L007",
                     "Q001", "R001", "R002", "S002", "T001", "T003", "T004", "T005", "W001", "X001"]:
            self.assertIn(code, found, f"{code} not detected")

    def test_lint_is_read_only(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*.md")}
        lint(Vault(self.brain))
        after = {p: p.read_bytes() for p in self.root.rglob("*.md")}
        self.assertEqual(before, after)

    # ------------------------------------------------------------ repair
    def test_repair_converges_and_leaves_only_judgment(self):
        vault = Vault(self.brain)
        applied, findings = repair.run(vault, Journal(self.brain))
        self.assertGreaterEqual(len(applied), 15)
        self.assertEqual([f for f in findings if f.cls == "A"], [])
        self.assertIn("X001", self.codes(findings, "C"))  # contradictions stay for the human
        self.assertIn("R001", self.codes(findings, "C"))

    def test_repair_is_idempotent(self):
        repair.run(Vault(self.brain), Journal(self.brain))
        snapshot = {p: p.read_bytes() for p in self.root.rglob("*.md")}
        applied, _ = repair.run(Vault(self.brain), Journal(self.brain))
        self.assertEqual(applied, [])
        self.assertEqual(snapshot, {p: p.read_bytes() for p in self.root.rglob("*.md")})

    def test_duplicate_id_keeps_original_holder(self):
        repair.run(Vault(self.brain), Journal(self.brain))
        vault = Vault(self.brain)
        self.assertEqual(str(vault.by_id["d-i-garden"].path), "ideas/second-brain-as-a-garden.md")
        copy = next(n for n in vault.nodes if n.path.name == "second-brain-as-garden.md")
        self.assertNotEqual(copy.id, "d-i-garden")

    def test_rename_is_followed_and_links_rewritten(self):
        repair.run(Vault(self.brain), Journal(self.brain))
        idea = (self.root / "ideas/second-brain-as-a-garden.md").read_text(encoding="utf-8")
        self.assertIn("[[research/agent-memory-architectures|LLM memory notes]]", idea)
        # now rename a file by hand and check links by old stem are repaired
        (self.root / "goals/run-a-half-marathon.md").rename(self.root / "goals/half-marathon.md")
        wl = self.root / "worklists/this-week.md"
        wl.write_text(wl.read_text(encoding="utf-8") + "- [ ] Long run [[run-a-half-marathon]]\n", encoding="utf-8")
        repair.run(Vault(self.brain), Journal(self.brain))
        self.assertIn("[[goals/half-marathon|run-a-half-marathon]]", wl.read_text(encoding="utf-8"))
        reg = json.loads((self.root / "system/state/registry.json").read_text(encoding="utf-8"))
        self.assertIn("run-a-half-marathon", reg["nodes"]["d-g-run"]["aliases"])

    def test_repairs_do_not_bump_updated(self):
        before = parse_markdown((self.root / "plans/q1-training-block.md").read_text(encoding="utf-8"))[0]["updated"]
        repair.run(Vault(self.brain), Journal(self.brain))
        after = parse_markdown((self.root / "plans/q1-training-block.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(before, after["updated"])
        self.assertEqual(after["links"][0]["to"], "d-g-run")  # but the link was normalized

    def test_processed_capture_is_auto_archived(self):
        repair.run(Vault(self.brain), Journal(self.brain))
        self.assertTrue(any((self.root / "archive/inbox").glob("*-old.md")))
        vault = Vault(self.brain)
        self.assertTrue(vault.by_id["d-cap-old"].archived)

    # ------------------------------------------------------------ proposals
    def test_proposal_gate(self):
        vault = Vault(self.brain)
        summary = proposals.process(vault, Journal(self.brain))
        applied = [p for p, _ in summary["applied"]]
        held = [p for p, _ in summary["held"]]
        rejected = [p for p, _ in summary["rejected"]]
        self.assertEqual(applied, ["p-demo-link"])
        self.assertEqual(sorted(held), ["p-demo-belief", "p-demo-tidy"])
        self.assertEqual(rejected, ["p-demo-rogue"])
        self.assertNotIn("Evidence", (self.root / "philosophies/systems-beat-goals.md").read_text(encoding="utf-8"))
        proposals.decide(self.brain, "p-demo-belief", "approve")
        summary = proposals.process(Vault(self.brain), Journal(self.brain))
        self.assertEqual([p for p, _ in summary["applied"]], ["p-demo-belief"])
        self.assertIn("Evidence", (self.root / "philosophies/systems-beat-goals.md").read_text(encoding="utf-8"))

    def test_protected_fields_and_judgment_ops_need_human(self):
        vault = Vault(self.brain)
        errors, _ = proposals.validate(vault, {"ops": [{"op": "set_field", "node": "d-r-mem", "field": "id", "value": "x"}]})
        self.assertTrue(errors)
        errors, needs = proposals.validate(vault, {"ops": [{"op": "archive", "node": "d-r-mem"}]})
        self.assertFalse(errors)
        self.assertTrue(needs)
        errors, needs = proposals.validate(vault, {"ops": [{"op": "add_link", "node": "d-ph-goals", "rel": "contradicts", "to": "d-ph-sys"}]})
        self.assertTrue(needs)

    def test_create_and_mark_processed_in_one_proposal(self):
        pid = proposals.new_proposal(self.brain, "clerk", "triage", "file the call", [
            {"op": "create_node", "ref": "r1", "type": "research", "title": "Trip dates",
             "fields": {"question": "Which week in March?"}, "links": [{"rel": "derived_from", "to": "d-cap-mum"}]},
            {"op": "mark_processed", "node": "d-cap-mum", "into": ["r1"]}])
        summary = proposals.process(Vault(self.brain), Journal(self.brain), only=pid)
        self.assertEqual(len(summary["applied"]), 1)
        vault = Vault(self.brain)
        cap = vault.by_id["d-cap-mum"]
        self.assertEqual(cap.status, "processed")
        new = vault.by_id[cap.fm["processed_into"][0]]
        self.assertEqual(new.type, "research")
        self.assertEqual(new.fm["author"], "ai")

    # ------------------------------------------------------------ derived & briefs
    def test_derived_generation_and_hand_edit_protection(self):
        vault = Vault(self.brain)
        applied, findings = repair.run(vault, Journal(self.brain))
        written = derive.generate(vault, findings, Journal(self.brain), applied)
        for f in ["derived/now.md", "derived/index.md", "derived/review.md", "derived/health.md",
                  "derived/graph.json", "derived/maps/area-health.md"]:
            self.assertIn(f, written)
        now = (self.root / "derived/now.md").read_text(encoding="utf-8")
        self.assertIn("Run a half marathon", now)
        self.assertIn("OVERDUE", now)
        (self.root / "derived/now.md").write_text(now + "\nmy note\n", encoding="utf-8")
        derive.generate(Vault(self.brain), findings, Journal(self.brain))
        kept = list((self.root / "system/state/overwritten").glob("*now.md"))
        self.assertEqual(len(kept), 1)
        self.assertIn("my note", kept[0].read_text(encoding="utf-8"))
        graph = json.loads((self.root / "derived/graph.json").read_text(encoding="utf-8"))
        self.assertTrue(any(e["rel"] == "serves" for e in graph["edges"]))

    def test_briefs(self):
        vault = Vault(self.brain)
        _, findings = repair.run(vault, Journal(self.brain))
        r = brief.reflect_brief(vault, findings, Journal(self.brain))
        t = brief.triage_brief(vault, Journal(self.brain))
        w = brief.weekly_review(vault, findings, Journal(self.brain))
        self.assertIn("Candidate connections", (self.root / r).read_text(encoding="utf-8"))
        self.assertIn("Call mum", (self.root / t).read_text(encoding="utf-8"))
        self.assertIn("Get creative", (self.root / w).read_text(encoding="utf-8"))


class Units(unittest.TestCase):
    def test_frontmatter_roundtrip_keeps_dates_as_text(self):
        text = "---\nid: x\ncreated: 2026-12-12T21:46:00+00:00\ndue: 2026-12-20\ntitle: a---b\n---\n\nBody\n"
        fm, body, err, had = parse_markdown(text)
        self.assertIsNone(err)
        self.assertEqual(fm["created"], "2026-12-12T21:46:00+00:00")
        self.assertEqual(fm["title"], "a---b")
        self.assertEqual(render_markdown(fm, body, ["id", "title"]).count("2026-12-20"), 1)

    def test_bad_yaml_is_reported_not_crashed(self):
        fm, body, err, had = parse_markdown("---\ntitle: [unclosed\n---\nx")
        self.assertIsNotNone(err)

    def test_recurrence(self):
        start = date(2026, 12, 1)
        weekly = expand("every week on mon,thu at 07:00", start, date(2026, 12, 14), date(2026, 12, 20), ZoneInfo("UTC"))
        self.assertEqual([d.date() for d in weekly], [date(2026, 12, 14), date(2026, 12, 17)])
        self.assertEqual(weekly[0].hour, 7)
        fortnight = expand("every 2 weeks on sat", date(2026, 12, 5), date(2026, 12, 1), date(2026, 12, 31), ZoneInfo("UTC"))
        self.assertEqual([d.day for d in fortnight], [5, 19])
        monthly = expand("every month on 15", start, date(2026, 12, 1), date(2027, 2, 28), ZoneInfo("UTC"))
        self.assertEqual(len(monthly), 3)
        with self.assertRaises(RecurrenceError):
            parse_rule("every fortnight on mondays")
        with self.assertRaises(RecurrenceError):
            parse_rule("every day at 25:00")

    def test_worklist_sweep(self):
        body = "# L\n\n- [ ] open\n- [x] old done:2026-11-01\n    - child note\n- [x] recent done:2026-12-10\n"
        new, moved = sweep_done(body, date(2026, 12, 12), 14)
        self.assertEqual(moved, 1)
        self.assertTrue(new.rstrip().endswith("- [x] old done:2026-11-01\n    - child note"))
        self.assertEqual([i.text for i in parse_items(new) if i.in_done_section], ["old done:2026-11-01"])


if __name__ == "__main__":
    unittest.main()
