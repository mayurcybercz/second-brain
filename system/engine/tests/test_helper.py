"""Tests for the page's helper: who may come in, what it saves, and when it stops."""
import json
import socket
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import timedelta
from unittest import mock

from test_organize import NOW, Base

from brain import helper, live
from brain.config import Brain
from brain.lock import writing
from brain.vault import Vault

TODAY = NOW.date().isoformat()


class Helper(Base):
    def setUp(self):
        super().setUp()
        self.now = NOW
        self.capture("Gym 3 times a week")
        self.run_organize()
        self.gym = next(n.id for n in Vault(self.brain).live() if n.type == "habit")
        s = helper.settings(self.brain)
        helper.save_settings(self.brain, {**s, "port": 0})      # any free port
        self.server = helper.Server((helper.HOST, 0), s["key"], helper.Keeper(lambda: Brain(self.root, now=self.now)))
        self.port, self.key = self.server.server_address[1], s["key"]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def call(self, path, body=None, key=None, **headers):
        own = f"http://127.0.0.1:{self.port}"
        head = {"Origin": own, "Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}}
        req = urllib.request.Request(f"{own}/{self.key if key is None else key}/{path}", headers={k: v for k, v in head.items() if v},
                                     data=None if body is None else json.dumps(body).encode() if not isinstance(body, bytes) else body)
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=20) as r:
                return r.status, r.read().decode("utf-8"), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8"), e.headers

    def tick(self, state="done", **more):
        return self.call("click", {"id": "x", "do": "habit", "node": self.gym, "date": TODAY, "state": state, **more})

    def test_a_refusal_arrives_even_while_the_page_is_still_sending(self):
        """A connection closed on unread words breaks on Windows, and the page never hears why."""
        own = f"127.0.0.1:{self.port}"
        for where, size, code in (("click", 600_000, 413), ("nothing-here", 600_000, 404)):
            with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
                s.sendall(f"POST /{self.key}/{where} HTTP/1.1\r\nHost: {own}\r\nOrigin: http://{own}\r\nContent-Length: {size}\r\n\r\n".encode())
                for _ in range(6):
                    time.sleep(0.05)
                    s.sendall(b"x" * (size // 6))
                self.assertIn(f" {code} ".encode(), s.recv(200))

    def test_started_again_it_has_the_same_address(self):
        """A page that is still open, and the phone, look for it where it was."""
        self.assertEqual(self.call("v")[0], 200)                         # a connection it has just closed
        self.server.shutdown()
        self.server.server_close()
        with mock.patch("socket.getfqdn", side_effect=AssertionError("asks the network for a name")):
            self.server = helper.Server((helper.HOST, self.port), self.key, self.server.keeper)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.assertEqual(self.call("v")[0], 200)
        with self.assertRaises(OSError):                               # and never two at one address
            helper.Server((helper.HOST, self.port), self.key, self.server.keeper)

    def test_only_the_page_itself_may_come_in(self):
        self.assertEqual(self.call("")[0], 200)
        self.assertEqual(self.call("", key="guess")[0], 404)
        self.assertEqual(self.call("", key="")[0], 404)
        self.assertEqual(self.call("", Host="evil.example:80")[0], 404)         # a web address pointed at this computer
        for origin in ("https://evil.example", "null", None, f"http://127.0.0.1:{self.port + 1}"):
            status, _, _ = self.call("click", {"do": "habit", "node": self.gym, "date": TODAY, "state": "done"}, Origin=origin)
            self.assertEqual(status, 404, origin)
        self.assertEqual(self.call("click", b"x" * 9000)[0], 413)
        self.assertEqual(self.call("click", b"not json")[0], 400)
        self.assertEqual(self.call("../../CONSTITUTION.md")[0], 404)
        self.assertNotIn("[x]", self.read(f"days/{TODAY}.md"))
        head = self.call("")[2]
        self.assertEqual((head["X-Frame-Options"], head["Referrer-Policy"], head["Access-Control-Allow-Origin"]), ("DENY", "no-referrer", None))
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_the_tab_has_its_icon_and_the_file_asks_for_nothing(self):
        self.assertIn('<link rel="icon" href="icon-192.png">', self.call("")[1])
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{self.port}/{self.key}/icon-192.png", timeout=20) as r:
            self.assertEqual((r.status, r.headers["Content-Type"], r.read(4)), (200, "image/png", b"\x89PNG"))
        self.assertNotIn("icon-192.png", self.read("derived/brain.html"))

    def test_a_click_is_saved_at_once_and_shown_on_the_next_load(self):
        status, text, _ = self.tick()
        self.assertEqual((status, json.loads(text)["ok"]), (200, True))
        self.assertIn("- [x] [[habits/gym|Gym]]", self.read(f"days/{TODAY}.md"))
        self.assertIn("1 of 3 this week", self.call("")[1])
        self.tick("open")
        self.assertIn("- [ ] [[habits/gym|Gym]]", self.read(f"days/{TODAY}.md"))
        status, text, _ = self.call("click", {"do": "delete", "node": self.gym, "extra": "x\ny"})
        self.assertFalse(json.loads(text)["ok"])
        self.assertNotIn("extra", self.read("system/page/events.jsonl"))

    def test_the_version_changes_and_a_click_says_which_it_made(self):
        v = lambda: json.loads(self.call("v")[1])["v"]
        html = self.call("")[1]
        first = v()
        self.assertIn(f'<html data-v="{first}"', html)      # the page knows which version it is
        r = json.loads(self.tick()[1])                      # another open page (the phone) has to notice it; the one that clicked is told
        self.assertEqual((r["was"], r["v"]), (first, v()))
        self.assertNotEqual(r["v"], first)
        first = r["v"]
        p = self.root / "habits/gym.md"
        p.write_text(p.read_text(encoding="utf-8").replace("# Gym", "# Gym\n\nLeg day on Friday."), encoding="utf-8")
        second = v()
        self.assertNotEqual(second, first)
        self.assertIn("Leg day on Friday.", self.call("")[1])
        self.now = NOW + timedelta(days=1)                  # midnight passes while the page is open
        self.assertNotEqual(v(), second)
        self.assertTrue((self.root / f"days/{self.now.date().isoformat()}.md").exists())

    def test_an_open_page_gets_new_data_without_loading_again(self):
        html = self.call("")[1]
        first = json.loads(self.call("data")[1])
        self.assertIn(f'<html data-v="{first["v"]}" data-code="{first["code"]}"', html)     # made by the code that answers
        self.assertEqual(first["data"]["day"]["habits"][0]["title"], "Gym")
        p = self.root / "habits/gym.md"
        p.write_text(p.read_text(encoding="utf-8").replace("# Gym", "# Gym\n\n</script> day on Friday."), encoding="utf-8")
        second = json.loads(self.call("data")[1])
        self.assertNotEqual(second["v"], first["v"])
        self.assertTrue(any("</script> day on Friday." in (n.get("body") or "") for n in second["data"]["nodes"]))
        self.assertEqual(self.call("data", key="guess")[0], 404)

    def test_clicks_wait_for_a_running_command(self):
        held, done = threading.Event(), []

        def command():      # another process would hold the file lock; here the same lock in another thread
            with writing(self.brain):
                held.set()
                time.sleep(0.5)
                done.append("command")
        threading.Thread(target=command, daemon=True).start()
        held.wait(5)
        self.assertTrue(json.loads(self.tick()[1])["ok"])
        self.assertEqual(done, ["command"])


class Fresh(Base):
    def test_a_change_during_a_rebuild_is_seen_right_after(self):
        """The evening's upkeep writes down that it is done just when the page is drawn again."""
        keeper = helper.Keeper(lambda: Brain(self.root, now=NOW))
        first, draw = keeper.fresh(), helper.derive.generate

        def slowly(*a, **k):
            r = draw(*a, **k)
            live.remember(self.brain, on="2026-12-01T10:00:00+00:00")       # after the page was drawn, before the rebuild is over
            return r
        (self.root / "notes").mkdir(exist_ok=True)
        (self.root / "notes" / "new.md").write_text("---\nid: n-new\ntype: note\ntitle: New\nstatus: active\n---\n\nwords\n", encoding="utf-8")
        with mock.patch.object(helper.derive, "generate", side_effect=slowly):
            second = keeper.fresh()
        self.assertNotEqual(first, second)
        third = keeper.fresh()
        self.assertNotEqual(second, third)
        self.assertIn(b'"live":{"on":true', keeper.data())
        self.assertEqual(keeper.fresh(), third)                             # and then it is quiet again


class Life(Base):
    def test_it_stops_by_itself_and_sooner_after_goodbye(self):
        helper.save_settings(self.brain, {"key": "k" * 30, "port": 18377})
        t = threading.Thread(target=helper.serve, args=(lambda: self.brain, 0.05), daemon=True)
        t.start()
        for _ in range(100):
            if helper.ask(helper.settings(self.brain), "v"):
                break
            time.sleep(0.05)
        s = helper.settings(self.brain)
        self.assertEqual(helper.ask(s, "v")["code"], helper.code_version())
        helper.ask(s, "bye", post=True)
        t.join(10)
        self.assertFalse(t.is_alive())
        self.assertIsNone(helper.ask(s, "v"))

    def test_told_to_stop_while_busy_it_stops_whoever_asks_something_after_that(self):
        """An open page looks for news all the time. That must not keep a helper alive that was told to stop."""
        helper.save_settings(self.brain, {"key": "k" * 30, "port": 18378})
        busy, ready = threading.Event(), threading.Event()
        with mock.patch.object(helper.Keeper, "tidy_up", lambda keeper: (busy.set(), ready.wait(20))):
            t = threading.Thread(target=helper.serve, args=(lambda: self.brain, 0.05), daemon=True)
            t.start()
            self.assertTrue(busy.wait(10))
            s = helper.settings(self.brain)
            self.assertTrue(helper.ask(s, "stop", post=True))
            self.assertTrue(helper.ask(s, "v"))         # the page, before the helper got round to stopping
            ready.set()
            t.join(3)
        self.assertFalse(t.is_alive())
        self.assertIsNone(helper.ask(s, "v"))


if __name__ == "__main__":
    unittest.main()
