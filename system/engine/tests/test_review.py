"""Tests for the weekly review: what it asks, what one press does, and that private things stay out of it."""
import json
from datetime import timedelta

from test_organize import NOW, Base

from brain import clicks, days, phone, review, ui
from brain.config import Brain
from brain.derive import Deriver
from brain.journal import Journal
from brain.vault import Vault

TODAY = NOW.date()                      # a Saturday: the review day
AT = TODAY.isoformat()
ago = lambda n: (NOW - timedelta(days=n)).isoformat(timespec="seconds")


class Review(Base):
    def setUp(self):
        super().setUp()
        self.k = 0
        self.put("plans", "p-tower", "plan", "Bean tower", "active", 23, next_action="Measure the poles")
        self.put("plans", "p-new", "plan", "New desk", "active", 2)
        self.put("goals", "g-job", "goal", "Learn the cello", "active", 9)
        self.put("goals", "g-secret", "goal", "Very private wish", "active", 60, sensitive="true")
        self.put("ideas", "i-old", "idea", "Rain lamp", "seed", 90)
        self.put("interests", "n-fold", "interest", "Origami", "active", 200)
        self.put("worklists", "w-todo", "worklist", "To do", "active", 5, body="- [ ] Renew the passport due:2026-12-01 #travel\n- [ ] Buy a lamp\n"
                 "- [ ] Ask about the letter due:2026-12-01 #private\n- [x] Sell the bike done:2026-12-10\n- [x] Old thing done:2026-12-03\n")
        vault = Vault(self.brain)
        page = days.ensure_day(vault, Journal(self.brain), TODAY)
        days.add_line(page, "Today", "- [ ] Start the course ↻4")
        days.add_line(page, "Today", "- [ ] Water the plants ↻1")
        vault.save(page)

    def put(self, folder, nid, kind, title, status, old, body="", **fm):
        extra = "".join(f"{k}: {v}\n" for k, v in fm.items())
        (self.root / folder / f"{nid}.md").write_text(f"---\nid: {nid}\ntype: {kind}\ntitle: {title}\nstatus: {status}\ncreated: {ago(old)}\nupdated: {ago(old)}\nauthor: human\n{extra}---\n\n# {title}\n\n{body}", encoding="utf-8", newline="\n")

    def model(self, brain=None):
        brain = brain or self.brain
        return review.model(Vault(brain), brain.clock.now())

    def say(self, **ev):
        self.k += 1
        clicks.record(self.brain, {"id": f"e{self.k}", "at": f"{AT}T21:00:00+00:00", "date": AT, "do": "week", "week": AT, **ev})
        return clicks.consume(Vault(self.brain), Journal(self.brain))["failed"]

    def titles(self, m=None):
        return [a["title"] for a in (m or self.model())["asks"]]

    def ask(self, part):
        return next(a for a in self.model()["asks"] if part in a["title"])

    def test_what_it_asks(self):
        m = self.model()
        self.assertEqual((m["at"], m["next"]), (AT, "2026-12-19"))
        self.assertEqual(self.titles(m), ["“Start the course” was moved 4 times", "“Renew the passport” is 11 days late", "Bean tower hasn’t moved for 3 weeks",
                                          "Is “Learn the cello” still a goal?", "Still into Origami?"])
        self.assertEqual(self.ask("tower")["why"], "The next step was: Measure the poles")
        self.assertEqual((m["sum"]["tasks"], m["sum"]["before"]), (1, 1))
        self.assertEqual(m["old"]["id"], "i-old")
        self.assertNotIn("private", json.dumps(m).lower()); self.assertNotIn("letter", json.dumps(m))

    def test_it_stays_until_the_next_one(self):
        self.assertEqual(self.model(Brain(self.root, now=NOW + timedelta(days=6)))["at"], AT)
        self.assertEqual(self.model(Brain(self.root, now=NOW + timedelta(days=7)))["at"], "2026-12-19")
        self.assertEqual(self.say(state="over"), [])
        self.assertEqual(self.model(), {"at": AT, "next": "2026-12-19", "over": True})
        self.assertIn("asks", self.model(Brain(self.root, now=NOW + timedelta(days=7))))
        self.say(state="open"); self.assertIn("asks", self.model())

    def test_one_press_on_a_note_and_undo(self):
        before = self.read("plans/p-tower.md")
        self.assertEqual(self.say(node="p-tower", state="drop"), [])
        self.assertEqual(self.fm("plans/p-tower.md")["status"], "abandoned")
        self.assertNotIn("Bean tower", str(self.titles()))
        self.assertEqual(self.say(node="p-tower", state="back"), [])
        self.assertEqual(self.read("plans/p-tower.md"), before)
        self.say(node="p-tower", state="keep")                      # looked at: not asked again next week
        self.assertEqual(self.fm("plans/p-tower.md")["status"], "active")
        later = Brain(self.root, now=NOW + timedelta(days=7))
        self.assertNotIn("Bean tower", str(self.titles(self.model(later))))
        self.say(node="g-job", state="pause"); self.say(node="n-fold", state="pause")
        self.assertEqual((self.fm("goals/g-job.md")["status"], self.fm("interests/n-fold.md")["status"]), ("paused", "dormant"))

    def test_a_task_goes_to_monday_and_back(self):
        before = self.read("worklists/w-todo.md"), self.read(f"days/{AT}.md")
        late, slid = self.ask("passport"), self.ask("course")
        self.assertEqual(self.say(node=late["id"], text=late["text"], state="monday"), [])
        self.assertIn("- [ ] Renew the passport #travel due:2026-12-14\n", self.read("worklists/w-todo.md"))
        self.assertEqual(self.say(node=slid["id"], text=slid["text"], state="monday"), [])
        self.assertIn("- [ ] Start the course due:2026-12-14", self.read("worklists/w-todo.md"))
        self.assertIn("- [>] Start the course ↻4 → [[worklists/w-todo|To do]]", self.read(f"days/{AT}.md"))
        self.assertEqual(len(self.titles()), 3)
        for a in (slid, late):
            self.assertEqual(self.say(node=a["id"], text=a["text"], state="back"), [])
        self.assertIn("- [ ] Start the course ↻4\n", self.read(f"days/{AT}.md")); self.assertNotIn("- [>]", self.read(f"days/{AT}.md"))
        self.assertIn("- [ ] Renew the passport #travel due:2026-12-01\n", self.read("worklists/w-todo.md"))
        self.assertNotIn("Start the course", self.read("worklists/w-todo.md")); self.assertEqual(before[0].count("- ["), self.read("worklists/w-todo.md").count("- ["))
        self.say(node=late["id"], text=late["text"], state="drop"); self.assertIn("- [-] Renew the passport", self.read("worklists/w-todo.md"))
        self.say(node=late["id"], text=late["text"], state="back"); self.assertIn("- [ ] Renew the passport", self.read("worklists/w-todo.md"))

    def test_what_is_refused(self):
        self.assertEqual(self.say(node="g-secret", state="drop"), ["no such note"])
        self.assertEqual(self.say(node="p-tower", state="burn"), ["unknown answer 'burn'"])
        self.assertEqual(self.say(node="p-tower", state="back"), ["that was not answered here"])
        self.assertEqual(self.say(node="i-old", state="drop"), ["a idea is not asked about"])
        self.assertEqual(self.say(node="w-todo", text="Never there", state="drop"), ["no such task"])
        self.assertTrue(self.say(week="2026-12-11", node="p-tower", state="drop")[0].startswith("no such week"))
        self.assertEqual(self.fm("goals/g-secret.md")["status"], "active")

    def test_the_phone_gets_it_through_its_own_filter(self):
        vault = Vault(self.brain)
        page = ui.Page(Deriver(vault, [], Journal(self.brain)))
        full = page.model()
        full["week"]["asks"].append({"key": "x", "id": "g-secret", "kind": "goal", "title": "A wish", "why": "", "answers": []})
        full["week"]["asks"].append({"key": "y", "id": "p-new", "kind": "plan", "title": "Say it #private", "why": "", "answers": []})
        full["week"]["extra"] = "never"
        week = phone.trim(full, vault)["week"]
        self.assertEqual(len(week["asks"]), 5); self.assertNotIn("extra", week); self.assertEqual(week["old"]["id"], "i-old")
        self.assertIn("“Start the course” was moved 4 times", [a["title"] for a in week["asks"]])
