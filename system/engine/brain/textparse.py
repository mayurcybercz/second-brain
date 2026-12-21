"""Pulls structure out of free text: due dates, times, recurrences, URLs,
clean titles, and multi-item captures split into separate items.

Dates are read day-first (20/12 is 20 December), as in most of the world; set `dates: mdy` in config.yaml to read month-first.
"""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

WEEKDAYS = {"monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
            "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4,
            "saturday": 5, "sat": 5, "sunday": 6, "sun": 6}
DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9
WD = r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues|tue|wed|thurs|thur|thu|fri|sat|sun)"
MON = r"(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)"
FULL_WD = r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
URL_RX = re.compile(r"https?://[^\s)>\]]+")


@dataclass
class Found:
    value: object
    span: tuple[int, int]     # where in the (lowercased) text it was found


# ---------------------------------------------------------------- times
def find_time(text: str) -> Found | None:
    t = text.lower()
    m = re.search(r"\b(?:at\s+)?(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)", t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        if 1 <= h <= 12 and mi < 60:
            if m.group(3).startswith("p") and h != 12:
                h += 12
            if m.group(3).startswith("a") and h == 12:
                h = 0
            return Found((h, mi), m.span())
    m = re.search(r"\bat\s+([01]?\d|2[0-3])[:.]([0-5]\d)\b", t) or \
        re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t)
    if m:
        return Found((int(m.group(1)), int(m.group(2))), m.span())
    m = re.search(r"\bat\s+noon\b|\bnoon\b", t)
    if m:
        return Found((12, 0), m.span())
    return None


# ---------------------------------------------------------------- recurrence
def find_recurrence(text: str) -> Found | None:
    """Return a recurrence in the schedule grammar (see schedule.py)."""
    t = text.lower()
    tm = find_time(t)
    at = f" at {tm.value[0]:02d}:{tm.value[1]:02d}" if tm else ""

    def days_in(s):
        found = []
        for w in re.findall(WD + r"s?\b", s):
            k = DAY_KEYS[WEEKDAYS[w]]
            if k not in found:
                found.append(k)
        return found

    m = re.search(r"\bevery\s+(day|morning|evening|night)\b|\bdaily\b|\beach day\b", t)
    if m:
        return Found("every day" + at, m.span())
    m = re.search(r"\bevery\s+(\d+)\s+days\b", t)
    if m:
        return Found(f"every {m.group(1)} days" + at, m.span())
    m = re.search(r"\bevery\s+weekday\b|\bweekdays\b|\bmonday to friday\b|\bmon-fri\b", t)
    if m:
        return Found("every weekday" + at, m.span())
    m = re.search(r"\b(every\s+(other|second|2nd)\s+week|fortnightly|biweekly|every\s+2\s+weeks)\b", t)
    if m:
        days = days_in(t[m.start():m.end() + 40])
        return Found("every 2 weeks" + (f" on {','.join(days)}" if days else "") + at, m.span())
    m = re.search(r"\bevery\s+(\d+)\s+weeks?\b", t)
    if m:
        days = days_in(t[m.end():m.end() + 40])
        return Found(f"every {m.group(1)} weeks" + (f" on {','.join(days)}" if days else "") + at, m.span())
    m = re.search(r"\bevery\s+" + WD + r"\b(?:\s*(?:,|and|&)\s*" + WD + r"\b)*", t) or \
        re.search(r"\b(?:on\s+)?" + FULL_WD + r"s\b(?:\s*(?:,|and|&)\s*" + FULL_WD + r"s\b)*", t)
    if m:
        return Found(f"every week on {','.join(days_in(m.group(0)))}" + at, m.span())
    m = re.search(r"\b(every\s+week|weekly)\b", t)
    if m:
        days = days_in(t[m.end():m.end() + 30])
        return Found("every week" + (f" on {','.join(days)}" if days else "") + at, m.span())
    m = re.search(r"\b(?:every\s+(\d+)\s+months?|every\s+month|monthly)\b", t)
    if m:
        n = m.group(1)
        dm = re.search(r"\b(?:on\s+)?(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\b(?!\s*(?:am|pm|:|km|kg|%|weeks?|months?|days?))",
                       t[m.end():m.end() + 25]) or \
            re.search(r"\bon\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\b", t)
        unit = f"every {n} months" if n else "every month"
        return Found(unit + (f" on {int(dm.group(1))}" if dm and 1 <= int(dm.group(1)) <= 31 else "") + at, m.span())
    m = re.search(r"\b(every\s+year|yearly|annually|every\s+birthday)\b", t)
    if m:
        d = _day_month(t)
        return Found("every year" + (f" on {d[1]:02d}-{d[0]:02d}" if d else "") + at, m.span())
    return None


