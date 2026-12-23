"""The visual page: derived/brain.html, the whole brain as something you look at.

One self-contained file (HTML, CSS, JavaScript, drawings and data), rebuilt with
the rest of derived/ on every add, today and cycle. Nothing goes online and there is no
dependency; `brain ui` opens it.

Four tabs: Daily life (what is used and changes often), Brain (what is kept, one
illustrated place per life area), Mind map, and Sync. Two things decide
where a note shows up:

    board   daily | brain          the note's own `board:`, else its charter's
    area    through its category   areas/ nodes own categories (`category`, `covers`)

Opened through its helper (helper.py), the page can also save clicks; the file itself is a
read-only copy. Note text is data. It is embedded as JSON that cannot close its script tag, the
page builds every element with textContent, and a content security policy allows
only the page's own script, talking to nothing but its own helper.

`sensitive: true` blurs a note's text. Without a PIN a click shows it; with one (phone.py)
the text is not in this page at all until the PIN is given. The files stay readable.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from pathlib import Path

from . import ai, backup, days, phone, pictures, scenes
from .habits import chosen, focus, history, ribbon, streak
from .privacy import truthy
from .proposals import pending_proposals
from .util import ME, iso
from .worklist import parse_items

PAGE = "derived/brain.html"
SCRIPTS = ("stage.js", "island.js", "web.js", "pin.js", "pictures.js", "wall.js", "grove.js", "review.js", "page.js")      # joined into one, in this order
PARTS = Path(__file__).with_name("page")

# the page as an app on the owner's phone (phone.py, page/phone.js)
PHONE_SCRIPTS = ("waiting.js", "stage.js", "island.js", "web.js", "lockbox.js", "pin.js", "pictures.js", "wall.js", "grove.js", "review.js", "phone.js", "page.js")
PHONE_CSP = "; manifest-src 'self'; worker-src 'self'"
PHONE_HEAD = """<link rel="manifest" href="/manifest.json"><link rel="icon" href="/icon-192.png"><meta name="theme-color" content="#6db8ea">"""
MANIFEST = {
    "id": "/", "name": "Second brain", "short_name": "Second brain", "start_url": "/", "scope": "/", "display": "standalone",
    "background_color": "#8ccbe8", "theme_color": "#6db8ea",
    "icons": [{"src": f"/icon-{n}.png", "sizes": f"{n}x{n}", "type": "image/png", "purpose": p} for n in (192, 512) for p in ("any", "maskable")],
    "share_target": {"action": "/share", "method": "POST", "enctype": "multipart/form-data", "params": {"title": "title", "text": "text", "url": "url", "files": [{"name": "pics", "accept": ["image/*"]}]}},
}

# kind: (type, plural heading). Order is the order on the page: direction first.
KINDS = [("goal", "Goals"), ("plan", "Plans"), ("habit", "Habits"), ("philosophy", "Principles"), ("idea", "Ideas"),
         ("interest", "Interests"), ("research", "Research"), ("note", "Notes"), ("collection", "Lists"),
         ("worklist", "Lists"), ("schedule", "Schedule"), ("source", "Sources")]
SINGULAR = {"philosophy": "principle", "collection": "list", "worklist": "list", "day": "day page"}

# the picture of an area comes from its main category; anything else gets the open field
SCENE_OF = {"health": "hills", "mind": "lake", "money": "money", "work": "desk", "home": "house", "travel": "peaks",
            "entertainment": "cinema"}
SHELVES = [("todos", "To-dos", "board"), ("shopping", "Shopping", "stall"), ("routines", "Routines", "shelf"),
           ("watch", "Watch next", "sofa"), ("scratch", "Scratch", "notebook")]
CARRIED_RX = re.compile(r"\s*↻\d+\s*$")
SHOPPING_RX = re.compile(r"\b(shop|shopping|buy|purchases?|grocer(?:y|ies))\b", re.IGNORECASE)
MAX_CALLS = 40          # judgment calls listed on the page; derived/review.md has them all
OUT_OF_SIGHT = ("area", "capture", "day")   # reachable and linkable, but not items on a board


def board_of(vault, n) -> str:
    own = str(n.fm.get("board") or "")
    return own if own in ("daily", "brain") else vault.charter(n).board


def shelf_of(tax, n) -> str:
    """Where a daily item sits: its own `shelf:`, else judged from what it is."""
    own = str(n.fm.get("shelf") or "")
    if own in {s[0] for s in SHELVES}:
        return own
    if n.type == "worklist":
        return "shopping" if SHOPPING_RX.search(n.title) else "todos"
    if n.type == "collection":
        return "watch" if tax.top(tax.resolve(n.fm.get("category")) or "unsorted") == "entertainment" else "shopping"
    return "routines" if n.type in ("schedule", "habit") else "scratch"


def clean_body(n) -> str:
    """The text as written, without the engine's comments and the title repeated on top."""
    body = re.sub(r"<!--.*?-->", "", n.body, flags=re.DOTALL).strip("\n")
    first, _, rest = body.partition("\n")
    if first.startswith("# ") and first[2:].strip() == n.title.strip():
        body = rest.strip("\n")
    return body.rstrip()


