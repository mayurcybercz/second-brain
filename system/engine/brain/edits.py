"""The owner adds to the brain, or edits a note, from the visual page.

Adding is the same as `brain add`: the words land in the inbox untouched, and the
organizer files them. Editing is the owner changing their own note, as they would in
any editor, so it needs no proposal; the engine only keeps the parts it looks after
(the heading, its own comments, the identity fields) and refuses to overwrite a
change it did not know about. Raw captures and sources are never edited.
"""
from __future__ import annotations

import re
from datetime import timedelta
from difflib import SequenceMatcher
from pathlib import PurePosixPath

from . import clicks, days, organize, privacy
from .model import Node
from .taxonomy import tag_slug
from .util import iso, new_id, parse_dt, slugify, text_hash
from .vault import Vault

MAX_TEXT = 400_000
CHANGED = "it was changed in another program since you opened it"
COMMENT_RX = re.compile(r"<!--.*?-->", re.DOTALL)
KIND = {"philosophy": "principle", "collection": "list", "worklist": "list", "research": "question"}


# ---------------------------------------------------------------- adding
def capture(vault, journal, text: str, *, title=None, channel="page", actor="you", file_it=True, ready=None, at=None, pictures=None):
    """Save the words as a capture and file them. Returns (capture id, path, report or None).
    `at`: when they were written, if that was earlier (they waited on the phone)."""
    brain = vault.brain
    now = brain.clock.now()
    if at is not None and timedelta(0) <= now - at <= timedelta(days=60):
        now = at
    nid = new_id(now, vault.all_ids())
    title = title or text.split("\n")[0][:70]
    fm = {"id": nid, "type": "capture", "title": title, "status": "new", "created": iso(now),
          "updated": iso(now), "author": "human", "channel": channel, **({"pictures": pictures, "whole": True} if pictures else {})}      # pictures stay with all their words
    rel = vault.unique_path("inbox", f"{now:%Y%m%d-%H%M%S}-{slugify(title, 40)}")
    vault.save(Node(path=PurePosixPath(rel), fm=fm, body="\n" + text + "\n"))
    vault.reload()
    vault.sync_registry(journal)        # fingerprints the raw text immediately
    journal.log(actor, "capture", nid, str(rel))
    if not file_it:
        return nid, rel, None
    return nid, rel, file(vault, journal, nid, ready)


def read(brain, nid) -> dict:
    """Ask the AIs about a saved capture, before anything is locked: this is the slow part.
    The answers go to `file`; without them, or with AI off, the built-in rules file it."""
    from .classify import AiClassifier, get_classifier
    from .textparse import split_items
    vault = Vault(brain)
    clf = get_classifier(vault)
    cap = vault.by_id.get(nid)
    if cap is None or not isinstance(clf, AiClassifier):
        return {}
    context, items = split_items(cap.body)
    written = parse_dt(cap.fm.get("created"), brain.tz)
    vault.brain.said = written.date() if written else None
    return clf.prepare(items, context)


def file(vault, journal, nid, ready=None) -> dict:
    """Put a saved capture in its place."""
    clicks.consume(vault, journal)
    days.open_today(vault, journal)
    report = organize.organize(vault, journal, only={nid}, ready=ready)
    vault.reload()
    vault.sync_registry(journal)
    return report


