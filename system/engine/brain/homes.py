"""What is there already comes first: before something new gets a place of its own, look for its home.

"To do" and "My to-dos" are the same list. A film belongs on the watchlist, a thing to buy on the
grocery list, a line about repotting in the note about houseplants, under its own heading. Three ways lead there:

1. The owner says it: "add milk to my groceries" (`named`).
2. The AI that files is shown what is there (`shelf`) and may name one (`choice`, `allowed`).
3. Names and kinds decide (`list_for`, `collection_for`): without an AI, or when it named none.

A home only ever takes in the owner's own words, written the way the lines around them are written
(`add`), and one click makes them a note of their own after all (`take_out`, organize.set_apart).

Notes about the same thing are found by meaning, with the index that questions use, and get a `related`
link (`kin`). The text is never touched, private notes are left out, and a pair is linked once: a link
the owner removes does not come back.
"""
from __future__ import annotations

import math
import re
from operator import mul

from . import pictures, privacy
from .taxonomy import UNSORTED, stem
from .worklist import DONE_HEADING

# which kinds of thing may go into which kinds of note
TAKES = {
    "task": ("worklist", "collection"),             # never into a plain note: a task there would be lost
    "collection_item": ("collection", "worklist", "note", "idea", "interest", "plan"),
    "goal": ("interest", "collection"),             # "visit Lisbon" belongs with the places to go
    "note": ("note", "idea", "interest", "philosophy", "collection", "plan", "research"),
    "idea": ("idea", "collection"),
    "philosophy": ("philosophy",),
    "interest": ("interest", "collection"),
    "research": ("research", "idea"),
}
HOMES = {t for types in TAKES.values() for t in types}
OWN_NOTE = ("note", "idea", "philosophy", "interest", "research", "goal")   # these would be a note of their own otherwise
MOST_LINES, MOST_CHARS = 3, 300     # more than this is a note, not a line in one
NEAREST = 3                         # the home the AI on this computer names has to be among the closest few by meaning
SURE = 0.6                          # less sure than this, and a thing gets a note of its own
SHELF = {"claude": (90, 380), "local": (45, 150)}       # how many homes an AI is shown, and how much about each
NEWLY = "Newly added"
SHOPPING = re.compile(r"\b(shop|shopping|buy|purchases?|grocer(?:y|ies))\b", re.IGNORECASE)
BUYING = re.compile(r"^\s*(?:(?:i\s+)?(?:need|have|want) to\s+|must\s+|remember to\s+)?(?:buy|purchase|order|stock up on)\b", re.IGNORECASE)
ADD = re.compile(r"^\s*(?:please\s+)?(?:add|put|include)\s+", re.IGNORECASE)
LATER = re.compile(r"\blong[\s-]*term\b|\blater\b|\bsomeday\b|\bwish", re.IGNORECASE)
GENERAL = {"todo", "task", "reminder"}
IDLE = {"list", "lists", "my", "the", "a", "an", "of", "and", "for", "to", "in", "on", "note", "notes", "thing", "things", "some"}
LIST_LINE = re.compile(r"^(\s*)([-*•]|\d+[.)])\s+(\[[ xX>-]\]\s+)?(.*)$")
HEADING = re.compile(r"^(#{2,6})\s+(.*?)\s*$")
NAMED = re.compile(r"^\s*(?:please\s+)?(?:add|put|save|note)\s+(.+?)\s+(?:to|on|onto|in|into|under)\s+(?:(?:my|the)\s+)?([^,;:]{2,60}?)(\s+(?:list|note|page))?\s*[.!]*\s*$",
                   re.IGNORECASE)


# ---------------------------------------------------------------- names
def words(name: str) -> set[str]:
    """What a name says: "My to-dos" is {todo}, "Films & Shows ✨" is {film, show}."""
    low = re.sub(r"\bto[\s-]*dos?\b", "todo", str(name).lower())
    low = re.sub(r"\bwatch[\s-]+list\b", "watchlist", low)
    return {stem(w) for w in re.findall(r"[^\W_]+", low) if w not in IDLE}


