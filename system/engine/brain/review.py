"""The weekly review on the page: one question per card, each answered with one press.

It opens on the day of the week that `live: weekly:` names (Saturday) and stays until it is finished or put off, or the
next one opens. First the week in numbers, then at most MOST questions (a task that keeps moving, a plan or a goal that
stands still, a habit that does not stick, an interest that cools off), last something old worth another look.

An answer is a click like any other (clicks.py): {"do": "week", "week": "<Saturday>", "node": …, "text": …, "state": …}.
"Drop it" is a state, never a deletion. What is private is not asked about, so all of this may show on the phone.
The registry remembers what was answered this week, and what it was before, for one press on Undo.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date, datetime, time, timedelta

from . import brief, days, habits, privacy
from .graph import Graph, last_touched, vitality
from .journal import read_log
from .util import iso, parse_date, parse_dt
from .worklist import DONE_RX, DUE_RX, append_item, parse_items

MOST, TASKS, PLANS, GOALS = 6, 2, 2, 1
OFTEN = 3                      # a task moved this many times is asked about
AGAIN = 28                     # days before a goal without a plan is asked about again
PAUSE = {"plan": "on_hold", "goal": "paused", "interest": "dormant", "habit": "paused"}
DROP = {"plan": "abandoned", "goal": "dropped", "interest": "retired", "habit": "dropped"}


def saturday(brain, today: date) -> date:
    """The review day that was last: today, when it is one."""
    from . import live                          # it needs the helper, which needs this file
    try:
        want = live.WEEKDAYS.index(live.config(brain)["weekly"])
    except ValueError:
        want = 5
    return today - timedelta(days=(today.weekday() - want) % 7)


def _private(n) -> bool:
    return privacy.truthy(n.fm.get("sensitive")) or _hidden(n.title)


def _hidden(text) -> bool:
    return bool(privacy.TAG_RX.search(str(text)) or privacy.SECRET.search(str(text)))


def same(text) -> str:
    """Task text without the bookkeeping the engine adds to it."""
    return " ".join(DUE_RX.sub("", DONE_RX.sub("", days.CARRY_RX.sub("", str(text)))).split()).lower()


def key(node_id, text="") -> str:
    return hashlib.sha256(f"{node_id}|{same(text)}".encode()).hexdigest()[:12] if text else str(node_id)


def _said(vault, at: date) -> dict:
    s = (vault.registry.get("page") or {}).get("week") or {}
    return s if s.get("at") == at.isoformat() else {}


# ---------------------------------------------------------------- what it shows
def model(vault, now: datetime, stats=None) -> dict:
    at = saturday(vault.brain, now.date())
    said, out = _said(vault, at), {"at": at.isoformat(), "next": (at + timedelta(days=7)).isoformat()}
    if said.get("over"):
        return {**out, "over": True}
    graph = Graph(vault)
    stats = habits.compute(vault, now.date()) if stats is None and days.enabled(vault.brain) else stats or []
    asks = [a for a in _asks(vault, graph, now, stats) if a["key"] not in (said.get("said") or {})]
    old = _old(vault, graph, datetime.combine(at, time(12), tzinfo=vault.brain.tz), {a["id"] for a in asks})
    return {**out, "sum": _sum(vault, at, stats), "asks": asks[:max(0, MOST - len(said.get("said") or {}))], **({"old": old} if old else {})}


def _sum(vault, at: date, stats) -> dict:
    """The seven days up to the review day, and how many tasks were done in the seven before."""
    done = {0: 0, 1: 0}
    for n in vault.live():
        if n.type == "worklist":
            when = [i.done for i in parse_items(n.body) if i.state == "done" and i.done]
        elif n.type == "day" and days.day_date(n):
            when = [days.day_date(n)] * sum(1 for _, l in days.section_lines(n.body, "Today") if (m := days.LINE_RX.match(l)) and m.group(2) in "xX")
        else:
            continue
        for d in when:
            if (ago := (at - d).days) in range(14):
                done[ago // 7] += 1
    rows = []
    for s in sorted((s for s in stats if s.node.type == "habit" and not _private(s.node)), key=lambda s: not habits.chosen(s)):
        week = [r.state for r in s.records if 0 <= (at - r.day).days < 7]
        due = s.per_week or sum(x in ("done", "missed", "skipped") for x in week)
        if week and due:
            rows.append([s.node.title, min(due, week.count("done")), due])
    made = [parse_dt(n.fm.get("created"), vault.brain.tz) for n in vault.live()
            if n.type not in ("capture", "day", "area") and not vault.charter(n).raw and n.fm.get("author") != "engine"]
    return {"tasks": done[0], "before": done[1], "habits": rows[:3], "new": sum(1 for t in made if t and 0 <= (at - t.date()).days < 7)}


def _old(vault, graph, now, asked) -> dict | None:
    for n in brief.resurface(vault, graph, now, 12):
        if not _private(n) and n.id not in asked and (t := last_touched(n, vault.brain.tz)):
            return {"id": n.id, "since": t.date().isoformat()}
    return None


def _for(n: int) -> str:
    return f"{n} days" if n < 14 else f"{n // 7} weeks" if n < 60 else f"{n // 30} months"


def _asks(vault, graph, now, stats) -> list[dict]:
    return [*_tasks(vault, now)[:TASKS], *_plans(vault, graph, now)[:PLANS], *_goals(vault, graph, now)[:GOALS],
            *_habit(vault, now, stats)[:1], *_interests(vault, graph, now)[:1]]


def _ask(n, kind, title, why, answers, text="") -> dict:
    return {"key": key(n.id, text), "id": n.id, "kind": kind, "title": title, "why": why, "answers": answers, **({"text": text} if text else {})}


def _tasks(vault, now) -> list[dict]:
    """Tasks that slide from day to day, or that are well past their day."""
    out, today = [], now.date()
    week_ago = (now - timedelta(days=7)).isoformat(timespec="seconds")
    moved = {same(e.get("item")) for e in read_log(vault.brain, 3000) if e.get("op") == "carried_out" and e.get("ts", "") >= week_ago}
    page = days.find_day(vault, today)
    for t in days.open_tasks(page) if page else []:
        n = int(m.group(1)) if (m := days.CARRY_RX.search(t)) else 0
        if n >= OFTEN and not _hidden(t):
            out.append((-100 * n, _ask(page, "task", f"“{plain(t)}” was moved {n} times", "It keeps sliding from day to day.",
                                       [["monday", "Plan it for Monday"], ["keep", "Keep it for today"], ["drop", "Drop it"]], t)))
    for wl in vault.live():
        if wl.type != "worklist" or wl.archived or vault.charter(wl).is_terminal(wl.status) or _private(wl):
            continue
        for i in parse_items(wl.body):
            late = (today - i.due).days if i.due else 0
            slid = same(i.text) in moved and not i.due
            if i.state != "open" or _hidden(i.text) or not (slid or late >= 3):
                continue
            title = f"“{plain(i.text)}” kept moving from day to day" if slid else f"“{plain(i.text)}” is {_for(late)} late"
            out.append((-1000 if slid else -late, _ask(wl, "task", title, f"It is on {wl.title} now." if slid else f"It was due on {i.due.day} {i.due:%B}, and is on {wl.title}.",
                                                       [["monday", "Plan it for Monday"], ["keep", "Keep on the list"], ["drop", "Drop it"]], i.text)))
    return [a for _, a in sorted(out, key=lambda x: x[0])]


def plain(text) -> str:
    text = days.LINK_RX.sub(lambda m: m.group(2) or m.group(1), days.CARRY_RX.sub("", str(text)))
    return " ".join(re.sub(r"(?<!\S)#[\w/-]+", "", DUE_RX.sub("", DONE_RX.sub("", text))).split())


def _open(vault, kind):
    return [n for n in vault.live() if n.type == kind and not n.archived and not vault.charter(n).is_terminal(n.status) and not _private(n)]


def _serves(vault, graph, n) -> str:
    to = next((vault.by_id[e.dst] for e in graph.out.get(n.id, []) if e.rel == "serves" and e.dst in vault.by_id), None)
    return f"It is part of {to.title}." if to is not None and not _private(to) else ""


def _plans(vault, graph, now) -> list[dict]:
    out = []
    for n in _open(vault, "plan"):
        since, limit = last_touched(n, vault.brain.tz), vault.charter(n).stale_days or 14
        if n.status != "active" or not since or (age := (now - since).days) <= limit:
            continue
        step = str(n.fm.get("next_action") or "")
        why = f"The next step was: {step}" if step and not _hidden(step) else _serves(vault, graph, n) or "It has no next step."
        out.append((-age, _ask(n, "plan", f"{n.title} hasn’t moved for {_for(age)}", why, [["keep", "Still on it"], ["pause", "Pause it"], ["drop", "Drop it"]])))
    return [a for _, a in sorted(out, key=lambda x: x[0])]


def _goals(vault, graph, now) -> list[dict]:
    out = []
    for n in _open(vault, "goal"):
        since = last_touched(n, vault.brain.tz)
        planned = any(e.rel == "serves" and (p := vault.by_id.get(e.src)) and p.type == "plan" and not vault.charter(p).is_terminal(p.status) for e in graph.inc.get(n.id, []))
        if n.status != "active" or not since or (now - since).days < (vault.charter(n).stale_days or 30 if planned else 3):
            continue
        seen = parse_dt(n.fm.get("reviewed"), vault.brain.tz)
        if seen and (now - seen).days < AGAIN:
            continue
        out.append((planned, since, _ask(n, "goal", f"Is “{n.title}” still a goal?", f"Nothing changed in it for {_for((now - since).days)}." if planned else "No step is planned under it yet.",
                                         [["step", "Yes, add a first step"] if not planned else ["keep", "Yes, it is"], ["pause", "Pause it"], ["drop", "Drop it"]])))
    return [a for *_, a in sorted(out, key=lambda x: x[:2])]


def _habit(vault, now, stats) -> list[dict]:
    """The habit that is hardest to keep, unless it was asked about in the last weeks."""
    out = []
    for s in habits.focus(stats, vault.brain):
        seen, (done, due) = parse_dt(s.node.fm.get("reviewed"), vault.brain.tz), s.windows.get(30, (0, 0))
        if s.node.type != "habit" or _private(s.node) or due < 5 or done / due > .7 or seen and (now - seen).days < AGAIN:
            continue
        out.append((done / due, _ask(s.node, "habit", f"{s.node.title}: {s.last()}", s.suggestion or "The other habits go better.",
                                     [["keep", "Keep going"], *([] if habits.chosen(s) else [["star", "Put it in focus"]]), ["pause", "Pause it"]])))
    return [a for _, a in sorted(out, key=lambda x: x[0])]


def _interests(vault, graph, now) -> list[dict]:
    low, out = (vault.brain.config.get("vitality") or {}).get("dormant_below", 0.25), []
    for n in _open(vault, "interest"):
        v = vitality(vault, graph, n, now)
        if n.status == "active" and v < low:
            out.append((v, _ask(n, "interest", f"Still into {n.title}?", f"You last touched it {_for((now - last_touched(n, vault.brain.tz)).days)} ago.",
                                [["keep", "Yes"], ["pause", "Not right now"], ["drop", "Let it go"]])))
    return [a for _, a in sorted(out, key=lambda x: x[0])]


# ---------------------------------------------------------------- one answer
def answer(vault, journal, ev: dict) -> tuple[str, str]:
    """Applies one press on a card. Returns what was done, and to which note."""
    today, at = vault.brain.clock.today(), parse_date(ev.get("week"))
    if at is None or at > today or (today - at).days > 60 or saturday(vault.brain, at) != at:
        raise ValueError(f"no such week ({ev.get('week')!r})")
    page, state = vault.registry.setdefault("page", {"read": 0}), str(ev.get("state") or "")
    seen = page.get("week") or {}
    if str(seen.get("at") or "") < at.isoformat():
        seen = page["week"] = {"at": at.isoformat(), "said": {}}
    current = seen["at"] == at.isoformat()             # an answer from the phone may come when the next week is already open
    if state in ("over", "open") and not ev.get("node"):
        if current:
            seen["over"] = state == "over"
        return f"the review of {at.isoformat()} is {'done' if state == 'over' else 'open again'}", ""
    n = vault.by_id.get(str(ev.get("node") or ""))
    if n is None or n.archived or _private(n):
        raise ValueError("no such note")
    text, now = " ".join(str(ev.get("text") or "").split()), vault.brain.clock.now()
    k, said = key(n.id, text), seen.setdefault("said", {})
    if state == "back":
        was = said.pop(k, None) if current else None
        if was is None:
            raise ValueError("that was not answered here")
        detail = _task_back(vault, n, text, was) if text else _note_back(n, was)
    elif text:
        detail, was = _task(vault, n, text, state, parse_date(ev.get("date")) or today, now)
    else:
        detail, was = _note(vault, n, state, now)
    if state != "back" and current:
        said[k] = was
    if n.dirty:
        vault.save(n)
    return detail, n.id


def _note(vault, n, state, now):
    if n.type not in PAUSE:
        raise ValueError(f"a {n.type} is not asked about")
    was = {"status": n.status, "reviewed": str(n.fm.get("reviewed") or ""), "updated": str(n.fm.get("updated") or "")}
    if state == "star" and n.type == "habit":
        was["star"] = privacy.truthy(n.fm.get("focus"))
        n.set("focus", True)
    elif state in ("pause", "drop"):
        n.set("status", (PAUSE if state == "pause" else DROP)[n.type])
        n.set("updated", iso(now))
    elif state != "keep":
        raise ValueError(f"unknown answer {state!r}")
    n.set("reviewed", iso(now))
    return f"{n.title}: {'looked at' if state in ('keep', 'star') else n.status}", was


def _note_back(n, was) -> str:
    n.set("status", was["status"])
    for f in ("reviewed", "updated"):
        if was.get(f):
            n.set(f, was[f])
        else:
            n.fm.pop(f, None)
    if was.get("star") is False:
        n.fm.pop("focus", None)
    n.dirty = True
    return f"{n.title}: {n.status} again"


def _find(n, text, marks):
    lines = n.body.split("\n")
    for i, l in enumerate(lines):
        if (m := days.LINE_RX.match(l)) and m.group(2) in marks and same(re.split(r" → \[\[", m.group(3))[0]) == same(text):
            return lines, i, m
    raise ValueError("no such task")


def _task(vault, n, text, state, day, now):
    if n.type not in ("worklist", "day"):
        raise ValueError("no such list")
    lines, i, m = _find(n, text, " ")
    due = d.group(1) if (d := DUE_RX.search(m.group(3))) else ""
    if state == "keep":
        return f"'{text}' stays in {n.title}", {"due": due}
    if state == "drop":
        lines[i] = f"{m.group(1)}- [-] {m.group(3)}"
        said, was = f"'{text}' dropped in {n.title}", {"due": due}
    elif state == "monday":
        when = (day + timedelta(days=7 - day.weekday())).isoformat()
        words, was = " ".join(DUE_RX.sub("", days.CARRY_RX.sub("", m.group(3))).split()), {"due": due, "to": n.id}
        if n.type == "day":
            wl = days.default_worklist(vault, now)
            wl.set_body(append_item(wl.body, f"- [ ] {words} due:{when}"))
            wl.set("updated", iso(now))
            vault.save(wl)
            privacy.hold(vault, wl, words)
            lines[i], was["to"] = f"{m.group(1)}- [>] {m.group(3)} → [[{wl.path.with_suffix('').as_posix()}|{wl.title}]]", wl.id
        else:
            lines[i] = f"{m.group(1)}- [ ] {words} due:{when}"
        said = f"'{words}' planned for {when}"
    else:
        raise ValueError(f"unknown answer {state!r}")
    n.set_body("\n".join(lines))
    n.set("updated", iso(now))
    return said, was


def _task_back(vault, n, text, was) -> str:
    """Puts the line back as it was. A line that went from today's page to a list is taken off that list again."""
    lines, i, m = _find(n, text, " ->")
    words = re.split(r" → \[\[", m.group(3))[0]
    if n.type == "day" and was.get("to") not in (None, n.id) and (wl := vault.by_id.get(was["to"])) is not None:
        there, j, _ = _find(wl, text, " ")
        del there[j]
        wl.set_body("\n".join(there))
        vault.save(wl)
    elif n.type != "day":
        words = " ".join(DUE_RX.sub("", words).split()) + (f" due:{was['due']}" if was.get("due") else "")
    lines[i] = f"{m.group(1)}- [ ] {words}"
    n.set_body("\n".join(lines))
    return f"'{text}' is back in {n.title}"
