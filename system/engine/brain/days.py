"""Day pages: the temporary part of the brain (Constitution, Article 12).

One page per date, days/YYYY-MM-DD.md, with four sections:

    ## Habits   habits due that day (and schedules with track: true), ticked by you
    ## Today    tasks for today; tasks carried from earlier days show ↻N
    ## Log      what happened (and unsure captures, if classifier.unsure_to is day)
    ## Notes    free writing, never touched

The engine creates the page, adds lines to it, closes it when the day is over
(carrying open tasks forward) and lets the charter archive it after 30 days.
It adds lines and changes checkbox marks; it never rewrites what you wrote.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import PurePosixPath

from . import privacy
from .model import Node
from .schedule import RecurrenceError, occurrences, parse_rule
from .util import iso, new_id, parse_date, parse_dt, text_hash
from .worklist import append_item

ACTOR = "days"
SECTIONS = ["Habits", "Today", "Log", "Notes"]
LINE_RX = re.compile(r"^(\s*)[-*] \[( |x|X|-|>)\] (.*)$")
CARRY_RX = re.compile(r"\s*↻(\d+)\s*$")
LINK_RX = re.compile(r"\[\[([^\[\]|#]+)(?:#[^\[\]|]*)?(?:\|([^\[\]]*))?\]\]")
PER_WEEK_RX = re.compile(r"^\s*·\s*\d+ a week")
TIME_PREFIX_RX = re.compile(r"^(?:\d{1,2}:\d{2}|\d{1,2} \w{3} \d{1,2}:\d{2})\s+")
HEADING_RX = re.compile(r"^#{1,2}\s")
ACTIVE_HABIT = ("building", "established")


# ---------------------------------------------------------------- finding pages
def enabled(brain) -> bool:
    return "day" in brain.by_type


def day_date(node) -> date | None:
    return parse_date(node.fm.get("date")) or parse_date(node.stem)


def day_nodes(vault, include_archived: bool = True) -> list[Node]:
    out = [n for n in vault.live() if n.type == "day" and (include_archived or not n.archived)]
    return sorted(out, key=lambda n: (day_date(n) or date.min, str(n.path)))


def find_day(vault, d: date) -> Node | None:
    for n in day_nodes(vault):
        if day_date(n) == d:
            return n
    return None


def title_for(d: date) -> str:
    return f"{d:%a %d %b %Y}"


# ---------------------------------------------------------------- sections
def section_range(lines: list[str], name: str) -> tuple[int, int] | None:
    """(heading line, first line after the section) for '## name', or None."""
    rx = re.compile(r"^##\s+" + re.escape(name) + r"\s*$", re.IGNORECASE)
    start = next((i for i, l in enumerate(lines) if rx.match(l)), None)
    if start is None:
        return None
    end = next((j for j in range(start + 1, len(lines)) if HEADING_RX.match(lines[j])), len(lines))
    return start, end


def section_lines(body: str, name: str) -> list[tuple[int, str]]:
    lines = body.split("\n")
    rng = section_range(lines, name)
    return [(i, lines[i]) for i in range(rng[0] + 1, rng[1])] if rng else []


def add_line(node: Node, section: str, line: str):
    """Append one line at the end of a section, creating the section if needed."""
    lines = node.body.rstrip("\n").split("\n")
    rng = section_range(lines, section)
    if rng is None:
        notes = section_range(lines, "Notes") if section != "Notes" else None
        block = [f"## {section}", "", line]
        if notes:
            lines[notes[0]:notes[0]] = block + [""]
        else:
            lines += ["", *block]
    else:
        start, end = rng
        last = end
        while last > start + 1 and not lines[last - 1].strip():
            last -= 1
        if last == start + 1:  # empty section
            lines[start + 1:end] = ["", line] + ([""] if end < len(lines) else [])
        else:
            lines.insert(last, line)
    node.set_body("\n".join(lines) + "\n")


# ---------------------------------------------------------------- what is due
@dataclass
class Tracked:
    node: Node
    at: time | None
    per_week: int | None


def _int(v) -> int | None:
    try:
        return int(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _truthy(v) -> bool:
    return v is True or str(v).strip().lower() in ("true", "yes", "1", "on")


def habit_start(node) -> date | None:
    return parse_date(node.fm.get("start")) or parse_date(node.fm.get("created"))


def tracked_for(vault, d: date) -> list[Tracked]:
    """Habits due on a date, plus schedules marked `track: true` that occur on it."""
    out = []
    tz = vault.brain.tz
    for n in vault.live():
        if n.archived:
            continue
        if n.type == "habit" and n.status in ACTIVE_HABIT:
            start = habit_start(n) or d
            if d < start:
                continue
            per_week = _int(n.fm.get("per_week"))
            rule_text = n.fm.get("recurrence")
            if per_week and not rule_text:
                out.append(Tracked(n, None, per_week))
                continue
            try:
                rule = parse_rule(rule_text or "every day")
            except RecurrenceError:
                continue
            if occurrences(rule, start, d, d):
                out.append(Tracked(n, rule["at"], None))
        elif n.type == "schedule" and n.status == "active" and _truthy(n.fm.get("track")):
            rule_text = n.fm.get("recurrence")
            if rule_text:
                start = parse_date(n.fm.get("start")) or parse_date(n.fm.get("created")) or d
                until = parse_date(n.fm.get("until"))
                if d < start or (until and d > until):
                    continue
                try:
                    rule = parse_rule(rule_text)
                except RecurrenceError:
                    continue
                if occurrences(rule, start, d, d):
                    out.append(Tracked(n, rule["at"], None))
            else:
                when = parse_dt(n.fm.get("when"), tz)
                if when and when.date() == d:
                    out.append(Tracked(n, when.time() if len(str(n.fm.get("when"))) > 10 else None, None))
    out.sort(key=lambda t: (t.at is None, t.at or time(0), t.node.title.lower()))
    return out


def tracked_line(t: Tracked, mark: str = " ") -> str:
    at = f"{t.at:%H:%M} " if t.at else ""
    extra = f" · {t.per_week} a week" if t.per_week else ""
    title = t.node.title.replace("|", "-")
    return f"- [{mark}] {at}[[{t.node.path.with_suffix('')}|{title}]]{extra}"


# ---------------------------------------------------------------- reading ticks
@dataclass
class Mark:
    line_no: int
    state: str          # done | skipped | open
    node: Node | None   # the habit (or tracked schedule) the line is about
    reason: str
    text: str


def _plain(text: str) -> str:
    text = TIME_PREFIX_RX.sub("", text)
    text = LINK_RX.sub(lambda m: m.group(2) or m.group(1), text)
    return re.sub(r"\s+·.*$", "", text).strip()


def habit_marks(vault, day: Node) -> list[Mark]:
    out = []
    for i, line in section_lines(day.body, "Habits"):
        m = LINE_RX.match(line)
        if not m or m.group(1):
            continue
        state = {"x": "done", "X": "done", "-": "skipped"}.get(m.group(2), "open")
        text = m.group(3)
        lk = LINK_RX.search(text)
        node = vault.resolve(lk.group(1))[0] if lk else None
        reason = ""
        if lk:
            after = PER_WEEK_RX.sub("", text[lk.end():])
            reason = after.strip(" -—–:·")
        else:  # a line you wrote by hand: match it by title
            title = _plain(text).split(" — ")[0].split(" - ")[0]
            node = vault.resolve(title)[0]
            reason = text.split(" — ", 1)[1].strip() if " — " in text else ""
        if node is not None and node.type not in ("habit", "schedule"):
            node = None
        out.append(Mark(i, state, node, reason, text))
    return out


def set_mark(vault, day: Node, habit: Node, state: str, reason: str = "") -> bool:
    """Tick (done), skip or clear (open) a habit on a day page; adds the line if it is missing."""
    mark = {"done": "x", "open": " "}.get(state, "-")
    lines = day.body.split("\n")
    for m in habit_marks(vault, day):
        if m.node is not None and m.node.id == habit.id:
            line = lines[m.line_no]
            line = LINE_RX.sub(lambda g: f"{g.group(1)}- [{mark}] {g.group(3)}", line, count=1)
            if reason and not m.reason:
                line = f"{line.rstrip()} — {reason}"
            lines[m.line_no] = line
            day.set_body("\n".join(lines))
            return True
    per_week = _int(habit.fm.get("per_week")) if habit.type == "habit" and not habit.fm.get("recurrence") else None
    line = tracked_line(Tracked(habit, None, per_week), mark)
    add_line(day, "Habits", line + (f" — {reason}" if reason else ""))
    return True


# ---------------------------------------------------------------- check-ins from captures
CHECKIN_SKIP = re.compile(r"\b(skipped|skip(ping)?|missed|didn'?t|did not|couldn'?t|could not|no time for|"
                          r"not today|bailed on|no \w+ today)\b", re.IGNORECASE)
CHECKIN_DONE = {"did", "done", "went", "finished", "completed", "had", "took", "managed", "got"}
IRREGULAR = {"ran": "run", "wrote": "write", "swam": "swim", "slept": "sleep", "woke": "wake", "drank": "drink",
             "ate": "eat", "read": "read", "rode": "ride", "practised": "practice"}
CHECKIN_FILLER = {"great", "good", "nice", "quick", "short", "long", "solid", "easy", "hard", "tough", "little", "bit",
                  "full", "again", "finally", "just", "already", "early", "late", "really", "session", "done", "didn't",
                  "didnt", "couldn't", "couldnt", "not", "no", "skipped", "skip", "skipping", "missed", "could", "go",
                  "going", "time", "bailed", "yes", "also", "i", "it", "was", "is"}
# what follows these is circumstance ("by the river", "because of rain"), not what was done
CLAUSE_END = re.compile(r"[,;:—(]|\s-\s|\b(by|at|in|with|near|around|along|before|after|while|because|since|due to|"
                        r"despite|even though|for \d+)\b", re.IGNORECASE)
NOT_CHECKIN = re.compile(r"\b(start(s|ed|ing)?|restart\w*|resum\w*|stopp?(ed|ing)?|quit|gave up|giving up|paus\w*|"
                         r"drop(s|ped|ping)?|want to|wanna|will|going to|plan(ning)? to|tomorrow|every|daily|habit|"
                         r"times a week|a week)\b", re.IGNORECASE)
CHECKIN_STOP = {"the", "a", "an", "my", "to", "of", "and", "for", "min", "mins", "minute", "minutes", "hour", "hours",
                "page", "pages", "km", "times", "with", "in", "on", "at", "today", "day", "some", "this", "morning",
                "evening", "night", "before", "after", "bed"}


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z'-]+", text.lower()) if w not in CHECKIN_STOP]


def _same_word(a: str, b: str) -> bool:
    n = min(5, len(a), len(b))
    return n >= 3 and a[:n] == b[:n]


def match_checkin(vault, text: str):
    """A short capture that reports doing (or skipping) one of your habits, and
    nothing else. Returns (habit or tracked schedule, 'done' | 'skipped') or None.

    Strict on purpose: a wrong tick corrupts the record and swallows the capture.
    "finished reading Deep Work" is news about a book and "Read the lease" is a
    task, even when you have a reading habit."""
    t = " ".join(text.split())
    if not t or len(t.split()) > 15 or "\n" in text.strip() or NOT_CHECKIN.search(t):
        return None
    cut = CLAUSE_END.search(t)
    clause = t[:cut.start()] if cut and cut.start() > 0 else t
    raw = re.findall(r"[a-z][a-z'-]+", clause.lower())
    words = [w for w in raw if w not in CHECKIN_STOP]
    skipped = bool(CHECKIN_SKIP.search(clause))
    scored = []
    for n in vault.live():
        if n.archived:
            continue
        tracked = (n.type == "habit" and n.status in ACTIVE_HABIT) or \
                  (n.type == "schedule" and n.status == "active" and _truthy(n.fm.get("track")))
        theirs = [w for w in _words(n.title) if len(w) >= 3] if tracked else []
        if not theirs:
            continue
        mine = lambda w: any(_same_word(x, IRREGULAR.get(w, w)) for x in theirs)
        hits = sum(1 for x in theirs if any(_same_word(x, IRREGULAR.get(w, w)) for w in words))
        if not hits or hits / len(theirs) < 0.5:
            continue
        extra = [w for w in words if not mine(w) and w not in CHECKIN_DONE and w not in CHECKIN_FILLER]
        if extra:
            continue   # it talks about something else too
        # done: a general word ("did yoga", "gym done") or the habit's own verb in the past tense
        done = any(w in CHECKIN_DONE for w in raw) or \
            any(mine(w) and (w in IRREGULAR or w.endswith("ed")) for w in raw)
        if skipped or done:
            scored.append((hits / len(theirs), n))
    scored.sort(key=lambda x: -x[0])
    if not scored or (len(scored) > 1 and scored[1][0] == scored[0][0]):
        return None
    return scored[0][1], "skipped" if skipped else "done"


# ---------------------------------------------------------------- making pages
def ensure_day(vault, journal, d: date, now: datetime | None = None) -> Node | None:
    """The page for a date, created if missing. An open page also gets a line for
    any habit due that day that it does not list yet (never removes lines)."""
    brain = vault.brain
    ch = brain.by_type.get("day")
    if ch is None:
        return None
    now = now or brain.clock.now()
    node = find_day(vault, d)
    if node is None:
        nid = new_id(now, vault.all_ids())
        title = title_for(d)
        tpl = ch.body_template.strip() or "\n\n".join(f"## {s}" for s in SECTIONS)
        fm = {"id": nid, "type": "day", "title": title, "status": ch.initial_status, "date": d.isoformat(),
              "created": iso(now), "updated": iso(now), "author": "human"}
        rel = PurePosixPath(ch.folder) / f"{d.isoformat()}.md"
        if (brain.root / rel).exists():
            rel = vault.unique_path(ch.folder, d.isoformat())
        node = Node(path=rel, fm=fm, body=f"\n# {title}\n\n{tpl}\n")
        vault.save(node)
        vault.nodes.append(node)
        vault.by_id[nid] = node
        rec = vault.registry["nodes"].setdefault(nid, {})
        rec.update({"path": str(rel), "title": title, "type": "day", "status": fm["status"],
                    "status_since": iso(now), "first_seen": iso(now), "last_seen": iso(now),
                    "aliases": [], "filed_by": ACTOR})
        if journal:
            journal.log(ACTOR, "day_opened", nid, str(rel))
    if node.status == "open" and not node.archived:
        refresh_habits(vault, node, d)
    return node


def refresh_habits(vault, day: Node, d: date) -> int:
    present = {m.node.id for m in habit_marks(vault, day) if m.node is not None}
    added = 0
    for t in tracked_for(vault, d):
        if t.node.id not in present:
            add_line(day, "Habits", tracked_line(t))
            added += 1
    if day.dirty:
        vault.save(day)
    return added


def open_today(vault, journal) -> bool:
    """The first touch of a new day (a capture, the watcher) closes yesterday and
    opens today's page. Returns True if it did."""
    if not enabled(vault.brain):
        return False
    today = vault.brain.clock.today()
    left_open = any(n.status == "open" and (day_date(n) or today) < today for n in day_nodes(vault, include_archived=False))
    if find_day(vault, today) is not None and not left_open:   # a click on the page may have opened today first
        return False
    day_step(vault, journal)
    vault.reload()
    vault.sync_registry(journal)
    return True


