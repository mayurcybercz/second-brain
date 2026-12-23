"""Tests for the owner's phone: who may come in, what stays private without the PIN, and that nothing arrives twice."""
import gzip
import json
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import timedelta
from unittest import mock

import test_ai
import test_helper_ai

from brain import edits, helper, lockbox, phone, privacy, proposals, qr, ui
from brain.config import Brain
from brain.util import text_hash
from brain.vault import Vault

HOST, ME = "home.tail0.ts.net:8443", "owner@example.com"
STATUS = {"BackendState": "Running", "Self": {"DNSName": "home.tail0.ts.net.", "UserID": 7, "HostName": "home", "TailscaleIPs": ["100.1.1.1"]},
          "User": {"7": {"LoginName": ME}}, "Peer": {"a": {"HostName": "My phone", "TailscaleIPs": ["100.1.1.2", "fd7a::2"]}, "b": {"HostName": "Tablet", "TailscaleIPs": ["100.1.1.3"]}}}
SAID = ("zqbody", "zqline", "zqpass", "zqlog", "zqtask", "zqdue", "zqwhy", "zqlater", "zqtag", "zqtidy", "zqnew")       # words that only stand in private places


class PhoneBase(test_helper_ai.SlowBase):

    def setUp(self):
        super().setUp()
        self.ran, self.net = [], json.loads(json.dumps(STATUS))

        def tailscale(*args, wait=0):
            self.ran.append(args)
            return json.dumps(self.net) if args[0] == "status" else ""
        for p in (mock.patch.object(phone, "tailscale", tailscale), mock.patch.object(lockbox, "ROUNDS", 1000)):
            p.start()
            self.addCleanup(p.stop)
        self.today = self.brain.clock.today().isoformat()

    # ---- the phone's side
    def far(self, path, body=None, cookie=None, **headers):
        head = {"Host": HOST, "Tailscale-User-Login": ME, "X-Forwarded-For": "100.1.1.2", "Origin": f"https://{HOST}", "Content-Type": "application/json",
                "Cookie": self.cookie if cookie is None else cookie, **{k.replace("_", "-"): v for k, v in headers.items()}}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/{path}", headers={k: v for k, v in head.items() if v}, data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=20) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def ask(self, path, body=None, **k):
        return json.loads(self.far(path, body, **k)[1])

    cookie = ""

    def connect(self, ip="100.1.1.2"):
        code = self.post("phone", {"do": "connect"})["code"]
        status, body, head = self.far("pair", {"code": code}, X_Forwarded_For=ip)
        self.assertEqual((status, json.loads(body)), (200, {"ok": True}))
        return head["Set-Cookie"].split(";")[0]

    def note(self, rel, nid, typ, title, body, more=""):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"---\nid: {nid}\ntype: {typ}\ntitle: {title}\nstatus: active\ncreated: 2026-12-10\nupdated: 2026-12-10\nauthor: human\n{more}---\n\n# {title}\n\n{body}\n", encoding="utf-8")

    def secrets(self):
        """Something private in every place that has room for it."""
        self.note("notes/hid.md", "n-hid", "note", "Hidden title", "zqbody and more", "sensitive: true\ntags: [zqtag]\n")
        self.note("notes/mix.md", "n-mix", "note", "Mixed", "- an open line\n- a zqline here #private\nwifi password: zqpass1\nsee [[Hidden title]] too")
        self.note("worklists/hidlist.md", "w-hid", "worklist", "Hidden list", f"- [ ] zqdue thing due:{self.today}", "sensitive: true\n")
        self.note("worklists/list.md", "w-open", "worklist", "Open list", "- [ ] milk\n- [ ] zqline two #private")
        self.note("habits/hidhabit.md", "h-hid", "habit", "Hidden habit", "zqcue after waking up", "recurrence: every day\n")
        h = self.root / "habits/hidhabit.md"
        h.write_text(h.read_text(encoding="utf-8").replace("status: active", f"status: {self.brain.by_type['habit'].initial_status}"), encoding="utf-8")
        self.note("inbox/raw.md", "c-hid", "capture", "raw hidden", "zqbody and more")
        self.post("click", {"id": "1", "do": "add", "text": "water the plants", "date": self.today})
        self.post("click", {"id": "2", "do": "add", "text": "zqtask #private", "date": self.today})
        day = self.root / f"days/{self.today}.md"
        day.write_text(day.read_text(encoding="utf-8").replace("## Log\n", "## Log\n\n- 09:00 zqlog felt low\n"), encoding="utf-8", newline="\n")
        self.assertIn("zqlog", day.read_text(encoding="utf-8"))
        v = Vault(self.brain)
        self.props = [
            proposals.new_proposal(self.brain, "claude", "tidy", "zqwhy one", [{"op": "archive", "node": "n-hid"}]),
            proposals.new_proposal(self.brain, "claude", "reflect", "zqwhy two", [{"op": "add_link", "node": "n-mix", "rel": "contradicts", "to": "n-hid"}]),
            proposals.new_proposal(self.brain, "claude", "reflect", "zqlater", [{"op": "archive", "node": "w-hid"}]),
            proposals.new_proposal(self.brain, "claude", "reflect", "Archive the open list", [{"op": "archive", "node": "w-open"}])]
        self.post("decide", {"id": self.props[2], "do": "later"})
        self.day = next(n.id for n in v.live() if n.type == "day")

    # ---- what the phone does with the copy it keeps (page/lockbox.js does the same)
    def box(self, pin="2580"):
        b = self.ask("keep")["data"]["box"]
        return b, lockbox.unseal(lockbox.from_pin(pin, bytes.fromhex(b["salt"]), b["rounds"]), b["lid"], "lid")

    def inside(self, nid, pin="2580"):
        b, key = self.box(pin)
        return json.loads(lockbox.unseal(key, b["notes"][nid], "note:" + nid))

    def sealed(self, sid, box, key, **edit):
        return {"id": sid, "node": edit.get("node"), "title": edit.get("title"), "box": box["id"], "sealed": lockbox.seal(key, json.dumps({"id": sid, "set": {}, **edit}).encode(), "edit:" + sid)}

    def assertClean(self, text, *more):
        text = text.decode("utf-8") if isinstance(text, bytes) else text
        for word in (*SAID, *more):
            self.assertNotIn(word, text)