class Page:
    def __init__(self, d):
        self.d = d                       # derive.Deriver: today's data, the graph, the taxonomy
        self.vault, self.brain, self.tax = d.vault, d.brain, d.tax
        self.areas = [a for a in d.nodes_in("areas")]
        self.area_ids = {a.id for a in self.areas}
        # what each area says it covers counts at once, before the organizer has linked the categories
        self.covered = {}
        for a in self.areas:
            for cid in [a.fm.get("category"), *(a.fm.get("covers") or [])]:
                if self.tax.resolve(cid):
                    self.covered.setdefault(self.tax.resolve(cid), a.id)

    def area_of(self, n) -> str | None:
        cid = self.tax.resolve(n.fm.get("category"))
        while cid:
            aid = self.covered.get(cid) or (self.tax.categories.get(cid) or {}).get("area")
            if aid in self.area_ids:
                return aid
            cid = self.tax.parent(cid)
        for l in n.links:                # an explicit link to an area still places it
            if l.get("rel") in ("serves", "part_of") and str(l.get("to")) in self.area_ids:
                return str(l["to"])
        return None

    # ------------------------------------------------------------ data
    def node(self, n) -> dict:
        ch = self.vault.charter(n)
        items = [i for i in parse_items(n.body) if i.state != "dropped"]
        # every day page links to its habits: under “What links here” that would only be a list of dates
        back = {(e.src, e.rel) for e in self.d.graph.inc.get(n.id, []) if e.src in self.shown and not self.vault.temporary(self.vault.by_id[e.src])}
        out = [(e.dst, e.rel) for e in self.d.graph.out.get(n.id, []) if e.dst in self.shown and e.rel != "derived_from"]
        rec = {
            "id": n.id, "title": n.title, "type": n.type, "kind": SINGULAR.get(n.type, n.type), "status": n.status,
            "board": board_of(self.vault, n), "shelf": shelf_of(self.tax, n), "area": self.area_of(n),
            "sens": truthy(n.fm.get("sensitive")), "body": clean_body(n),
            "tags": [str(t) for t in n.fm.get("tags") or []],
            "updated": str(n.fm.get("updated") or n.fm.get("created") or "")[:10], "path": str(n.path),
            "done": sum(i.state == "done" for i in items), "total": len(items),
            "fin": ch.is_terminal(n.status), "arch": n.archived,
            "pics": pictures.of(self.brain, n), "bare": pictures.wordless(n), "held": phone.holds(self.vault, n, far=False),
            "raw": ch.raw, "src": str(n.fm.get("source") or ""),
            "out": [[i, r] for i, r in dict.fromkeys(out)],
            "back": [[i, self.brain.relations.get(r, {}).get("inverse", r)] for i, r in sorted(back) if r != "derived_from"],
        }
        names = {}
        for w in n.wikilinks():
            t, _ = self.vault.resolve(w.target)
            if t and t.id in self.shown:
                names[w.target] = t.id
        if names:
            rec["names"] = names
        return {k: v for k, v in rec.items() if v not in (None, "", [], False) or k in ("area",)}

    def habits(self) -> list[dict]:
        d, today = self.d, self.d.today
        if not d.days_on:
            return []
        marks = {m.node.id: m for m in days.habit_marks(self.vault, d.page) if m.node} if d.page else {}
        due_now = {t.node.id: t for t in days.tracked_for(self.vault, today)}
        hard = {s.node.id for s in focus(d.habits, self.brain)}
        out = []
        for s in d.habits:
            by_day = {r.day: r.state for r in s.records}
            dots = []
            for back in range(35, -1, -1):      # five finished weeks and today
                day = today.fromordinal(today.toordinal() - back)
                dots.append(by_day.get(day, "none"))
            m, t = marks.get(s.node.id), due_now.get(s.node.id)
            out.append({"id": s.node.id, "title": s.node.title, "dots": dots,
                        "at": f"{t.at:%H:%M}" if t and t.at else "", "due": bool(t), "week": s.per_week or 0, "state": (m.state if m else "open") if t else "",
                        "sum": f"{s.this_week} of {s.per_week} this week" if s.per_week else s.last(),
                        "star": chosen(s), "run": [streak(s, today, False), streak(s, today, True)],       # with today open, and ticked
                        "focus": s.node.id in hard, "past": ribbon(s, today), "more": [history(s, today, False), history(s, today, True)], "tip": s.suggestion.replace("`", "") if s.node.id in hard else ""})
        return sorted(out, key=lambda h: (not h["star"], not h["focus"], not h["due"], h["at"] or "99"))

    def today(self) -> dict:
        d = self.d
        tasks = [{"text": CARRIED_RX.sub("", t), "raw": t, "id": d.page.id, "tick": True} for t in (days.open_tasks(d.page) if d.page else [])]
        for due, text, n in d.due_items(0):
            tasks.append({"text": re.sub(r"\s*\b(?:due|done):\d{4}-\d{2}-\d{2}|\s*📅\s*\d{4}-\d{2}-\d{2}", "", text), "id": n.id,
                          "raw": text, "tick": n.type == "worklist", "late": (d.today - due).days})
        return {"tasks": tasks, "habits": self.habits(), "page": d.page.id if d.page else None,
                "schedule": [{"at": f"{dt:%H:%M}" if timed else "", "title": s.title, "id": s.id} for dt, s, timed in d.upcoming(0)]}

    def waiting(self) -> dict:
        props, later = [], []
        for p in pending_proposals(self.brain, self.vault):
            if not p.get("_needs_human"):
                continue
            if p["_later"]:
                later.append({"id": str(p["proposal"]), "why": str(p.get("rationale") or ""), "until": p["_later"]})
                continue
            ops, all_ops = [], p.get("ops") or []
            tidied = {str(o.get("node")) for o in all_ops if o.get("op") == "replace_body"}
            names = {str(o.get("node")): str(o.get("value")) for o in all_ops
                     if o.get("op") == "set_field" and o.get("field") == "title"}
            for op in all_ops:
                if op.get("op") == "set_field" and op.get("field") == "title" and str(op.get("node")) in tidied:
                    continue              # shown with the tidy of the same note
                rec = {"do": op.get("op"), "node": str(op.get("node") or "")}
                if op.get("op") == "replace_body":
                    n = self.vault.by_id.get(rec["node"])
                    rec["before"] = clean_body(n)
                    rec["after"] = re.sub(r"\A\s*# .*\n+", "", str(op["text"])).strip("\n")
                    if rec["node"] in names:
                        rec["title"] = names[rec["node"]]
                else:
                    rec["say"] = self.say(op)
                ops.append(rec)
            props.append({"id": str(p["proposal"]), "why": str(p.get("rationale") or ""), "by": str(p.get("actor") or "an agent"),
                          "ops": ops})
        calls = []
        for f in self.d.judgment_calls():
            n = self.vault.by_id.get(f.node_id) if f.node_id else None
            calls.append({"id": n.id if n else None, "title": n.title if n else f.path, "say": f.message})
        return {"props": props, "later": later, "calls": calls[:MAX_CALLS], "more": max(0, len(calls) - MAX_CALLS)}

    def say(self, op) -> str:
        """One operation in plain words."""
        def name(x):
            n = self.vault.by_id.get(str(x))
            return f"“{n.title}”" if n else str(x or "")
        kind = op.get("op")
        if kind == "set_field":
            return f"Set {op.get('field')} to {op.get('value')} on {name(op.get('node'))}"
        if kind in ("add_link", "remove_link"):
            verb = "Link" if kind == "add_link" else "Remove the link from"
            return f"{verb} {name(op.get('node'))} to {name(op.get('to'))} ({str(op.get('rel')).replace('_', ' ')})"
        if kind == "append_section":
            return f"Add a section “{op.get('heading')}” to {name(op.get('node'))}: {str(op.get('text', '')).strip().lstrip('- ')}"
        if kind == "create_node":
            return f"Create {op.get('type')} “{op.get('title')}”"
        if kind == "create_compartment":
            return f"Create a new folder “{op.get('name')}”"
        if kind == "update_item":
            return f"Mark “{op.get('item')}” {op.get('state')} in {name(op.get('node'))}"
        if kind == "supersede":
            return f"Replace {name(op.get('node'))} with {name(op.get('by'))}"
        if kind == "add_tag":
            return f"Tag {name(op.get('node'))} “{op.get('tag')}”"
        return f"{str(kind).replace('_', ' ').capitalize()} {name(op.get('node'))}"

    def model(self) -> dict:
        live = self.vault.live()
        keep = [n for n in live if n.type != "capture"]      # raw captures stay in their files
        self.shown = {n.id for n in keep}
        known = {t for t, _ in KINDS} | set(OUT_OF_SIGHT)
        extra = [(c.node_type, c.name.replace("-", " ").capitalize()) for c in self.brain.charters.values()
                 if c.node_type not in known]
        order = {a.id: i for i, a in enumerate(self.areas)}
        seeds = list(SCENE_OF)

        def rank(a):
            cid = self.tax.resolve(a.fm.get("category")) or ""
            return (seeds.index(cid) if cid in seeds else len(seeds), order[a.id])
        from . import live, review              # they need the helper, which needs this file
        return {
            "today": self.d.today.isoformat(), "made": iso(self.d.now), "root": str(self.brain.root), "cmd": ME,
            "areas": [{"id": a.id, "title": a.title, "scene": SCENE_OF.get(self.tax.resolve(a.fm.get("category")) or "", "field")}
                      for a in sorted(self.areas, key=rank)],
            "kinds": [list(k) for k in KINDS + extra], "hidden": list(OUT_OF_SIGHT), "shelves": [list(s) for s in SHELVES],
            "nodes": [self.node(n) for n in keep], "day": self.today(), "week": review.model(self.vault, self.d.now, self.d.habits), "waiting": self.waiting(),
            "backup": backup.status(self.brain), "live": live.status(self.brain), "ai": ai.enabled(self.brain),
        }


