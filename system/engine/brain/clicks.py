"""What the owner clicks on the visual page: habits ticked, tasks added, tasks done.

The page hands each click to its helper (helper.py), which appends it as one JSON
line to system/page/events.jsonl and applies it at once:

    {"id": "…", "at": "2026-12-19T08:05:00+00:00", "do": "habit", "node": "<habit id>", "date": "2026-12-19", "state": "done"}
    {"id": "…", "at": "…", "do": "add",  "date": "2026-12-19", "text": "Call the bank"}                  a task for that day
    {"id": "…", "at": "…", "do": "add",  "node": "<worklist id>", "text": "Oat milk"}                     a line on a list
    {"id": "…", "at": "…", "do": "tick", "node": "<worklist or day id>", "date": "…", "text": "…", "state": "done"}

    {"id": "…", "at": "…", "do": "focus", "node": "<habit id>", "state": "on"}                            show its streak and tracker
    {"id": "…", "at": "…", "do": "week", "week": "2026-12-26", "node": "…", "text": "…", "state": "keep"} an answer in the weekly review (review.py)

The line is written first, so a click is never lost: if applying it is interrupted,
the next command picks it up (the registry remembers how far it got). The file is
append-only, the raw record of what was clicked. Undo is another line (state: open).
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from . import days, privacy, review
from .textparse import find_date
from .util import iso, parse_date
from .worklist import DONE_RX, append_item

FOLDER = ("system", "page")
NAME = "events.jsonl"
ACTOR = "you"
MAX_TEXT = 500
STATES = ("done", "skipped", "open")
FIELDS = ("id", "at", "do", "node", "date", "state", "text", "cap", "week")


def path(brain):
    return brain.path(*FOLDER, NAME)


def record(brain, ev: dict):
    """Append one click. Only the known fields are kept, as one line."""
    p = path(brain)
    p.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps({k: str(ev[k])[:MAX_TEXT] for k in FIELDS if ev.get(k) not in (None, "")}, ensure_ascii=False)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(line + "\n")


def _lines(brain) -> list[str]:
    p = path(brain)
    return [l for l in p.read_text(encoding="utf-8").split("\n") if l.strip()] if p.exists() else []


def waiting(vault) -> bool:
    return len(_lines(vault.brain)) > int((vault.registry.get("page") or {}).get("read", 0))


def consume(vault, journal) -> dict:
    """Apply every click not seen yet. A line that cannot be applied is logged and passed over."""
    report = {"applied": 0, "failed": [], "did": []}
    lines = _lines(vault.brain)
    state = vault.registry.setdefault("page", {"read": 0})
    start = min(int(state.get("read", 0)), len(lines))
    for raw in lines[start:]:
        ev = {}
        try:
            ev = json.loads(raw)
            detail, target = _apply(vault, journal, ev)
            report["applied"] += 1
            report["did"].append({"node": target, "say": detail})
            if journal:
                journal.log(ACTOR, "clicked", target, detail, via="page")
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            report["failed"].append(str(e))
            if journal:
                journal.log("engine", "click_failed", str((ev or {}).get("node", "")) if isinstance(ev, dict) else "", f"{e}: {raw[:200]}")
    if len(lines) != start:
        state["read"] = len(lines)
        vault.save_registry()               # also keeps what `hold` noted
        vault.reload()
    return report


# ---------------------------------------------------------------- one click
def _apply(vault, journal, ev: dict) -> tuple[str, str]:
    todo = {"habit": _habit, "add": _add, "tick": _tick, "open": _open, "focus": _focus, "own": _own, "week": review.answer}.get(ev.get("do"))
    if not todo:
        raise ValueError(f"unknown click {ev.get('do')!r}")
    return todo(vault, journal, ev)


def _day(vault, ev) -> date:
    d, today = parse_date(ev.get("date")), vault.brain.clock.today()
    if d is None or d > today + timedelta(days=1) or (today - d).days > 60:
        raise ValueError(f"no usable date ({ev.get('date')!r})")
    return d


def _text(ev) -> str:
    text = " ".join(str(ev.get("text") or "").split())
    if not text:
        raise ValueError("no text")
    return text[:MAX_TEXT]


def _state(ev) -> str:
    if ev.get("state") not in STATES:
        raise ValueError(f"unknown state {ev.get('state')!r}")
    return ev["state"]


def _habit(vault, journal, ev):
    habit = vault.by_id.get(str(ev.get("node")))
    if habit is None or habit.type not in ("habit", "schedule"):
        raise ValueError("no such habit")
    d, state = _day(vault, ev), _state(ev)
    page = days.ensure_day(vault, journal, d)
    days.set_mark(vault, page, habit, state)
    vault.save(page)
    return f"{habit.title}: {state} on {d.isoformat()}", habit.id


def _focus(vault, journal, ev):
    habit = vault.by_id.get(str(ev.get("node")))
    if habit is None or habit.type != "habit" or habit.archived:
        raise ValueError("no such habit")
    if ev.get("state") not in ("on", "off"):
        raise ValueError(f"unknown state {ev.get('state')!r}")
    if ev["state"] == "on":
        habit.set("focus", True)
    elif habit.fm.pop("focus", None) is not None:
        habit.dirty = True
    vault.save(habit)
    return f"{habit.title}: {'in focus' if ev['state'] == 'on' else 'not in focus'}", habit.id


def _add(vault, journal, ev):
    text = _text(ev)
    if ev.get("node"):
        wl = vault.by_id.get(str(ev["node"]))
        if wl is None or wl.type != "worklist":
            raise ValueError("no such list")
        wl.set_body(append_item(wl.body, f"- [ ] {text}"))
        wl.set("updated", iso(vault.brain.clock.now()))
        vault.save(wl)
        privacy.hold(vault, wl, text)       # typed straight onto a list: not read by anyone yet
        return f"added '{text}' to {wl.title}", wl.id
    d = _day(vault, ev)
    due = find_date(text, d, str(vault.brain.config.get("dates", "dmy")))
    if due and due.value > d:      # "call the bank on Monday": not for today, so it goes to the default list
        wl = days.default_worklist(vault, vault.brain.clock.now())
        wl.set_body(append_item(wl.body, f"- [ ] {text} due:{due.value.isoformat()}"))
        wl.set("updated", iso(vault.brain.clock.now()))
        vault.save(wl)
        privacy.hold(vault, wl, text)
        return f"added '{text}' to {wl.title}, due {due.value.isoformat()}", wl.id
    page = days.ensure_day(vault, journal, d)
    if page.status != "open":   # that day is closed: the task is still wanted, so it goes to today
        page = days.ensure_day(vault, journal, vault.brain.clock.today())
    days.add_line(page, "Today", f"- [ ] {text}")
    vault.save(page)
    return f"added '{text}' for {d.isoformat()}", page.id


def _own(vault, journal, ev):
    """Words that were put into an existing note become a note of their own after all."""
    from .organize import Organizer
    node = Organizer(vault, journal).set_apart(str(ev.get("cap") or ""), str(ev.get("node") or ""), str(ev.get("text") or ""))
    return f"“{node.title}” is a note of its own now", node.id


def _open(vault, journal, ev):
    """The owner says something the engine marked private is not."""
    n = vault.by_id.get(str(ev.get("node")))
    ch = vault.charter(n) if n is not None else None
    if ch is None or ch.raw or ch.temporary:
        raise ValueError("no such note")
    text = " ".join(str(ev.get("text") or "").split()).lower()
    if privacy.truthy(n.fm.get("sensitive")) and not text:
        n.fm.pop("sensitive")
        n.dirty = True
    else:
        lines = n.body.split("\n")
        i = next((i for i, l in enumerate(lines) if text and privacy.TAG_RX.search(l) and text in " ".join(l.split()).lower()), None)
        if i is None:
            raise ValueError("that is not marked private")
        lines[i] = privacy.TAG_RX.sub("", lines[i])
        n.set_body("\n".join(lines))
    vault.save(n)
    return f"{text or n.title}: not private", n.id


def _same(text) -> str:
    """Task text without the bookkeeping the engine adds to it."""
    return " ".join(DONE_RX.sub("", days.CARRY_RX.sub("", str(text))).split()).lower()


def _tick(vault, journal, ev):
    state, text = _state(ev), _text(ev)
    if ev.get("node"):
        node = vault.by_id.get(str(ev["node"]))
    else:
        d, today = _day(vault, ev), vault.brain.clock.today()
        node, now = days.find_day(vault, d), days.find_day(vault, today)
        if d < today and now is not None and any(m and _same(m.group(3)) == _same(text) for m in map(days.LINE_RX.match, now.body.split("\n"))):
            node = now                      # it was carried over while the click waited on the phone
    if node is None or node.type not in ("worklist", "day", "collection"):
        raise ValueError("no such list")
    lines, hit = node.body.split("\n"), None
    for i, line in enumerate(lines):
        m = days.LINE_RX.match(line)
        if m and _same(m.group(3)) == _same(text):
            hit = (i, m)
            if (m.group(2) == " ") == (state != "open"):   # prefer the copy this click can change
                break
    if hit is None:
        raise ValueError("no such task")
    i, m = hit
    words = DONE_RX.sub("", m.group(3)).rstrip()
    if state == "done" and node.type != "day":
        words += f" done:{(parse_date(ev.get('date')) or vault.brain.clock.today()).isoformat()}"
    lines[i] = f"{m.group(1)}- [{ {'done': 'x', 'skipped': '-', 'open': ' '}[state] }] {words}"
    node.set_body("\n".join(lines))
    node.set("updated", iso(vault.brain.clock.now()))
    vault.save(node)
    return f"'{words}' {state} in {node.title}", node.id