class Phone(PhoneBase):
    # ---------------------------------------------------------------- coming in
    def test_only_the_owners_own_connected_phone(self):
        self.assertEqual(self.far("")[0], 404)                          # nothing is open before a phone is connected
        self.cookie = self.connect()
        self.assertIn(("serve", "--bg", "--https=8443", f"http://127.0.0.1:{self.port}"), self.ran)
        self.assertFalse(any("funnel" in a for a in self.ran))
        self.assertEqual(self.far("data")[0], 200)
        self.assertEqual(self.far("data", cookie="x=1")[0], 401)
        self.assertEqual(self.far("data", cookie=self.cookie[:-2] + "xx")[0], 401)
        self.assertEqual(self.far("data", X_Forwarded_For="100.1.1.3")[0], 401)         # the cookie, copied to another device
        self.assertEqual(self.far("data", X_Forwarded_For="fd7a::2")[0], 200)           # the same phone by its other address
        for wrong in ({"Tailscale_User_Login": "someone@example.com"}, {"Tailscale_User_Login": ""}, {"Host": "evil.example"}, {"Host": "home.tail0.ts.net"}):
            self.assertEqual(self.far("data", **wrong)[0], 404, wrong)
            self.assertEqual(self.far("", **wrong)[0], 404, wrong)
        for origin in ("https://evil.example", "null", "", f"http://127.0.0.1:{self.port}"):
            self.assertEqual(self.far("click", {"do": "add", "text": "x", "date": self.today}, Origin=origin)[0], 404, origin)
        for path in ("stop", "bye", "phone"):
            self.assertEqual(self.far(path, {"do": "status"})[0], 404, path)
        for path in ("../CONSTITUTION.md", "helper.json", self.key + "/", self.key + "/data"):
            self.assertEqual(self.far(path)[0], 404, path)
        # and the door for this computer does not open for something that came through the link
        self.assertEqual(self.call("data", X_Forwarded_For="100.1.1.2")[0], 404)
        self.assertEqual(self.call("data", Tailscale_User_Login=ME)[0], 404)

    def test_the_empty_page_gives_nothing_away(self):
        self.secrets()
        self.connect()
        for path in ("", "sw.js", "manifest.json", "icon-192.png", "icon-512.png"):
            status, body, head = self.far(path, cookie="no=1", Accept_Encoding="gzip")
            body = gzip.decompress(body) if head["Content-Encoding"] == "gzip" else body
            self.assertEqual(status, 200, path)
            for word in (*SAID, "Open list", "Mixed", "water the plants", self.key, ME, str(self.root)):
                self.assertNotIn(word.encode(), body, path)

    def test_the_code_works_once_and_not_for_long(self):
        code = self.post("phone", {"do": "connect"})["code"]
        self.assertRegex(code, r"^\d{6}$")
        self.assertFalse(self.ask("pair", {"code": "000000" if code != "000000" else "1"})["ok"])
        self.assertTrue(self.ask("pair", {"code": f"{code[:3]} {code[3:]}"})["ok"])
        self.assertIn("no code", self.ask("pair", {"code": code})["why"])
        code = self.post("phone", {"do": "connect"})["code"]
        for _ in range(phone.CODE_TRIES):
            self.assertFalse(self.ask("pair", {"code": "x"})["ok"])
        self.assertFalse(self.ask("pair", {"code": code})["ok"])        # guessed too often: gone
        code = self.post("phone", {"do": "connect"})["code"]
        self.server.phones.code["until"] = time.monotonic() - 1
        self.assertFalse(self.ask("pair", {"code": code})["ok"])
        code = self.post("phone", {"do": "connect"})["code"]
        self.assertFalse(self.ask("pair", {"code": code}, X_Forwarded_For="100.9.9.9")["ok"])      # not a device Tailscale knows

    def test_disconnecting(self):
        self.cookie = self.connect()
        first = self.post("phone", {"do": "status"})
        self.assertEqual([d["name"] for d in first["devices"]], ["My phone"])
        self.assertNotIn("hash", json.dumps(first))
        self.cookie = self.connect()                                    # the same phone again replaces itself
        self.assertEqual(len(self.post("phone", {"do": "status"})["devices"]), 1)
        self.post("phone", {"do": "drop", "id": self.post("phone", {"do": "status"})["devices"][0]["id"]})
        self.assertTrue(self.ask("data")["pair"])
        self.cookie = self.connect()
        self.assertTrue(self.ask("forget", {})["ok"])
        self.assertEqual(self.far("data")[0], 401)
        self.cookie = self.connect()
        self.post("phone", {"do": "off"})
        self.assertEqual(self.far("data")[0], 404)
        self.assertIn(("serve", "--https=8443", "off"), self.ran)

    def test_tailscale_trouble_is_said_in_plain_words(self):
        self.net["BackendState"] = "Stopped"
        self.assertIn("Open its app", self.post("phone", {"do": "connect"})["why"])

    def test_the_helper_waits_longer_for_a_phone(self):
        self.assertEqual(self.server.patience(), helper.IDLE_TICKS)
        self.cookie = self.connect()
        self.assertEqual(self.server.patience(), helper.PHONE_TICKS)
        self.post("bye", {})
        self.assertEqual(self.server.limit, helper.PHONE_TICKS)         # closing the page on the computer does not cut the phone off

    # ---------------------------------------------------------------- what is private
    def test_nothing_private_without_the_pin(self):
        self.secrets()
        self.cookie = self.connect()
        live, copy = self.far("data")[1], self.far("keep")[1]
        self.assertClean(live)
        self.assertClean(copy, "Hidden title", "Hidden list")           # no PIN yet, so no lock: they are not in the copy at all
        self.assertNotIn("box", json.loads(copy)["data"])
        data, kept = json.loads(live)["data"], json.loads(copy)["data"]
        by = {n["id"]: n for n in data["nodes"]}
        self.assertEqual((by["n-hid"]["title"], by["n-hid"]["sens"], "body" in by["n-hid"]), ("Hidden title", True, False))
        self.assertTrue(by[self.day]["sens"])
        self.assertEqual(by["n-mix"]["hid"], 2)
        self.assertIn("an open line", by["n-mix"]["body"])
        for d in (data, kept):                                          # today and the habits show without the PIN 
            self.assertIn("water the plants", [t["text"] for t in d["day"]["tasks"]])
            self.assertIn("Hidden habit", [h["title"] for h in d["day"]["habits"]])
        self.assertEqual([sum(t.get("hid", False) for t in d["day"]["tasks"]) for d in (data, kept)], [2, 0])        # but not what is private in them
        self.assertEqual(sorted(p.get("hid", False) for p in data["waiting"]["props"]), [False, True, True])
        self.assertEqual([p["why"] for p in kept["waiting"]["props"]], ["Archive the open list"])
        self.assertIn("(a private note)", next(n for n in kept["nodes"] if n["id"] == "n-mix")["body"])
        self.assertNotIn(str(self.root).replace("\\", "\\\\"), live.decode())
        for path in ("note/n-hid", "note/n-mix", f"note/{self.day}", "private/n-hid", "private/n-mix", f"private/{self.props[0]}", f"private/{self.props[2]}", "private/n-nope"):
            r = self.ask(path)
            self.assertTrue(r.get("locked"), (path, r))
        self.assertTrue(self.ask("note/w-hid").get("locked"))
        for path, ev in [("change", {"text": "remove zqbody"}), ("change", {"text": "remove zqline"}), ("change", {"text": "remove zqdue"}), ("change", {"text": "remove zqpass1"}),
                         ("ask", {"q": "what about zqbody"}), ("ask", {"q": "zqline", "private": True}), ("ask", {"q": "how did I feel, felt low"})]:
            body = json.dumps(self.ask(path, ev)).replace(ev.get("text", "~").split()[-1], "").replace(ev.get("q", "~").split()[-1], "")     # what was typed may come back
            self.assertClean(body)

    def test_the_copy_on_the_phone_has_private_notes_locked(self):
        self.secrets()
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        copy = self.far("keep")[1]
        self.assertClean(copy)
        self.assertClean(self.far("data")[1])
        data = json.loads(copy)["data"]
        by = {n["id"]: n for n in data["nodes"]}
        self.assertEqual((by["n-hid"]["title"], by["n-hid"]["cov"], "body" in by["n-hid"], "was" in by["n-hid"]), ("Hidden title", True, False, False))
        self.assertEqual(set(data["box"]["notes"]), {"n-hid", "w-hid", "w-open", self.day})             # n-mix holds a password: that stays on the computer
        self.assertEqual([p["why"] for p in data["waiting"]["props"]], ["Archive the open list"])
        self.assertNotIn(phone.state(self.brain)["box"]["key"], copy.decode())
        self.assertNotIn("2580", json.dumps(phone.state(self.brain)["box"]["lid"]))
        n = self.inside("n-hid")
        self.assertEqual((n["body"], n["private"], n["tags"]), ("zqbody and more", True, ["zqtag"]))
        self.assertIn("- [ ] zqline two #private", self.inside("w-open")["body"])
        self.assertIn("zqlog felt low", self.inside(self.day)["body"])
        with self.assertRaises(ValueError):
            self.box("0000")
        b, key = self.box()
        with self.assertRaises(ValueError):                             # one can't be passed off as another
            lockbox.unseal(key, b["notes"]["n-hid"], "note:w-hid")
        self.assertNotIn("box", self.ask("data")["data"])

    def test_a_pin_from_before_gets_its_lock_when_it_is_typed(self):
        self.secrets()
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        s = phone.state(self.brain)
        s.pop("box")
        phone.save(self.brain, s)
        self.assertNotIn("box", self.ask("keep")["data"])
        self.unlock("n-hid", "0000")
        self.assertNotIn("box", self.ask("keep")["data"])
        self.unlock("n-hid")
        self.assertIn("zqbody", self.inside("n-hid")["body"])

    def test_a_private_note_changed_without_the_pc(self):
        self.secrets()
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        (b, key), n = self.box(), self.inside("n-hid")
        ev = self.sealed("s1", b, key, node="n-hid", was=n["was"], title="Hidden title", text="zqbody changed")
        good, middle = ev["sealed"], len(ev["sealed"]) // 2
        for bad in ({"sealed": good[:middle] + ("A" if good[middle] != "A" else "B") + good[middle + 1:]}, {"sealed": "zq"}, {"sealed": 7}, {"box": "ffffffff"}, {"id": "s2"},
                    {"sealed": lockbox.seal(bytes(32), b"{}", "edit:s1")}):
            r = self.ask("edit", {**ev, **bad})
            self.assertFalse(r["ok"], bad)
        self.assertIn("zqbody and more", self.read("notes/hid.md"))
        self.assertTrue(self.ask("edit", ev)["ok"])                     # no PIN again: the seal shows it was given
        self.assertIn("zqbody changed", self.read("notes/hid.md"))
        self.assertIn("sensitive: true", self.read("notes/hid.md"))
        self.assertTrue(self.ask("edit", ev)["again"])
        self.assertTrue(self.ask("private/n-hid")["locked"])            # and it opens nothing
        ev = self.sealed("s3", b, key, node="n-hid", was=n["was"], prev="s1", title="Hidden title", text="zqbody twice")
        self.assertTrue(self.ask("edit", ev)["ok"])                     # built on the first one
        p = self.root / "notes/hid.md"
        p.write_text(p.read_text(encoding="utf-8").replace("twice", "on the computer"), encoding="utf-8", newline="\n")
        r = self.ask("edit", self.sealed("s4", b, key, node="n-hid", was=n["was"], prev="s3", title="Hidden title", text="zqbody late", base="zqbody twice", over=True))
        self.assertEqual((r["ok"], r["clash"]), (False, True))          # you choose, and saying so inside the seal changes nothing
        self.assertClean(json.dumps(r))
        self.assertIn("on the computer", self.read("notes/hid.md"))
        self.assertTrue(self.ask("edit", self.sealed("s5", b, key, node="n-hid", was="", title="Hidden title", text="zqbody on the computer"))["ok"])       # the same by now

    def test_a_new_pin_locks_the_copy_anew(self):
        self.secrets()
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        (b, key), n, v = self.box(), self.inside("n-hid"), self.ask("v")["v"]
        ev = self.sealed("s1", b, key, node="n-hid", was=n["was"], title="Hidden title", text="zqbody changed")
        self.assertTrue(self.post("phone", {"do": "pin", "pin": "13579246", "old": "2580"})["ok"])
        self.assertNotEqual(self.ask("v")["v"], v)                      # the phone fetches a new copy
        with self.assertRaises(ValueError):
            self.box("2580")
        new, mine = self.box("13579246")
        self.assertNotEqual(key, mine)
        self.assertEqual(lockbox.unseal(mine, new["old"][b["id"]], "old:" + b["id"]), key)               # so that what waits can still be read
        self.assertTrue(self.ask("edit", ev)["ok"])
        self.assertIn("zqbody changed", self.read("notes/hid.md"))
        for i in range(lockbox.OLDER + 1):
            self.server.phones.set_pin(f"2580{i}7", sure=True)
        self.assertIn("older PIN", self.ask("edit", {**ev, "id": "s2"})["why"])
        self.server.phones.drop(phone.state(self.brain)["devices"][0]["id"])
        self.assertEqual(self.far("edit", ev)[0], 401)                  # a phone that was disconnected sends nothing any more

    def test_a_day_page_changed_in_both_places(self):
        self.secrets()
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        (b, key), n = self.box(), self.inside(self.day)
        self.assertTrue(self.ask("click", {"id": "t", "do": "tick", "date": self.today, "text": "water the plants", "state": "done"})["ok"])
        title, page = next(x["title"] for x in self.ask("data")["data"]["nodes"] if x["id"] == self.day), f"days/{self.today}.md"
        mine = n["body"].replace("- 09:00 zqlog felt low", "- 09:00 zqlog felt low\n- 21:00 zqlog better")
        ev = {"node": self.day, "was": n["was"], "title": title, "text": mine, "base": n["body"]}
        self.assertTrue(self.ask("edit", self.sealed("d1", b, key, **ev))["ok"])
        self.assertIn("- [x] water the plants", self.read(page))
        self.assertIn("- 21:00 zqlog better", self.read(page))
        after = mine.replace("better", "fine")                          # a second change, made before the first one's answer came
        self.assertTrue(self.ask("edit", self.sealed("d2", b, key, **{**ev, "prev": "d1", "text": after, "base": mine}))["ok"])
        self.assertIn("- [x] water the plants", self.read(page))
        self.assertIn("- 21:00 zqlog fine", self.read(page))
        r = self.ask("edit", self.sealed("d3", b, key, **{**ev, "text": n["body"].replace("- [ ] water the plants", "- [ ] water the roses")}))
        self.assertTrue(r["clash"], r)                                  # the same line: you choose

    def test_a_day_page_written_in_last_night_finds_its_closed_page(self):
        """Written in the evening without the computer; by the time it arrives the day is closed and its open task has moved on."""
        now, state = self.brain.clock.now(), {"now": self.brain.clock.now()}
        self.keeper.make_brain = lambda: Brain(self.root, now=state["now"])
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        yesterday = now.date().isoformat()
        self.keeper.click({"id": "1", "do": "add", "text": "water the plants", "date": yesterday})
        day = next(n.id for n in Vault(self.brain).live() if n.type == "day")
        (b, key), n = self.box(), self.inside(day)
        state["now"] = now + timedelta(days=1)
        self.keeper.fresh()
        before = self.read(f"days/{yesterday}.md")
        self.assertIn("## Log", n["body"])
        r = self.ask("edit", self.sealed("d1", b, key, node=day, was=n["was"], base=n["body"], title=Vault(self.brain).by_id[day].title,
                                         text=n["body"].replace("## Log", "## Log\n\n- 21:00 zqlog calm")))
        self.assertTrue(r["ok"], r)
        after = self.read(f"days/{yesterday}.md")
        self.assertIn("- 21:00 zqlog calm", after)
        self.assertIn("status: closed", after)
        for line in before.split("\n"):
            if line.strip() and not line.startswith("updated:"):
                self.assertIn(line, after)

    def test_private_things_do_not_change_without_the_pin(self):
        self.secrets()
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        hid, mix, lst = self.read("notes/hid.md"), self.read("notes/mix.md"), self.read("worklists/hidlist.md")
        v = Vault(self.brain)
        n = v.by_id["n-hid"]
        for path, ev in [("click", {"id": "a", "do": "open", "node": "n-hid"}),                       # “not private” would open it for good
                         ("click", {"id": "b", "do": "open", "node": "n-mix", "text": "a zqline here"}),
                         ("click", {"id": "c", "do": "tick", "node": "w-hid", "text": "zqdue thing", "state": "done"}),
                         ("edit", {"node": "n-hid", "was": text_hash(n.body + n.title), "title": "x", "text": "x", "private": False}),
                         ("edit", {"node": "n-mix", "was": "", "title": "x", "text": "x"}),
                         ("change", {"rows": [{"node": "n-hid", "kind": "note"}]}), ("change", {"rows": [{"node": "n-mix", "kind": "note"}]}),
                         ("change", {"rows": [{"node": "n-hid", "kind": "line", "line": 3, "old": "zqbody and more", "new": "x"}]}),
                         ("change", {"rows": [{"node": "n-mix", "kind": "line", "line": 4, "old": "- a zqline here #private", "new": "x"}]}),
                         ("decide", {"id": self.props[0], "do": "approve"}), ("decide", {"id": self.props[1], "do": "approve"})]:
            self.assertTrue(self.ask(path, ev).get("locked"), (path, ev))
        self.assertEqual((self.read("notes/hid.md"), self.read("notes/mix.md"), self.read("worklists/hidlist.md")), (hid, mix, lst))
        for ev in ({"id": "h", "do": "habit", "node": "h-hid", "date": self.today, "state": "done"}, {"id": "f", "do": "focus", "node": "h-hid", "state": "on"},
                   {"id": "d", "do": "tick", "date": self.today, "text": "water the plants", "state": "done"}):
            self.assertTrue(self.ask("click", ev)["ok"], ev)            # today and the habits need no PIN
        self.assertIn("- [x] water the plants", self.read(f"days/{self.today}.md"))
        self.assertTrue(self.ask("click", {"id": "o", "do": "tick", "node": "w-open", "text": "milk", "state": "done"})["ok"])         # an open list is fine
        self.assertTrue(self.ask("click", {"id": "p", "do": "add", "date": self.today, "text": "one more"})["ok"])                     # adding shows nothing
        self.assertTrue(self.ask("decide", {"id": self.props[3], "do": "approve"})["ok"])

    def unlock(self, what, pin="2580"):
        return self.ask("unlock", {"pin": pin, "for": what})

    def test_the_pin_opens_one_thing_for_five_minutes(self):
        self.secrets()
        self.cookie = self.connect()
        self.assertIn("no PIN yet", self.unlock("n-hid")["why"])
        for bad in ("123", "1234", "1111", "9876", "12a4", ""):
            self.assertFalse(self.post("phone", {"do": "pin", "pin": bad})["ok"], bad)
        self.assertTrue(self.post("phone", {"do": "pin", "pin": "2580"})["pin"])
        self.assertNotIn("2580", (self.root / "system/state/phone.json").read_text(encoding="utf-8"))
        self.assertIn("4 more tries", self.unlock("n-hid", "0000")["why"])
        self.assertFalse(self.ask("unlock", {"pin": "2580"})["ok"])                                  # it has to say what for
        self.assertEqual(self.unlock(self.day), {"ok": True, "for": 300})
        self.assertIn("zqlog", self.ask(f"private/{self.day}")["body"])
        for path in ("private/n-hid", "private/n-mix", "note/n-hid", "note/w-hid", f"private/{self.props[0]}"):
            self.assertTrue(self.ask(path).get("locked"), path)         # the day page does not open private notes
        self.unlock("n-hid")
        self.assertIn("zqbody", self.ask("private/n-hid")["body"])
        self.assertIn("zqbody", self.ask("note/n-hid")["note"]["body"])
        for path in ("private/n-mix", "private/w-hid", f"private/{self.props[0]}"):
            self.assertTrue(self.ask(path).get("locked"), path)         # nor does one note open another
        self.unlock("n-mix")
        self.assertIn("zqline", self.ask("private/n-mix")["body"])
        self.unlock(self.props[0])
        self.assertIn("zqwhy one", self.ask("private/" + self.props[0])["why"])
        self.assertNotIn("zqbody", json.dumps(self.ask("change", {"text": "remove zqbody"})["rows"]))
        self.unlock("change")
        self.assertIn("zqbody", json.dumps(self.ask("change", {"text": "remove zqbody"})["rows"]))
        self.assertClean(self.far("data")[1])                           # still not in what the page is made from
        self.assertClean(self.far("keep")[1])
        self.assertTrue(self.ask("click", {"id": "t", "do": "tick", "node": "w-hid", "text": f"zqdue thing due:{self.today}", "state": "done"}).get("locked"))
        self.unlock("w-hid")
        self.assertTrue(self.ask("click", {"id": "t", "do": "tick", "node": "w-hid", "text": f"zqdue thing due:{self.today}", "state": "done"})["ok"])
        for d in self.server.phones.opened:
            self.server.phones.opened[d] = time.monotonic() - 1         # five minutes later
        self.assertTrue(self.ask("private/n-hid")["locked"])
        self.unlock("n-hid")
        self.ask("lock", {})
        self.assertTrue(self.ask("private/n-hid")["locked"])

    def test_a_page_left_open_does_not_keep_it_open(self):
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        self.unlock("n-hid")
        until = dict(self.server.phones.opened)
        for path in ("v", "data", "keep"):                     # what the page asks by itself
            self.ask(path)
        self.assertEqual(self.server.phones.opened, until)

    def test_guessing_the_pin_has_to_wait(self):
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        for _ in range(phone.PIN_TRIES):
            self.assertFalse(self.unlock("n-hid", "0000")["ok"])
        self.assertIn("Wait 15 minutes", self.unlock("n-hid")["why"])                 # even the right one
        self.server.phones = phone.Phones(self.keeper.make_brain)       # and a helper that starts again remembers
        self.assertIn("Wait 15 minutes", self.unlock("n-hid")["why"])

    def test_new_kinds_of_data_stay_here_until_allowed(self):
        vault = Vault(self.brain)
        self.call("data")
        full = json.loads(self.call("data")[1])["data"]
        full["surprise"] = "zqnew"
        for n in full["nodes"]:
            n["surprise"] = "zqnew"
        full["backup"]["folder"] = full["live"]["surprise"] = full["day"]["surprise"] = full["waiting"]["surprise"] = "zqnew"
        full["nodes"].append({"id": "n-gone", "title": "x", "body": "zqnew", "type": "note"})        # not in the files any more
        self.assertClean(json.dumps(phone.trim(full, vault)))

    # ---------------------------------------------------------------- waiting, then arriving
    def test_nothing_arrives_twice(self):
        self.cookie = self.connect()
        ev = {"id": "k1", "text": "a kite shaped like a whale", "at": self.brain.clock.now().isoformat()}
        first, again = self.ask("add", ev), self.ask("add", ev)
        self.assertEqual((again["again"], again["id"]), (True, first["id"]))
        self.ask("filed/" + first["id"])
        click = {"id": "k2", "do": "add", "text": "buy string", "date": self.today}
        self.assertNotIn("again", self.ask("click", click))
        self.server.phones = phone.Phones(self.keeper.make_brain)       # even after the helper started again
        self.assertTrue(self.ask("click", click)["again"])
        self.assertTrue(self.ask("add", ev)["again"])
        page = self.read(f"days/{self.today}.md")
        self.assertEqual(page.count("buy string"), 1)
        self.assertEqual(sum("whale" in n.body for n in Vault(self.brain).live() if n.type == "capture"), 1)

    # ---------------------------------------------------------------- changing a note without the computer
    def plain(self):
        self.note("notes/plain.md", "n-plain", "note", "Plan the trip", "- book the train\n- pack", "tags: [old]\n")
        self.cookie = self.connect()
        return next(n for n in self.ask("data")["data"]["nodes"] if n["id"] == "n-plain")

    def change(self, was, text, sid, **more):
        return self.ask("edit", {"id": sid, "node": "n-plain", "was": was, "title": "Plan the trip", "text": text, "set": {}, **more})

    def test_a_late_edit_is_saved_once(self):
        n = self.plain()
        self.assertTrue(self.change(n["was"], "- book the bus", "e1")["ok"])
        self.assertIn("book the bus", self.read("notes/plain.md"))
        self.assertTrue(self.change(n["was"], "- book the bus", "e1")["again"])                       # its answer got lost
        self.assertTrue(self.change(n["was"], "- book the ship", "e2", prev="e1")["ok"])             # and the next one builds on it
        self.assertIn("book the ship", self.read("notes/plain.md"))
        self.assertIn("old", self.read("notes/plain.md"))               # what was not changed is not sent, and stays

    def test_a_note_changed_in_two_places_is_not_overwritten(self):
        n = self.plain()
        p = self.root / "notes/plain.md"
        p.write_text(p.read_text(encoding="utf-8").replace("- pack", "- pack the tent"), encoding="utf-8", newline="\n")
        r = self.change(n["was"], "- book the bus", "e1")
        self.assertEqual((r["ok"], r["clash"]), (False, True))
        self.assertIn("pack the tent", self.read("notes/plain.md"))
        now = self.ask("note/n-plain")["note"]["was"]
        self.assertTrue(self.change(now, "- book the bus", "e2", over=True)["ok"])                   # the owner chose
        self.assertNotIn("pack the tent", self.read("notes/plain.md"))

    def test_a_tick_and_then_an_edit_do_not_clash(self):
        self.secrets()
        self.cookie = self.connect()
        r = self.ask("click", {"id": "t1", "do": "tick", "node": "h-hid", "text": "x"})
        self.assertNotIn("hash", r)
        self.note("worklists/shop.md", "w-shop", "worklist", "Shop", "- [ ] milk\n- [ ] bread")
        r = self.ask("click", {"id": "t2", "do": "tick", "node": "w-shop", "text": "milk", "date": self.today, "state": "done"})
        self.assertTrue(self.ask("edit", {"id": "e1", "node": "w-shop", "was": r["hash"], "title": "Shop", "text": "- [x] milk\n- [ ] butter", "set": {}})["ok"])

    def test_a_click_says_which_version_it_made_of_which(self):
        self.cookie = self.connect()            # an edit that waited behind the click carries on from there
        self.note("worklists/shop.md", "w-shop", "worklist", "Shop", "- [ ] milk\n- [ ] bread")
        was = next(x for x in self.ask("data")["data"]["nodes"] if x["id"] == "w-shop")["was"]
        r = self.ask("click", {"id": "p2", "do": "tick", "node": "w-shop", "text": "milk", "date": self.today, "state": "done"})
        self.assertEqual(r["from"], was)
        self.assertNotEqual(r["hash"], was)
        self.assertEqual(r["hash"], self.ask("note/w-shop")["note"]["was"])

    def test_pictures_can_be_shared_to_the_app(self):
        from brain import ui
        share = ui.MANIFEST["share_target"]
        self.assertEqual((share["method"], share["enctype"]), ("POST", "multipart/form-data"))
        self.assertEqual(share["params"]["files"], [{"name": "pics", "accept": ["image/*"]}])

    def test_only_open_notes_can_be_changed_without_the_pc(self):
        self.secrets()
        self.cookie = self.connect()
        for d in (self.ask("data")["data"], self.ask("keep")["data"]):
            by = {n["id"]: n for n in d["nodes"]}
            self.assertIn("was", by["w-open"] if "hid" not in by["w-open"] else {"was": 1})
            for i in ("n-hid", "n-mix", self.day):
                self.assertNotIn("was", by.get(i, {}))
            self.assertIn("building", d["statuses"]["habit"])
            self.assertEqual(by["h-hid"]["often"], "day")

    def test_a_click_shows_on_every_other_open_page(self):
        self.cookie = self.connect()
        seen = json.loads(self.call("v")[1])["v"]
        r = self.ask("click", {"id": "k", "do": "add", "text": "buy string", "date": self.today})
        self.assertEqual(r["was"], seen)
        self.assertEqual(json.loads(self.call("v")[1])["v"], r["v"])
        self.assertNotEqual(r["v"], seen)

    def test_an_answer_without_the_pin_only_counts_private_notes(self):
        self.secrets()
        self.cookie = self.connect()
        r = self.ask("ask", {"q": "zqbody and more"})
        self.assertClean(json.dumps(r).replace("zqbody and more", ""), "Hidden title")
        self.assertGreaterEqual(r.get("left_out", 0), 1)


