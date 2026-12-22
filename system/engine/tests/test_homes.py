"""Tests for existing homes: what is there already comes first, before anything new is made."""
import re
import unittest
import unittest.mock

from test_ai import AiBase, item
from test_organize import Base

from brain import clicks, days, edits, homes, phone
from brain.journal import Journal
from brain.vault import Vault

PLANTS = "## Indoors\n\n- Fern first, then the ivy\n- Blinds up every morning\n\n## Balcony\n\n1. Compost in spring\n2. Rain barrel\n"


class Homes(Base):
    def note(self, folder, name, typ, title, body, more=""):
        status = self.brain.by_type[typ].initial_status
        (self.root / folder / f"{name}.md").write_text(
            f"---\nid: {name}\ntype: {typ}\ntitle: {title}\nstatus: {status}\ncreated: 2026-12-01T10:00:00+05:30\n"
            f"updated: 2026-12-01T10:00:00+05:30\nauthor: human\n{more}---\n\n# {title}\n\n{body}", encoding="utf-8")
        return name

    def body(self, nid):
        return Vault(self.brain).by_id[nid].body

    def titles(self, typ):
        return sorted(n.title for n in Vault(self.brain).live() if n.type == typ)


class Names(Homes):
    def test_the_same_name_in_other_words(self):
        for a, b, want in (("To do", "My to-dos", True), ("To do", "My todos", True), ("Watch list", "Watchlist 🎥✨", True),
                           ("To do", "To-dos and errands for one week", False), ("🎥", "✨", False), ("Books", "Films", False)):
            self.assertEqual(homes.same(a, b), want, (a, b))

    def test_a_task_goes_to_the_list_that_is_there(self):
        self.note("worklists", "mine", "worklist", "My to-dos", "- [ ] Fix the tap\n", "category: home\n")
        self.note("worklists", "other", "worklist", "To-dos and errands for one week", "- [ ] Umbrella\n", "category: home\n")
        self.note("worklists", "shop", "worklist", "Grocery list", "- [ ] Lamp\n", "category: money\n")
        self.note("worklists", "later", "worklist", "Someday shopping", "- [ ] Birdhouse\n- [ ] Trellis\n- [ ] Canoe\n", "category: money\n")
        self.capture("- [ ] Book the train tickets\n- [ ] Pay the electricity bill\n- [ ] Buy a kettle")
        self.run_organize()
        self.assertIn("- [ ] Book the train tickets", self.body("mine"))
        self.assertIn("Pay the electricity bill", self.body("mine"))        # money, but not a thing to buy
        self.assertIn("- [ ] Buy a kettle", self.body("shop"))
        self.assertEqual(len(self.titles("worklist")), 4)                   # no new list
        self.assertEqual(days.default_worklist(Vault(self.brain), self.brain.clock.now()).id, "mine")

    def test_the_list_is_made_only_when_there_is_none(self):
        self.note("worklists", "old", "worklist", "To do", "- [ ] Old\n", "archived: true\n")
        self.capture("- [ ] Book the train tickets")
        self.run_organize()
        self.assertIn("To do", self.titles("worklist"))
        self.assertNotIn("train", self.body("old"))

    def test_a_film_goes_on_the_watchlist(self):
        self.note("collections", "watch", "collection", "Watchlist 🎥✨", "## Movies\n\n- Paterson\n\n## Series\n\n- Pingu\n")
        self.note("collections", "taste", "collection", "Films by mood and country", "- Playtime\n")
        self.capture("movie: The Straight Story")
        report, vault = self.run_organize()
        self.assertEqual(edits.told(vault, report, lambda n: None)[0]["say"], f"Added to “Watchlist 🎥✨”, under “{homes.NEWLY}”")
        self.assertIn(f"## {homes.NEWLY}\n\n- The Straight Story", self.body("watch"))        # no section was named, so not simply the last one
        self.capture("movie: My Neighbour Totoro")
        self.run_organize()
        self.assertEqual(self.body("watch").count(homes.NEWLY), 1)
        self.assertIn("- The Straight Story\n- My Neighbour Totoro", self.body("watch"))
        self.assertEqual(len(self.titles("collection")), 2)

    def test_you_say_where_it_goes(self):
        self.note("worklists", "shop", "worklist", "Grocery list", "- [ ] Lamp\n")
        self.note("worklists", "later", "worklist", "Someday shopping", "- [ ] Birdhouse\n")
        self.note("notes", "plants", "note", "Houseplants, balcony, seeds", PLANTS)
        self.capture("Add oat milk to my groceries")
        self.capture("put coffee grounds once a week in houseplants")
        self.capture("Add salt to the water")
        self.run_organize()
        self.assertIn("- [ ] oat milk", self.body("shop").lower())
        self.assertEqual(homes.named(Vault(self.brain), "add a rug to my someday shopping")[1].id, "later")
        self.assertIn("- coffee grounds once a week", self.body("plants"))
        self.assertNotIn("salt", self.body("shop") + self.body("plants"))
        v = Vault(self.brain)
        self.assertIsNone(homes.named(v, "add a lamp to the garden"))
        self.note("notes", "plants2", "note", "Houseplants for winter", "- Cactus\n")
        self.assertIsNone(homes.named(Vault(self.brain), "add cactus to houseplants"))      # two could be meant: not a guess

    def test_what_is_there_is_not_added_twice_but_what_was_done_is(self):
        self.note("worklists", "mine", "worklist", "My to-dos", "- [ ] Call the plumber #home\n- [x] Water the plants done:2026-12-01\n")
        self.capture("- [ ] Call the plumber\n- [ ] Water the plants")
        report, vault = self.run_organize()
        self.assertEqual(self.body("mine").count("Call the plumber"), 1)
        self.assertEqual(self.body("mine").count("Water the plants"), 2)
        self.assertIn("in “My to-dos” already", edits.told(vault, report, lambda n: None)[0]["say"])


