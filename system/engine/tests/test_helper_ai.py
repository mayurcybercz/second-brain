"""Tests for the helper's slower work: filing in the background, questions, backups, catching up."""
import json
import threading
import time
import unittest
from unittest import mock

from test_ai import AiBase
import test_helper

from brain import ai, backup, helper, privacy
from brain.config import Brain
from brain.vault import Vault


class SlowBase(AiBase):
    call = test_helper.Helper.call

    def setUp(self):
        super().setUp()
        self.gate = threading.Event()
        self.gate.set()
        s = helper.settings(self.brain)
        self.server = helper.Server((helper.HOST, 0), s["key"], helper.Keeper(lambda: Brain(self.root, now=self.brain.clock.now())))
        self.port, self.key, self.keeper = self.server.server_address[1], s["key"], self.server.keeper
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def tearDown(self):
        self.gate.set()
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def claude(self, *a, **k):
        self.gate.wait(20)
        return super().claude(*a, **k)

    def post(self, path, body=None):
        return json.loads(self.call(path, body)[1])


class Slow(SlowBase):
    def test_a_slow_ai_holds_nothing_up(self):
        self.gate.clear()
        start = time.monotonic()
        r = self.post("add", {"text": "a kite shaped like a whale"})
        self.assertTrue(r["ok"])
        self.assertTrue(list((self.root / "inbox").glob("*kite*")))
        self.assertTrue(self.post("click", {"id": "1", "do": "add", "text": "buy string", "date": self.brain.clock.today().isoformat()})["ok"])
        self.assertIn("buy string", self.call("")[1])
        self.assertLess(time.monotonic() - start, 15)
        self.assertFalse(self.keeper.filing[r["id"]]["done"].is_set())
        self.gate.set()
        self.assertIn("Saved as a note", self.post("filed/" + r["id"])["told"][0]["say"])

    def test_if_filing_breaks_it_stays_in_the_inbox(self):
        self.sort = lambda t: 1 / 0
        r = self.post("add", {"text": "a kite shaped like a whale"})
        self.assertIn("inbox", self.post("filed/" + r["id"])["told"][0]["say"])
        self.assertTrue(any(n.type == "capture" and n.status == "new" for n in Vault(self.brain).live()))

    def test_not_private_after_all(self):
        self.private = {"kite": "personal"}
        told = self.post("filed/" + self.post("add", {"text": "a kite shaped like a whale"})["id"])["told"][0]
        self.assertEqual(told["private"], "")
        self.assertTrue(self.post("click", {"id": "1", "do": "open", "node": told["node"]})["ok"])
        self.assertNotIn("sensitive", Vault(self.brain).by_id[told["node"]].fm)
        self.assertFalse(self.post("click", {"id": "2", "do": "open", "node": told["node"]})["ok"])
        self.assertFalse(self.post("click", {"id": "3", "do": "open", "node": r"..\x"})["ok"])

    def test_questions(self):
        self.answer = lambda text: {"found": True, "answer": "A whale [1]."}
        self.post("filed/" + self.post("add", {"text": "a kite shaped like a whale"})["id"])
        r = self.post("ask", {"q": "what shape is the kite?"})
        self.assertEqual((r["ok"], r["found"], r["by"], r["answer"]), (True, True, "claude", "A whale [1]."))
        self.assertFalse(self.post("ask", {"q": " "})["ok"])
        self.assertEqual(self.call("ask", {"q": "x"}, Origin="https://evil.example")[0], 404)
        self.assertEqual(self.call("ask", b"x" * 5000)[0], 413)
        for p in self.root.rglob("*"):                  # nothing about a question is kept
            if p.is_file() and p.suffix in (".md", ".json", ".jsonl", ".log"):
                self.assertNotIn("what shape is the kite", p.read_text(encoding="utf-8"), p)

    def test_change_choose_and_undo(self):
        self.post("click", {"id": "1", "do": "add", "text": "buy string", "date": self.brain.clock.today().isoformat()})
        found = self.post("change", {"text": "remove buy string"})
        self.assertEqual((found["ok"], len(found["rows"]), found["rows"][0]["on"]), (True, 1, True))
        self.assertIn("buy string", self.call("")[1])                   # finding changes nothing
        r = self.post("change", {"rows": [{**{k: found["rows"][0][k] for k in ("node", "kind", "line", "old")}, "new": None}]})
        self.assertTrue(r["ok"], r)
        self.assertNotIn("buy string", self.call("")[1])
        self.assertEqual(self.post("change", {"undo": r["undo"]})["did"], "Put back as it was")
        self.assertIn("buy string", self.call("")[1])
        self.assertIn("any more", self.post("change", {"undo": r["undo"]})["why"])
        self.assertTrue(self.post("change", {"text": "fix the tap"})["add"])
        self.assertFalse(self.post("change", {"rows": []})["ok"])
        self.assertEqual(self.call("change", {"text": "x"}, Origin="https://evil.example")[0], 404)

    def test_deciding_from_the_page(self):
        from brain import proposals
        nid = self.post("filed/" + self.post("add", {"text": "a kite shaped like a whale"})["id"])["told"][0]["node"]
        pid = proposals.new_proposal(self.brain, "claude", "reflect", "Keep it?", [{"op": "archive", "node": nid}])
        self.assertEqual([p["id"] for p in json.loads(self.call("data")[1])["data"]["waiting"]["props"]], [pid])
        r = self.post("decide", {"id": pid, "do": "approve"})
        self.assertTrue(r["ok"] and r["undo"], r)
        self.assertTrue(Vault(self.brain).by_id[nid].archived)
        self.assertEqual(json.loads(self.call("data")[1])["data"]["waiting"]["props"], [])
        self.assertIn("Taken back", self.post("change", {"undo": r["undo"]})["did"])
        self.assertFalse(Vault(self.brain).by_id[nid].archived)
        self.post("decide", {"id": pid, "do": "later"})
        w = json.loads(self.call("data")[1])["data"]["waiting"]
        self.assertEqual((w["props"], [p["id"] for p in w["later"]]), ([], [pid]))
        self.assertFalse(self.post("decide", {"id": "../../config", "do": "approve"})["ok"])
        self.assertEqual(self.call("decide", {"id": pid, "do": "approve"}, Origin="https://evil.example")[0], 404)     # another website cannot approve

    def test_backup_from_the_page(self):
        self.assertIn("Choose a backup password", self.post("backup", {})["why"])
        drive = self.tmp / "drive"
        drive.mkdir()
        cfg = self.root / "system/config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace('folder: ""', f"folder: {drive.as_posix()}"), encoding="utf-8")
        backup.set_password(self.brain, "correct horse battery staple")
        r = self.post("backup", {})
        self.assertEqual((r["ok"], r["made"], r["backup"]["late"]), (True, True, False))
        self.assertEqual(len(backup.copies(drive)), 1)
        self.assertIn('"backup":{"ready":true', self.call("")[1])
        self.assertNotIn("correct horse", self.call("")[1])

    def test_it_catches_up_in_a_quiet_moment(self):
        self.local_away = "closed"
        self.private = {"kite": "personal"}
        told = self.post("filed/" + self.post("add", {"text": "a kite shaped like a whale"})["id"])["told"][0]
        self.keeper.catch_up()
        self.assertTrue(privacy.waiting(Vault(self.brain)))
        self.local_away = None
        self.keeper.catch_up()                          # too soon to try again
        self.assertTrue(privacy.waiting(Vault(self.brain)))
        self.keeper.read_at = (self.keeper.read_at[0], time.monotonic() - helper.REREAD - 1)
        self.keeper.catch_up()
        self.assertFalse(privacy.waiting(Vault(self.brain)))
        self.assertTrue(Vault(self.brain).by_id[told["node"]].fm["sensitive"])
        self.assertEqual(self.to_claude, [])

    def test_related_notes_are_linked_in_a_quiet_moment(self):
        for i in range(10):
            (self.root / "notes" / f"r{i}.md").write_text(
                f"---\nid: r{i}\ntype: note\ntitle: Subject {i}\nstatus: active\ncreated: 2026-12-0{1 + i % 9}\n---\n\nWords {i}\n", encoding="utf-8")
        def near(brain, found):                         # 0 and 1 are about the same thing, everything else is not
            subjects = {}
            for f in found:
                subjects.setdefault("r0" if f["node"] == "r1" else f["node"], len(subjects))
            at = {}
            for f in found:
                v = [0.0] * (len(subjects) + 1)
                v[subjects["r0" if f["node"] == "r1" else f["node"]]] = v[-1] = 1.0
                at[f["key"]] = v
            return at
        def related():
            return sorted((n.id, l["to"]) for n in Vault(self.brain).live() for l in n.links
                          if l["rel"] == "related" and n.id.startswith("r"))
        with mock.patch.object(helper.asking, "index", lambda brain, found, *a: near(brain, found)):
            self.keeper.catch_up()
            first = related()
            self.assertIn(first, ([("r0", "r1")], [("r1", "r0")]))
            self.keeper.read_at = None
            self.keeper.catch_up()                      # nothing is linked twice
        self.assertEqual(related(), first)
        self.assertTrue(self.keeper.uncommitted)

    def test_with_ai_off_nothing_is_asked(self):
        cfg = self.root / "system/config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace("  enabled: true", "  enabled: false"), encoding="utf-8")
        self.assertTrue(self.post("filed/" + self.post("add", {"text": "idea: a kite"})["id"])["told"][0]["say"].startswith("Saved as an idea"))
        self.assertIn("switched off", self.post("ask", {"q": "what kite?"})["why"])
        self.keeper.catch_up()
        self.assertEqual((self.to_claude, self.to_local), ([], []))
        self.assertFalse(ai.enabled(Brain(self.root)))


if __name__ == "__main__":
    unittest.main()
