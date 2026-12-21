"""Tests for tidying notes (replace_body) and for areas that say what they cover.

Run from the brain root:  python -m unittest discover -s system/engine/tests
"""
import unittest
from datetime import timedelta

from test_organize import NOW, Base

from brain import proposals
from brain.config import Brain
from brain.journal import Journal
from brain.organize import organize
from brain.taxonomy import Taxonomy
from brain.util import text_hash
from brain.vault import Vault

MESSY = "# My list\n\n1. waek up at 6:30\n2. waek up at 6:30\n3. reed https://example.com/a?b=1 , save 1,200 rs\n"
CLEAN = "# My list\n\n- Wake up at 6:30.\n- Read https://example.com/a?b=1, save 1200 Rs.\n"


class Tidy(Base):
    def setUp(self):
        super().setUp()
        self.write("inbox/raw.md", "c-1", "capture", "processed", MESSY)
        self.write("notes/mine.md", "n-1", "note", "active", MESSY, "links:\n  - {rel: derived_from, to: c-1}\n")
        self.write("notes/orphan.md", "n-2", "note", "active", MESSY)

    def write(self, rel, nid, typ, status, body, extra=""):
        (self.root / rel).write_text(
            f"---\nid: {nid}\ntype: {typ}\ntitle: {nid} title\nstatus: {status}\ncreated: 2026-12-10\n"
            f"updated: 2026-12-10\nauthor: human\n{extra}---\n\n{body}", encoding="utf-8")

    def check(self, **op):
        vault = Vault(self.brain)
        op = {"op": "replace_body", "node": "n-1", "text": CLEAN, **op}
        op.setdefault("was", text_hash(vault.by_id[op["node"]].body))
        return proposals.validate(vault, {"ops": [op]})

    def test_waits_for_the_owner_then_keeps_the_original(self):
        was = text_hash(Vault(self.brain).by_id["n-1"].body)
        raw = self.read("inbox/raw.md")
        pid = proposals.new_proposal(self.brain, "claude", "tidy", "typos", [
            {"op": "replace_body", "node": "n-1", "was": was, "text": CLEAN}])
        summary = proposals.process(Vault(self.brain), Journal(self.brain))
        self.assertEqual([p for p, _ in summary["held"]], [pid])
        self.assertIn("waek up", self.read("notes/mine.md"))
        proposals.decide(self.brain, pid, "approve")
        summary = proposals.process(Vault(self.brain), Journal(self.brain))
        self.assertEqual([p for p, _ in summary["applied"]], [pid])
        self.assertIn("Wake up at 6:30.", self.read("notes/mine.md"))
        self.assertNotIn("waek", self.read("notes/mine.md"))
        self.assertEqual(self.fm("notes/mine.md")["tidied"], "2026-12-12")
        self.assertEqual(self.read("inbox/raw.md"), raw)

    # ---------------------------------------------------------------- deciding on the page
    def suggest(self, *ops):
        return proposals.new_proposal(self.brain, "claude", "tidy", "typos", list(ops))

    def tidy(self):
        return {"op": "replace_body", "node": "n-1", "was": text_hash(Vault(self.brain).by_id["n-1"].body), "text": CLEAN}

    def settle(self, pid, what):
        return proposals.settle(Vault(self.brain), Journal(self.brain), pid, what)

    def unsettle(self, back):
        return proposals.unsettle(Vault(self.brain), Journal(self.brain), back)

    def waiting(self):
        return [(p["proposal"], p["_later"]) for p in proposals.pending_proposals(self.brain) if p["_needs_human"]]

    def test_approve_and_take_it_back(self):
        before = self.read("notes/mine.md")
        pid = self.suggest(self.tidy(), {"op": "archive", "node": "n-2"}, {"op": "create_node", "type": "area", "title": "Health", "fields": {"category": "health"}})
        said, back = self.settle(pid, "approve")
        self.assertEqual(said, "Approved: 3 notes are changed")
        self.assertIn("Wake up at 6:30.", self.read("notes/mine.md"))
        self.assertTrue(Vault(self.brain).by_id["n-2"].archived)
        self.assertEqual(self.waiting(), [])
        self.assertEqual(self.unsettle(back), "Taken back. The suggestion is on the list again")
        self.assertEqual(self.read("notes/mine.md"), before)
        vault = Vault(self.brain)
        self.assertEqual(str(vault.by_id["n-2"].path), "notes/orphan.md")
        self.assertNotIn("archived", vault.by_id["n-2"].fm)
        self.assertTrue(vault.by_id[back["made"][0]].archived)      # what it made is kept, out of the way
        self.assertEqual(self.waiting(), [(pid, None)])
        self.assertEqual(self.settle(pid, "approve")[0], "Approved: 3 notes are changed")       # and it can be approved again

    def test_put_off_comes_back_in_a_week(self):
        pid = self.suggest(self.tidy())
        said, back = self.settle(pid, "later")
        self.assertEqual((said, self.waiting()), ("Put off until Saturday 19 December", [(pid, "2026-12-19")]))
        proposals.process(Vault(self.brain), Journal(self.brain))
        self.assertIn("waek up", self.read("notes/mine.md"))        # never applied by itself
        self.assertEqual([(p["proposal"], p["_later"]) for p in proposals.pending_proposals(Brain(self.root, now=NOW + timedelta(days=7)))], [(pid, None)])
        self.assertEqual(self.settle(pid, "now")[0], "Back on the list")
        self.assertEqual(self.waiting(), [(pid, None)])

    def test_no_thanks_changes_nothing(self):
        before, pid = self.read("notes/mine.md"), self.suggest(self.tidy())
        said, back = self.settle(pid, "reject")
        self.assertEqual((said, self.waiting(), self.read("notes/mine.md")), ("Turned down. Nothing in your notes changed", [], before))
        self.unsettle(back)
        self.assertEqual(self.waiting(), [(pid, None)])

    def test_what_cannot_be_decided(self):
        pid = self.suggest(self.tidy())
        for what, why in (("delete", "not something"), ("", "not something")):
            with self.assertRaisesRegex(ValueError, why):
                self.settle(pid, what)
        with self.assertRaisesRegex(ValueError, "not there any more"):
            self.settle("p-nope", "approve")
        p = self.root / "notes/mine.md"
        p.write_text(p.read_text(encoding="utf-8") + "\n4. more\n", encoding="utf-8", newline="\n")
        with self.assertRaisesRegex(ValueError, "no longer fits your notes .*the note changed after"):
            self.settle(pid, "approve")
        self.assertIn("waek up", self.read("notes/mine.md"))

    def test_taking_back_leaves_later_changes_alone(self):
        _, back = self.settle(self.suggest(self.tidy()), "approve")
        p = self.root / "notes/mine.md"
        p.write_text(p.read_text(encoding="utf-8") + "\n- My own line\n", encoding="utf-8", newline="\n")
        with self.assertRaisesRegex(ValueError, "changed again since"):
            self.unsettle(back)
        self.assertIn("My own line", self.read("notes/mine.md"))

    def test_refused_without_a_kept_original_or_on_raw_text(self):
        self.assertIn("no raw capture", self.check(node="n-2")[0][0])
        self.assertIn("never rewritten", self.check(node="c-1")[0][0])

    def test_refused_when_the_note_changed_meanwhile(self):
        self.assertIn("changed after", self.check(was="0" * 16)[0][0])

    def test_refused_when_a_number_or_link_is_lost(self):
        errors, _ = self.check(text=CLEAN.replace("6:30", "6"))
        self.assertIn("30", errors[0])
        errors, _ = self.check(text=CLEAN.replace("https://example.com/a?b=1", "the article"))
        self.assertIn("https://example.com/a?b=1", errors[0])
        self.assertEqual(self.check()[0], [])   # list numbers and thousands commas are not facts


class AreaCoverage(Base):
    def area(self, nid, title, extra):
        (self.root / "areas" / f"{nid}.md").write_text(
            f"---\nid: {nid}\ntype: area\ntitle: {title}\nstatus: active\ncreated: 2026-12-10\n"
            f"updated: 2026-12-10\nauthor: human\n{extra}---\n\n# {title}\n", encoding="utf-8")

    def test_an_area_says_which_categories_belong_to_it(self):
        self.area("a-1", "Work", "category: work\ncovers: [learning, technology]\n")
        self.area("a-2", "Body", "category: health\ncovers: [fitness, food]\n")
        self.capture("I want to run a half marathon by March")
        organize(Vault(self.brain), Journal(self.brain))
        tax = Taxonomy(self.brain)
        self.assertEqual({c: tax.categories[c].get("area") for c in ("work", "learning", "technology", "fitness", "food")},
                         {"work": "a-1", "learning": "a-1", "technology": "a-1", "fitness": "a-2", "food": "a-2"})
        goal = next(n for n in Vault(self.brain).live() if n.type == "goal")
        self.assertIn({"rel": "serves", "to": "a-2"}, goal.links)


if __name__ == "__main__":
    unittest.main()