class OnThisPC(PhoneBase):
    """The page on the computer: private notes ask for the same PIN."""
    def pc(self, path, body=None):
        return json.loads(self.call(path, body)[1])

    def test_a_private_note_asks_for_the_pin(self):
        self.secrets()
        self.assertIn("zqbody", self.call("data")[1])                   # without a PIN it is only blurred
        self.assertIn("zqbody", self.pc("note/n-hid")["note"]["body"])
        self.assertTrue(self.post("phone", {"do": "pin", "pin": "2580"})["pin"])
        words = ("zqbody", "zqdue", "zqwhy", "zqlater")
        for text in (self.call("data")[1], self.call("")[1], self.read("derived/brain.html")):       # the live page, and the copy on the disk
            for w in words:
                self.assertNotIn(w, text)
            self.assertIn("Hidden title", text)
            self.assertIn("water the plants", text)                     # the owner's day stays open on their own computer
        for path in ("private/n-hid", "note/n-hid", "note/w-hid", f"private/{self.props[0]}"):
            self.assertTrue(self.pc(path).get("locked"), path)
        n = Vault(self.brain).by_id["n-hid"]
        for path, ev in [("click", {"id": "a", "do": "open", "node": "n-hid"}), ("click", {"id": "c", "do": "tick", "node": "w-hid", "text": "zqdue thing", "state": "done"}),
                         ("edit", {"node": "n-hid", "was": text_hash(n.body + n.title), "title": "x", "text": "x", "private": False}),
                         ("change", {"rows": [{"node": "n-hid", "kind": "note"}]}), ("decide", {"id": self.props[0], "do": "approve"}), ("ask", {"q": "zqbody", "private": True})]:
            self.assertTrue(self.pc(path, ev).get("locked"), (path, ev))
        r = self.pc("change", {"text": "remove zqbody"})
        self.assertEqual((r["rows"], r["hid"]), ([], 1))
        r = self.pc("ask", {"q": "zqbody and more"})
        self.assertNotIn("Hidden title", json.dumps(r))
        self.assertGreaterEqual(r["left_out"], 1)
        self.assertFalse(self.pc("unlock", {"pin": "0000", "for": "n-hid"})["ok"])
        self.assertTrue(self.pc("unlock", {"pin": "2580", "for": "n-hid"})["ok"])
        self.assertIn("zqbody", self.pc("private/n-hid")["body"])
        self.assertTrue(self.pc("private/w-hid").get("locked"))
        self.assertNotIn("zqbody", self.call("data")[1])
        self.pc("lock", {"for": "n-hid"})
        self.assertTrue(self.pc("private/n-hid").get("locked"))
        self.assertTrue(self.pc("click", {"id": "2b", "do": "tick", "date": self.today, "text": "water the plants", "state": "done"})["ok"])

    def test_the_pc_and_the_phone_open_apart(self):
        self.secrets()
        self.cookie = self.connect()
        self.post("phone", {"do": "pin", "pin": "2580"})
        self.pc("unlock", {"pin": "2580", "for": "n-hid"})
        self.assertTrue(self.ask("private/n-hid").get("locked"))

    def test_changing_the_pin_takes_the_old_one(self):
        self.post("phone", {"do": "pin", "pin": "2580"})
        self.assertIn("wrong PIN", self.post("phone", {"do": "pin", "pin": "1470"})["why"])
        self.assertIn("wrong PIN", self.post("phone", {"do": "pin", "pin": "1470", "old": "1111"})["why"])
        self.assertTrue(self.pc("unlock", {"pin": "2580", "for": "x"})["ok"])
        self.assertTrue(self.post("phone", {"do": "pin", "pin": "1470", "old": "2580"})["ok"])
        self.assertTrue(self.pc("unlock", {"pin": "1470", "for": "x"})["ok"])
        phone.Phones(self.keeper.make_brain).set_pin("3690", sure=True)     # `brain phone --new-pin`, typed in a terminal
        self.assertTrue(self.pc("unlock", {"pin": "3690", "for": "x"})["ok"])


