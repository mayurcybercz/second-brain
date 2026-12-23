"""Tests for the visual page (derived/brain.html)."""
import base64
import hashlib
import json
import re
import unittest

from test_organize import Base

from brain import derive
from brain.journal import Journal
from brain.vault import Vault


class Page(Base):
    def put(self, rel, nid, typ, extra="", body="text"):
        (self.root / rel).write_text(
            f"---\nid: {nid}\ntype: {typ}\ntitle: {nid} title\nstatus: active\ncreated: 2026-12-10\n"
            f"updated: 2026-12-10\nauthor: human\n{extra}---\n\n{body}\n", encoding="utf-8")

    def page(self):
        derive.generate(Vault(self.brain), [], Journal(self.brain))
        html = self.read("derived/brain.html")
        data = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.DOTALL).group(1)
        return html, json.loads(data)

    def test_places_boards_and_hostile_text(self):
        evil = "</script><script>alert(1)</script> {{SCRIPT}} [[n-2 title]]"
        self.put("notes/a.md", "n-1", "note", "category: money\nsensitive: true\n", evil)
        self.put("notes/b.md", "n-2", "note", "board: daily\nshelf: routines\n")
        self.put("worklists/c.md", "w-1", "worklist", body="- [ ] one\n- [x] two")
        html, d = self.page()
        n = {x["id"]: x for x in d["nodes"]}
        self.assertEqual(n["n-1"]["body"], evil)            # kept as data, word for word
        self.assertEqual(html.count("<script"), 3)          # data, three.js, the page: and no script of its own
        allowed = re.search(r"script-src ([^;]*);", html).group(1).split()
        scripts = re.findall(r"<script>(.*?)</script>", html, re.DOTALL)
        self.assertEqual(allowed, ["'sha256-" + base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode() + "'" for s in scripts])
        self.assertIn("default-src 'none'", html)           # nothing is fetched from anywhere but its own helper
        self.assertIn("connect-src 'self';", html)
        self.assertEqual(re.findall(r'<(?:script|img|link|iframe)[^>]+(?:src|href)=|@import|url\(\s*.?https?:', html), [])
        self.assertTrue(n["n-1"]["sens"])
        self.assertIsNone(n["n-1"]["area"])                 # no areas yet: shown as not placed
        self.assertEqual((n["n-2"]["board"], n["n-2"]["shelf"]), ("daily", "routines"))
        self.assertEqual((n["w-1"]["board"], n["w-1"]["done"], n["w-1"]["total"]), ("daily", 1, 2))
        self.put("areas/m.md", "a-1", "area", "category: money\n")
        from brain.organize import organize
        organize(Vault(self.brain), Journal(self.brain))
        _, d = self.page()
        self.assertEqual(next(x for x in d["nodes"] if x["id"] == "n-1")["area"], "a-1")
        self.assertEqual(d["areas"][0]["scene"], "money")

    def test_day_pages_do_not_pile_up_in_what_links_here(self):
        self.put("habits/run.md", "h-1", "habit")
        self.put("notes/b.md", "n-2", "note", body="see [[habits/run|the run]]")
        for d in ("2026-12-11", "2026-12-12"):
            self.put(f"days/{d}.md", f"d-{d}", "day", f"date: {d}\n", "## Habits\n- [x] [[habits/run|Run]]")
        n = {x["id"]: x for x in self.page()[1]["nodes"]}
        self.assertEqual([i for i, _ in n["h-1"]["back"]], ["n-2"])
        self.assertEqual([i for i, _ in n["d-2026-12-11"]["out"]], ["h-1"])         # the day page still leads to its habits


if __name__ == "__main__":
    unittest.main()