def same(a: str, b: str) -> bool:
    return bool(words(a)) and words(a) == words(b)


def bare(text: str) -> str:
    """What was typed, without the bullet, the box or the "todo:" in front of it."""
    return re.sub(r"^\s*(?:[-*•]\s+)?(?:\[[ xX]\]\s*)?(?:(?:to[ -]?do|task|reminder|note|fyi|info)\s*:\s*)?", "", text.rstrip(), flags=re.IGNORECASE)


def _holds(vault, n) -> bool:
    ch = vault.charter(n)
    return ch is not None and not ch.raw and not ch.temporary and not n.archived and not ch.is_terminal(n.status)


def _all(vault, *types) -> list:
    return [n for n in vault.live() if n.type in types and _holds(vault, n) and not pictures.wordless(n)]


def _size(n) -> int:
    return sum(bool(LIST_LINE.match(l)) for l in n.body.split("\n"))


def default_list(vault, name: str):
    """The list for tasks that fit no other: called `name`, or the same thing in other words."""
    lists = _all(vault, "worklist")
    mine = [n for n in lists if n.title.strip().lower() == name.lower()] or [n for n in lists if same(n.title, name)]
    return max(mine, key=_size) if mine else None


def list_for(vault, text: str, category, name: str, tax):
    """The worklist a task belongs on, or None if there is none yet."""
    lists = _all(vault, "worklist")
    shops = [n for n in lists if SHOPPING.search(n.title)]
    if shops and BUYING.search(bare(text)):
        return max([n for n in shops if not LATER.search(n.title)] or shops, key=_size)
    if category and category != UNSORTED:           # a list about this subject: by its name, or by its category
        about = words(tax.name(category)) | {stem(category.split("/")[-1])}
        rest = [n for n in lists if n not in shops and not words(n.title) & GENERAL and not same(n.title, name)]
        fit = [n for n in rest if words(n.title) & about] or [n for n in rest if tax.resolve(n.fm.get("category")) == category]
        if fit:
            return max(fit, key=_size)
    return default_list(vault, name)


def collection_for(vault, key: str, spec: dict):
    """The list a film, book or tool belongs on, whatever the owner called it."""
    lists = _all(vault, "collection")
    exact = [n for n in lists if n.fm.get("kind") == key or same(n.title, spec["title"])]
    if exact:
        return max(exact, key=_size)
    about = {stem(w) for w in [key, *(spec.get("names") or [])]}
    fit = [n for n in lists if words(n.title) & about]
    return max(fit, key=lambda n: (len(words(n.title) & about) / len(words(n.title)), _size(n))) if fit else None


def named(vault, text: str):
    """"Add milk to my groceries": (what, the note), if exactly one note goes by that name."""
    m = NAMED.match(bare(text)) if "\n" not in text.strip() else None
    want = words(m.group(2)) if m else set()
    if not want:
        return None
    every = _all(vault, *HOMES)
    fit = [n for n in every if words(n.title) == want]
    if not fit and SHOPPING.search(m.group(2)) and not LATER.search(m.group(2)):       # the everyday one, not the long-term one
        fit = [n for n in every if n.type == "worklist" and SHOPPING.search(n.title) and not LATER.search(n.title)]
    fit = fit or [n for n in every if want <= words(n.title)]
    if m.group(3) and m.group(3).strip().lower() == "list" and len(fit) != 1:
        fit = [n for n in fit if n.type in ("worklist", "collection")] or \
            [n for n in every if n.type in ("worklist", "collection") and want & words(n.title)]
    return (m.group(1).strip(), fit[0]) if len(fit) == 1 else None