class Lines(Homes):
    def put(self, body, text, under=None):
        self.note("notes", "n", "note", "N", body)
        n = Vault(self.brain).by_id["n"]
        was = n.body.rstrip("\n")
        line, section = homes.add(n, text, under)
        out = n.body
        self.assertTrue(homes.take_out(n, line), out)
        self.assertEqual(n.body.rstrip("\n"), was)          # out again leaves no trace
        return out.split("# N\n\n", 1)[1], section

    def test_written_like_its_neighbours(self):
        out, section = self.put(PLANTS, "Turn the pots", "indoors")
        self.assertEqual((out.split("## Balcony")[0], section), ("## Indoors\n\n- Fern first, then the ivy\n- Blinds up every morning\n- Turn the pots\n\n", "Indoors"))
        self.assertIn("2. Rain barrel\n3. Seed tray\n", self.put(PLANTS, "Seed tray", "Balcony")[0])
        self.assertIn("* a\n    * under a\n* b\n", self.put("* a\n    * under a\n", "b")[0])
        self.assertIn("- [ ] a\n- [ ] b\n", self.put("- [ ] a\n", "b")[0])
        self.assertEqual(self.put("Just a sentence.\n", "b")[0], "Just a sentence.\n\n- b\n")
        self.assertEqual(self.put("", "b")[0], "- b\n")

    def test_sections(self):
        self.assertEqual(self.put(PLANTS, "Sharpen the shears", "Tools")[1], homes.NEWLY)     # a section that is not there
        self.assertIn("## Empty\n\n- x\n\n## Next", self.put("## Empty\n\n## Next\n\n- y\n", "x", "Empty")[0])
        self.assertIn("- a\n\n- b\n\n## Done", self.put("## Open\n\n- a\n\n## Done\n\n- c\n", "b", "Open")[0].replace("- a\n- b", "- a\n\n- b"))
        self.assertIn("- two lines\n  the second", self.put("- a\n", "two lines\nthe second")[0])

    def test_a_line_that_changed_stays(self):
        self.note("notes", "n", "note", "N", "- a\n")
        n = Vault(self.brain).by_id["n"]
        line, _ = homes.add(n, "b")
        n.set_body(n.body.replace("- b", "- b, and more"))
        self.assertFalse(homes.take_out(n, line))


