"""Habits: how well each one sticks, read from the ticks on day pages.

The record is yours: `[x]` done, `[-]` skipped (with an optional reason), a
line left unticked on a closed day is a miss. Nothing is stored apart from the
day pages, so the files stay the truth and a renamed habit keeps its history.

What the research says, and how it shows up here:
- A typical habit takes about two months to feel automatic (median 59-66 days)
  but the mean is 106-154 (Singh et al., 2024): 66 is a minimum to wait before
  proposing 'established', never a finish line.
- One missed day barely matters, many add up (Lally et al., 2010): the alarm is
  two misses in a row (a rule of thumb, not a finding), not one.
- Seeing a broken streak lowers motivation (Silverman & Barasch, 2023): the
  numbers are consistency ("12 of last 14"). Only a habit the owner focuses on
  (`focus: true`) also shows a streak, and a kind one:
  a skipped day pauses it, "4 a week" counts weeks, and when it ends the page
  shows the best one instead of a zero.
- If-then plans ("after coffee, I meditate") strengthen follow-through
  (Gollwitzer & Sheeran, 2006: d = .65, a medium-to-large effect): a habit
  that struggles without a `cue` is told to add one.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from .days import (ACTIVE_HABIT, _int, _truthy, day_date, day_nodes, enabled, habit_marks, habit_start)
from .schedule import RecurrenceError, parse_rule

WEEKDAYS = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]
HORIZON = 120  # days of history the numbers look at
LONG = 730     # days a best streak is remembered


@dataclass
class Record:
    day: date
    state: str          # done | skipped | missed | pending
    reason: str = ""


@dataclass
class Stats:
    node: object
    records: list[Record]
    long: list[Record]
    per_week: int | None
    timed: bool
    day_n: int
    windows: dict = field(default_factory=dict)       # days -> (done, due)
    misses_in_row: int = 0
    weak_day: tuple[str, float] | None = None
    reasons: Counter = field(default_factory=Counter)
    this_week: int = 0
    today: str | None = None                          # done | skipped | pending | None (not due)
    trend: float | None = None
    suggestion: str = ""
    ready: bool = False                               # H004
    struggling: bool = False                          # H003

    def adherence(self, days: int) -> float | None:
        done, due = self.windows.get(days, (0, 0))
        return done / due if due else None

    @property
    def difficulty(self) -> float | None:
        a = self.adherence(30)
        if a is None:
            return None
        return round((1 - a) + 0.1 * min(self.misses_in_row, 5), 3)

    def last(self, days: int = 14) -> str:
        done, due = self.windows.get(days, (0, 0))
        if not due:
            return "no record yet"
        if self.per_week:
            return f"{done} of {due} in the last {due // self.per_week} week(s)"
        return f"{done} of last {due}"


SKIP_LEAD = re.compile(r"^(?:i\s+)?(?:skipped|skip|skipping|missed|didn'?t|did not|couldn'?t|could not|bailed on|"
                       r"no time for)\b[^,;:—]*?(?:[,;:—]\s*|\s-\s|\b(?:because(?: of)?|due to|since)\s+|$)",
                       re.IGNORECASE)


def skip_reason(text: str) -> str:
    """'skipped gym, late meeting' and 'late meeting' are the same reason."""
    return SKIP_LEAD.sub("", text.strip(), count=1).strip().rstrip(".").lower()


def config(brain) -> dict:
    cfg = brain.config.get("habits") or {}
    return {"max_building": int(cfg.get("max_building", 3)),
            "automatic_after_days": int(cfg.get("automatic_after_days", 66)),
            "established_at": float(cfg.get("established_at", 0.85)),
            "struggling_below": float(cfg.get("struggling_below", 0.3)),
            "focus": int(cfg.get("focus", 2))}


def collect(vault, today: date) -> dict[str, dict[date, Record]]:
    """Every habit line on every day page in the last LONG days."""
    marks: dict[str, dict[date, Record]] = defaultdict(dict)
    for day in day_nodes(vault):
        d = day_date(day)
        if not d or d > today or (today - d).days > LONG:
            continue
        closed = day.status == "closed" or d < today
        for m in habit_marks(vault, day):
            if m.node is None:
                continue
            state = m.state if m.state != "open" else ("missed" if closed else "pending")
            prev = marks[m.node.id].get(d)
            if prev is None or state == "done":   # two lines for one habit: a tick wins
                marks[m.node.id][d] = Record(d, state, m.reason)
    return marks


def tracked_nodes(vault) -> list:
    out = []
    for n in vault.live():
        if n.archived:
            continue
        if n.type == "habit" and n.status in ACTIVE_HABIT:
            out.append(n)
        elif n.type == "schedule" and n.status == "active" and _truthy(n.fm.get("track")):
            out.append(n)
    return out


def compute(vault, today: date | None = None) -> list[Stats]:
    if not enabled(vault.brain):
        return []
    today = today or vault.brain.clock.today()
    cfg = config(vault.brain)
    marks = collect(vault, today)
    out = []
    for n in tracked_nodes(vault):
        long = sorted(marks.get(n.id, {}).values(), key=lambda r: r.day)
        recs = [r for r in long if (today - r.day).days <= HORIZON]
        per_week = _int(n.fm.get("per_week")) if n.type == "habit" and not n.fm.get("recurrence") else None
        timed = False
        if n.fm.get("recurrence"):
            try:
                timed = parse_rule(n.fm["recurrence"])["at"] is not None
            except (RecurrenceError, TypeError):
                pass
        elif n.type == "schedule":
            timed = len(str(n.fm.get("when") or "")) > 10
        start = habit_start(n) or today
        s = Stats(node=n, records=recs, long=long, per_week=per_week, timed=timed, day_n=(today - start).days + 1)
        todays = next((r for r in recs if r.day == today), None)
        s.today = todays.state if todays else None
        closed = [r for r in recs if r.state != "pending" and r.day < today]
        if per_week:
            _weekly(s, recs, closed, today, per_week)
        else:
            _daily(s, closed, today)
            if s.today == "done":
                s.misses_in_row = 0
        for r in closed:
            why = skip_reason(r.reason) if r.state == "skipped" else ""
            if why:
                s.reasons[why] += 1
        a30 = s.adherence(30)
        due30 = s.windows.get(30, (0, 0))[1]
        if n.type == "habit":
            s.ready = (n.status == "building" and s.day_n >= cfg["automatic_after_days"]
                       and due30 >= (3 * per_week if per_week else 10)
                       and a30 is not None and a30 >= cfg["established_at"])
            s.struggling = (s.day_n >= 14 and a30 is not None and a30 < cfg["struggling_below"]
                            and due30 >= (2 * per_week if per_week else 7))
        s.suggestion = suggest(s)
        out.append(s)
    out.sort(key=lambda s: (s.node.type != "habit", not s.timed, s.node.title.lower()))
    return out


def _daily(s: Stats, closed: list[Record], today: date):
    for days in (7, 14, 30, 90):
        rs = [r for r in closed if (today - r.day).days <= days]
        s.windows[days] = (sum(r.state == "done" for r in rs), len(rs))
    for r in reversed(closed):
        if r.state == "done":
            break
        s.misses_in_row += 1
    a14 = [r for r in closed if (today - r.day).days <= 14]
    p14 = [r for r in closed if 14 < (today - r.day).days <= 28]
    if len(a14) >= 5 and len(p14) >= 5:
        s.trend = round(sum(r.state == "done" for r in a14) / len(a14)
                        - sum(r.state == "done" for r in p14) / len(p14), 2)
    by_wd: dict[int, list[Record]] = defaultdict(list)
    for r in closed:
        by_wd[r.day.weekday()].append(r)
    if closed:
        overall = sum(r.state == "done" for r in closed) / len(closed)
        rates = {wd: sum(r.state == "done" for r in rs) / len(rs) for wd, rs in by_wd.items() if len(rs) >= 3}
        if len(rates) >= 2:
            wd, rate = min(rates.items(), key=lambda kv: kv[1])
            if rate <= overall - 0.25:
                s.weak_day = (WEEKDAYS[wd], round(rate, 2))


def _weekly(s: Stats, recs: list[Record], closed: list[Record], today: date, target: int):
    monday = today - timedelta(days=today.weekday())
    start = today - timedelta(days=s.day_n - 1)
    s.this_week = sum(1 for r in recs if r.day >= monday and r.state == "done")
    weeks = []   # (week monday, done that week), full completed weeks only, newest first
    w = monday - timedelta(days=7)
    while w >= start and (today - w).days <= 91:
        done = sum(1 for r in closed if w <= r.day < w + timedelta(days=7) and r.state == "done")
        weeks.append((w, min(done, target)))
        w -= timedelta(days=7)
    for days in (7, 14, 30, 90):
        ws = [x for x in weeks if (today - x[0]).days <= days + 6]
        s.windows[days] = (sum(d for _, d in ws), target * len(ws))
    for _, done in weeks:
        if done >= target:
            break
        s.misses_in_row += 1


def _states(s: Stats, today: date, done: bool | None) -> dict[date, str]:
    state = {r.day: r.state for r in s.long}
    if done is not None:
        state[today] = "done" if done else "pending"
    return state


def runs(s: Stats, today: date, done: bool | None = None) -> tuple[list[tuple[int, date, date]], int]:
    """Every streak there was, (how long, first day, last day), oldest first, and how long the one is that still goes
    on (then it is the last). Days in a row, or weeks that reached their number. A skipped day, and a day the habit
    was not due or had no page, neither counts nor ends one. `done` asks what it would be with today ticked or not."""
    out: list[tuple[int, date, date]] = []
    now, since, last = 0, today, today

    def over():
        nonlocal now
        if now:
            out.append((now, since, last))
        now = 0
    state = _states(s, today, done)
    if s.per_week:
        weeks: dict[date, int] = {}
        for d, st in state.items():
            if st != "skipped" or d == today:
                weeks.setdefault(d - timedelta(days=d.weekday()), 0)
            if st == "done":
                weeks[d - timedelta(days=d.weekday())] += 1
        first, this = min(weeks, default=today), today - timedelta(days=today.weekday())
        for monday in sorted(weeks):
            if weeks[monday] >= s.per_week:
                now, since, last = now + 1, since if now else monday, min(monday + timedelta(days=6), today)
            elif monday not in (first, this):       # a first week that began halfway, and this one, are not over
                over()
    else:
        for d in sorted(state):
            if state[d] == "done":
                now, since, last = now + 1, since if now else d, d
            elif state[d] == "missed":
                over()
    return ([*out, (now, since, last)] if now else out), now


def streak(s: Stats, today: date, done: bool | None = None) -> dict:
    """{now, best, unit}: the streak that goes on, and the longest there was."""
    every, now = runs(s, today, done)
    return {"now": now, "best": max((r[0] for r in every), default=0), "unit": "week" if s.per_week else "day"}


def history(s: Stats, today: date, done: bool | None = None) -> dict:
    """What the page tells about one habit beyond the last weeks: the longest streaks with their dates, how each
    weekday goes, the share of the last 30 days, and one sentence. Only from ticks, so nothing private is in it."""
    now, all_runs = streak(s, today, done), runs(s, today, done)[0]
    top = sorted(all_runs, key=lambda r: (-r[0], -r[2].toordinal()))[:3]
    seen = [(d, st) for d, st in _states(s, today, done).items() if st == "done" or st in ("missed", "skipped") and d < today]
    by = [[st == "done" for d, st in seen if d.weekday() == wd] for wd in range(7)]
    week = [round(100 * sum(x) / len(x)) if len(x) >= 2 else None for x in by]
    near = [st == "done" for d, st in seen if (today - d).days < 30]
    if s.per_week:
        had, due = s.windows.get(30, (0, 0))
        share = round(100 * had / due) if due else None
    else:
        share = round(100 * sum(near) / len(near)) if near else None
    rated, low = [(r, wd) for wd, r in enumerate(week) if r is not None], None
    if len(seen) >= 14 and len(rated) >= 2 and not s.per_week:
        rate, wd = min(rated)
        low = wd if rate <= 100 * sum(st == "done" for _, st in seen) / len(seen) - 15 else None
    many = lambda n: f"{n} {now['unit']}{'' if n == 1 else 's'}"
    left = now["best"] - now["now"] + 1
    say = [f"{WEEKDAYS[low]} are the weak spot."] if low is not None else []
    if not now["best"]:
        say.append(f"Your first {now['unit']} starts now.")
    elif not now["now"]:
        say.append(f"You had {many(now['best'])} in a row before, so you can do it again. Start today.")
    elif now["now"] < now["best"]:
        say.append(f"{left} more {now['unit']}{'' if left == 1 else 's'} and this is your longest streak ever.")
    elif len(all_runs) > 1:
        say.append("This is your longest streak so far.")
    else:
        say.append(f"Every {now['unit']} makes the tree a little taller.")
    return {"top": [[n, a.isoformat(), b.isoformat(), bool(now["now"]) and (n, a, b) == all_runs[-1]] for n, a, b in top], "week": week if len(seen) >= 14 else [],
            "low": low, "share": share, "say": " ".join(say)}


def ribbon(s: Stats, today: date, back: int = 400) -> str:
    """One letter for each day up to today: d done, s skipped, m missed, p still open, . nothing."""
    states = {r.day: r.state for r in s.long}
    first = max(min(states, default=today), today - timedelta(days=back))
    return "".join(states.get(first + timedelta(days=i), ".")[0] for i in range((today - first).days + 1))


def streak_text(s: Stats, today: date) -> str:
    r = streak(s, today)
    many = lambda n: r["unit"] + ("" if n == 1 else "s")
    if r["now"]:
        return f"{r['now']} {many(r['now'])} in a row (best {r['best']})"
    return f"best {r['best']} {many(r['best'])} in a row: start again today" if r["best"] else f"first {r['unit']} starts now"


def chosen(s: Stats) -> bool:
    """The owner starred it: focus on this one."""
    return _truthy(s.node.fm.get("focus"))


def suggest(s: Stats) -> str:
    n = s.node
    a30 = s.adherence(30)
    minimum = n.fm.get("minimum")
    if a30 is None or s.windows.get(30, (0, 0))[1] < (2 * s.per_week if s.per_week else 5):
        if n.type != "habit":
            return ""
        if not n.fm.get("cue"):
            return 'Early days. Anchor it: set `cue:` to something you already do, e.g. "after morning coffee".'
        return "Early days: tick it on today's page."
    if n.type != "habit":
        return ""
    # most specific evidence first: your own reason, then the weekday, then the setup
    top = s.reasons.most_common(1)
    if top and top[0][1] >= 3:
        return f"Most skips: “{top[0][0]}” ({top[0][1]} times). Decide now what you will do when that happens."
    if s.weak_day and s.weak_day[1] < 0.5:
        return f"{s.weak_day[0]} fail most ({s.weak_day[1]:.0%}): move it on {s.weak_day[0]}, or plan around them."
    if a30 < 0.5 and not minimum:
        return "Make it smaller: set `minimum:` to a version you can do on your worst day."
    if a30 < 0.8 and not n.fm.get("cue"):
        return 'Anchor it: set `cue:` to something you already do every day, e.g. "after morning coffee".'
    if s.misses_in_row >= 2:
        unit = "weeks short" if s.per_week else "in a row"
        return f"Missed {s.misses_in_row} {unit}: do the smallest version today" + (f" ({minimum})." if minimum else ".")
    if s.ready:
        return "Ready to call it established."
    if a30 < 0.8:
        return f"Keep it small and keep going: {s.last()}."
    return "Going well."


def focus(stats: list[Stats], brain) -> list[Stats]:
    """The habits worth attention this week: the ones the owner starred, or else the hardest being built."""
    k, mine = config(brain)["focus"], [s for s in stats if chosen(s)]
    if mine:
        return mine
    cands = [s for s in stats if s.node.type == "habit" and s.node.status == "building"
             and s.difficulty is not None and s.difficulty > 0.2
             and s.windows.get(30, (0, 0))[1] >= (2 * s.per_week if s.per_week else 5)]
    return sorted(cands, key=lambda s: -s.difficulty)[:k]


def too_many(stats: list[Stats], brain) -> int:
    building = [s for s in stats if s.node.type == "habit" and s.node.status == "building"]
    limit = config(brain)["max_building"]
    return len(building) if len(building) > limit else 0


def routine(stats: list[Stats], days: int = 30) -> tuple[int, int]:
    """Done and due over the window, across everything with a time of day."""
    done = due = 0
    for s in stats:
        if s.timed:
            d, u = s.windows.get(days, (0, 0))
            done, due = done + d, due + u
    return done, due


def propose_established(vault, journal) -> list[str]:
    """H004: a one-click proposal per habit ready to be called established."""
    from .proposals import new_proposal, pending_proposals
    from .util import iso, parse_dt
    brain = vault.brain
    now = brain.clock.now()
    pending = {str(p.get("suggestion_key")) for p in pending_proposals(brain, vault)}
    made = []
    for s in compute(vault, now.date()):
        if not s.ready:
            continue
        key = f"established:{s.node.id}"
        rec = vault.registry["nodes"].setdefault(s.node.id, {})
        last = parse_dt(rec.get("established_proposed"), brain.tz)
        if key in pending or (last and (now - last).days < 30):
            continue
        pid = new_proposal(brain, "habits", "habits",
                           f"'{s.node.title}': {s.adherence(30):.0%} over 30 days, day {s.day_n}. "
                           "It looks automatic now: mark it established?",
                           [{"op": "set_field", "node": s.node.id, "field": "status", "value": "established"}])
        _tag(brain, pid, key)
        rec["established_proposed"] = iso(now)
        made.append(pid)
        if journal:
            journal.log("habits", "proposed", s.node.id, f"H004 established? → {pid}")
    return made


def _tag(brain, pid, key):
    from .model import parse_markdown, render_markdown
    p = brain.path("system", "proposals", "pending", f"{pid}.md")
    fm, body, _, _ = parse_markdown(p.read_text(encoding="utf-8"))
    fm["suggestion_key"] = key
    p.write_text(render_markdown(fm, body, ["proposal", "actor", "protocol", "rationale", "decision"]),
                 encoding="utf-8", newline="\n")
