"""Append-only event log (system/log/YYYY-MM.jsonl) and optional git commits.

Every change any actor makes is one JSON line: when, who, what, to which node,
and why. Combined with per-change git commits, every automated action can be
traced and undone.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .util import iso


class Journal:
    def __init__(self, brain, run: str | None = None):
        self.brain = brain
        self.run = run
        self.events: list[dict] = []

    def log(self, actor: str, op: str, target: str | None = None, detail: str = "", **extra):
        now = self.brain.clock.now()
        event = {"ts": iso(now), "actor": actor, "op": op}
        if target:
            event["target"] = target
        if detail:
            event["detail"] = detail
        if self.run:
            event["run"] = self.run
        event.update(extra)
        self.events.append(event)
        log_dir = self.brain.path("system", "log")
        log_dir.mkdir(parents=True, exist_ok=True)
        with open(log_dir / f"{now:%Y-%m}.jsonl", "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event


def read_log(brain, limit: int = 30) -> list[dict]:
    log_dir = brain.path("system", "log")
    if not log_dir.exists():
        return []
    lines: list[str] = []
    for f in sorted(log_dir.glob("*.jsonl")):
        lines.extend(f.read_text(encoding="utf-8").splitlines())
    out = []
    for line in lines[-limit:]:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


# ---------------------------------------------------------------- git
def is_git_repo(root: Path) -> bool:
    return (root / ".git").exists()


# without this, Windows flashes a console for every git call made by the page's helper
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if hasattr(subprocess, "CREATE_NO_WINDOW") else {}


def commit(brain, message: str, actor: str = "engine") -> bool:
    """Commit everything if this brain is a git repo and auto_commit is on."""
    root = brain.root
    if not brain.config.get("auto_commit", True) or not is_git_repo(root):
        return False
    try:
        subprocess.run(["git", "add", "-A"], cwd=root, check=True, capture_output=True, **QUIET)
        staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=root, **QUIET)
        if staged.returncode == 0:
            return False  # nothing to commit
        said = ["commit", "-q", "-m", f"{message}\n\nActor: {actor}"]
        if subprocess.run(["git", *said], cwd=root, capture_output=True, **QUIET).returncode:
            # git does not know a name yet: the history is worth more than the name in it
            subprocess.run(["git", "-c", "user.name=Second brain", "-c", "user.email=brain@localhost", *said],
                           cwd=root, check=True, capture_output=True, **QUIET)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