def default_worklist(vault, now: datetime) -> Node:
    """The worklist undated tasks go to (`classifier.default_worklist`, 'To do')."""
    brain = vault.brain
    name = (brain.config.get("classifier") or {}).get("default_worklist", "To do")
    found = next((w for w in vault.live() if w.type == "worklist" and not w.archived
                  and w.title.lower() == name.lower()), None)
    if found:
        return found
    ch = brain.by_type["worklist"]
    nid = new_id(now, vault.all_ids())
    fm = {"id": nid, "type": "worklist", "title": name, "status": ch.initial_status,
          "created": iso(now), "updated": iso(now), "author": "human"}
    from .util import slugify
    rel = vault.unique_path(ch.folder, slugify(name))
    node = Node(path=rel, fm=fm, body=f"\n# {name}\n\nTasks filed automatically. Each line carries its category as a tag.\n\n")
    vault.save(node)
    vault.nodes.append(node)
    vault.by_id[nid] = node
    rec = vault.registry["nodes"].setdefault(nid, {})
    rec.update({"path": str(rel), "title": name, "type": "worklist", "status": fm["status"],
                "status_since": iso(now), "first_seen": iso(now), "last_seen": iso(now), "aliases": []})
    return node


# ---------------------------------------------------------------- closing days
def close_past_days(vault, journal, now: datetime | None = None) -> dict:
    """Close every open page dated before today: open tasks move to today's page
    (↻N), or to the default worklist once they reach the carry limit."""
    brain = vault.brain
    now = now or brain.clock.now()
    today = now.date()
    limit = int((brain.config.get("days") or {}).get("carry_limit", 3))
    report = {"closed": [], "carried": [], "moved": []}
    page = ensure_day(vault, journal, today, now)
    if page is None:
        return report
    past = [n for n in day_nodes(vault, include_archived=False)
            if n.status == "open" and (day_date(n) or today) < today]
    for day in past:
        lines = day.body.split("\n")
        rng = section_range(lines, "Today")
        for i in (range(rng[0] + 1, rng[1]) if rng else []):
            m = LINE_RX.match(lines[i])
            if not m or m.group(1) or m.group(2) != " ":
                continue
            text = m.group(3)
            cm = CARRY_RX.search(text)
            n = int(cm.group(1)) if cm else 0
            plain = CARRY_RX.sub("", text).rstrip()
            if n + 1 >= limit:
                wl = default_worklist(vault, now)
                wl.set_body(append_item(wl.body, f"- [ ] {plain}"))
                vault.save(wl)
                privacy.hold(vault, wl, plain)      # day pages are private, lists are not
                lines[i] = f"- [>] {text} → [[{wl.path.with_suffix('')}|{wl.title}]]"
                report["moved"].append(plain)
                if journal:
                    journal.log(ACTOR, "carried_out", wl.id,
                                f"Y001 '{plain}' carried {n + 1} times: moved to {wl.title}", day=day.id, item=plain)
            else:
                open_today = {CARRY_RX.sub("", LINE_RX.match(l).group(3)).rstrip()
                              for _, l in section_lines(page.body, "Today") if LINE_RX.match(l)}
                if plain not in open_today:
                    add_line(page, "Today", f"- [ ] {plain} ↻{n + 1}")
                lines[i] = f"- [>] {text}"
                report["carried"].append(plain)
                if journal:
                    journal.log(ACTOR, "carried", page.id, f"'{plain}' ↻{n + 1}", day=day.id, item=plain)
        day.set_body("\n".join(lines))
        day.set("status", "closed")
        vault.save(day)
        report["closed"].append(day.id)
        if journal:
            journal.log(ACTOR, "day_closed", day.id, str(day.path))
    if page.dirty:
        vault.save(page)
    return report