class Chosen(AiBase, Homes):
    """The AI names a home; the engine decides whether it goes there."""
    def setUp(self):
        super().setUp()
        self.note("notes", "plants", "note", "Houseplants, balcony, seeds", PLANTS)
        self.note("notes", "secret", "note", "Old quarrel", "- the kite\n", "sensitive: true\n")
        self.note("worklists", "mine", "worklist", "My to-dos", "- [ ] Fix the tap\n")

    def number(self, title, shown=None):
        m = re.search(rf"(?m)^(\d+) \| \w+ \| {re.escape(title)}", (shown or self.to_claude or self.to_local)[-1])
        return int(m.group(1)) if m else None

    def goes(self, title="Houseplants, balcony, seeds", under="Indoors", kind="note", shown=None, **more):
        self.sort = lambda t: item(kind=kind, title=t[:60], home=self.number(title, shown), under=under, **more)

    def test_a_tip_goes_into_the_note_about_it(self):
        self.goes()
        report, vault = self.add("Feed the fern in spring, the ivy in autumn")
        self.assertIn("- Blinds up every morning\n- Feed the fern in spring, the ivy in autumn\n\n## Balcony", vault.by_id["plants"].body)
        self.assertEqual([n.title for n in vault.live() if n.type == "note" and n.id not in ("plants", "secret")], [])
        cap = next(n for n in vault.nodes if n.type == "capture")
        self.assertIn("Feed the fern in spring, the ivy in autumn", cap.body)         # the raw words stay
        self.assertEqual(cap.fm["processed_into"], ["plants"])
        told = edits.told(vault, report, lambda n: None)[0]
        self.assertEqual(told["say"], "Added to “Houseplants, balcony, seeds”, under “Indoors”")
        # and out again, as a note of its own
        ev = {"do": "own", "node": told["node"], **told["own"]}
        clicks.record(self.brain, ev)
        got = clicks.consume(vault, Journal(self.brain))
        self.assertEqual(got["failed"], [])
        vault = Vault(self.brain)
        self.assertEqual(vault.by_id["plants"].body.split("# Houseplants, balcony, seeds\n\n")[1], PLANTS)
        own = vault.by_id[got["did"][0]["node"]]
        self.assertEqual((own.type, own.title), ("note", "Feed the fern in spring, the ivy in autumn"))
        self.assertEqual(vault.by_id[cap.id].fm["processed_into"], [own.id])
        clicks.record(self.brain, ev)
        self.assertIn("not in a note any more", clicks.consume(vault, Journal(self.brain))["failed"][0])

    def test_what_does_not_go_in(self):
        for text, how in (("idea: a shelf for pots", {"kind": "idea"}), ("Call the dentist", {"kind": "task"}),
                          ("Doves mate for life", {"confidence": 0.5}), ("x" * 400, {}), ("Learn to sail this year", {"kind": "goal"})):
            with self.subTest(text[:20]):
                self.goes(**how)
                self.add(text)
                self.assertNotIn(text[:20], self.body("plants"))
        for n in (0, 99, -1, True, "1", 1.0, None):
            self.sort = lambda t: item(title=t, home=n)
            self.add(f"Nothing {n!r}")
        self.assertEqual(self.body("plants").split("seeds\n\n")[1], PLANTS)

    def test_advice_and_adding(self):
        self.goes(kind="habit", under="Balcony")
        self.add("Rinse with rain water")
        self.assertIn("3. Rinse with rain water", self.body("plants"))
        self.goes(kind="habit", under="Balcony", recurrence="every week on sun")
        _, vault = self.add("Wash the trowels every Sunday")
        self.assertEqual([n.title for n in vault.live() if n.type == "habit"], ["Wash the trowels"])
        self.goes(kind="task")
        self.add("Add sand before the soil")
        self.assertIn("- sand before the soil", self.body("plants"))

    def test_claude_never_sees_a_private_home(self):
        self.goes("Old quarrel", under=None)
        self.add("The kite is blue")
        self.assertNotIn("quarrel", " ".join(self.to_claude))
        self.assertNotIn("the kite", " ".join(self.to_claude))
        self.assertIn("Houseplants", self.to_claude[-1])
        self.assertNotIn("blue", self.body("secret"))

    def test_private_words_in_an_open_note_are_marked(self):
        self.private = {"rash": "health"}
        self.goes(shown=self.to_local)
        self.embed = None
        with unittest.mock.patch.object(homes, "second_look", lambda v, t, i: i):
            report, vault = self.add("The rash on my arm needs the blue cream")
        self.assertIn("- The rash on my arm needs the blue cream #private", vault.by_id["plants"].body)
        told = edits.told(vault, report, lambda n: None)[0]
        self.assertIn("Marked private", told["say"])
        clicks.record(self.brain, {"do": "own", "node": "plants", **told["own"]})
        node = clicks.consume(vault, Journal(self.brain))["did"][0]["node"]
        self.assertTrue(Vault(self.brain).by_id[node].fm["sensitive"])                  # still private on its own
        self.assertNotIn("rash", self.body("plants"))

    def test_the_small_ai_is_not_enough_on_its_own(self):
        self.claude_away = "signed out"
        self.goes(shown=self.to_local)
        self.add("Comets have two tails")                   # nothing to measure with: its word does not count
        self.assertNotIn("Comets", self.body("plants"))

    def test_the_phone_is_not_told_a_private_name(self):
        keeper = unittest.mock.Mock()
        keeper.filed.return_value = {"ok": True, "told": [{"say": "Added to “Old quarrel”", "node": "secret"}, {"say": "Added to “My to-dos”", "node": "mine"}]}
        keeper.peek = lambda look: look(Vault(self.brain))
        far = phone.answer(None, keeper, {"id": "x"}, "filed/abc", None)["told"]
        self.assertEqual([t["say"] for t in far], ["Added to a private note", "Added to “My to-dos”"])
        near = phone.answer(None, keeper, phone.PC, "filed/abc", None)["told"]
        self.assertEqual(near[0]["say"], "Added to “Old quarrel”")