# ---------------------------------------------------------------- what an AI is shown, and what it may choose
def shelf(vault, texts: list[str], who: str) -> list[tuple]:
    """[(node, a line about it)]: where things can go. Claude is shown nothing private, not even a name."""
    most, length = SHELF[who]
    held = vault.registry.get("unchecked") or {}
    out = []
    for n in _all(vault, *HOMES):
        if who == "claude":
            if privacy.closed(vault, n) or n.id in held or privacy.SECRET.search(n.title):
                continue
            text = privacy.apart(vault, n, n.body)[0]
        else:
            text = n.body
        rows = text.split("\n")
        heads = [m.group(2) for m in map(HEADING.match, rows) if m]
        few = [" ".join(m.group(4).split()) for m in map(LIST_LINE.match, rows) if m and m.group(4).strip()]
        line = f"{n.type} | {' '.join(n.title.split())}"
        if heads:
            line += f" | sections: {'; '.join(heads[:12])}"
        if few:
            line += f" | holds: {'; '.join(x[:40] for x in few[::max(1, len(few) // 4)][:4])}"
        out.append((n, line[:length]))
    if len(out) > most:                             # the lists, and what shares words with the new things
        want = set().union(*(words(t) for t in texts))
        out.sort(key=lambda p: (p[0].type not in ("worklist", "collection"), -len(words(p[1]) & want)))
        out = out[:most]
    return out


def choice(shown: list[tuple], raw: dict) -> dict:
    """The AI answers with a number; what is kept is the note it stands for."""
    raw = dict(raw)
    i, under = raw.pop("home", None), raw.pop("under", None)
    if isinstance(i, int) and not isinstance(i, bool) and 1 <= i <= len(shown):
        raw["home"] = shown[i - 1][0].id
        raw["under"] = under if isinstance(under, str) and under.strip().lower() not in ("", "null", "none") else None
    return raw


def second_look(vault, texts: list[str], items: list[dict]) -> list[dict]:
    """The small AI on this computer names a home too freely. It counts only if the meaning of the words, measured
    apart from it, is close to that note as well; without that measure it does not count at all."""
    from . import ai, ask
    asked = [i for i, r in enumerate(items) if r.get("home")]
    if not asked:
        return items
    at = ask._load(vault.brain)["at"]
    where = [(p["node"], at[p["key"]]) for p in ask.passages(vault) if p["key"] in at and vault.by_id[p["node"]].type in HOMES]
    try:
        got = ai.embed(vault.brain, ["search_query: " + texts[i] for i in asked], 20) if where else []
    except ai.Away:
        got = []
    mid = [sum(c) / len(c) for c in zip(*(v for _, v in where))]
    where = [(nid, _unit([x - m for x, m in zip(v, mid)])) for nid, v in where]
    for k, i in enumerate(asked):
        best: dict[str, float] = {}
        if len(got) == len(asked):
            q = _unit([x - m for x, m in zip(got[k], mid)])
            for nid, v in where:
                best[nid] = max(best.get(nid, -1.0), sum(map(mul, q, v)))
        if items[i]["home"] not in sorted(best, key=best.get, reverse=True)[:NEAREST]:
            items[i] = {**items[i], "home": None, "under": None}
    return items


def allowed(vault, cls, labelled: bool):
    """The home the AI named, if this thing may go in there; else None."""
    n = vault.by_id.get(cls.home or "")
    if n is None or not _holds(vault, n) or cls.confidence < SURE:
        return None
    if n.type in TAKES["note"] and n.type != "collection" and not labelled:
        put = ADD.match(cls.text) if cls.kind == "task" else None
        if put:                                     # "add thyme to the soup" is not a task, it says what goes in there
            cls.kind, cls.text = "note", cls.text[put.end():]
        elif cls.kind == "habit" and not (cls.recurrence or cls.per_week or cls.cue):
            cls.kind = "note"                       # advice without a rhythm, in a note about just that: a tip
    if n.type not in TAKES.get(cls.kind, ()):
        return None
    text = cls.text.strip()
    if cls.kind in OWN_NOTE and (labelled or len(text) > MOST_CHARS or len(text.split("\n")) > MOST_LINES):
        return None                                 # "idea: ..." is the owner's word for a note of its own; a long text is one
    return n


