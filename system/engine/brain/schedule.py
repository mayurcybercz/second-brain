"""A tiny, human-writable recurrence language and its expansion.

    every day [at HH:MM]
    every weekday [at HH:MM]
    every [N] week(s) on mon,thu [at HH:MM]
    every [N] month(s) on 15 [at HH:MM]
    every year on 03-21 [at HH:MM]
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
RULE_RX = re.compile(
    r"^every\s+(?:(\d+)\s+)?(day|days|weekday|weekdays|week|weeks|month|months|year|years)"
    r"(?:\s+on\s+([a-z0-9,\- ]+?))?(?:\s+at\s+(\d{1,2}):(\d{2}))?\s*$",
    re.IGNORECASE,
)


class RecurrenceError(ValueError):
    pass


def parse_rule(text: str) -> dict:
    m = RULE_RX.match(str(text).strip())
    if not m:
        raise RecurrenceError(f"cannot read recurrence {text!r}")
    n = int(m.group(1) or 1)
    unit = m.group(2).lower().rstrip("s")
    on = (m.group(3) or "").strip().lower()
    at = None
    if m.group(4):
        try:
            at = time(int(m.group(4)), int(m.group(5)))
        except ValueError:
            raise RecurrenceError(f"bad time {m.group(4)}:{m.group(5)}") from None
    rule = {"n": n, "unit": unit, "at": at}
    if unit == "week":
        days = [d.strip()[:3] for d in on.split(",") if d.strip()] if on else []
        bad = [d for d in days if d not in DAYS]
        if bad:
            raise RecurrenceError(f"unknown weekday(s) {bad}")
        rule["days"] = [DAYS.index(d) for d in days]
    elif unit == "month":
        if on and not on.isdigit():
            raise RecurrenceError("monthly recurrence needs a day number, e.g. 'every month on 15'")
        rule["day"] = int(on) if on else None
        if rule["day"] is not None and not 1 <= rule["day"] <= 31:
            raise RecurrenceError("day of month must be 1-31")
    elif unit == "year":
        mm = re.match(r"^(\d{1,2})-(\d{1,2})$", on)
        if on and not mm:
            raise RecurrenceError("yearly recurrence needs MM-DD, e.g. 'every year on 03-21'")
        rule["md"] = (int(mm.group(1)), int(mm.group(2))) if mm else None
    elif on:
        raise RecurrenceError(f"'on' is not used with 'every {unit}'")
    return rule


def occurrences(rule: dict, start: date, frm: date, to: date) -> list[date]:
    """All dates in [frm, to] matching the rule, counting intervals from start."""
    out = []
    d = max(frm, start)
    while d <= to:
        if _matches(rule, start, d):
            out.append(d)
        d += timedelta(days=1)
    return out


def _matches(rule: dict, start: date, d: date) -> bool:
    n, unit = rule["n"], rule["unit"]
    if unit == "day":
        return (d - start).days % n == 0
    if unit == "weekday":
        return d.weekday() < 5
    if unit == "week":
        days = rule.get("days") or [start.weekday()]
        if d.weekday() not in days:
            return False
        weeks = ((d - timedelta(days=d.weekday())) - (start - timedelta(days=start.weekday()))).days // 7
        return weeks % n == 0
    if unit == "month":
        day = rule.get("day") or start.day
        months = (d.year - start.year) * 12 + (d.month - start.month)
        return d.day == day and months % n == 0
    if unit == "year":
        mmdd = rule.get("md") or (start.month, start.day)
        return (d.month, d.day) == mmdd and (d.year - start.year) % n == 0
    return False


def expand(rule_text: str, start: date, frm: date, to: date, tz) -> list[datetime]:
    rule = parse_rule(rule_text)
    at = rule["at"] or time(0, 0)
    return [datetime.combine(d, at, tzinfo=tz) for d in occurrences(rule, start, frm, to)]