NUMBER_WORDS = {"once": 1, "one": 1, "twice": 2, "two": 2, "three": 3, "thrice": 3, "four": 4, "five": 5, "six": 6}
PER_WEEK_RX = re.compile(r"\b([1-7]|once|one|twice|two|thrice|three|four|five|six)\s*(?:x|times?)?\s*"
                         r"(?:a|per|each|every)\s+week\b")
CUE_RX = re.compile(r"\b(?:right after|straight after|after|before|as soon as|first thing when|when)\s+"
                    r"(?:i\s+)?([a-z][a-z' ]{2,40}?)(?=[,.;!?]|$|\s+(?:every|daily|each|for|and)\b)")


def find_per_week(text: str) -> Found | None:
    """'3 times a week', 'twice a week', '4x per week' → 3, 2, 4 (flexible weekly habits)."""
    m = PER_WEEK_RX.search(text.lower())
    if not m:
        return None
    w = m.group(1)
    n = int(w) if w.isdigit() else NUMBER_WORDS[w]
    return Found(n, m.span()) if 1 <= n <= 7 else None


def find_cue(text: str) -> Found | None:
    """An if-then anchor for a habit: 'after morning coffee', 'before bed'."""
    t = text.lower()
    m = CUE_RX.search(t)
    if not m:
        return None
    phrase = t[m.start():m.end()].strip()
    if find_time(phrase) or re.search(r"\b(\d+\s*(am|pm)|noon|midnight)\b", phrase):
        return None   # "before 10pm" is a time, not a cue
    return Found(phrase, m.span())


# ---------------------------------------------------------------- dates
def _day_month(t: str):
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + MON + r"\b", t)
    if m:
        return int(m.group(1)), MONTHS[m.group(2)]
    m = re.search(r"\b" + MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b", t)
    if m:
        return int(m.group(2)), MONTHS[m.group(1)]
    return None


def _safe(y, mo, d):
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def find_date(text: str, today: date, order: str = "dmy") -> Found | None:
    """The first date mentioned, resolved against today (future-biased)."""
    t = text.lower()
    rules = [
        (r"\bday after tomorrow\b", lambda m: today + timedelta(days=2)),
        (r"\b(today|tonight|this evening|this afternoon|eod)\b", lambda m: today),
        (r"\b(tomorrow|tmrw|tmr)\b", lambda m: today + timedelta(days=1)),
        (r"\bin\s+(\d+|a|one|two|three)\s+(day|days|week|weeks)\b", lambda m: today + timedelta(
            days=_num(m.group(1)) * (7 if m.group(2).startswith("week") else 1))),
        (r"\bnext\s+week\b", lambda m: today + timedelta(days=7 - today.weekday())),
        (r"\b(this|by the|on the|over the)\s+weekend\b", lambda m: today + timedelta(days=(5 - today.weekday()) % 7)),
        (r"\bnext\s+weekend\b", lambda m: today + timedelta(days=(5 - today.weekday()) % 7 + 7)),
        (r"\bend of (the )?week\b", lambda m: today + timedelta(days=(4 - today.weekday()) % 7)),
        (r"\bnext\s+month\b", lambda m: (today.replace(day=1) + timedelta(days=32)).replace(day=1)),
        (r"\bend of (the )?month\b", lambda m: today.replace(day=calendar.monthrange(today.year, today.month)[1])),
        (r"\b(\d{4})-(\d{2})-(\d{2})\b", lambda m: _safe(int(m.group(1)), int(m.group(2)), int(m.group(3)))),
        (r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b(?!\s*(?:cups?|tbsp|tsp|teaspoons?|tablespoons?|kg|g\b|ml|l\b))",
         lambda m: _numeric(m, today, order)),
        (r"\b(\d{1,2})\.(\d{1,2})\.(\d{2,4})\b", lambda m: _numeric(m, today, order)),
        (r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + MON + r"\b(?:,?\s+(\d{4}))?",
         lambda m: _future(today, MONTHS[m.group(2)], int(m.group(1)), m.group(3))),
        (r"\b" + MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(\d{4}))?",
         lambda m: _future(today, MONTHS[m.group(1)], int(m.group(2)), m.group(3))),
        (r"\b(?:(next|this|on|by|before|coming|until)\s+)?" + FULL_WD + r"\b", lambda m: _weekday(today, m.group(2), m.group(1))),
        (r"\b(next|this|on|by|before|coming|until)\s+" + WD + r"\b", lambda m: _weekday(today, m.group(2), m.group(1))),
    ]
    best = None
    for rx, fn in rules:
        m = re.search(rx, t)
        if m:
            d = fn(m)
            if d and (best is None or m.start() < best.span[0]):
                best = Found(d, m.span())
    return best