def told(vault, report, area_title) -> list[dict]:
    """What happened to it, in plain words: [{say, node}]."""
    out = []
    for e in report["filed"]:
        n = vault.by_id.get(e["node"])
        if n is None:
            continue
        if n.type == "day":
            say = "Added to today's tasks" if e["kind"] == "task" else "Added to today's log"
        elif e.get("already"):
            say = f"“{e['title']}” is in “{n.title}” already"
        elif n.type in ("worklist", "collection") and e["kind"] in ("task", "collection_item") or "into" in e:
            say = f"Added to “{n.title}”" + (f", under “{e['into']}”" if e.get("into") else "")
        else:
            kind = KIND.get(n.type, n.type)
            where = area_title(n)
            say = f"Saved as {'an' if kind[0] in 'aeiou' else 'a'} {kind}" + (f" in {where}" if where else ", not placed in an area yet")
            if e["confidence"] < 0.5:
                say += ". I wasn't sure, so have a look"
        rec = {"say": say, "node": n.id}
        if e.get("line"):
            rec["own"] = {"cap": e["capture"], "text": e["line"]}
        if e.get("private"):
            rec["say"] += f". Marked private, because it looks like {e['private']}"
            rec["private"] = "" if privacy.truthy(n.fm.get("sensitive")) else e.get("words") or e["title"]
        out.append(rec)
    for e in report.get("evolved", []):
        out.append({"say": f"Updated “{e['about']}”: {e['did']}", "node": None})
    for c in report.get("checked", []):
        out.append({"say": f"{c['habit']}: {'done' if c['state'] == 'done' else 'skipped'} today", "node": None})
    for h in report["held"]:
        out.append({"say": f"Kept in the inbox, not filed: it {h['why']}", "node": None})
    if report.get("asked"):
        out.append({"say": "There is a question about it under Sync", "node": None})
    return out


# ---------------------------------------------------------------- editing
def _note(vault, nid) -> Node:
    n = vault.by_id.get(str(nid or ""))
    if n is None:
        raise ValueError("this note is not there any more")
    ch = vault.charter(n)
    if ch is None or ch.raw:
        raise ValueError("original captures and sources are kept as they came in")
    return n


def often(n) -> str:
    """A habit's rhythm as the page offers it: day, 1 to 6 (times a week), or own (something else)."""
    rule = str(n.fm.get("recurrence") or "").strip().lower()
    if not rule and str(n.fm.get("per_week") or "").isdigit():
        return str(n.fm["per_week"]) if 1 <= int(n.fm["per_week"]) <= 6 else "day"
    return "day" if rule in ("", "every day", "daily") else "own"


def load(page, nid) -> dict:
    """Everything the editor needs, read from the file now. `page` is a ui.Page."""
    from .ui import board_of, clean_body, truthy
    vault = page.vault
    n = _note(vault, nid)
    ch = vault.charter(n)
    return {"id": n.id, "type": n.type, "title": n.title, "body": clean_body(n), "was": version(n),
            "status": n.status, "statuses": [] if n.type in ("day", "area") else ch.statuses,
            "area": page.area_of(n), "board": board_of(vault, n), "private": truthy(n.fm.get("sensitive")),
            "tags": [str(t) for t in n.fm.get("tags") or []], "often": often(n) if n.type == "habit" else None}


def version(n) -> str:
    """What an edit started from. If the note is another one by the time it is saved, nothing is overwritten."""
    return text_hash(n.body + n.title)


def merge(base: str, mine: str, theirs: str) -> str | None:
    """Both changes to one text, line by line; `base` is what they started from. None: both changed the same place.
    Empty lines don't count as a change; they stay as `theirs` has them."""
    def split(text):
        out, gap = [], 0
        for line in str(text).rstrip().split("\n"):
            if line.strip():
                out.append((gap, line.rstrip()))
            gap = 0 if line.strip() else gap + 1
        return out
    b, m, t = split(base), split(mine), split(theirs)
    words = lambda part: [line for _, line in part]
    same = lambda x: {i + k: j + k for i, j, n in SequenceMatcher(None, words(b), words(x), autojunk=False).get_matching_blocks() for k in range(n)}
    in_m, in_t = same(m), same(t)
    out, at, am, ax = [], 0, 0, 0
    for i in [*(i for i in range(len(b)) if i in in_m and i in in_t), len(b)]:         # the lines nobody changed, and what lies between them
        jm, jt = in_m.get(i, len(m)), in_t.get(i, len(t))
        old, new_m, new_t = b[at:i], m[am:jm], t[ax:jt]
        if words(new_m) == words(old) or words(new_m) == words(new_t):
            out += new_t
        elif words(new_t) == words(old):
            out += new_m
        else:
            return None
        if i < len(b):
            out.append(t[jt])
        at, am, ax = i + 1, jm + 1, jt + 1
    return "\n".join("\n" * gap + line for gap, line in out).strip("\n")