class Kin(Homes):
    def test_notes_about_the_same_thing_are_linked_once(self):
        ids = [self.note("notes", f"n{i}", "note", f"Note {i}", f"text {i}\n", "sensitive: true\n" if i == 9 else "") for i in range(10)]
        vault = Vault(self.brain)
        at = {}
        for i, nid in enumerate(ids):                       # 0 and 1 are close, and so is 9, which is private
            v = [0.0] * 12
            v[0 if i in (0, 1, 9) else i] = 1.0
            v[11] = 1.0
            at[nid] = v
        found = [{"node": n, "key": n, "private": n == "n9", "title": "", "text": ""} for n in ids]
        pairs = homes.close(vault, found, at)
        self.assertEqual([p[1:] for p in pairs], [("n0", "n1")])
        self.assertEqual(len(homes.kin(vault, pairs, Journal(self.brain))), 1)
        vault = Vault(self.brain)
        a, b = vault.by_id["n0"], vault.by_id["n1"]
        self.assertEqual([l["to"] for l in a.links + b.links if l["rel"] == "related"], ["n0"] if b.links else ["n1"])
        for n in (a, b):                                    # the owner takes the link out: it stays out
            n.fm.pop("links", None)
            n.dirty = True
            vault.save(n)
        self.assertEqual(homes.kin(Vault(self.brain), pairs), [])
        self.assertEqual(homes.close(vault, found[:5], at), [])     # too few notes to tell what is alike

    def test_one_note_does_not_get_every_link(self):
        ids = [self.note("notes", f"n{i}", "note", f"Note {i}", "x\n") for i in range(6)]
        homes.kin(Vault(self.brain), [(0.9 - i / 100, "n0", n) for i, n in enumerate(ids[1:])])
        vault = Vault(self.brain)
        self.assertEqual(sum(len(n.links) for n in vault.live() if n.id in ids), homes.KIN_MOST)


if __name__ == "__main__":
    unittest.main()
