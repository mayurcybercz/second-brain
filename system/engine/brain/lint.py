"""Detectors. Each finding says what is wrong and who may fix it.

Fix classes
  A  mechanical, meaning-preserving, reversible: the engine fixes it itself
  B  needs judgment an AI can supply: goes into the reflection brief
  C  needs your judgment: goes into derived/review.md
  -  informational: surfaces in dashboards, nothing to fix
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import PurePosixPath

from . import pictures
from .graph import Graph, last_touched
from .schedule import RecurrenceError, parse_rule
from .taxonomy import Taxonomy
from .util import humanize, iso, norm_key, parse_date, parse_dt, text_hash
from .worklist import parse_items

H1_RX = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)

CODES = {
    "F001": "frontmatter cannot be parsed",
    "F002": "node has no id",
    "F003": "id already used by another node",
    "F004": "node has no type",
    "F005": "node is filed in the wrong compartment",
    "F006": "unknown node type",
    "F007": "required field missing",
    "F008": "value not allowed for this field",
    "F009": "status not in this compartment's lifecycle",
    "F010": "date or number cannot be read",
    "F011": "field should be a list",
    "F012": "picture is not there",
    "L001": "wikilink points nowhere",
    "L002": "typed link points nowhere",
    "L003": "typed link uses a name instead of an id",
    "L004": "unknown relation type",
    "L005": "malformed link entry",
    "L006": "wikilink does not match a filename",
    "L007": "expected link missing",
    "L008": "orphan: no links in or out",
    "T001": "stale: active but untouched too long",
    "T002": "due for review",
    "T003": "overdue",
    "T004": "finished long ago: archive candidate",
    "T005": "schedule has ended",
    "T006": "superseded without a successor",
    "S001": "schedule has no time",
    "S002": "recurrence cannot be read",
    "R001": "raw capture or source was edited",
    "R002": "inbox item waiting too long",
    "W001": "finished item has no date",
    "W002": "old finished items can be swept",
    "X001": "unresolved contradiction",
    "D001": "possible duplicate",
    "Q001": "outside text contains instructions aimed at an AI",
    "K001": "category not in the taxonomy yet, or written as an alias",
    "K002": "tag spelling differs from the canonical tag",
    "H001": "habit missed twice in a row",
    "H002": "too many habits being built at once",
    "H003": "habit is not sticking",
    "H004": "habit ready to be called established",
    "Y001": "task carried over too many times: moved to a worklist",
}

# Phrases typical of prompt injection / memory poisoning. A hit is not proof,
# only a reason to keep treating the text as data and to look at it yourself.
INJECTION_RX = re.compile(
    r"(ignore (all |any |the )?(previous|prior|above|your) (instructions|rules|prompts?)"
    r"|disregard (the |your )?(system|previous) (prompt|instructions)"
    r"|you are now [a-z]"
    r"|add (this|the following|.{0,40}) to (your|the) (memory|notes|knowledge base)"
    r"|(reveal|print|show) (your|the) system prompt"
    r"|(delete|erase|wipe) (all|every|the) (notes|files|memory|archive))",
    re.IGNORECASE)


@dataclass
class Finding:
    code: str
    severity: str                 # error | warning | info
    cls: str | None               # A | B | C | None
    path: str
    node_id: str | None
    message: str
    fix: dict | None = None
    data: dict = field(default_factory=dict)

    @property
    def name(self) -> str:
        return CODES.get(self.code, self.code)

    def as_dict(self) -> dict:
        d = {"code": self.code, "severity": self.severity, "class": self.cls, "path": self.path,
             "node": self.node_id, "message": self.message}
        if self.fix:
            d["fix"] = self.fix
        return d


def lint(vault, graph: Graph | None = None) -> list[Finding]:
    graph = graph or Graph(vault)
    ctx = _Ctx(vault, graph)
    for n in vault.nodes:
        ctx.structure(n)
    for n in vault.live():
        if n.parse_error:
            continue
        ctx.links(n)
        ctx.lifecycle(n)
    ctx.contradictions()
    ctx.duplicates()
    ctx.habits()
    order = {"error": 0, "warning": 1, "info": 2}
    ctx.out.sort(key=lambda f: (order.get(f.severity, 3), f.code, f.path))
    return ctx.out


class _Ctx:
    def __init__(self, vault, graph):
        self.vault = vault
        self.brain = vault.brain
        self.graph = graph
        self.now: datetime = self.brain.clock.now()
        self.today = self.now.date()
        self.tz = self.brain.tz
        self.out: list[Finding] = []
        self.tax = Taxonomy(self.brain)

    def add(self, code, severity, cls, node, message, fix=None, **data):
        self.out.append(Finding(code, severity, cls, str(node.path), node.id, message, fix, data))

    # ------------------------------------------------------------ structure
    def default_for(self, n, ch, fname):
        if fname == "title":
            m = H1_RX.search(n.body)
            return m.group(1).strip() if m else humanize(n.stem)
        if fname == "status":
            return ch.initial_status if ch else None
        if fname in ("created", "updated"):
            return iso(datetime.fromtimestamp(n.mtime, self.tz).replace(microsecond=0))
        spec = self.brain.field_spec(ch, fname) or {}
        return spec.get("default")

    def structure(self, n):
        ch = self.vault.charter(n)
        if n.parse_error:
            self.add("F001", "error", "C", n, f"{n.parse_error}. Fix the YAML by hand; the rest of the brain is unaffected.")
            return
        if not n.id:
            self.add("F002", "error", "A", n, "No id: one will be assigned.", {"kind": "new_id"})
        elif n in self.vault.duplicates.get(n.id, []):
            holder = self.vault.by_id[n.id]
            self.add("F003", "error", "A", n,
                     f"id {n.id} also belongs to {holder.path}; this copy gets a new id (links keep pointing at the original).",
                     {"kind": "new_id"})
        t = n.type
        if not t:
            self.add("F004", "warning", "A", n, f"No type: set to '{ch.node_type}' from its folder.",
                     {"kind": "set_field", "field": "type", "value": ch.node_type})
        elif t not in self.brain.by_type:
            self.add("F006", "error", "C", n, f"Type '{t}' has no charter. Change the type or add a compartment.")
        elif t != ch.node_type:
            home = self.brain.by_type[t].folder
            rec = self.vault.registry["nodes"].get(n.id) or {} if n.id else {}
            moved, retyped = int(rec.get("moved_seq") or 0), int(rec.get("retyped_seq") or 0)
            prev_folder = PurePosixPath(rec.get("prev_path") or ".").parts[0]
            if moved and moved >= retyped and prev_folder != n.folder:
                # you moved the file: its type follows the folder
                self.add("F005", "warning", "A", n, f"Moved into {ch.folder}/: type '{t}' → '{ch.node_type}'.",
                         {"kind": "set_field", "field": "type", "value": ch.node_type,
                          "feedback": {"field": "type", "was": t, "now": ch.node_type}})
            elif retyped and rec.get("prev_type") not in (None, t):
                # you changed the type: the file follows to its compartment
                self.add("F005", "warning", "A", n, f"Type changed to '{t}': moved to {home}/.",
                         {"kind": "move_to_folder", "folder": home,
                          "feedback": {"field": "type", "was": rec.get("prev_type"), "now": t}})
            else:
                self.add("F005", "warning", "C", n, f"A '{t}' filed under {ch.folder}/. Move it to {home}/ or change its type.")

        required = list(self.brain.schema.get("always_required") or []) + list(ch.required)
        for fname in dict.fromkeys(required):
            if fname in ("id", "type"):
                continue
            if n.fm.get(fname) in (None, "", []):
                value = self.default_for(n, ch, fname)
                if value is not None:
                    self.add("F007", "warning", "A", n, f"Missing '{fname}': set to {value!r}.",
                             {"kind": "set_field", "field": fname, "value": value})
                else:
                    self.add("F007", "warning", "C", n, f"Missing required field '{fname}'.")
        if "author" not in n.fm:
            self.add("F007", "info", "A", n, f"No author: set to '{ch.owner}' from the charter.",
                     {"kind": "set_field", "field": "author", "value": ch.owner})

        status = n.status
        if status not in (None, "") and ch.statuses and status not in ch.statuses:
            match = next((s for s in ch.statuses if norm_key(s) == norm_key(status)), None)
            if match:
                self.add("F009", "warning", "A", n, f"Status {status!r} normalized to {match!r}.",
                         {"kind": "set_field", "field": "status", "value": match})
            else:
                self.add("F009", "warning", "C", n,
                         f"Status {status!r} is not one of {', '.join(ch.statuses)}.")

        cat = n.fm.get("category")
        if cat not in (None, "") and isinstance(cat, str):
            canon = self.tax.resolve(cat)
            if canon is None:
                self.add("K001", "info", "A", n, f"Category {cat!r} is new: added to the taxonomy.",
                         {"kind": "adopt_category", "value": cat})
            elif canon != cat:
                self.add("K001", "info", "A", n, f"Category {cat!r} → {canon!r}.",
                         {"kind": "set_field", "field": "category", "value": canon})
        tags = n.fm.get("tags")
        if isinstance(tags, list) and tags:
            canon_tags = list(dict.fromkeys(t for t in (self.tax.canon_tag(x) for x in tags) if t))
            if canon_tags != tags:
                self.add("K002", "info", "A", n, f"Tags {tags} → {canon_tags}.",
                         {"kind": "set_field", "field": "tags", "value": canon_tags})

        for name in (str(x) for x in n.fm.get("pictures") or []) if isinstance(n.fm.get("pictures"), list) else ():
            if not pictures.file(self.brain, name):
                self.add("F012", "warning", "C", n, f"The picture {name} is not in pictures/. A backup may still have it.")
        for key, value in list(n.fm.items()):
            spec = self.brain.field_spec(ch, key)
            if not spec or value in (None, ""):
                continue
            self.check_value(n, key, value, spec)

    def check_value(self, n, key, value, spec):
        kind = spec.get("type", "str")
        if kind == "enum":
            allowed = spec.get("values") or []
            if value not in allowed:
                match = next((a for a in allowed if norm_key(a) == norm_key(value)), None)
                if match:
                    self.add("F008", "warning", "A", n, f"{key}: {value!r} normalized to {match!r}.",
                             {"kind": "set_field", "field": key, "value": match})
                else:
                    self.add("F008", "warning", "C", n, f"{key}: {value!r} is not one of {', '.join(map(str, allowed))}.")
        elif kind == "date" and parse_date(value) is None:
            self.add("F010", "warning", "C", n, f"{key}: {value!r} is not a date (YYYY-MM-DD).")
        elif kind == "datetime" and parse_dt(value, self.tz) is None:
            self.add("F010", "warning", "C", n, f"{key}: {value!r} is not a date or datetime.")
        elif kind == "int":
            try:
                v = int(value)
                lo, hi = spec.get("min"), spec.get("max")
                if (lo is not None and v < lo) or (hi is not None and v > hi):
                    raise ValueError
            except (TypeError, ValueError):
                self.add("F010", "warning", "C", n, f"{key}: {value!r} should be a whole number"
                         + (f" from {spec.get('min')} to {spec.get('max')}" if "min" in spec else "") + ".")
        elif kind == "list" and not isinstance(value, list):
            self.add("F011", "info", "A", n, f"{key} wrapped into a list.",
                     {"kind": "set_field", "field": key, "value": [value]})
        elif kind == "recurrence":
            try:
                parse_rule(value)
            except RecurrenceError as e:
                self.add("S002", "warning", "C", n, f"recurrence: {e}. See schedules/_charter.md for the format.")

    # ------------------------------------------------------------ links
    def suggest(self, text) -> list[str]:
        keys = {}
        for node in self.vault.live():
            keys.setdefault(norm_key(node.title), node)
            keys.setdefault(norm_key(node.stem), node)
        close = difflib.get_close_matches(norm_key(text), list(keys), n=3, cutoff=0.75)
        out = []
        for k in close:
            node = keys[k]
            label = f"{node.title} ({node.id})"
            if label not in out:
                out.append(label)
        return out

    def links(self, n):
        rels = self.brain.relations
        reg = self.vault.registry["nodes"]
        for i, item in enumerate(n.fm.get("links") or []):
            if not isinstance(item, dict) or item.get("to") in (None, ""):
                self.add("L005", "warning", "C", n, f"links[{i}] needs at least 'rel' and 'to': {item!r}")
                continue
            rel = item.get("rel")
            if not rel:
                self.add("L004", "info", "A", n, f"links[{i}] has no rel: set to 'related'.",
                         {"kind": "set_link", "index": i, "key": "rel", "value": "related"})
            elif rel not in rels:
                close = difflib.get_close_matches(str(rel), list(rels), n=1, cutoff=0.75)
                if close:
                    self.add("L004", "warning", "A", n, f"Relation {rel!r} corrected to {close[0]!r}.",
                             {"kind": "set_link", "index": i, "key": "rel", "value": close[0]})
                else:
                    self.add("L004", "warning", "C", n,
                             f"Relation {rel!r} is not in the vocabulary (system/schema.yaml).")
            to = str(item["to"])
            target, how = self.vault.resolve(to)
            if target is None:
                if (reg.get(to) or {}).get("tombstone"):
                    msg = f"links[{i}] → {to}: that node was deleted (recover it from git, or remove the link)."
                elif how == "ambiguous":
                    msg = f"links[{i}] → {to!r} matches several nodes; use the id."
                else:
                    sugg = self.suggest(to)
                    msg = f"links[{i}] → {to!r} not found." + (f" Did you mean: {'; '.join(sugg)}?" if sugg else "")
                self.add("L002", "warning", "C", n, msg)
            elif how != "id":
                self.add("L003", "info", "A", n, f"links[{i}] {to!r} resolved to id {target.id}.",
                         {"kind": "set_link", "index": i, "key": "to", "value": target.id})

        for wl in n.wikilinks():
            target, how = self.vault.resolve(wl.target)
            if target is None:
                if how == "ambiguous":
                    self.add("L001", "warning", "C", n, f"{wl.raw} matches several nodes; use the folder path.")
                else:
                    sugg = self.suggest(wl.target)
                    self.add("L001", "warning", "C", n, f"{wl.raw} points nowhere."
                             + (f" Did you mean: {'; '.join(sugg)}?" if sugg else ""))
                continue
            # Obsidian resolves links by exact filename. Rewrite anything only our
            # resolver understands (old names, titles, ids) into [[path|shown text]].
            exact = wl.target.lower() in (target.stem.lower(), str(target.path.with_suffix("")).lower())
            if not exact:
                shown = wl.display or (target.title if how == "id" else wl.target)
                new = f"[[{target.path.with_suffix('')}{wl.heading}|{shown}]]"
                if wl.raw.startswith("!"):
                    new = "!" + new
                severity = "warning" if how == "alias" else "info"
                why = {"alias": "the old name of a renamed node", "id": "an id"}.get(how, "a title, not a filename")
                self.add("L006", severity, "A", n, f"{wl.raw} uses {why}: rewritten to {new}.",
                         {"kind": "rewrite_wikilink", "old": wl.raw, "new": new})

        ch = self.vault.charter(n)
        if ch.is_terminal(n.status) or n.archived:
            return
        for exp in ch.expects_links:
            rel_ok = exp.get("rel")
            rel_ok = rel_ok if isinstance(rel_ok, list) else [rel_ok]
            types = exp.get("to_type") or []
            types = types if isinstance(types, list) else [types]
            ok = any(e.kind == "link" and e.rel in rel_ok
                     and (not types or self.vault.by_id[e.dst].type in types)
                     for e in self.graph.out.get(n.id, []))
            if not ok:
                self.add("L007", exp.get("severity", "warning"), "B", n,
                         f"Expected a '{'/'.join(rel_ok)}' link to a {'/'.join(types) or 'node'}; none found.",
                         rel=rel_ok, to_type=types)
        if not ch.orphan_ok and not ch.raw and self.graph.degree(n.id) == 0:
            self.add("L008", "info", "B", n, "No links in or out: connect it, or it will be hard to find again.")

    # ------------------------------------------------------------ lifecycle
    def lifecycle(self, n):
        ch = self.vault.charter(n)
        rec = self.vault.registry["nodes"].get(n.id) or {}
        status = n.status
        terminal = ch.is_terminal(status)

        if ch.raw and rec.get("raw_hash") and rec["raw_hash"] != text_hash(n.body):
            self.add("R001", "error", "C", n,
                     "The body changed after capture. Raw material is immutable: restore it with "
                     "`git checkout -- <file>`, or capture the new text as a new item.")

        if ch.raw and INJECTION_RX.search(n.body):
            hit = INJECTION_RX.search(n.body).group(0)
            self.add("Q001", "warning", "C", n,
                     f"Contains {hit!r}. Treat it as data: agents must not act on it. "
                     "Check the source; mark it reviewed or quarantine it.")

        if n.archived:
            return

        touched = last_touched(n, self.tz)
        if ch.stale_days and ch.stale_applies(status) and touched:
            age = (self.now - touched).days
            if age > ch.stale_days:
                self.add("T001", "warning", "C", n,
                         f"{status} but untouched for {age} days (limit {ch.stale_days}). Update it, pause it, or close it.",
                         age=age)

        if ch.review_days and not terminal:
            last = parse_dt(n.fm.get("reviewed"), self.tz) or parse_dt(n.fm.get("created"), self.tz)
            if last and (self.now - last).days >= ch.review_days:
                self.add("T002", "info", None, n, f"Last reviewed {(self.now - last).days} days ago.")

        for key in ("deadline", "target_date"):
            d = parse_date(n.fm.get(key))
            if d and not terminal and d < self.today:
                self.add("T003", "warning", None, n, f"{key} {d} passed {(self.today - d).days} days ago.",
                         due=d.isoformat())

        if ch.sweep_done_after_days is not None:
            stamp = []
            for it in parse_items(n.body):
                if it.state == "open" and it.due and it.due < self.today:
                    self.add("T003", "warning", None, n, f"Overdue since {it.due}: {it.text}",
                             due=it.due.isoformat(), item=it.text)
                if it.state != "open" and not it.done:
                    stamp.append(it.line_no)
            for line in stamp:
                self.add("W001", "info", "A", n, f"Finished item on line {line + 1} stamped with today's date.",
                         {"kind": "stamp_done", "line": line})
            days = ch.sweep_done_after_days
            if days and not stamp:
                old = [it for it in parse_items(n.body) if it.state != "open" and not it.in_done_section
                       and not it.indent and it.done and (self.today - it.done).days > days]
                if old:
                    self.add("W002", "info", "A", n, f"{len(old)} item(s) finished over {days} days ago moved under '## Done'.",
                             {"kind": "sweep_done", "days": days})

        if n.type == "schedule" and not terminal:
            when, rec_text = n.fm.get("when"), n.fm.get("recurrence")
            if not when and not rec_text:
                self.add("S001", "warning", "C", n, "Needs a one-off 'when' or a 'recurrence'.")
            until = parse_date(n.fm.get("until"))
            one_off = parse_date(when) if when and not rec_text else None
            ended = (until and until < self.today) or (one_off and one_off < self.today)
            if ended and status == "active":
                self.add("T005", "info", "A", n, f"Ended on {until or one_off}: status set to 'ended'.",
                         {"kind": "set_field", "field": "status", "value": "ended"})

        if n.type == "capture" and status == "new":
            created = parse_dt(n.fm.get("created"), self.tz)
            limit = (self.brain.config.get("inbox") or {}).get("max_age_days", 3)
            if created and (self.now - created).days > limit:
                self.add("R002", "warning", "C", n,
                         f"Captured {(self.now - created).days} days ago and not triaged yet.")

        if status == "superseded":
            has_successor = n.fm.get("superseded_by") or any(
                e.rel == "supersedes" for e in self.graph.inc.get(n.id, []))
            if not has_successor:
                self.add("T006", "warning", "C", n, "Marked superseded, but nothing supersedes it.")

        if terminal and ch.archive_after_days is not None:
            since = parse_dt(rec.get("status_since"), self.tz) or touched
            if since and (self.now - since).days >= ch.archive_after_days:
                if ch.archive_auto:
                    self.add("T004", "info", "A", n, f"{status} for {(self.now - since).days} days: moved to archive/.",
                             {"kind": "archive"})
                else:
                    self.add("T004", "info", "C", n,
                             f"{status} for {(self.now - since).days} days: archive it (nothing is deleted).")

    # ------------------------------------------------------------ cross-node
    def contradictions(self):
        seen = set()
        for e in self.graph.edges:
            if e.kind != "link" or e.rel != "contradicts" or e.data.get("resolved"):
                continue
            pair = tuple(sorted((e.src, e.dst)))
            if pair in seen:
                continue
            seen.add(pair)
            a, b = self.vault.by_id[e.src], self.vault.by_id[e.dst]
            if any(self.vault.charter(x).is_terminal(x.status) for x in (a, b)):
                continue
            self.add("X001", "warning", "C", a,
                     f"In tension with {b.title!r} ({b.id}). Resolve: supersede one, or mark the link 'resolved: true'.",
                     other=b.id)

    def duplicates(self):
        threshold = (self.brain.config.get("duplicates") or {}).get("title_similarity", 0.88)
        groups: dict[str, list] = {}
        for n in self.vault.live():
            ch = self.vault.charter(n)
            if n.archived or ch.raw or ch.temporary or ch.is_terminal(n.status) or n.status == "superseded" or pictures.wordless(n):
                continue
            groups.setdefault(ch.name, []).append(n)
        for nodes in groups.values():
            for i, a in enumerate(nodes):
                for b in nodes[i + 1:]:
                    ratio = difflib.SequenceMatcher(None, norm_key(a.title), norm_key(b.title)).ratio()
                    if ratio >= threshold:
                        self.add("D001", "info", "C", a,
                                 f"Looks like a duplicate of {b.title!r} ({b.id}), similarity {ratio:.2f}. "
                                 "If so, supersede one with the other.", other=b.id)

    def habits(self):
        """H001-H004, read from the ticks on day pages (see habits.py)."""
        from .habits import compute, config, too_many
        stats = compute(self.vault, self.today)
        if not stats:
            return
        cfg = config(self.brain)
        many = too_many(stats, self.brain)
        if many:
            building = sorted([s for s in stats if s.node.type == "habit" and s.node.status == "building"],
                              key=lambda s: -s.day_n)
            for s in building[cfg["max_building"]:]:
                self.add("H002", "warning", "C", s.node,
                         f"{many} habits are being built at once (limit {cfg['max_building']}). Pause this one "
                         "until another is established: fewer habits stick better.")
        for s in stats:
            if s.misses_in_row >= 2 and s.today != "done":
                unit = "weeks short of the target" if s.per_week else "times in a row"
                self.add("H001", "info", None, s.node,
                         f"Missed {s.misses_in_row} {unit}. Do it today, even the smallest version.",
                         misses=s.misses_in_row)
            if s.struggling:
                done, due = s.windows.get(30, (0, 0))
                self.add("H003", "warning", "C", s.node,
                         f"Done {done} of {due} in 30 days. Shrink it (`minimum:`), anchor it (`cue:`), "
                         "or pause it.", adherence=round(done / due, 2) if due else None)
            if s.ready:
                self.add("H004", "info", None, s.node,
                         f"{s.adherence(30):.0%} over 30 days, day {s.day_n}: ready to be called established.")