# ---------------------------------------------------------------- the day step
def day_step(vault, journal) -> dict:
    """Run once per cycle: close past days, open today's page, propose habits that
    have become established."""
    if not enabled(vault.brain):
        return {}
    report = close_past_days(vault, journal)
    from . import habits
    report["proposed"] = habits.propose_established(vault, journal)
    vault.save_registry()
    return report


# ---------------------------------------------------------------- writing from captures
def stamp(now: datetime, d: date) -> str:
    return f"{now:%H:%M}" if now.date() == d else f"{now:%d %b %H:%M}"


def add_log(vault, journal, text: str, when: datetime | None = None) -> Node | None:
    """Append a log entry (verbatim) to today's page."""
    now = vault.brain.clock.now()
    page = ensure_day(vault, journal, now.date(), now)
    if page is None:
        return None
    first, *rest = text.strip().split("\n")
    line = f"- {stamp(when or now, now.date())} {first.strip()}"
    add_line(page, "Log", "\n".join([line, *("  " + r.rstrip() for r in rest if r.strip())]))
    vault.save(page)
    return page


def add_task(vault, journal, line: str) -> Node | None:
    """Append a task line to today's page."""
    page = ensure_day(vault, journal, vault.brain.clock.today())
    if page is None:
        return None
    add_line(page, "Today", line)
    vault.save(page)
    return page