def _num(s):
    return {"a": 1, "one": 1, "two": 2, "three": 3}.get(s, None) or int(s)


def _future(today, month, day, year):
    if year:
        return _safe(int(year), month, day)
    d = _safe(today.year, month, day)
    if d and d < today - timedelta(days=1):
        d = _safe(today.year + 1, month, day)
    return d


def _numeric(m, today, order):
    a, b = int(m.group(1)), int(m.group(2))
    day, month = (a, b) if order == "dmy" else (b, a)
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    y = m.group(3)
    if y:
        y = int(y)
        return _safe(y + 2000 if y < 100 else y, month, day)
    return _future(today, month, day, None)


def _weekday(today, name, prefix):
    """Next occurrence of a weekday; said on that same weekday, it means a week later
    (unless 'this')."""
    ahead = (WEEKDAYS[name] - today.weekday()) % 7
    if ahead == 0 and prefix != "this":
        ahead = 7
    return today + timedelta(days=ahead)


# ---------------------------------------------------------------- titles
LABEL_PREFIX = re.compile(
    r"^\s*(?:todo|to-do|to do|task|idea|thought|shower thought|note|fyi|info|goal|my goal|plan|project|question|q|"
    r"principle|belief|rule|lesson learned|lesson|mantra|reminder|research|book|movie|film|show|series|album|song|"
    r"podcast|recipe|quote|restaurant|cafe|place|game|app|tool|interest|new habit|habit|routine|log|journal|diary)"
    r"\s*[:\-–]\s*", re.IGNORECASE)
KIND_PREFIX = {
    "task": re.compile(r"^\s*(?:(?:today|tonight|tomorrow),?\s+)?(?:i will|i'll|remind me to|remember to|don'?t forget to|i need to|i have to|need to|have to|"
                       r"i must|i should|gotta)\s+", re.IGNORECASE),
    "goal": re.compile(r"^\s*(?:i want to|i'd like to|i would like to|my goal is to|i will|i'm going to|"
                       r"i am going to|i aim to|aim to)\s+", re.IGNORECASE),
    "habit": re.compile(r"^\s*(?:i want to|i'd like to|i would like to|i will|i'm going to|"
                        r"(?:start|begin|build|form|get into|make)(?: a| the)? habit (?:of|to)|"
                        r"make it a habit to|start|begin|try to|aim to)\s+", re.IGNORECASE),
    "interest": re.compile(r"^\s*(?:i'?ve\s+)?(?:been\s+)?(?:getting into|curious about|interested in|fascinated by|"
                           r"really into|into)\s+", re.IGNORECASE),
    "collection_item": re.compile(r"^\s*(?:i want to|want to|wanna|i'd like to|would like to)\s+(?:read|watch|listen to|try out|try|visit|play|explore|check out)\s+"
                                  r"|^\s*(?:to read|to watch|must read|must watch)\s*[:\-]?\s*", re.IGNORECASE),
}
CONNECTOR_TAIL = re.compile(r"\s+(?:on|by|at|before|for|due|from|and|every|this|next|the|until)\s*$", re.IGNORECASE)


