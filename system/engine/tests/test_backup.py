"""Tests for the locked copies: they open, they match, they refuse, and old ones are thinned out."""
import contextlib
import io
import json
import os
import subprocess
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from test_organize import NOW, Base

from brain import backup, cli
from brain.config import Brain
from brain.lock import writing

PASSWORD = "correct horse battery staple"
NOTE = "---\nid: n-1\ntype: note\ntitle: Café ideas ☕\nstatus: active\ncreated: 2026-12-12T20:00:00+00:00\nupdated: 2026-12-12T20:00:00+00:00\nauthor: human\n---\n\n# Café ideas ☕\n\nनमस्ते, the code word is marigold.\n"


class Backup(Base):
    def setUp(self):
        super().setUp()
        # the brain sits two folders down in a project, as the owner's does
        self.project = self.tmp / "project"
        (self.project / "outer").mkdir(parents=True)
        os.replace(self.root, self.project / "outer" / "brain")
        self.root = self.project / "outer" / "brain"
        (self.project / "DESIGN.md").write_text("the look\n", encoding="utf-8")
        (self.project / "docs").mkdir()
        (self.project / "docs" / "plan.md").write_text("the plan\n", encoding="utf-8")
        (self.root / "notes").mkdir(exist_ok=True)
        (self.root / "notes" / "café.md").write_text(NOTE, encoding="utf-8")
        self.drive = self.tmp / "drive"
        self.drive.mkdir()
        cfg = self.root / "system/config.yaml"
        cfg.write_text(cfg.read_text(encoding="utf-8").replace('folder: ""', f"folder: {self.drive.as_posix()}").replace('project: ""', "project: ../.."), encoding="utf-8")
        for a in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"], ["add", "-A"], ["commit", "-qm", "first"]):
            subprocess.run(["git", *a], cwd=self.root, check=True, capture_output=True)
        self.now = NOW
        self.brain = Brain(self.root, now=NOW)

    def make(self, **k):
        return backup.make(self.brain, writing, **k)

    def test_a_copy_comes_back_whole_with_its_history(self):
        backup.set_password(self.brain, PASSWORD)
        (self.root / "system/state/helper.json").write_text('{"key": "secret-address"}', encoding="utf-8")
        (self.root / "notes" / "new.md").write_text("not in git yet\n", encoding="utf-8")
        (self.root / ".gitignore").write_text("pictures/\n", encoding="utf-8")       # as in a real brain: the copy is all there is of them
        for made in ("panel/client.json", "panel/Second brain.exe", "panel/out/icon.png", "panel/state/pause.lock"):      # on each computer anew
            (self.root / made).parent.mkdir(parents=True, exist_ok=True)
            (self.root / made).write_text("made here", encoding="utf-8")
        (self.root / "panel/README.md").write_text("the panel\n", encoding="utf-8")
        (self.root / "pictures").mkdir(exist_ok=True)
        (self.root / "pictures" / "2026-12-12-0f3a9c41d2e7.webp").write_bytes(b"RIFF\x00\x01picture")
        r = self.make()
        locked = self.drive / "brain-2026-12-12.gpg"
        self.assertTrue(r["made"])
        self.assertEqual(sorted(p.name for p in self.drive.iterdir()), ["HOW TO RESTORE.txt", "brain-2026-12-12.gpg"])
        for word in (b"marigold", b"the plan", b"notes/", PASSWORD.encode()):
            self.assertNotIn(word, locked.read_bytes())
        back = self.tmp / "back"
        out = backup.restore(locked, back, PASSWORD)
        self.assertEqual((back / "docs/plan.md").read_text(encoding="utf-8"), "the plan\n")
        self.assertEqual((out["root"] / "notes/café.md").read_bytes(), (self.root / "notes/café.md").read_bytes())
        self.assertTrue((out["root"] / "notes/new.md").exists())
        self.assertEqual((out["root"] / "pictures/2026-12-12-0f3a9c41d2e7.webp").read_bytes(), b"RIFF\x00\x01picture")
        for private in ("helper.json", "backup.key", "backup.json"):
            self.assertFalse((out["root"] / "system/state" / private).exists(), private)
        self.assertEqual([p.name for p in (out["root"] / "panel").rglob("*")], ["README.md"])
        git = lambda *a: subprocess.run(["git", *a], cwd=out["root"], capture_output=True, text=True).stdout
        self.assertIn("first", git("log", "--oneline"))
        self.assertEqual(git("remote"), "")
        self.assertIn("new.md", git("status", "--short"))
        with self.assertRaisesRegex(ValueError, "not empty"):
            backup.restore(locked, back, PASSWORD)

    def test_the_restore_guide_works_by_hand(self):
        backup.set_password(self.brain, PASSWORD)
        self.make()
        guide = (self.drive / "HOW TO RESTORE.txt").read_text(encoding="utf-8")
        self.assertIn("outer\\brain\\brain", guide)
        self.assertNotIn(PASSWORD, guide)
        backup.unlock(self.drive / "brain-2026-12-12.gpg", self.tmp / "brain.zip", PASSWORD)
        import zipfile
        zipfile.ZipFile(self.tmp / "brain.zip").extractall(self.tmp / "open")
        out = backup.restore(self.tmp / "open", self.tmp / "again")
        self.assertTrue((out["root"] / ".git").is_dir())

    def test_a_wrong_password_or_a_damaged_file_is_refused(self):
        backup.set_password(self.brain, PASSWORD)
        self.make()
        locked = self.drive / "brain-2026-12-12.gpg"
        with self.assertRaisesRegex(ValueError, "did not open"):
            backup.restore(locked, self.tmp / "a", "another password here")
        data = bytearray(locked.read_bytes())
        data[len(data) // 2] ^= 1
        locked.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "did not open"):
            backup.restore(locked, self.tmp / "b", PASSWORD)
        self.assertFalse((self.tmp / "b").exists())

    def test_nothing_changed_means_no_new_copy(self):
        backup.set_password(self.brain, PASSWORD)
        self.make()
        self.brain = Brain(self.root, now=NOW + timedelta(days=1))
        (self.root / "derived").mkdir(exist_ok=True)
        (self.root / "derived/now.md").write_text("counted again\n", encoding="utf-8")
        self.assertFalse(self.make()["made"])
        self.assertFalse(backup.status(self.brain)["late"])
        (self.root / "notes/café.md").write_text(NOTE + "More.\n", encoding="utf-8")
        self.assertEqual(self.make()["name"], "brain-2026-12-13.gpg")
        self.assertEqual(len(backup.copies(self.drive)), 2)

    def test_check_compares_the_newest_copy_with_the_brain(self):
        backup.set_password(self.brain, PASSWORD)
        self.make()
        r = backup.check(self.brain)
        self.assertEqual((r["changed"], r["name"]), ([], "brain-2026-12-12.gpg"))
        (self.root / "notes/café.md").write_text(NOTE + "More.\n", encoding="utf-8")
        self.assertEqual(backup.check(self.brain)["changed"], ["outer/brain/notes/café.md"])
        self.assertTrue(backup.status(self.brain)["checked"])

    def test_old_copies_are_thinned_out_and_nothing_else_is_touched(self):
        today = date(2026, 12, 12)
        names = [f"brain-{(today - timedelta(days=i)).isoformat()}.gpg" for i in range(800)]
        gone = set(backup.surplus(names + ["holiday.jpg", "brain-notes.gpg", "brain-2026-12-01 (1).gpg"], today))
        kept = [n for n in names if n not in gone]
        self.assertEqual(kept[:14], names[:14])
        months = {}
        for n in names:
            months.setdefault(n[6:13], n)           # the newest of each month comes first
        self.assertEqual(set(kept[14:]), set(list(months.values())[:12]) - set(kept[:14]))
        self.assertEqual(len({n[6:13] for n in kept}), 12)
        self.assertTrue(all(backup.NAME.fullmatch(n) for n in gone))
        self.assertEqual(backup.surplus(names[:14], today), [])

    def test_it_says_what_to_do_when_it_cannot(self):
        with self.assertRaisesRegex(ValueError, "Choose a backup password"):
            self.make()
        for poor in ("short", "aaaaaaaaaaaaaaaa", " padded password "):
            with self.assertRaises(ValueError):
                backup.set_password(self.brain, poor)
        backup.set_password(self.brain, PASSWORD)
        self.brain.config["backup"]["folder"] = str(self.tmp / "unplugged")
        with self.assertRaisesRegex(ValueError, "plugged in"):
            self.make()
        self.assertIn("plugged in", backup.status(self.brain)["problem"])
        self.brain.config["backup"]["folder"] = "google drive"
        with mock.patch.object(backup, "drive", return_value=None), self.assertRaisesRegex(ValueError, "Google Drive is not running"):
            self.make()

    def test_the_password_is_not_kept_readable(self):
        backup.set_password(self.brain, PASSWORD)
        self.assertEqual(backup.password_of(self.brain), PASSWORD)
        if os.name == "nt":
            self.assertNotIn(PASSWORD.encode(), (self.root / "system/state/backup.key").read_bytes())
        self.make()
        self.assertNotIn(PASSWORD, json.dumps(backup.state(self.brain)))

    def test_a_demo_never_copies_the_folder_above_it(self):
        (self.project / "DESIGN.md").unlink()
        self.assertEqual(backup.project_of(self.brain), self.root.resolve())

    def test_the_command(self):
        backup.set_password(self.brain, PASSWORD)
        def run(*a):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["--root", str(self.root), *a])
            return out.getvalue()
        self.assertIn("locked, opened again and checked", run("backup"))
        self.assertIn("nothing changed", run("backup"))
        self.assertIn("matches your brain exactly", run("backup", "--check"))
        self.assertIn("backup: last on", run("status"))
        # never from a program: only typed by the owner. Windows calls an empty input a keyboard too.
        with open(os.devnull) as nothing, mock.patch("getpass.getpass", side_effect=AssertionError("it waits for someone to type")):
            for given in (nothing, io.StringIO(), None):
                with mock.patch("sys.stdin", given), self.assertRaises(SystemExit):
                    run("backup", "--set-password")


if __name__ == "__main__":
    unittest.main()
