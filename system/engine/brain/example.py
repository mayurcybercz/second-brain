"""Writes the example brain: an invented person's notes, with days that end today.

    ./brain example ../example-brain
    ./brain --root ../example-brain ui

The notes are plain files in system/example/. A date there is written as days from
today (`@-12`, `@6 10:30`), and days.yaml says what was ticked, logged and added.
The pictures in system/example/pictures/ are drawn, not photographed.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from .demo import skeleton
from .util import Clock, dump_yaml, load_yaml, slugify, text_hash

HOME = "system/example"
WHEN = re.compile(r"'@(-?\d+)(?: (\d\d):(\d\d))?'|(?<=due:)@(-?\d+)|(?<=done:)@(-?\d+)")
SPOKEN = re.compile(r"(?<=Picture, )@(-?\d+)")          # the title of a picture without words is the day it came in
MARK = {"x": "x", "-": "-", ".": " "}


def build(target: Path, source_root: Path, now: datetime | None = None, git: bool = True) -> Path:
    source = source_root / HOME
    if not (source / "days.yaml").is_file():
        raise SystemExit(f"the example notes are missing: {source}")
    target = skeleton(target, source_root, getattr(now.tzinfo, "key", "") if now else "")
    shutil.copyfile(source_root / ".gitignore", target / ".gitignore")
    clock = Clock(load_yaml((target / "system/config.yaml").read_text(encoding="utf-8")).get("timezone"), fixed=now)
    now = clock.now()

    def at(days: int, hour=9, minute=0) -> str:
        return (now + timedelta(days=days)).replace(hour=hour, minute=minute, second=0).isoformat(timespec="seconds")

    def day(days: int):
        return (now + timedelta(days=days)).date()

    def fresh(m) -> str:
        if m[2]:
            return "'" + at(int(m[1]), int(m[2]), int(m[3])) + "'"
        return ("'{}'" if m[1] else "{}").format(day(int(m[1] or m[4] or m[5])).isoformat())

    def write(rel: str, text: str):
        p = target / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")

    def node(fm: dict, body: str) -> str:
        return "---\n" + dump_yaml(fm) + "---\n" + body

    bodies = {}
    for p in sorted(source.glob("*/*.md")):
        text = SPOKEN.sub(lambda m: f"{day(int(m[1])).day} {day(int(m[1])):%B %Y}", WHEN.sub(fresh, p.read_text(encoding="utf-8")))
        name = p.name
        if p.parent.name == "inbox":                    # captures are named after the moment they were written
            made = re.search(r"^created: '(\S+)T(\d\d):(\d\d)", text, re.M)
            name = f"{made[1].replace('-', '')}-{made[2]}{made[3]}00-{p.name}"
        write(f"{p.parent.name}/{name}", text)
        head, _, body = text[4:].partition("\n---\n")
        fm = load_yaml(head)
        bodies[fm["id"]] = (fm, body, f"{p.parent.name}/{p.stem}")

    shutil.copytree(source / "pictures", target / "pictures", dirs_exist_ok=True)

    days = load_yaml((source / "days.yaml").read_text(encoding="utf-8"))

    def lines(k: int, marks: dict) -> str:
        out = []
        for hid in days["ticks"]:
            fm, _, rel = bodies[hid]
            if fm["start"] > day(k).isoformat():
                continue
            clocked = re.search(r" at (\d\d:\d\d)", str(fm.get("recurrence", "")))
            week = f" · {fm['per_week']} a week" if fm.get("per_week") else ""
            mark = marks.get(hid, " ")
            why = f" — {days['skipped'][hid]}" if mark == "-" and hid in days["skipped"] else ""
            out.append(f"- [{mark}] {clocked[1] + ' ' if clocked else ''}[[{rel}|{fm['title']}]]{week}{why}")
        return "\n".join(out)

    def page(k: int, status: str, marks: dict, tasks=(), log=()):
        d = day(k)
        write(f"days/{d.isoformat()}.md", node(
            {"id": f"x-day-{d:%Y%m%d}", "type": "day", "title": f"{d:%a %d %b %Y}", "status": status,
             "created": at(k, 7), "updated": at(k, 22), "author": "human", "date": d.isoformat()},
            f"\n# {d:%a %d %b %Y}\n\n## Habits\n\n{lines(k, marks)}\n\n## Today\n\n" + "".join(f"- {t}\n" for t in tasks)
            + "\n## Log\n\n" + "".join(f"- {t}\n" for t in log) + "\n## Notes\n"))

    for k in range(-max(map(len, days["ticks"].values())), 0):
        page(k, "closed", {h: MARK[t[-k - 1]] for h, t in days["ticks"].items() if -k <= len(t)}, log=days["log"].get(k, ()))
    page(0, "open", dict.fromkeys(days["today"]["done"], "x"), days["today"]["tasks"], days["today"]["log"])

    for i, cap in enumerate(days["inbox"]):
        made = at(-1, 10 + i)
        write(f"inbox/{day(-1):%Y%m%d}-{10 + i}0000-{slugify(cap['text'])[:40]}.md", node(
            {"id": f"x-cap-{i}", "type": "capture", "title": cap["text"][:60], "status": "new",
             "created": made, "updated": made, "author": "human", "channel": cap["channel"]}, "\n" + cap["text"] + "\n"))

    for p in days["proposals"]:
        ops = [{**op, "was": text_hash(bodies[op["node"]][1])} if op["op"] == "replace_body" else op for op in p["ops"]]
        write(f"system/proposals/pending/{p['proposal']}.md", node({**p, "decision": "pending", "ops": ops}, "\n"))

    if git and shutil.which("git"):
        run = lambda *a: subprocess.run(["git", *a], cwd=target, capture_output=True)
        run("init", "-q")
        run("config", "user.name", "Example")
        run("config", "user.email", "example@example.com")
        run("add", "-A")
        run("commit", "-q", "-m", "the example notes, as written")
    return target
