"""python -m unittest discover -s tests      (on practice brains; Windows' tasks, Tailscale and the browser are stand-ins)"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

if os.name != "nt":
    raise unittest.SkipTest("the panel is for Windows")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "system/engine/tests")]
import bridge
bridge.load(bridge.BRAIN)
from test_organize import Base

NOW = datetime(2027, 3, 10, 20, 40, tzinfo=ZoneInfo("Europe/Lisbon"))
ENDS = datetime(2027, 8, 14, 12, 0, tzinfo=timezone.utc)
# The brain's locks belong to a program, so whoever holds one here has to be a program of its own, as in real life.
APART = """
import sys, time; sys.dont_write_bytecode = True
from pathlib import Path
sys.path.insert(0, sys.argv[1]); import bridge
brain = bridge.load(Path(sys.argv[2])); bridge.STATE = Path(sys.argv[3])
bridge.live.schtasks = lambda *a: bridge.helper.start(brain) if a[0] == "/run" else ""
if sys.argv[4] == "hold":
    bridge.hold(brain, 0.1)
elif sys.argv[4] == "look":
    print(bridge.live.run(lambda: brain)["why"])
else:
    with bridge.lock.turn(brain, "live.lock", wait=0):
        print("working", flush=True); sys.stdin.readline()
"""


def fact(**more):
    f = {"live": {"on": True, "at": "21:30", "last": "2027-03-09T21:30:01+00:00", "problem": False}, "due": False, "answers": True, "paused": None,
         "tailscale": {"state": "Running", "ends": ENDS, "online": True}, "phones": 1, "link": True, "seen": NOW - timedelta(minutes=20),
         "backup": {"ready": True, "at": "2027-03-09T21:30:03+00:00", "checked": "2027-03-09T10:15:00+00:00", "problem": None, "off": False, "late": False}, "copies": 3, "drive": True}
    for k, v in more.items():
        f[k] = {**f[k], **v} if isinstance(v, dict) else v
    return f


def words(now=NOW, **more):
    p = bridge.panel(fact(**more), now)
    return p, {r["id"]: (r["tone"], r["text"], r["sub"], r["do"]) for r in p["rows"]}


class Words(unittest.TestCase):
    def test_all_is_well(self):
        p, r = words()
        self.assertEqual((p["tone"], p["tip"]), ("ok", "Second brain active"))
        self.assertEqual(r["brain"], ("ok", "Second brain active", "Upkeep tonight at 21:30", "pause"))
        self.assertEqual(r["phone"], ("ok", "Phone connected", "Last seen today at 20:20", "disconnect"))
        self.assertEqual(r["backup"], ("ok", "Backed up yesterday at 21:30", "3 copies, tested yesterday", "backup"))
        self.assertEqual(r["tailscale"], ("ok", "Tailscale signed in", "Until 14 August", None))

    def test_the_brain(self):
        late = NOW.replace(hour=22)
        self.assertEqual(words(late, due=True)[1]["brain"][2], "Upkeep is due and runs soon")
        self.assertEqual(words(late)[1]["brain"][2], "Next upkeep tomorrow at 21:30")
        self.assertEqual(words(answers=False)[1]["brain"][:2], ("warn", "Second brain not answering"))
        self.assertEqual(words(live={"problem": True})[1]["brain"][:2], ("warn", "Second brain active"))
        p, r = words(answers=False, paused=NOW + timedelta(hours=1))
        self.assertEqual((p["tone"], r["brain"]), ("off", ("off", "Second brain paused", "Until 21:40", "start")))
        self.assertEqual(words(answers=False, paused=NOW + timedelta(hours=9))[1]["brain"][2], "Until tomorrow at 05:40")
        self.assertEqual(words(answers=False, live={"on": False})[1]["brain"][1:], ("Second brain switched off", "No upkeep, no backup", "start"))
        self.assertEqual(words(live={"on": False})[1]["brain"][1], "Second brain open")

    def test_the_phone(self):
        say = lambda **k: words(**k)[1]["phone"]
        self.assertEqual(say(tailscale={"state": "Stopped"})[1:], ("Phone disconnected", "Its changes wait until you connect", "connect"))
        self.assertEqual(say(tailscale={"state": None})[::3], ("warn", "connect"))
        self.assertEqual(say(tailscale={"state": "NeedsLogin"})[::3], ("warn", None))
        self.assertEqual(say(tailscale={"online": False})[:2], ("off", "Phone not in reach"))
        self.assertEqual(say(answers=False)[1::2], ("Phone waits", None))
        self.assertEqual(say(phones=0)[1::2], ("No phone connected", "open"))
        self.assertEqual(say(seen=None)[2], "Not seen yet")

    def test_the_backup(self):
        say = lambda **k: words(**k)[1]["backup"]
        self.assertEqual(say(backup={"late": True})[:2], ("warn", "Your backup is late"))
        self.assertEqual(say(backup={"problem": "secret words"}), ("warn", "The last backup did not work", "Last good copy yesterday at 21:30", "backup"))
        self.assertEqual(say(copies=None)[::3], ("warn", "drive"))
        self.assertEqual(say(copies=None, drive=False)[::3], ("warn", None))          # a USB disk, say
        self.assertEqual(say(copies=None, backup={"off": True, "at": None})[:2], ("off", "No backup set up"))
        self.assertEqual(say(copies=1, backup={"checked": None})[2], "1 copy")
        self.assertEqual(say(backup={"ready": False})[::3], ("warn", "open"))
        self.assertEqual(say(copies=0, backup={"at": None, "checked": None, "late": True}), ("warn", "No backup yet", "Make the first one now", "backup"))
        self.assertEqual(say(copies=0, backup={"at": None, "problem": "secret words"})[2], "There is no copy yet")

    def test_the_sign_in(self):
        say = lambda d: words(tailscale={"ends": d})[1]["tailscale"]
        self.assertEqual(say(datetime(2027, 3, 19, 12, 0, tzinfo=timezone.utc)), ("warn", "Tailscale signs you out soon", "On 19 March, in 9 days", "renew"))
        self.assertEqual(say(datetime(2028, 1, 5, 12, 0, tzinfo=timezone.utc))[2], "Until 5 January 2028")
        self.assertEqual(say(NOW + timedelta(days=1))[2], "Tomorrow")
        self.assertEqual(say(NOW)[2], "Today")
        self.assertEqual(say(None)[2], "Without an end date")
        self.assertEqual(words(tailscale={"state": "NeedsLogin"})[1]["tailscale"][::3], ("warn", "tailscale"))
        self.assertNotIn("tailscale", words(phones=0, tailscale={"state": None})[1])
        self.assertNotIn("tailscale", words(phones=0, tailscale={"ends": NOW})[1])        # it may be there for something else

    def test_a_warning_shows_on_the_icon(self):
        p, _ = words(backup={"late": True})
        self.assertEqual((p["tone"], p["tip"]), ("warn", "Second brain active. Your backup is late"))


REAL = subprocess.Popen


class Practice(Base):
    """A practice brain with its real helper; what reaches outside it is a stand-in."""
    def setUp(self):
        super().setUp()
        self.client = self.tmp / "client"
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        c = self.root / "system/config.yaml"
        c.write_text(c.read_text(encoding="utf-8").replace("port: 8377", f"port: {self.port}"), encoding="utf-8")
        self.brain = bridge.Brain(self.root)
        self.assertEqual(bridge.helper.settings(self.brain)["port"], self.port)
        self.ran, self.opened = [], []
        for target, name, value in ((bridge, "STATE", self.client), (bridge.live, "schtasks", self.task),
                                    (bridge.webbrowser, "open", self.opened.append), (bridge.live, "there", lambda n: True)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.stop)

    def stop(self):
        bridge.helper.stop(self.brain)

    def task(self, *args):
        self.ran.append(args)
        if args[0] == "/run":                       # Windows starts the brain
            bridge.helper.start(self.brain)
        return ""

    def live(self):
        bridge.live.remember(self.brain, on="2026-12-12T09:00:00+00:00")
        bridge.helper.start(self.brain)
        self.assertTrue(bridge.answers(self.brain))

    def apart(self, what, **k):
        p = REAL([sys.executable, "-c", APART, str(HERE), str(self.root), str(self.client), what], stdin=subprocess.PIPE,
                 stdout=subprocess.PIPE, text=True, **k)
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait(), p.stdin.close(), p.stdout.close()))
        return p

    def begin(self, args, **k):
        """`pause` starts its program: the same one, with stand-ins for what reaches outside the practice brain."""
        if args[-1] == "hold":
            self.holder = self.apart("hold")
            return self.holder
        return REAL(args, **k)

    def paused(self, how="60"):
        with mock.patch.object(bridge.subprocess, "Popen", self.begin):
            return bridge.pause(self.brain, how)


class Doing(Practice):
    def test_a_pause_and_its_early_end(self):
        self.live()
        self.assertEqual(self.paused(), {"ok": True})
        self.assertFalse(bridge.answers(self.brain))
        left = (bridge.paused() - self.brain.clock.now()).total_seconds() / 60
        self.assertTrue(58 < left <= 60, left)
        self.assertEqual(self.apart("look").communicate(timeout=20)[0].strip(), "it is already at work")     # the half-hourly look
        self.assertFalse(bridge.answers(self.brain))
        self.assertEqual(bridge.start(self.brain), {"ok": True})
        self.assertEqual(self.holder.wait(5), 0)
        self.assertIsNone(bridge.paused())
        self.assertTrue(bridge.answers(self.brain))
        self.assertTrue(bridge.live.on(self.brain))

    def test_a_pause_ends_by_itself(self):
        self.live()
        with mock.patch.object(bridge, "until", lambda b, how: b.clock.now() + timedelta(seconds=12)):
            self.paused()
        self.assertFalse(bridge.answers(self.brain))
        self.assertEqual(self.holder.wait(30), 0)
        self.assertTrue(bridge.answers(self.brain))
        self.assertEqual(list((self.tmp / "client").glob("pause.json")), [])

    def test_a_pause_whose_program_died_is_none(self):
        self.live()
        bridge._write({"until": (self.brain.clock.now() + timedelta(hours=1)).isoformat(), "held": True})
        self.assertIsNone(bridge.paused())

    def test_a_backup_during_a_pause(self):
        """The brain is the folder around this one, and a pause keeps a file in here that nobody can read."""
        places = self.tmp / "copies"
        places.mkdir()
        c = self.root / "system/config.yaml"
        c.write_text(c.read_text(encoding="utf-8").replace('folder: ""', f"folder: {places.as_posix()}"), encoding="utf-8")
        self.brain = bridge.Brain(self.root)
        bridge.backup.set_password(self.brain, "four plain invented words")
        self.client = self.root / "panel/state"
        with mock.patch.object(bridge, "STATE", self.client):
            self.live()
            self.paused()
            with self.assertRaises(PermissionError):
                (self.client / "pause.lock").read_bytes()
            self.assertEqual(bridge.back_up(self.brain), {"ok": True})
            self.assertIsNotNone(bridge.paused())
        self.assertEqual(len(list(places.glob("*.gpg"))), 1)

    def test_no_pause_during_the_upkeep(self):
        self.live()
        busy = self.apart("work")
        self.assertEqual(busy.stdout.readline().strip(), "working")
        with self.assertRaisesRegex(ValueError, "busy with its upkeep"):
            self.paused()
        self.assertTrue(bridge.answers(self.brain))
        self.assertEqual(list((self.tmp / "client").glob("pause.json")), [])
        busy.communicate("done\n", timeout=10)

    def test_switched_off_and_on(self):
        self.live()
        self.assertEqual(bridge.off(self.brain), {"ok": True})
        self.assertFalse(bridge.answers(self.brain))
        self.assertFalse(bridge.live.on(self.brain))
        self.assertEqual(sum(a[0] == "/delete" for a in self.ran), 2)
        with self.assertRaisesRegex(ValueError, "switched off already"):
            bridge.pause(self.brain, "60")
        bridge.start(self.brain)
        self.assertTrue(bridge.live.on(self.brain) and bridge.answers(self.brain))
        self.assertEqual(sum(a[0] == "/create" for a in self.ran), 2)

    def test_open_goes_to_the_browser(self):
        self.live()
        bridge.show(self.brain)
        self.assertEqual(self.opened, [bridge.helper.address(bridge.helper.settings(self.brain))])
        self.paused()
        bridge.show(self.brain)
        self.assertEqual(len(self.opened), 2)
        self.assertIsNone(bridge.paused())

    def test_open_leaves_a_switched_off_brain_switched_off(self):
        started = []
        with mock.patch.object(bridge.subprocess, "Popen", lambda a, **k: started.append(a)):
            bridge.show(self.brain)
        self.assertEqual(started[0][-1], "ui")
        self.assertFalse(bridge.live.on(self.brain))
        self.assertEqual(self.ran, [])

    def test_drive_is_only_opened(self):
        started = []
        with mock.patch.object(bridge.subprocess, "Popen", lambda a, **k: started.append(a)), \
                mock.patch.object(bridge.live, "program", lambda n: [n]):
            bridge.DO["drive"](self.brain)
        self.assertEqual((started, self.ran, bridge.live.on(self.brain)), ([["google drive"]], [], False))

    def test_the_phone(self):
        said = []
        with mock.patch.object(bridge.phone, "tailscale", lambda *a, **k: said.append(a) or ""), \
                mock.patch.object(bridge.live, "program", lambda n: None):
            bridge.disconnect(self.brain)
            bridge.connect(self.brain)
        self.assertEqual([a[0] for a in said], ["down", "up"])

    def test_due_is_what_the_brain_says(self):
        now = self.brain.clock.now()
        with mock.patch.object(bridge, "tailscale", lambda: {"state": None, "ends": None, "online": False}):
            bridge.live.remember(self.brain, on=now.isoformat())       # switched on just now: nothing was missed
            self.assertFalse(bridge.facts(self.brain)["due"])
            bridge.live.remember(self.brain, on=(now - timedelta(days=2)).isoformat())
            self.assertTrue(bridge.facts(self.brain)["due"])
            bridge.live.remember(self.brain, on=None)
            self.assertFalse(bridge.facts(self.brain)["due"])

    def test_looking_does_not_keep_a_switched_off_brain_awake(self):
        asked = []
        with mock.patch.object(bridge, "tailscale", lambda: {"state": None, "ends": None, "online": False}), \
                mock.patch.object(bridge.helper, "ask", lambda *a, **k: asked.append(a)):
            self.assertFalse(bridge.facts(self.brain)["answers"])
            with socket.create_server(("127.0.0.1", self.port)):
                self.assertTrue(bridge.facts(self.brain)["answers"])
        self.assertEqual(asked, [])

    def test_how_long(self):
        t = bridge.until(self.brain, "morning")
        self.assertEqual((t.hour, t.minute), bridge.live.config(self.brain)["morning"])
        self.assertTrue(timedelta(0) < t - self.brain.clock.now() <= timedelta(days=1))
        for wrong in ("0", "2000", "-5", "soon", ""):
            with self.assertRaises(ValueError):
                bridge.until(self.brain, wrong)

    def test_nothing_of_the_brain_is_changed_by_a_look(self):
        # looking makes the secret address once, if there was none; nothing else
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        bridge.panel(bridge.facts(self.brain), self.brain.clock.now())
        self.assertEqual({p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}, before)


class Program(unittest.TestCase):
    def test_every_brain_has_its_own_pause(self):
        self.addCleanup(setattr, bridge, "STATE", bridge.STATE)
        self.assertEqual(bridge.STATE, HERE / "state")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "system").mkdir()
            (Path(d) / "system/config.yaml").write_text("", encoding="utf-8")
            with mock.patch.object(bridge, "Brain"), mock.patch("brain.config.Brain"):
                bridge.load(Path(d))
        self.assertEqual(bridge.STATE.parent, HERE / "state")

    def run_it(self, *args):
        r = subprocess.run([sys.executable, "-B", str(HERE / "bridge.py"), *args], capture_output=True, timeout=60)
        return json.loads(r.stdout), r.stderr

    def test_a_mistake_is_said_not_thrown(self):
        self.assertEqual(self.run_it("dance"), ({"ok": False, "why": "there is no 'dance' here"}, b""))
        out, err = self.run_it("--brain", str(HERE), "status")
        self.assertFalse(out["ok"])
        self.assertIn("no brain in", out["why"])


if __name__ == "__main__":
    unittest.main()
