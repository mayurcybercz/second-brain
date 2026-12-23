"""Pictures on notes: what you paste, drop or share.

A picture is a file in `pictures/`. It never changes and is never deleted, so it needs no history:
git leaves it out (.gitignore), and only the locked backup takes it along. A note names its
pictures in its frontmatter, and the first one is the one on top:

    pictures: [2026-12-23-0f3a9c41d2e7.webp, 2026-12-24-77b1e0c5a9d3.webp]

A name is the day the picture came in and a fingerprint of what is in it, so the same picture
sent twice is kept once. The page makes a picture smaller before it sends it,
which also leaves out what a camera writes into it, such as the place. It sends a small one for
the wall along with it (`-s`). This file takes nothing that is not really a picture.

The pictures of a private note show without the PIN: only its words are locked. phone.py says which
notes hold their pictures back too (`holds`), and where to change that. No picture ever goes to an AI.
Taking one off a note leaves the file where it is: the brain deletes nothing.
"""
from __future__ import annotations

import base64
import hashlib
import re
import struct
from pathlib import PurePosixPath

from .util import iso, new_id, replace, slugify

FOLDER = "pictures"
NAME = re.compile(r"\d{4}-\d{2}-\d{2}-[0-9a-f]{12}(-s)?\.(webp|jpg|png)")
KINDS = {"webp": "image/webp", "jpg": "image/jpeg", "png": "image/png"}
MOST, MOST_SMALL, WIDEST = 6_000_000, 1_000_000, 10_000
MANY, AT_ONCE = 60, 12                          # on one note, and in one go
UNNAMED = "Picture, "                           # the title of a picture that came without words
_sizes: dict[str, tuple[int, int]] = {}         # {name: (width, height)}; a file never changes


# ---------------------------------------------------------------- what is a picture
def look(data: bytes) -> tuple[str, int, int]:
    """What kind it really is, and how wide and high. Raises ValueError for anything else."""
    kind, size = None, None
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
            kind, size = "png", struct.unpack(">II", data[16:24])
        elif data[:3] == b"\xff\xd8\xff":
            kind, size = "jpg", _jpeg(data)
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            kind, size = "webp", _webp(data)
    except (struct.error, IndexError):
        pass
    if not kind or not size or not all(0 < x <= WIDEST for x in size):
        raise ValueError("that is not a picture I can keep")
    return kind, size[0], size[1]


def _jpeg(data):
    i = 2
    while data[i] == 0xFF:
        mark, length = data[i + 1], struct.unpack(">H", data[i + 2:i + 4])[0]
        if 0xC0 <= mark <= 0xCF and mark not in (0xC4, 0xC8, 0xCC):
            high, wide = struct.unpack(">HH", data[i + 5:i + 9])
            return wide, high
        i += 2 + length
    return None


def _webp(data):
    part = data[12:16]
    if part == b"VP8X":
        return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
    if part == b"VP8L" and data[20] == 0x2F:
        bits = int.from_bytes(data[21:25], "little")
        return 1 + (bits & 0x3FFF), 1 + (bits >> 14 & 0x3FFF)
    if part == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        wide, high = struct.unpack("<HH", data[26:30])
        return wide & 0x3FFF, high & 0x3FFF
    return None


# ---------------------------------------------------------------- the files
def small(name: str) -> str:
    stem, _, kind = name.rpartition(".")
    return f"{stem}-s.{kind}"


def file(brain, name: str):
    """Where a picture is, or None. Only names this file makes itself: nothing else can be asked for."""
    p = brain.path(FOLDER, name) if NAME.fullmatch(str(name)) else None
    if p is not None and not p.is_file() and "-s." in name:
        p = brain.path(FOLDER, name.replace("-s.", "."))        # there is no small one: then the picture itself
    return p if p is not None and p.is_file() else None


def _bytes(text, most: int) -> bytes:
    if not isinstance(text, str) or len(text) > most * 4 // 3 + 4:
        raise ValueError("that picture is too big")
    try:
        return base64.b64decode(text, validate=True)
    except ValueError:
        raise ValueError("that picture did not arrive whole") from None


def take(brain, sent) -> list[str]:
    """Keep the pictures the page sent, [{full, small}]: `small` is for the wall. Returns their names."""
    if not isinstance(sent, list) or not 0 < len(sent) <= AT_ONCE or not all(isinstance(x, dict) for x in sent):
        raise ValueError(f"up to {AT_ONCE} pictures at a time")
    ready = [_read(x) for x in sent]            # all of them are looked at before one is kept
    return list(dict.fromkeys(_write(brain, *x) for x in ready))


def _read(ev: dict) -> tuple:
    full, less = _bytes(ev.get("full"), MOST), _bytes(ev["small"], MOST_SMALL) if ev.get("small") else None
    kind, wide, high = look(full)
    if less is not None and look(less)[0] != kind:
        less = None
    return full, less, kind, wide, high


def _write(brain, full, less, kind, wide, high) -> str:
    mark = hashlib.sha256(full).hexdigest()[:12]
    folder = brain.path(FOLDER)
    folder.mkdir(exist_ok=True)
    known = next((p.name for p in sorted(folder.glob(f"*-{mark}.{kind}"))), None)
    name = known or f"{brain.clock.today().isoformat()}-{mark}.{kind}"
    for to, data in ((small(name), less), (name, full)):        # the picture last: once it is there, all of it is
        p = folder / to
        if data is not None and not p.exists():
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(data)
            replace(tmp, p)
    _sizes[name] = (wide, high)
    return name


