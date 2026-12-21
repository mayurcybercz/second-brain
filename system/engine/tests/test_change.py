"""Tests for correcting and removing things by saying so: find, choose, apply, undo."""
import unittest

from test_ai import AiBase

from brain import ai, change, privacy
from brain.config import Brain
from brain.journal import Journal
from brain.vault import Vault

BUY = """
# Grocery list

<!-- added by claude via p-1 on 2026-12-01 -->

- [ ] Desk lamp
- [ ] Umbrella
  - folding
  - green
- [ ] Trail shoes + laces
"""
DIET = """
# Meals

Cook more, and recieve enough sleep.

## Breakfast

- Muesli, milk, honey, one pinch cinnamon
- 12 walnuts (30 g) + 2 figs
- Kefir

## Dinner

- Kefir
- Kefir
- Lemonade for Grandma's umbrella
"""
SUBS = """
# Streaming costs

| Service | Price | Remark |
| --- | --- | --- |
| Filmbox | 240 | |
| Tunely | 110 | |

Total a month: 350
"""


class Change(AiBase):
    def setUp(self):
        super().setUp()
        for name, kind, folder, title, body in (
                ("buy", "worklist", "worklists", "Grocery list", BUY), ("meals", "note", "notes", "Meals", DIET), ("subs", "note", "notes", "Streaming costs", SUBS),
                ("game", "collection", "collections", "Board games", "\n# Board games\n\n- Catan\n"), ("self", "goal", "goals", "Quiet wishes", "\n# Quiet wishes\n\n- Stop losing the umbrella\n")):
            (self.root / f"{folder}/{name}.md").write_text(
                f"---\nid: {name}\ntype: {kind}\ntitle: {title}\nstatus: active\ncreated: 2026-12-01\nupdated: 2026-12-01\nauthor: human\n"
                + ("sensitive: true\n" if name == "self" else "") + f"---\n{body}", encoding="utf-8", newline="\n")
        self.suggest = []

    def local(self, brain, system, text, schema=None, timeout=60, longest=700):
        if system == change.ASK:
            if self.local_away:
                raise ai.Away(self.local_away)
            self.to_local.append(text)
            return {"changes": self.suggest(text) if callable(self.suggest) else self.suggest}
        return super().local(brain, system, text, schema, timeout, longest)

    def look(self, text):
        return change.look(self.brain, Vault(self.brain), text)

    def say(self, text):
        """The rows as short words: what is found, and what is ticked."""
        r = self.look(text)
        if r.get("add"):
            return "add"
        out = []
        for x in r["rows"]:
            to = x["ways"][x["way"]]["new"] if "ways" in x else x.get("new")
            out.append(("+" if x["on"] else "-") + x["node"] + (" whole" if x["kind"] == "note" else f": {x['text']}" + (f" > {to}" if to else "")))
        return out

    def apply(self, text, pick=lambda r: r["on"], **more):
        rows = [r for r in self.look(text)["rows"] if pick(r)]
        sent = [{**{k: r.get(k) for k in ("node", "kind", "line", "old")}, "new": r["ways"][r["way"]]["new"] if "ways" in r else r.get("new"), **more} for r in rows]
        return change.apply(Vault(self.brain), Journal(self.brain), sent)

    def body(self, nid):
        return Vault(self.brain).by_id[nid].body

    # ------------------------------------------------------------ what is a wish
    def test_ordinary_tasks_stay_tasks(self):
        for t in ("Fix the squeaking garden gate", "Change the bed sheets", "Take the bins out every Monday", "Update the museum card", "Drop the parcel at the post office",
                  "Clear the gutters", "Change clocks to winter time", "Take photos in Lisbon", "Buy an umbrella", "Remove umbrella\nand socks", "Repair the lamp in the hall"):
            self.assertEqual(self.say(t), "add", t)
        self.assertEqual(self.look("remove the stain from the carpet")["rows"], [])     # clear, but not found: the page asks

    def test_every_place_is_shown_and_the_owner_points(self):
        self.assertEqual(sorted(self.say("remove umbrella")), ["-buy: Umbrella", "-meals: Lemonade for Grandma's umbrella", "-self: Stop losing the umbrella"])
        self.assertEqual({r["node"] for r in self.look("remove umbrella")["rows"] if r["private"]}, {"self"})
        there = self.say("please take umbrella off my grocery list")
        self.assertEqual((there[0], len(there), [x[0] for x in there]), ("+buy: Umbrella", 3, ["+", "-", "-"]))
        self.assertEqual(self.say("remove desk lamp"), ["+buy: Desk lamp"])
        self.assertEqual(self.say("remove dessk lamp."), ["+buy: Desk lamp"])   # a typing mistake
        self.assertEqual({x[0] for x in self.say("remove everything about kefir")}, {"+"})
        self.assertEqual(self.to_local, [])

    def test_a_line_goes_with_what_hangs_below_it(self):
        self.assertEqual(self.look("remove umbrella from grocery list")["rows"][0]["under"], 2)
        said, back = self.apply("remove umbrella from grocery list")
        self.assertEqual(said, "Removed from “Grocery list”")
        self.assertEqual(self.body("buy"), BUY.replace("- [ ] Umbrella\n  - folding\n  - green\n", ""))
        self.assertEqual(change.undo(Vault(self.brain), Journal(self.brain), back), "Put back as it was")
        self.assertEqual(self.body("buy"), BUY)

    def test_only_these_words(self):
        self.assertEqual(self.say("remove honey from meals"), ["+meals: Muesli, milk, honey, one pinch cinnamon > Muesli, milk, one pinch cinnamon"])
        self.assertEqual(self.say("remove figs"), ["+meals: 12 walnuts (30 g) + 2 figs > 12 walnuts (30 g)"])
        self.apply("remove honey from meals")
        self.assertIn("- Muesli, milk, one pinch cinnamon\n", self.body("meals"))
        row = self.look("remove walnuts")["rows"][0]
        self.assertEqual([w["new"] for w in row["ways"]], [None, "2 figs"])

    def test_a_sentence_is_not_a_list(self):
        self.add("note: The umbrella on the desk was a gift from my brother, and I still like it very much")
        row = next(r for r in self.look("remove umbrella")["rows"] if "gift" in r.get("text", ""))
        self.assertEqual((row["way"], len(row["ways"])), (0, 2))        # the whole line, unless the owner says otherwise

    # ------------------------------------------------------------ correcting
    def test_words_and_amounts(self):
        self.assertEqual(self.say("correct recieve to receive"), ["+meals: Cook more, and recieve enough sleep. > Cook more, and receive enough sleep."])
        self.assertEqual(self.say("change Tunely to 130"), ["+subs: Tunely | 110 | > Tunely | 130 |"])
        self.assertEqual(self.say("change the price of Tunely to 130 in streaming costs"), ["+subs: Tunely | 110 | > Tunely | 130 |"])
        self.assertEqual(self.say("replace milk with oat milk"), ["+meals: Muesli, milk, honey, one pinch cinnamon > Muesli, oat milk, honey, one pinch cinnamon"])
        self.assertEqual(self.say("rename the list board games to Games"), ["+game: Board games > Games"])
        self.apply("change Tunely to 130")
        self.assertEqual(self.body("subs"), SUBS.replace("110", "130"))
        self.assertEqual(self.to_local, [])
        self.assertIn("unchecked", Vault(self.brain).registry)          # new words: read before Claude may see them

    def test_a_new_title_keeps_links_working(self):
        self.apply("rename board games to Games")
        n = Vault(self.brain).by_id["game"]
        self.assertEqual((n.title, n.body.split("\n")[1]), ("Games", "# Games"))
        self.assertEqual(Vault(self.brain).resolve("Board games")[0].id, "game")

    def test_the_owner_may_word_it_differently(self):
        self.apply("change Tunely to 130", new="Tunely family | 170 |")
        self.assertIn("| Tunely family | 170 | |\n", self.body("subs"))
        with self.assertRaisesRegex(ValueError, "keep the | signs".replace("|", r"\|")):
            self.apply("change Filmbox to 130", new="Filmbox 130")
        with self.assertRaisesRegex(ValueError, "needs some text"):
            self.apply("change Filmbox to 130", new="  ")

    # ------------------------------------------------------------ the AI on this computer
    def test_the_ai_suggests_and_only_for_lines_it_was_shown(self):
        self.suggest = lambda t: [{"n": 1, "do": "rewrite", "text": "Cook more, and receive enough sleep."}, {"n": 99, "do": "remove", "text": ""},
                                  {"n": 2, "do": "rewrite", "text": ""}, {"n": "x", "do": "remove", "text": ""}]
        self.assertEqual(self.say("fix the spelling in meals"), ["-meals: Cook more, and recieve enough sleep. > Cook more, and receive enough sleep."])
        self.assertNotIn("Filmbox", self.to_local[0])
        self.assertEqual(self.to_claude, [])
        self.suggest = [{"n": 2, "do": "rewrite", "text": "Cook more, and receive enough sleep."}, {"n": 4, "do": "rewrite", "text": "Something else entirely."},
                        {"n": 1, "do": "rewrite", "text": "Kefir"}]
        self.assertEqual(self.say("fix the spelling in meals"), ["-meals: Cook more, and recieve enough sleep. > Cook more, and receive enough sleep."])    # miscounted
        self.suggest = []
        self.assertEqual(self.say("fix the spelling in meals"), [])
        self.suggest = lambda t: [{"n": 3, "do": "rewrite", "text": "Tunely | 130 |"}]
        self.assertEqual(self.say("update streaming costs: tunely went up to 130"), ["-subs: Tunely | 110 | > Tunely | 130 |"])

    def test_without_the_ai_the_lines_are_shown_to_correct_by_hand(self):
        self.local_away = "a game is using the graphics card"
        r = self.look("change the Filmbox cost to the family one")
        self.assertEqual(([x["text"] for x in r["rows"]], r["why"]), (["Filmbox | 240 |"], self.local_away))
        r = self.look("correct lemnade")
        self.assertEqual(([(x["text"], x["new"], x["on"]) for x in r["rows"]], r["why"]),
                         ([("Lemonade for Grandma's umbrella",) * 2 + (False,)], self.local_away))

    # ------------------------------------------------------------ whole notes, repeats, safety
    def test_a_whole_note_goes_to_the_archive_and_back(self):
        self.assertEqual(self.say("remove the note board games"), ["+game whole"])
        self.assertEqual(self.say("remove board games"), ["+game whole"])
        said, back = self.apply("delete the note board games")
        self.assertEqual(said, "Moved “Board games” to the archive")
        self.assertTrue(Vault(self.brain).by_id["game"].archived)
        self.assertEqual(self.look("remove catan")["rows"], [])
        change.undo(Vault(self.brain), Journal(self.brain), back)
        n = Vault(self.brain).by_id["game"]
        self.assertEqual((n.archived, "archived" in n.fm, str(n.path)), (False, False, "collections/game.md"))

    def test_repeats(self):
        self.assertEqual(self.say("remove duplicates from meals"), ["-meals: Kefir", "+meals: Kefir"])
        self.apply("remove duplicates from meals")
        self.assertEqual(self.body("meals").count("- Kefir\n"), 2)

    def test_nothing_is_done_to_a_line_that_changed_meanwhile(self):
        rows = [r for r in self.look("remove kefir")["rows"]] + self.look("remove desk lamp")["rows"]
        p = self.root / "worklists/buy.md"
        p.write_text(p.read_text(encoding="utf-8").replace("Desk lamp", "Desk lamp, steel"), encoding="utf-8", newline="\n")
        before = self.body("meals")
        with self.assertRaisesRegex(ValueError, "changed meanwhile"):
            change.apply(Vault(self.brain), Journal(self.brain), [{**r, "new": None} for r in rows])
        self.assertEqual(self.body("meals"), before)                     # all or nothing
        p.write_text(p.read_text(encoding="utf-8").replace("- [ ] Desk lamp, steel", "- [ ] Soap\n- [ ] Desk lamp"), encoding="utf-8", newline="\n")
        self.apply("remove soap from grocery list")
        change.apply(Vault(self.brain), Journal(self.brain), [{**r, "new": None} for r in rows if r["node"] == "buy"])     # it only moved
        self.assertNotIn("Desk", self.body("buy"))

    def test_undo_leaves_later_changes_alone(self):
        _, back = self.apply("remove desk lamp")
        self.apply("remove umbrella from grocery list")
        with self.assertRaisesRegex(ValueError, "changed again since"):
            change.undo(Vault(self.brain), Journal(self.brain), back)

    def test_what_may_not_be_touched(self):
        self.add("a kite shaped like a whale")
        cap = next(n for n in Vault(self.brain).live() if n.type == "capture")
        self.assertNotIn(cap.id, [r["node"] for r in self.look("remove kite")["rows"]])
        for bad in ([], "x", [{"node": cap.id, "kind": "note"}], [{"node": "nope", "kind": "line"}], [{"node": "buy", "kind": "file"}], [{"node": "buy", "kind": "line", "line": -1, "old": "x"}]):
            with self.assertRaises(ValueError):
                change.apply(Vault(self.brain), Journal(self.brain), bad)
        log = "".join(p.read_text(encoding="utf-8") for p in (self.root / "system/log").glob("*.jsonl"))
        self.apply("remove umbrella", pick=lambda r: r["node"] == "self")
        log2 = "".join(p.read_text(encoding="utf-8") for p in (self.root / "system/log").glob("*.jsonl"))
        self.assertNotIn("Stop losing the umbrella", log2[len(log):])            # the log says how many lines, not which words


if __name__ == "__main__":
    unittest.main()