# ---------------------------------------------------------------- putting it in, taking it out
def _plain(line: str) -> str:
    m = LIST_LINE.match(line)
    text = re.sub(r"\s(?:due|done):\d{4}-\d{2}-\d{2}|\s#[\w/-]+|\[\[[^\]|]*\||\]\]|\[\[", " ", m.group(4) if m else line)
    return " ".join(text.lower().split()).strip(" .!")


def has(n, text: str) -> bool:
    """It stands there already, and is not ticked off."""
    want = _plain(text)
    return bool(want) and any(_plain(l) == want and not re.match(r"\s*[-*•] \[[xX>-]\]", l) for l in n.body.split("\n"))


def _span(rows: list[str], under: str | None) -> tuple[int, int, str | None]:
    """The rows (from, to) the words go into, and the name of that section. Makes "Newly added" if it has to."""
    heads = [(i, m.group(2)) for i, m in enumerate(map(HEADING.match, rows)) if m and m.group(0).strip() != DONE_HEADING]
    ends = [i for i, l in enumerate(rows) if HEADING.match(l)]
    pick = None
    if under:
        pick = next((h for h in heads if h[1].lower() == under.strip().lower()), None) or next((h for h in heads if same(h[1], under)), None)
    if pick is None and heads:                      # it has sections and none was named: not simply into the last one
        pick = next((h for h in heads if h[1] == NEWLY), None)
        if pick is None:
            while rows and not rows[-1].strip():
                rows.pop()
            rows += ["", f"## {NEWLY}"]
            pick = (len(rows) - 1, NEWLY)
            ends.append(pick[0])
    start = pick[0] + 1 if pick else 0
    return start, next((i for i in ends if i >= start), len(rows)), pick[1] if pick else None


def add(n, text: str, under: str | None = None) -> tuple[str, str | None]:
    """Puts the words where they belong, in the form of the list there. Returns (the line, its section)."""
    rows = n.body.rstrip("\n").split("\n")
    first, *more = [l.strip() for l in text.strip().split("\n") if l.strip()]
    start, end, section = _span(rows, under)
    forms = {i: m for i, m in enumerate(map(LIST_LINE.match, rows)) if m}
    here = [i for i in forms if start <= i < end]
    outer = [i for i in here if len(forms[i].group(1).expandtabs(4)) == min(len(forms[k].group(1).expandtabs(4)) for k in here)]
    like = forms[outer[-1]] if outer else next((m for m in reversed(forms.values()) if not m.group(2)[0].isdigit()), None)
    pad, mark = (like.group(1) if outer else "", like.group(2)) if like else ("", "-")      # written like its neighbours
    if mark[0].isdigit():
        mark = f"{int(mark[:-1]) + 1}{mark[-1]}"
    line = f"{pad}{mark} {'[ ] ' if like and like.group(3) else ''}{first}"
    new = [line, *(f"{pad}  {l}" for l in more)]
    if here:                                        # after the last item, and what is indented under it
        spot = here[-1] + 1
        while spot < end and rows[spot].strip():
            spot += 1
    else:
        spot = end
        while spot > start and not rows[spot - 1].strip():
            spot -= 1
        if spot and rows[spot - 1].strip():
            new.insert(0, "")
    if spot < len(rows) and rows[spot].strip():
        new.append("")
    rows[spot:spot] = new
    n.set_body("\n".join(rows) + "\n")
    return line, section