def edit(page, journal, ev: dict) -> str:
    """Apply the owner's edit to one note. Raises ValueError with a reason they can read."""
    from .ui import board_of, clean_body, truthy
    vault = page.vault
    n = _note(vault, ev.get("node"))
    ch = vault.charter(n)
    if str(ev.get("was") or "") != version(n):
        raise ValueError(CHANGED)
    title = " ".join(str(ev.get("title") or "").split())
    text = str(ev.get("text") if ev.get("text") is not None else "").replace("\r\n", "\n").replace("\r", "\n").replace("\0", "")
    if not title:
        raise ValueError("a note needs a title")
    if len(title) > 300 or len(text) > MAX_TEXT:
        raise ValueError("that is too long for one note")
    changed = []

    lines = n.body.strip("\n").split("\n", 1)
    heading = lines[0].startswith("# ") and lines[0][2:].strip() == n.title.strip()
    parts = [f"# {title}"] if heading or not n.body.strip() else []
    parts += COMMENT_RX.findall(n.body)         # the engine's own marks: not shown, so never lost by accident
    parts += [text.strip("\n")] if text.strip() else []
    body = "\n" + "\n\n".join(parts) + "\n"
    old_text = clean_body(n).strip("\n")        # as the page showed it
    if title != n.title:
        n.set("title", title)
        changed.append("title")
    if text.strip("\n") != old_text:
        n.set_body(body)
        changed.append("text")
    elif "title" in changed and heading:
        n.set_body(n.body.replace(lines[0], f"# {title}", 1))

    want = ev.get("set") if isinstance(ev.get("set"), dict) else {}
    area = str(want.get("area") or "")
    if area and area != page.area_of(n):
        a = vault.by_id.get(area)
        cid = page.tax.resolve(a.fm.get("category")) if a is not None and a.type == "area" else None
        if not cid:
            raise ValueError("that life area is not there")
        n.set("category", cid)
        changed.append("area")
    if want.get("board") in ("daily", "brain") and want["board"] != board_of(vault, n):
        n.set("board", want["board"])
        changed.append("board")
    if isinstance(want.get("private"), bool) and want["private"] != truthy(n.fm.get("sensitive")):
        if want["private"]:
            n.set("sensitive", True)
        else:
            n.fm.pop("sensitive", None)
            n.dirty = True
        changed.append("private")
    if want.get("status") and want["status"] != n.status:
        if want["status"] not in ch.statuses:
            raise ValueError(f"{want['status']!r} is not a state a {n.type} can have")
        n.set("status", want["status"])
        changed.append("status")
    if isinstance(want.get("tags"), list):
        tags = list(dict.fromkeys(t for t in (tag_slug(str(x)) for x in want["tags"][:30]) if t))
        if tags != [str(t) for t in n.fm.get("tags") or []]:
            n.set("tags", tags)
            changed.append("tags")
    pace = str(want.get("often") or "")
    if n.type == "habit" and pace and pace != "own" and pace != often(n):
        if pace == "day":
            n.fm.pop("per_week", None)
            n.set("recurrence", "every day")
        elif pace in "123456":
            n.fm.pop("recurrence", None)
            n.set("per_week", int(pace))
        else:
            raise ValueError("a habit is daily, or 1 to 6 times a week")
        changed.append("how often")

    if changed:
        n.set("updated", iso(vault.brain.clock.now()))
        vault.save(n)
        vault.reload()
        vault.sync_registry(journal)            # a new title: the old one keeps working in links
        journal.log("you", "edited", n.id, f"{title}: {', '.join(changed)}", via="page")
    return ", ".join(changed)