def strip_label(text: str) -> str:
    """Remove an explicit 'Idea:' / 'Book:' style label from the start."""
    return LABEL_PREFIX.sub("", text, count=1)


def clean_title(text: str, max_len: int = 80, remove: list[tuple[int, int]] | None = None,
                kind: str | None = None) -> str:
    """A short title from the first line. Explicit labels are dropped, and for
    tasks and schedules, trailing date, time and repeat phrases are removed
    (they live in their own fields)."""
    s = text.strip().split("\n")[0]
    spans = sorted(remove or [], key=lambda sp: sp[0])
    changed = True
    while spans and changed:  # peel trailing spans only, so mid-sentence words stay
        changed = False
        tail = len(s.rstrip(" .!,"))
        for sp in list(spans):
            if sp[1] >= tail - 1 and sp[0] < tail:
                s = s[:sp[0]].rstrip()
                s = CONNECTOR_TAIL.sub("", s)
                spans.remove(sp)
                changed = True
                break
    s = URL_RX.sub("", s)
    s = strip_label(s)
    if kind in KIND_PREFIX:
        s = KIND_PREFIX[kind].sub("", s, count=1)
    if kind == "interest":
        s = re.sub(r"\s+(lately|recently|these days|nowadays)\s*[.!]?$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip(" -–—:;,.")
    if len(s) > max_len:
        cut = s[:max_len].rsplit(" ", 1)[0]
        s = cut.rstrip(",;:") + "…"
    return (s[:1].upper() + s[1:]) if s else ""


def url_title(url: str) -> str:
    m = re.match(r"https?://(?:www\.)?([^/]+)(/[^?#]*)?", url)
    if not m:
        return url
    path = re.sub(r"\.(html?|php|aspx?)$", "", (m.group(2) or "").rstrip("/"))
    words = re.sub(r"[-_/]+", " ", path).strip()
    return f"{m.group(1)}: {words}" if words else m.group(1)


# ---------------------------------------------------------------- splitting
ITEM_LINE = re.compile(r"^\s*(?:[-*•]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+|\[[ xX]\]\s+)(.+)$")
CHECKBOX_LINE = re.compile(r"^\s*(?:[-*•]\s+)?\[ \]\s+")


def split_items(text: str) -> tuple[str, list[str]]:
    """Split a capture into separate items when it is a list.

    Returns (context, items). A capture that is not a list comes back as one
    item. A short heading line before the list ("Groceries:") is returned as
    context for classifying each item."""
    lines = [l for l in text.strip().split("\n")]
    # an unticked checkbox is a to-do whatever its words say
    items = [("todo: " if CHECKBOX_LINE.match(l) else "") + ITEM_LINE.match(l).group(1).strip()
             for l in lines if ITEM_LINE.match(l)]
    if len(items) < 2:
        return "", [text.strip()]
    rest = [l.strip() for l in lines if l.strip() and not ITEM_LINE.match(l)]
    context = ""
    if rest and len(" ".join(rest)) <= 80:
        context = " ".join(rest).rstrip(":")
    elif rest:
        items.insert(0, "\n".join(rest))
    return context, items


def find_url(text: str) -> str | None:
    m = URL_RX.search(text)
    return m.group(0).rstrip(".,") if m else None
