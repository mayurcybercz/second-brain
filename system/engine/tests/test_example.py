"""Tests for the example brain and for setting up a fresh copy."""
import contextlib
import io
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from test_organize import ROOT

from brain import cli, example, pictures
from brain.config import Brain
from brain.lint import lint
from brain.organize import ROOT_DOCS
from brain.proposals import pending_proposals
from brain.vault import Vault


class Example(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def brain(self, now):
        root = example.build(self.tmp / f"{now:%Y%m%d}", ROOT, now=now, git=False)
        brain = Brain(root, now=now)
        return brain, cli.cycle(brain, "weekly", quiet=True)

    def test_every_life_area_and_kind_of_note_is_there_and_healthy(self):
        # an ordinary day, the last day of a leap February, New Year, and the day after the clocks change
        for now in (datetime(2026, 12, 12, 9), datetime(2028, 2, 29, 23, 30), datetime(2027, 1, 1, 0, 5), datetime(2027, 3, 29, 7)):
            brain, done = self.brain(now.replace(tzinfo=ZoneInfo("Europe/Lisbon")))
            vault = Vault(brain)
            live = vault.live()
            self.assertEqual({n.type for n in live}, {c.node_type for c in brain.charters.values()})
            self.assertEqual(sum(n.type == "area" for n in live), 7)
            self.assertGreater(len([n for n in live if n.type != "day"]), 60)
            self.assertEqual([str(f) for f in lint(vault) if f.severity == "error"], [])
            self.assertEqual((len(done["organized"]["filed"]), len(done["organized"]["evolved"])), (4, 1))
            self.assertEqual({p["proposal"] for p in pending_proposals(brain, vault)} >= {"p-tidy", "p-belief", "p-progress"}, True)
            self.assertEqual(sum(bool(n.fm.get("sensitive")) for n in live), 2)
            today = next(n for n in live if n.type == "day" and n.status == "open")
            self.assertEqual(today.title, f"{now:%a %d %b %Y}")
            self.assertNotRegex("".join(n.body + str(n.fm) for n in live), r"@-?\d")
            with_pictures = [n for n in live if pictures.named(n)]
            self.assertGreater(len(with_pictures), 9)
            self.assertTrue(all(pictures.of(brain, n) for n in with_pictures))
            self.assertEqual([n.title for n in live if pictures.wordless(n)], [f"Picture, {(now - timedelta(days=2)).day} {now - timedelta(days=2):%B %Y}"])

    def test_the_command_writes_it_and_never_into_a_used_folder(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["example", str(self.tmp / "one")])
        self.assertIn("4 of them filed just now", out.getvalue())
        page = (self.tmp / "one/derived/brain.html").read_text(encoding="utf-8")
        self.assertIn("Cycle the coast to Porto", page)
        with self.assertRaises(SystemExit):
            cli.main(["example", str(self.tmp / "one")])


class Setup(unittest.TestCase):
    def test_a_fresh_clone_cannot_upload_notes_by_accident(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            d = Path(d)
            git = lambda *a, cwd: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=cwd, capture_output=True, text=True)
            example.skeleton(d / "brain", ROOT)
            shutil.copyfile(ROOT / ".gitattributes", d / "brain/.gitattributes")       # a real clone has it
            git("init", "-q", "--bare", str(d / "there"), cwd=d)
            git("init", "-q", cwd=d / "brain")
            git("remote", "add", "origin", str(d / "there"), cwd=d / "brain")
            git("add", "-A", cwd=d / "brain")
            git("commit", "-qm", "x", cwd=d / "brain")
            self.assertEqual(git("push", "origin", "HEAD:main", cwd=d / "brain").returncode, 0)     # so far it could
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["--root", str(d / "brain"), "setup"])
            self.assertIn("uploading is switched off", out.getvalue())
            self.assertNotEqual(git("push", "origin", "HEAD:main", cwd=d / "brain").returncode, 0)
            # an update of the engine arrives, and the owner's notes and categories stay
            git("clone", "-q", "-b", "main", str(d / "there"), str(d / "maker"), cwd=d)
            for name, text in {"README.md": "a newer engine\n", "system/taxonomy.yaml": "categories: {from-upstream: {}}\n"}.items():
                (d / "maker" / name).write_text(text, encoding="utf-8", newline="\n")
            git("add", "-A", cwd=d / "maker"); git("commit", "-qm", "update", cwd=d / "maker"); git("push", "-q", cwd=d / "maker")
            with contextlib.redirect_stdout(out):
                cli.main(["--root", str(d / "brain"), "add", "Idea: a garden on the roof"])
                cli.main(["--root", str(d / "brain"), "cycle", "daily"])
            mine = d / "brain/system/taxonomy.yaml"
            mine.write_text(mine.read_text(encoding="utf-8") + "# mine\n", encoding="utf-8", newline="\n")
            git("commit", "-qam", "mine", cwd=d / "brain")
            pulled = subprocess.run(["git", "pull", "-q", "origin", "main"], cwd=d / "brain", capture_output=True, text=True)
            self.assertEqual(pulled.returncode, 0, pulled.stdout + pulled.stderr)
            self.assertEqual((d / "brain/README.md").read_text(encoding="utf-8"), "a newer engine\n")
            self.assertIn("# mine", mine.read_text(encoding="utf-8"))
            self.assertTrue(list((d / "brain/ideas").glob("*garden*.md")))

    def test_the_documents_on_top_are_not_taken_for_notes(self):
        self.assertEqual({p.name for p in ROOT.glob("*.md")} - ROOT_DOCS, set())


if __name__ == "__main__":
    unittest.main()