def embed(data) -> str:
    """JSON that is safe inside a <script> element whatever the notes contain."""
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            .replace("<", "\\u003c").replace(">", "\\u003e").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def render(data: dict | None, phone=False) -> str:
    part = lambda name: (PARTS / name).read_text(encoding="utf-8").replace("\r\n", "\n")
    script = "\n".join(part(name) for name in (PHONE_SCRIPTS if phone else SCRIPTS))
    three = part("three.min.js")
    digest = lambda text: "sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode()
    fill = {"CSS": scenes.css() + part("page.css"), "SCENES": scenes.symbols(), "DATA": embed(data), "SCRIPT": script, "THREE": three,
            "SCRIPT_HASH": digest(script), "THREE_HASH": digest(three), "PHONE_CSP": PHONE_CSP if phone else "", "PHONE_HEAD": PHONE_HEAD if phone else ""}
    # one pass over the template, so nothing inside a note can ever be taken for a slot
    return re.sub(r"\{\{(\w+)\}\}", lambda m: fill[m.group(1)], part("page.html"))


def phone_part(name: str, code: str) -> tuple[bytes, str]:
    """What anyone on the private link may load: the page without any notes, and what makes it an app."""
    if name == "":
        return render(None, phone=True).replace("<html ", f'<html data-phone data-code="{code}" ', 1).encode("utf-8"), "text/html"
    if name == "sw.js":
        return "\n".join([f'const CODE = "{code}";', *((PARTS / p).read_text(encoding="utf-8") for p in ("waiting.js", "sw.js"))]).encode("utf-8"), "text/javascript"
    if name == "manifest.json":
        return json.dumps(MANIFEST).encode("utf-8"), "application/manifest+json"
    return (PARTS / name).read_bytes(), "image/png"


def build(deriver) -> str:
    from . import phone
    data = Page(deriver).model()
    if phone.state(deriver.brain).get("pin"):         # then the text of private notes is not in this file
        data = phone.cover(data, deriver.vault)
    return render(data)
