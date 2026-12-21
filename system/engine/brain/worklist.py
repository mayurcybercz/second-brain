"""Checkbox items inside worklists: parse, stamp done dates, sweep old items."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .util import parse_date

ITEM_RX = re.compile(r"^(\s*)[-*] \[( |x|X|-)\] (.*)$")
DUE_RX = re.compile(r"(?:\bdue:|📅\s*)(\d{4}-\d{2}-\d{2})")
DONE_RX = re.compile(r"(?:\bdone:|✅\s*)(\d{4}-\d{2}-\d{2})")
HEADING_RX = re.compile(r"^#{1,6}\s+(.*?)\s*$")
DONE_HEADING = "## Done"


@dataclass
class Item:
    line_no: int
    indent: str
    state: str          # "open" | "done" | "dropped"
    text: str
    due: date | None
    done: date | None
    in_done_section: bool


def parse_items(body: str) -> list[Item]:
    items = []
    section = ""
    for i, line in enumerate(body.split("\n")):
        h = HEADING_RX.match(line)
        if h:
            section = h.group(1).lower()
            continue
        m = ITEM_RX.match(line)
        if not m:
            continue
        mark = m.group(2)
        state = "open" if mark == " " else ("dropped" if mark == "-" else "done")
        text = m.group(3)
        due = DUE_RX.search(text)
        done = DONE_RX.search(text)
        items.append(Item(i, m.group(1), state, text,
                          parse_date(due.group(1)) if due else None,
                          parse_date(done.group(1)) if done else None,
                          section.startswith("done")))
    return items


def append_item(body: str, line: str) -> str:
    """Add a line to a worklist's open items, above any '## Done' section."""
    body = body.rstrip("\n")
    if DONE_HEADING in body:
        head, _, done = body.partition(DONE_HEADING)
        return head.rstrip("\n") + "\n" + line + "\n\n" + DONE_HEADING + done + "\n"
    return body + "\n" + line + "\n"


def stamp_done(body: str, line_no: int, today: date) -> str:
    lines = body.split("\n")
    if 0 <= line_no < len(lines) and not DONE_RX.search(lines[line_no]):
        lines[line_no] = lines[line_no].rstrip() + f" done:{today.isoformat()}"
    return "\n".join(lines)


def sweep_done(body: str, today: date, older_than_days: int) -> tuple[str, int]:
    """Move finished items older than N days under a '## Done' heading at the end.

    Only top-level items move (with any indented children under them).
    Returns (new_body, number_moved).
    """
    lines = body.split("\n")
    items = parse_items(body)
    to_move: list[int] = []
    for it in items:
        if it.in_done_section or it.indent or it.state == "open":
            continue
        if it.done and (today - it.done).days > older_than_days:
            to_move.append(it.line_no)
    if not to_move:
        return body, 0
    moved_blocks, keep = [], []
    skip_children_of = None
    move_set = set(to_move)
    for i, line in enumerate(lines):
        if i in move_set:
            moved_blocks.append(line)
            skip_children_of = i
            continue
        if skip_children_of is not None and line.startswith((" ", "\t")) and line.strip():
            moved_blocks.append(line)
            continue
        skip_children_of = None
        keep.append(line)
    text = "\n".join(keep).rstrip("\n")
    if DONE_HEADING in keep:
        text = text + "\n" + "\n".join(moved_blocks) + "\n"
    else:
        text = text + "\n\n" + DONE_HEADING + "\n\n" + "\n".join(moved_blocks) + "\n"
    return text, len(to_move)