# ---------------------------------------------------------------- on a note
def named(n) -> list[str]:
    got = n.fm.get("pictures")
    return [str(x) for x in got if NAME.fullmatch(str(x))] if isinstance(got, list) else []


def of(brain, n) -> list[list]:
    """[[name, width, height], …] of a note's pictures that are there."""
    out = []
    for name in named(n):
        if name not in _sizes:
            p = file(brain, name)
            try:
                _sizes[name] = look(p.read_bytes())[1:] if p else None
            except (ValueError, OSError):
                _sizes[name] = None
            if _sizes[name] is None:            # it may come back, so ask again the next time
                _sizes.pop(name)
                continue
        out.append([name, *_sizes[name]])
    return out


def _note(vault, nid):
    n = vault.by_id.get(str(nid or ""))
    ch = vault.charter(n) if n is not None else None
    if n is None or ch is None or ch.raw or n.archived:
        raise ValueError("this note is not there any more")
    return n


def _set(vault, journal, n, names, said):
    if names:
        n.set("pictures", names)
    elif n.fm.pop("pictures", None) is not None:
        n.dirty = True
    n.set("updated", iso(vault.brain.clock.now()))
    vault.save(n)
    if journal:
        journal.log("you", "picture", n.id, f"{n.title}: {said}", via="page")


def put(vault, journal, nid, new: list[str]) -> str:
    """Add pictures at the end; the first one a note gets is on top."""
    n = _note(vault, nid)
    names = named(n)
    if len(names) + len(new) > MANY:
        raise ValueError(f"a note can hold {MANY} pictures, and this one is full")
    _set(vault, journal, n, list(dict.fromkeys([*names, *new])), f"{len(new)} picture(s) added")
    return n.id


def wordless(n) -> bool:
    """A card that is only a picture: there is nothing in it to file, compare or search."""
    return n.title.startswith(UNNAMED) and bool(named(n)) and not re.sub(r"^#.*", "", n.body.strip()).strip()


def alone(vault, journal, names: list[str], category=None) -> str:
    """Pictures without a note are a card of their own."""
    from .model import Node
    brain, ch = vault.brain, vault.brain.by_type["note"]
    now = brain.clock.now()
    nid, title = new_id(now, vault.all_ids()), f"{UNNAMED}{now.day} {now:%B %Y}"
    fm = {"id": nid, "type": "note", "title": title, "status": ch.initial_status, "created": iso(now), "updated": iso(now), "author": "human", "tags": [], "pictures": names}
    if category:
        fm["category"] = category
    vault.save(Node(path=PurePosixPath(vault.unique_path(ch.folder, slugify(title))), fm=fm, body=f"\n# {title}\n"))
    if journal:
        journal.log("you", "picture", nid, f"{title}: a card of its own", via="page")
    return nid


def change(vault, journal, ev: dict) -> dict:
    """What the page asks: pictures for a note (or on their own), another one on top, or one taken off.
    With words but no note they wait in the inbox like anything added: {capture}, still to be filed."""
    do = ev.get("do")
    if do == "add":
        n = _note(vault, ev["node"]) if ev.get("node") else None        # first: no file is left behind for a note that is not there
        names, text = take(vault.brain, ev.get("pics")), str(ev.get("text") or "").replace("\r\n", "\n").replace("\0", "").strip()
        if n is not None:
            return {"node": put(vault, journal, n.id, names), "names": names}
        if text:
            from .edits import capture
            return {"capture": capture(vault, journal, text, file_it=False, pictures=names)[0], "names": names}
        a = vault.by_id.get(str(ev.get("area") or ""))
        return {"node": alone(vault, journal, names, a.fm.get("category") if a is not None and a.type == "area" else None), "names": names}
    n, name = _note(vault, ev.get("node")), str(ev.get("name") or "")
    names, at = named(n), ev.get("at")
    if do == "back" and NAME.fullmatch(name) and file(vault.brain, name) and name not in names:       # taken off a moment ago
        at = at if isinstance(at, int) and 0 <= at <= len(names) else len(names)
        _set(vault, journal, n, [*names[:at], name, *names[at:]], "a picture put back")
    elif do == "top" and name in names:
        _set(vault, journal, n, [name, *(x for x in names if x != name)], "another picture on top")
    elif do == "off" and name in names:
        _set(vault, journal, n, [x for x in names if x != name], "a picture taken off")
        return {"node": n.id, "at": names.index(name)}
    else:
        raise ValueError("that picture is not on this note" if do in ("back", "top", "off") else "not something this page can do with a picture")
    return {"node": n.id}


def where(vault) -> dict[str, list]:
    """{name: the notes it is on}, for the small ones too. What may be shown to whom is phone.py's to say.
    A raw capture does not count: the note made from it says whether they are private."""
    out: dict[str, list] = {}
    for n in vault.nodes:
        ch = vault.charter(n)
        for name in named(n) if n.id and ch is not None and not ch.raw else []:
            for x in (name, small(name)):
                out.setdefault(x, []).append(n)
    return out