def kept_lines(vault, day: Node, tag: str) -> list[tuple[str, str]]:
    """Lines under Log and Notes marked with the keep tag: [(hash, text without tag or time)]."""
    rx = re.compile(r"(?<![\w#])" + re.escape(tag) + r"\b", re.IGNORECASE)
    out = []
    for section in ("Log", "Notes"):
        for _, line in section_lines(day.body, section):
            if not rx.search(line):
                continue
            text = re.sub(r"^\s*[-*]\s+(\[.\]\s+)?", "", line)
            text = TIME_PREFIX_RX.sub("", text)
            text = rx.sub("", text)
            text = re.sub(r"\s+", " ", text).strip(" -—")
            if text:
                out.append((text_hash(text), text))
    return out


def log_lines(day: Node) -> list[str]:
    """The day's log entries, as written (first line of each)."""
    out = []
    for _, line in section_lines(day.body, "Log"):
        if re.match(r"^[-*]\s+\S", line):
            out.append(re.sub(r"^[-*]\s+", "", line).strip())
    return out


def open_tasks(day: Node) -> list[str]:
    out = []
    for _, line in section_lines(day.body, "Today"):
        m = LINE_RX.match(line)
        if m and not m.group(1) and m.group(2) == " ":
            out.append(m.group(3))
    return out