def take_out(n, line: str) -> bool:
    """The other way round, as long as the line still stands there as it was put."""
    rows = n.body.rstrip("\n").split("\n")
    if rows.count(line) != 1:
        return False
    i = rows.index(line)
    pad = len(line) - len(line.lstrip())
    j = i + 1
    while j < len(rows) and rows[j].strip() and len(rows[j]) - len(rows[j].lstrip()) > pad and not LIST_LINE.match(rows[j]):
        j += 1
    del rows[i:j]
    if 0 < i < len(rows) and not rows[i - 1].strip() and not rows[i].strip():
        del rows[i]
    if f"## {NEWLY}" in rows:                       # the section made for it goes too, once nothing is in it
        k = rows.index(f"## {NEWLY}")
        if not any(l.strip() for l in rows[k + 1:]):
            rows = rows[:k]
    n.set_body("\n".join(rows).rstrip("\n") + "\n")
    return True


# ---------------------------------------------------------------- notes about the same thing
KIN_AT, KIN_MOST, KIN_FROM = 0.28, 3, 8     # how close, how many for one note, and how many notes it takes to judge
KIN_NEW = 60                        # in a big brain only the notes changed last are compared with the rest


def _unit(v: list[float]) -> list[float]:
    size = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / size for x in v]


def close(vault, found: list[dict], at: dict) -> list[tuple[float, str, str]]:
    """Pairs of open notes that are about the same thing, closest first. `found`, `at`: ask.passages, ask.index.

    What all notes have in common is taken off first; what is left is what each is about."""
    held = vault.registry.get("unchecked") or {}
    by: dict[str, list] = {}
    for p in found:
        n = vault.by_id.get(p["node"])
        if n is None or p["private"] or p["key"] not in at or n.id in held or not _holds(vault, n) or privacy.closed(vault, n) \
                or n.type not in HOMES | {"goal", "habit"} or n.type == "worklist" and words(n.title) & GENERAL:
            continue
        by.setdefault(n.id, []).append(at[p["key"]])
    if len(by) < KIN_FROM:
        return []
    mid = [sum(c) / len(c) for c in zip(*(v for vs in by.values() for v in vs))]
    where = {k: _unit([sum(c) / len(c) - m for c, m in zip(zip(*vs), mid)]) for k, vs in by.items()}
    ids = sorted(where, key=lambda k: str(vault.by_id[k].fm.get("updated") or ""), reverse=True)
    out = []
    for i, a in enumerate(ids[:KIN_NEW]):
        for b in ids[i + 1:]:
            if vault.by_id[a].type == vault.by_id[b].type == "habit":
                continue                            # two habits read alike because they are habits
            s = sum(map(mul, where[a], where[b]))
            if s >= KIN_AT:
                out.append((round(s, 3), *sorted((a, b))))
    return sorted(out, reverse=True)


def kin(vault, pairs: list[tuple], journal=None) -> list[str]:
    """Links notes about the same thing, each pair once ever. Returns what it did, in words."""
    before = set(vault.registry.get("kin") or [])
    linked = {frozenset((n.id, str(l.get("to")))) for n in vault.live() for l in n.links}
    count: dict[str, int] = {}
    for key in before:
        for nid in key.split(" "):
            count[nid] = count.get(nid, 0) + 1
    did = []
    for s, a, b in pairs:
        key = f"{a} {b}"
        x, y = vault.by_id.get(a), vault.by_id.get(b)
        if key in before or x is None or y is None or max(count.get(a, 0), count.get(b, 0)) >= KIN_MOST:
            continue
        if frozenset((a, b)) not in linked:
            new, old = sorted((x, y), key=lambda n: str(n.fm.get("created") or ""), reverse=True)     # the newer one points at the older one
            new.fm.setdefault("links", []).append({"rel": "related", "to": old.id})
            new.dirty = True
            vault.save(new)
            did.append(f"{new.title} – {old.title}")
            if journal:
                journal.log("organizer", "related", new.id, f"about the same thing as '{old.title}' ({s:.0%})", to=old.id)
        before.add(key)
        for nid in (a, b):
            count[nid] = count.get(nid, 0) + 1
    if before != set(vault.registry.get("kin") or []):
        vault.registry["kin"] = sorted(before)
        vault.save_registry()
    return did