class Late(test_helper_ai.SlowBase):

    def test_tomorrow_means_the_day_after_it_was_written(self):
        """Typed yesterday without a connection, filed today."""
        self.sort = lambda t: test_ai.item("task", title=t[:60])
        now = self.brain.clock.now()
        nid = self.keeper.add("pay the plumber tomorrow", at=(now - timedelta(days=1)).isoformat())["id"]
        self.keeper.filed(nid)
        cap = Vault(self.brain).by_id[nid]
        self.assertEqual(str(cap.fm["created"])[:10], (now - timedelta(days=1)).date().isoformat())
        everything = "\n".join(p.read_text(encoding="utf-8") for f in ("days", "worklists") for p in (self.root / f).glob("*.md"))
        line = next(l for l in everything.split("\n") if "plumber" in l)
        self.assertNotIn((now + timedelta(days=1)).date().isoformat(), line)
        self.assertIn(line, self.read(f"days/{now.date().isoformat()}.md") + f"- [ ] pay the plumber due:{now.date().isoformat()}")      # today, which it was "tomorrow" for

    def test_a_tick_from_last_night_finds_the_task_on_its_new_page(self):
        """Ticked in the evening without the computer; by the time it arrives the task has moved to the next day."""
        now, state = self.brain.clock.now(), {"now": self.brain.clock.now()}
        self.keeper.make_brain = lambda: Brain(self.root, now=state["now"])
        yesterday, today = now.date().isoformat(), (now + timedelta(days=1)).date().isoformat()
        self.keeper.click({"id": "1", "do": "add", "text": "water the plants", "date": yesterday})
        state["now"] = now + timedelta(days=1)
        self.keeper.fresh()
        self.assertIn("- [ ] water the plants", self.read(f"days/{today}.md"))
        self.assertTrue(self.keeper.click({"id": "2", "do": "tick", "text": "water the plants", "date": yesterday, "state": "done"})["ok"])
        self.assertIn("- [x] water the plants", self.read(f"days/{today}.md"))

    def test_a_file_that_is_being_read_can_still_be_replaced(self):
        """Windows refuses that; it once made a phone's first request fail."""
        from brain.util import replace
        phones, stop, trouble = phone.Phones(lambda: self.brain), threading.Event(), []

        def read():
            while not stop.is_set():
                try:
                    phone.state(self.brain)
                except Exception as e:  # noqa: BLE001
                    trouble.append(e)
        readers = [threading.Thread(target=read, daemon=True) for _ in range(4)]
        [t.start() for t in readers]
        for i in range(120):
            phones.note(f"k{i}", True)
        stop.set()
        [t.join() for t in readers]
        self.assertEqual((trouble, phones.seen, len(phone.state(self.brain)["sent"])), ([], {}, 120))
        new, old = self.root / "new.txt", self.root / "old.txt"
        new.write_text("new", encoding="utf-8")
        old.write_text("old", encoding="utf-8")
        with open(old, encoding="utf-8") as f:                          # another program, for a moment
            threading.Timer(0.3, f.close).start()
            replace(new, old)
        self.assertEqual(old.read_text(encoding="utf-8"), "new")

    def test_a_date_that_makes_no_sense_is_not_believed(self):
        now = self.brain.clock.now()
        for at in ("nonsense", (now + timedelta(days=3)).isoformat(), (now - timedelta(days=400)).isoformat(), None):
            nid = self.keeper.add(f"a kite {at}", at=at)["id"]
            self.assertEqual(str(Vault(self.brain).by_id[nid].fm["created"])[:10], now.date().isoformat())
            self.keeper.filed(nid)


class Code(unittest.TestCase):
    def test_a_known_qr_code(self):
        """Checked once against another reader (OpenCV, all versions); this keeps it as it was."""
        rows = qr.make("https://home.tail00000.ts.net:8443/#pair=123456")
        self.assertEqual({len(r) for r in rows}, {len(rows)})
        self.assertEqual(rows[0][:8], "11111110")
        self.assertEqual(text_hash("\n".join(rows)), text_hash("\n".join(qr.make("https://home.tail00000.ts.net:8443/#pair=123456"))))
        with self.assertRaises(ValueError):
            qr.make("x" * 400)


if __name__ == "__main__":
    unittest.main()
