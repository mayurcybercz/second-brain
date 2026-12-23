"""Self-organization: everything you add finds its place and labels itself.

One pass (`organize`) does five things:

1. Adopt files dropped at the top of the brain into the inbox.
2. File every new capture: split lists into items, decide each item's kind,
   category and tags, and put it in its place (a new node, a line in a
   worklist, an entry in a collection). Your words are moved verbatim; the
   classifier only chooses labels and places. Suspicious captures are held.
3. Learn from corrections: when you change an auto-chosen category or tags,
   that node is locked and becomes training data for the next decision.
4. Label everything else: any node without a category or tags gets them.
5. Heal the taxonomy: found categories for recurring unsorted themes, promote,
   merge duplicates, split crowded categories, retire empty ones, merge tag
   variants, and suggest new compartments or areas (those wait for you).
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import PurePosixPath

from . import days
from . import ai, homes, pictures, privacy
from .classify import EXPLICIT, KIND_TYPE, LABEL_STOP, Classification, Corpus, get_classifier, tokens
from .lint import INJECTION_RX
from .model import Node, parse_markdown
from .proposals import new_proposal, pending_proposals
from .taxonomy import UNSORTED, Taxonomy, stem
from .util import iso, new_id, parse_dt, slugify, text_hash
from .textparse import LABEL_PREFIX, clean_title, strip_label
from .worklist import append_item

ROOT_DOCS = {"README.md", "PHILOSOPHY.md", "ARCHITECTURE.md", "CONSTITUTION.md", "DESIGN.md", "CONTRIBUTING.md", "AGENTS.md", "CLAUDE.md"}
ACTOR = "organizer"
ALREADY = "(it was there already)"


class Organizer:
    def __init__(self, vault, journal, classifier=None, ready=None):
        self.vault = vault
        self.brain = vault.brain
        self.journal = journal
        self.now = self.brain.clock.now()
        self.tax = Taxonomy(self.brain)
        self.cfg = self.brain.config.get("classifier") or {}
        self.tcfg = self.brain.config.get("taxonomy") or {}
        self.report = {"filed": [], "held": [], "labelled": [], "taxonomy": [], "adopted": [], "learned": [],
                       "evolved": [], "asked": [], "checked": [], "kept": []}
        self._classifier = classifier
        self.ready = ready if ready is not None else {}     # answers the AIs gave before the write lock was taken

    # ------------------------------------------------------------ entry point
    def run(self, only: set | None = None) -> dict:
        self.adopt_dropped_files()
        self.vault.reload()
        self.vault.sync_registry(self.journal)
        self.sync_areas()
        if only is None:
            self.promote_kept()
        self.file_inbox(only)
        self.vault.reload()
        self.vault.sync_registry(self.journal)
        if only is None:
            self.learn_from_corrections()
            self.label_all()
            self.grow_categories()
            self.heal_taxonomy()
            if ai.enabled(self.brain):
                privacy.recheck(self.vault, self.journal)
        self.tax.save()
        self.vault.save_registry()
        return self.report

    def classifier(self, fresh=False):
        if self._classifier is None or fresh:
            self._classifier = get_classifier(self.vault, self.tax, Corpus(self.vault), self.ready)
        return self._classifier

    def rec(self, nid) -> dict:
        return self.vault.registry["nodes"].setdefault(nid, {})

    def log(self, op, target, detail, **extra):
        self.journal.log(ACTOR, op, target, detail, **extra)

    # ------------------------------------------------------------ 1. drop zone
    def adopt_dropped_files(self):
        root = self.brain.root
        for p in sorted(root.glob("*.md")):
            if p.name in ROOT_DOCS or p.name.startswith((".", "_")):
                continue
            text = p.read_text(encoding="utf-8")
            fm, body, err, had = parse_markdown(text)
            body = body if had and not err else text
            nid = new_id(self.now, self.vault.all_ids())
            title = fm.get("title") if isinstance(fm.get("title"), str) else p.stem.replace("-", " ")
            dest = self.vault.unique_path("inbox", f"{self.now:%Y%m%d-%H%M%S}-{slugify(p.stem, 40)}")
            node = Node(path=PurePosixPath(p.name),
                        fm={"id": nid, "type": "capture", "title": title, "status": "new", "created": iso(self.now),
                            "updated": iso(self.now), "author": "human", "channel": "dropped file"},
                        body=body if body.startswith("\n") else "\n" + body)
            self.vault.save(node)        # rewrite in place with frontmatter ...
            self.vault.move(node, dest)  # ... then move it: no delete needed
            self.log("adopted", nid, f"{p.name} moved into the inbox")
            self.report["adopted"].append(p.name)

    # ------------------------------------------------------------ 2. filing
    def file_inbox(self, only=None):
        caps = [n for n in self.vault.live() if n.folder == "inbox" and n.status == "new" and not n.archived]
        caps.sort(key=lambda n: str(n.fm.get("created", "")))
        min_conf = float(self.cfg.get("min_confidence", 0.25))
        for cap in caps:
            if only is not None and cap.id not in only:
                continue
            reg = self.vault.registry["nodes"].get(cap.id) or {}
            held = None
            if INJECTION_RX.search(cap.body):
                held = "contains instructions aimed at an AI (possible prompt injection)"
            elif reg.get("raw_hash") and reg["raw_hash"] != text_hash(cap.body):
                held = "its text was edited after capture"
            if held:
                self.report["held"].append({"capture": cap.id, "title": cap.title, "why": held})
                if not cap.fm.get("held"):
                    cap.set("held", held)
                    self.vault.save(cap)
                    self.log("held", cap.id, held)
                continue
            if cap.fm.get("whole") is True or str(cap.fm.get("whole")).lower() == "true":
                self.file_whole(cap)
                continue
            from .textparse import split_items
            context, items = split_items(cap.body)
            written = parse_dt(cap.fm.get("created"), self.brain.tz)
            self.brain.said = written.date() if written else None
            clf = self.classifier()
            if hasattr(clf, "classify_many"):
                results = clf.classify_many(items, context)
            else:
                results = [clf.classify(t, context) for t in items]
            self.brain.said = None
            placed = []
            from .evolve import Evolver
            evolver = Evolver(self)
            archival = str(cap.fm.get("channel") or "") in {str(c) for c in self.cfg.get("archival_channels") or []}
            can_log = days.enabled(self.brain) and not archival
            unsure_to_day = can_log and self.cfg.get("unsure_to", "note") == "day"
            for cls in results:
                checked = None if archival else self.checkin(cls, cap)
                if checked:
                    placed.extend(checked)
                    continue
                told = None if archival else homes.named(self.vault, cls.text)     # "add milk to my groceries"
                if told:
                    cls.text, cls.home, cls.under = told[0], told[1].id, None
                    cls.title = clean_title(told[0]) or told[0]
                    cls.kind = "task" if told[1].type == "worklist" else "collection_item" if told[1].type == "collection" else "note"
                verdict = None if told else evolver.consider(cls, cap)
                if verdict and verdict[0] == "applied":
                    placed.append(verdict[1][0])
                    continue
                if verdict and verdict[0] == "ask" and verdict[2] in ("done", "dropped", "paused") \
                        and cls.kind in ("task", "collection_item", "log"):
                    cls.kind = "note"  # a report that something finished is not a new to-do or list entry
                if cls.confidence < min_conf and cls.kind not in ("task", "log") and not told:
                    # unsure: today's temporary page (or the notes shelf), never a guess. Passing
                    # remarks are short; a long unsure capture is more likely reference material.
                    short = len(cls.text.strip()) <= int(self.cfg.get("unsure_log_max_chars", 200))
                    to = "log" if unsure_to_day and short and not verdict else "note"
                    if to != cls.kind:
                        cls.scores["demoted_from"] = cls.kind
                        cls.kind = to
                if cls.kind == "log" and not can_log:
                    cls.kind = "note"
                day_task = cls.kind == "task" and cls.due == self.now.date() and can_log and not told
                label = LABEL_PREFIX.match(cls.text)
                home = told[1] if told else None if archival or day_task else homes.allowed(self.vault, cls, bool(
                    label and EXPLICIT.get(re.sub(r"[\s:\-–]+$", "", label.group(0)).strip().lower()) not in (None, "note")))
                cls.home = home.id if home else None
                if home:
                    cls.new_category = None         # a line in a note needs no category of its own
                else:
                    cls.under = None
                if cls.kind == "log":
                    category, tags = UNSORTED, []   # temporary material never grows the taxonomy
                else:
                    if day_task:
                        cls.new_category = None
                    category = self.category_for(cls)
                    tags = [] if day_task or home else \
                        [t for t in (self.tax.add_tag(t, ACTOR, self.now) for t in cls.tags) if t]
                before = len(self.rec(cap.id).get("put") or [])
                nid, where = self.place(cls, category, tags, cap)
                placed.append(nid)
                if verdict and verdict[0] == "link" and not home and nid in self.vault.by_id and verdict[1].node.id != nid:
                    node = self.vault.by_id[nid]
                    if node.type not in ("worklist", "collection"):
                        node.fm.setdefault("links", []).append({"rel": "related", "to": verdict[1].node.id})
                        node.dirty = True
                        self.vault.save(node)
                elif verdict and verdict[0] == "ask":
                    self.ask(verdict[1], verdict[2], cls, nid, cap, evolver)
                entry = {"capture": cap.id, "node": nid, "kind": cls.kind, "title": cls.title, "where": where,
                         "category": category, "tags": tags, "confidence": cls.confidence, "backend": cls.backend,
                         "unsure": "demoted_from" in cls.scores, "private": cls.private}
                if home and home.type not in ("worklist", "collection"):
                    entry["into"] = cls.under or ""
                    entry["words"] = cls.text.strip().split("\n")[0]
                    put = self.rec(cap.id).get("put") or []
                    if not told and len(put) > before:
                        entry["line"] = put[-1]["line"]         # one click takes it out again
                elif cls.under:
                    entry["into"] = cls.under
                if where.endswith(ALREADY):
                    entry["already"] = True
                self.report["filed"].append(entry)
                self.log("filed", nid, f"{cls.kind} '{cls.title}' → {where} [{category}]",
                         kind=cls.kind, title=cls.title, where=where, category=category, tags=tags,
                         confidence=cls.confidence, capture=cap.id, backend=cls.backend)
            cap.set("status", "processed")
            cap.set("processed_into", list(dict.fromkeys(placed)))
            cap.fm.pop("held", None)
            self.vault.save(cap)
            self.vault.reload()
            self.vault.sync_registry(None)
            self._classifier = None  # the corpus changed: learn from what was just filed

    def file_whole(self, cap):
        """A capture marked `whole: true` (an import, a long document) becomes ONE node in your
        exact words: never split into items, never read as an update or a habit check-in.
        Its `kind:` (a compartment's node type, e.g. philosophy) is your confirmed choice;
        without one the classifier picks. The classifier still chooses category and tags."""
        text = cap.body.strip()
        title = str(cap.fm.get("title") or "").strip() or (text.split("\n")[0][:80] if text else "Untitled")
        cls = self.classifier().classify(f"{title}\n{text}" if text else title)
        want = str(cap.fm.get("kind") or "").strip()
        ch = self.brain.by_type.get(want)
        if ch and not ch.raw and not ch.temporary:
            ntype, backend = want, "you"
        else:
            ntype, backend = {"task": "worklist", "log": "note"}.get(cls.kind) or KIND_TYPE[cls.kind], cls.backend
            if self.brain.by_type.get(ntype) is None or self.brain.by_type[ntype].temporary:
                ntype = "note"
        shown = pictures.named(cap)
        if shown and ntype not in ("idea", "goal", "plan", "philosophy", "interest", "research"):
            ntype = "note"                      # words that came with a picture are about the picture: no list or habit is made of them
        if ntype != "interest":
            cls.new_category = None
        category = self.category_for(cls)
        tags = [t for t in (self.tax.add_tag(t, ACTOR, self.now) for t in
                            [*(cap.fm.get("labels") or []), *cls.tags]) if t][: max(4, len(cap.fm.get("labels") or []))]
        fields = {"horizon": "year"} if ntype == "goal" else {}
        if cap.fm.get("source"):
            fields["source"] = str(cap.fm["source"])
        if shown:
            fields["pictures"] = shown
        body = f"\n# {title}\n\n{text}\n" if text else f"\n# {title}\n"
        node = self._new(ntype, title, fields, body, category, tags, [{"rel": "derived_from", "to": cap.id}])
        self.rec(node.id)["confidence"] = 1.0 if backend == "you" else cls.confidence
        self.guard(node, cls)
        entry = {"capture": cap.id, "node": node.id, "kind": ntype, "title": title, "where": str(node.path),
                 "category": category, "tags": tags, "confidence": 1.0 if backend == "you" else cls.confidence,
                 "backend": backend, "unsure": False, "private": cls.private}
        self.report["filed"].append(entry)
        self.log("filed", node.id, f"{ntype} '{title}' → {node.path} [{category}] (whole)", kind=ntype, title=title,
                 where=str(node.path), category=category, tags=tags, confidence=entry["confidence"],
                 capture=cap.id, backend=backend)
        cap.set("status", "processed")
        cap.set("processed_into", [node.id])
        cap.fm.pop("held", None)
        self.vault.save(cap)
        self.vault.reload()
        self.vault.sync_registry(None)
        self._classifier = None

    def ask(self, m, cue, cls, filed_id, cap, evolver):
        """An unclear update: file it as new, and ask with a one-click proposal."""
        target = m.node
        about = f"'{m.text}' in {target.title}" if m.kind == "line" else f"'{target.title}'"
        verb = {"started": "started", "done": "finished", "dropped": "dropped", "paused": "paused"}.get(cue, "updated")
        pid = new_proposal(self.brain, ACTOR, "evolve",
                           f"Did '{cls.text.strip()[:80]}' mean you {verb} {about}? (match {m.score:.0%})",
                           evolver.question_ops(m, cue, filed_id),
                           body=f"\nApprove to apply it; reject to keep them separate. The capture was filed as {filed_id}.\n")
        p = self.brain.path("system", "proposals", "pending", f"{pid}.md")
        fm, body, _, _ = parse_markdown(p.read_text(encoding="utf-8"))
        fm["confirm"] = True
        from .model import render_markdown
        p.write_text(render_markdown(fm, body, ["proposal", "actor", "protocol", "rationale", "decision"]), encoding="utf-8", newline="\n")
        self.report["asked"].append(f"is '{cls.text.strip()[:60]}' about {about}? → {pid}")
        self.log("asked", filed_id, f"possibly about {about} ({cue}, {m.score:.0%})", proposal=pid)

    def category_for(self, cls: Classification) -> str:
        if cls.new_category:
            parent = self.tax.resolve(cls.new_category.get("parent")) if cls.new_category.get("parent") else None
            kws = [stem(w) for w in re.findall(r"[a-z]{3,}", cls.new_category["name"].lower())]
            cid = self.tax.create(cls.new_category["name"], parent, kws, by=cls.backend, now=self.now)
            self.report["taxonomy"].append(f"new category '{self.tax.name(cid)}' ({cid}) for '{cls.title}'")
            self.log("category_created", cid, f"for '{cls.title}'", by=cls.backend)
            return cid
        return self.tax.resolve(cls.category) or UNSORTED

    # ------------------------------------------------------------ day pages
    def checkin(self, cls: Classification, cap) -> list[str] | None:
        """'meditated', 'skipped gym, late meeting': tick or skip today's habit line."""
        if not days.enabled(self.brain):
            return None
        hit = days.match_checkin(self.vault, cls.text)
        if not hit:
            return None
        habit, state = hit
        when = parse_dt(cap.fm.get("created"), self.brain.tz) or self.now     # it may have waited on the phone overnight
        today = when.date() if 0 <= (self.now.date() - when.date()).days <= 60 else self.now.date()
        page = days.ensure_day(self.vault, self.journal, today, self.now)
        text = " ".join(cls.text.split())
        days.set_mark(self.vault, page, habit, state, text if state == "skipped" else "")
        if state == "done" and len(text.split()) > 3:   # "had a great run by the river": keep the words too
            days.add_line(page, "Log", f"- {days.stamp(when, today)} {text}")
        self.vault.save(page)
        self.log("checked_in", habit.id, f"{state}: '{habit.title}' on {page.title}", capture=cap.id, day=page.id)
        self.report["checked"].append({"capture": cap.id, "habit": habit.title, "state": state, "text": text})
        return [page.id, habit.id]

    def promote_kept(self):
        """Lines marked #keep on day pages join the permanent brain as new captures (once)."""
        if not days.enabled(self.brain):
            return
        tag = str((self.brain.config.get("days") or {}).get("keep_tag", "#keep"))
        made = False
        for day in days.day_nodes(self.vault, include_archived=False):
            rec = self.rec(day.id)
            kept = list(rec.get("kept") or [])
            for h, text in days.kept_lines(self.vault, day, tag):
                if h in kept:
                    continue
                nid = new_id(self.now, self.vault.all_ids())
                title = text.split("\n")[0][:70]
                fm = {"id": nid, "type": "capture", "title": title, "status": "new", "created": iso(self.now),
                      "updated": iso(self.now), "author": "human", "channel": "day page",
                      "links": [{"rel": "derived_from", "to": day.id}]}
                rel = self.vault.unique_path("inbox", f"{self.now:%Y%m%d-%H%M%S}-{slugify(title, 40)}")
                self.vault.save(Node(path=PurePosixPath(rel), fm=fm, body="\n" + text + "\n"))
                kept.append(h)
                made = True
                self.log("kept", nid, f"'{title}' from {day.title}", day=day.id)
                self.report["kept"].append(title)
            if kept:
                rec["kept"] = kept
        if made:
            self.vault.reload()
            self.vault.sync_registry(self.journal)

    def append_log(self, cls, cap) -> tuple[str, str]:
        when = parse_dt(cap.fm.get("created"), self.brain.tz)
        page = days.add_log(self.vault, self.journal, cls.text, when)
        return page.id, f"{page.path} (log)"

    def append_day_task(self, cls, category) -> tuple[str, str]:
        line = f"- [ ] {cls.title}"
        plan = next((n for n, s in cls.related if n.type == "plan" and s >= 0.25), None)
        if plan:
            line += f" [[{plan.path.with_suffix('')}|{plan.title}]]"
        if category and category != UNSORTED:
            line += f" #{category}"
        page = days.add_task(self.vault, self.journal, line)
        return page.id, f"{page.path} (today)"

    # ------------------------------------------------------------ placing
    def place(self, cls: Classification, category: str, tags: list[str], cap) -> tuple[str, str]:
        if cls.kind == "log":
            return self.append_log(cls, cap)
        if cls.home and self.vault.by_id[cls.home].type not in ("worklist", "collection"):
            return self.append_to_note(cls, category, tags, cap)
        if cls.kind == "task":
            if cls.due == self.now.date() and days.enabled(self.brain) and not cls.home:
                return self.append_day_task(cls, category)
            return self.append_task(cls, category)
        if cls.kind == "collection_item":
            return self.append_to_collection(cls, category, tags, cap)
        nid, where = self.create_node(cls, category, tags, cap)
        if cls.kind == "habit":
            page = days.find_day(self.vault, self.now.date())
            if page is not None and page.status == "open" and not page.archived:
                days.refresh_habits(self.vault, page, self.now.date())
        return nid, where

    def _new(self, ntype, title, fields, body, category=None, tags=None, links=None, author="human") -> Node:
        ch = self.brain.by_type[ntype]
        nid = new_id(self.now, self.vault.all_ids())
        fm = {"id": nid, "type": ntype, "title": title, "status": ch.initial_status,
              "created": iso(self.now), "updated": iso(self.now), "author": author}
        if category:
            fm["category"] = category
        if tags is not None:
            fm["tags"] = tags
        fm.update({k: v for k, v in fields.items() if v not in (None, "")})
        if links:
            fm["links"] = links
        rel = self.vault.unique_path(ch.folder, slugify(title))
        node = Node(path=PurePosixPath(rel), fm=fm, body=body)
        self.vault.save(node)
        self.vault.nodes.append(node)
        self.vault.by_id[nid] = node
        rec = self.rec(nid)
        rec.update({"path": str(rel), "title": title, "type": ntype, "status": fm["status"],
                    "status_since": iso(self.now), "first_seen": iso(self.now), "last_seen": iso(self.now),
                    "aliases": [], "filed_by": ACTOR})
        if category:
            rec["auto_category"] = category
        if tags is not None:
            rec["auto_tags"] = list(tags)
        return node

    def create_node(self, cls, category, tags, cap) -> tuple[str, str]:
        ntype = KIND_TYPE[cls.kind]
        fields: dict = {}
        if cls.kind == "goal":
            fields = {"horizon": cls.horizon or "year", "target_date": cls.due.isoformat() if cls.due else None}
        elif cls.kind == "plan":
            fields = {"deadline": cls.due.isoformat() if cls.due else None}
        elif cls.kind == "schedule":
            fields = {"recurrence": cls.recurrence, "when": cls.when,
                      "start": self.now.date().isoformat() if cls.recurrence else None}
        elif cls.kind == "habit":
            fields = {"recurrence": cls.recurrence, "per_week": cls.per_week,
                      "start": self.now.date().isoformat(), "cue": cls.cue}
        elif cls.kind == "research":
            fields = {"question": cls.text.strip() if cls.text.strip().endswith("?") else cls.title}
        elif cls.kind == "source":
            fields = {"url": cls.url, "trust": "external", "retrieved": iso(self.now)}
        links = [{"rel": "derived_from", "to": cap.id}]
        links += self.related_links(cls, category)
        body = f"\n# {cls.title}\n\n{cls.text.strip()}\n"
        node = self._new(ntype, cls.title, fields, body, category, tags, links)
        self.rec(node.id)["confidence"] = cls.confidence
        self.guard(node, cls)
        return node.id, f"{node.path}"

    def guard(self, node, cls, line: str | None = None):
        """Something new that looks private, or could not be checked, does not leave this computer."""
        if cls.private:
            privacy.keep(self.vault, node, line)
        elif cls.private == "":
            privacy.hold(self.vault, node, line)

    def related_links(self, cls, category) -> list[dict]:
        links = []
        if cls.kind in ("goal", "plan"):
            if cls.kind == "plan":
                goal = next((n for n, s in cls.related if n.type == "goal" and s >= 0.2), None)
                if goal:
                    links.append({"rel": "serves", "to": goal.id})
            if not links:
                area = self.area_for(category)
                if area:
                    links.append({"rel": "serves", "to": area})
        for n, s in cls.related:
            if s >= 0.3 and n.type not in ("capture", "source", "worklist") \
                    and all(l["to"] != n.id for l in links):
                links.append({"rel": "related", "to": n.id})
                break
        return links

    def area_for(self, category) -> str | None:
        if not category or category == UNSORTED:
            return None
        top = self.tax.top(category)
        aid = (self.tax.categories.get(top) or {}).get("area")
        return aid if aid in self.vault.by_id else None

    def append_task(self, cls, category) -> tuple[str, str]:
        target = self.vault.by_id.get(cls.home or "") or \
            homes.list_for(self.vault, cls.text, category, str(self.cfg.get("default_worklist", "To do")), self.tax) or \
            days.default_worklist(self.vault, self.now)
        if homes.has(target, cls.title) and not cls.due:
            return target.id, f"{target.path} {ALREADY}"
        line = f"- [ ] {cls.title}"
        if cls.due:
            line += f" due:{cls.due.isoformat()}"
        plan = next((n for n, s in cls.related if n.type == "plan" and s >= 0.25), None)
        if plan:
            line += f" [[{plan.path.with_suffix('')}|{plan.title}]]"
        if category and category != UNSORTED:
            line += f" #{category}"
        target.set_body(append_item(target.body, line))
        cls.under = None
        self.vault.save(target)
        self.guard(target, cls, line)
        return target.id, f"{target.path} (task)"

    def append_to_note(self, cls, category, tags, cap) -> tuple[str, str]:
        """The owner's words as one more line of a note that is there already."""
        target = self.vault.by_id[cls.home]
        text = homes.bare(strip_label(homes.bare(cls.text))) or cls.text.strip()
        if homes.has(target, text):
            return target.id, f"{target.path} {ALREADY}"
        line, cls.under = homes.add(target, text, cls.under)
        target.set("updated", iso(self.now))
        self.vault.save(target)
        for l in () if cls.private is None or privacy.closed(self.vault, target) else target.body.split("\n"):
            if l == line or l.strip() and l.strip() in text:
                self.guard(target, cls, l)
        self.rec(cap.id).setdefault("put", []).append(
            {"node": target.id, "line": line, "text": text, "kind": cls.kind, "title": cls.title, "category": category,
             "tags": cls.tags[:4], "horizon": cls.horizon})
        return target.id, f"{target.path} (added{f' under {cls.under}' if cls.under else ''})"

    def set_apart(self, cap_id: str, home_id: str, line: str) -> Node:
        """The owner wants words that went into an existing note as a note of their own after all."""
        put = self.rec(cap_id).get("put") or []
        p = next((p for p in put if p["line"] == line and p["node"] == home_id), None)
        cap, home = self.vault.by_id.get(cap_id), self.vault.by_id.get(p["node"]) if p else None
        if p is None or cap is None or home is None:
            raise ValueError("that is not in a note any more")
        here = next((l for l in home.body.split("\n") if privacy.TAG_RX.sub("", l) == line), line)     # marked private meanwhile
        if not homes.take_out(home, here):
            raise ValueError(f"the line in “{home.title}” has changed since, so it stays there")
        self.vault.save(home)
        tags = [t for t in (self.tax.add_tag(t, ACTOR, self.now) for t in p["tags"]) if t]
        ntype = KIND_TYPE.get(p["kind"], "note")
        node = self._new(ntype if ntype not in ("collection", "worklist") else "note", p["title"],
                         {"horizon": p.get("horizon") or "year"} if ntype == "goal" else {}, f"\n# {p['title']}\n\n{p['text']}\n",
                         p["category"], tags, [{"rel": "derived_from", "to": cap_id}])
        if here != line or privacy.closed(self.vault, home):
            privacy.keep(self.vault, node)
        put.remove(p)
        cap.set("processed_into", [node.id if x == home.id and not any(q["node"] == home.id for q in put) else x
                                   for x in cap.fm.get("processed_into") or []])
        self.vault.save(cap)
        self.tax.save()
        self.vault.save_registry()
        self.log("set_apart", node.id, f"'{p['title']}' taken out of {home.title}: a note of its own")
        return node

    def append_to_collection(self, cls, category, tags, cap) -> tuple[str, str]:
        kinds = getattr(self.classifier(), "collections", None) or \
            getattr(getattr(self.classifier(), "fallback", None), "collections", {}) or {}
        key = cls.collection or "notes"
        spec = kinds.get(key) or {"title": key.replace("-", " ").capitalize()}
        target = self.vault.by_id.get(cls.home or "") or homes.collection_for(self.vault, key, spec)
        if target is not None and target.type == "worklist":
            return self.append_task(cls, category)
        if target is None:
            target = self._new("collection", spec["title"], {"kind": key}, f"\n# {spec['title']}\n\n",
                               category if category != UNSORTED else None, [])
            self.report["taxonomy"].append(f"new collection '{spec['title']}'")
            self.log("collection_created", target.id, spec["title"])
        long = len(cls.text) > 160 or "\n" in cls.text.strip()
        if long:  # a recipe or a long quote gets its own note, listed in the collection
            note = self._new("note", cls.title, {}, f"\n# {cls.title}\n\n{cls.text.strip()}\n",
                             category if category != UNSORTED else self.tax.resolve(target.fm.get("category")),
                             tags, [{"rel": "derived_from", "to": cap.id}, {"rel": "part_of", "to": target.id}])
            self.guard(note, cls)
            line = f"- [ ] [[{note.path.with_suffix('')}|{cls.title}]]"
        else:
            line = f"- [ ] {cls.title}"
        if homes.has(target, line):
            return target.id, f"{target.path} {ALREADY}"
        if any(homes.LIST_LINE.match(l) or homes.HEADING.match(l) for l in target.body.split("\n")):
            line, cls.under = homes.add(target, line[6:], cls.under)        # a list of the owner's own keeps its form
        else:
            target.set_body(target.body.rstrip("\n") + "\n" + line + "\n")
            cls.under = None
        self.vault.save(target)
        self.guard(target, cls, line)
        return target.id, f"{target.path} (list item)"

    # ------------------------------------------------------------ 3. learning
    def learn_from_corrections(self):
        fb = self.brain.path("system", "state", "feedback.jsonl")
        for n in self.vault.live():
            rec = self.vault.registry["nodes"].get(n.id) or {}
            if "auto_category" in rec and not rec.get("category_locked"):
                current = self.tax.resolve(n.fm.get("category")) or n.fm.get("category")
                if current != rec["auto_category"]:
                    rec["category_locked"] = True
                    self._feedback(fb, n, "category", rec["auto_category"], current)
            if "auto_tags" in rec and not rec.get("tags_locked"):
                current = list(n.fm.get("tags") or [])
                if sorted(current) != sorted(rec["auto_tags"]):
                    rec["tags_locked"] = True
                    self._feedback(fb, n, "tags", rec["auto_tags"], current)

    def _feedback(self, fb, node, field, was, now_value):
        fb.parent.mkdir(parents=True, exist_ok=True)
        with open(fb, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"ts": iso(self.now), "node": node.id, "title": node.title, "field": field,
                                "was": was, "now": now_value}, ensure_ascii=False) + "\n")
        self.log("learned", node.id, f"you changed {field} {was!r} → {now_value!r}; locked and remembered")
        self.report["learned"].append(f"{node.title}: {field} {was} → {now_value}")

    # ------------------------------------------------------------ 4. labelling
    def labellable(self, n) -> bool:
        ch = self.vault.charter(n)
        return not ch.raw and not ch.temporary and not n.archived and n.type != "worklist" and not pictures.wordless(n)

    def label_all(self):
        clf = self.classifier(fresh=True)
        for n in list(self.vault.live()):
            if not self.labellable(n):
                continue
            rec = self.rec(n.id)
            text = f"{n.title}\n{n.body[:1500]}"
            current = n.fm.get("category")
            needs_cat = (not current) or (current == UNSORTED and not rec.get("category_locked"))
            needs_tags = "tags" not in n.fm and not rec.get("tags_locked")
            if not (needs_cat or needs_tags):
                continue
            cls = clf.classify(text, exclude={n.id}) if not hasattr(clf, "fallback") \
                else clf.fallback.classify(text, exclude={n.id})
            changed = []
            if needs_cat:
                cat = self.tax.resolve(cls.category) or UNSORTED
                if cat != current:
                    n.set("category", cat)
                    rec["auto_category"] = cat
                    changed.append(f"category {cat}")
            if needs_tags:
                tags = [t for t in (self.tax.add_tag(t, ACTOR, self.now) for t in cls.tags) if t]
                n.set("tags", tags)
                rec["auto_tags"] = list(tags)
                changed.append(f"tags {', '.join(tags) or '(none)'}")
            if changed:
                self.vault.save(n)
                self.log("labelled", n.id, "; ".join(changed))
                self.report["labelled"].append(f"{n.title}: {'; '.join(changed)}")

    # ------------------------------------------------------------ areas ↔ categories
    def sync_areas(self):
        areas = [a for a in self.vault.live() if a.type == "area" and not a.archived]
        for a in areas:      # what the area says about itself wins over guessing from its name
            for cid in [a.fm.get("category"), *(a.fm.get("covers") or [])]:
                cid = self.tax.resolve(cid)
                if cid and cid != UNSORTED and not self.tax.parent(cid) and self.tax.categories[cid].get("area") != a.id:
                    self.tax.categories[cid]["area"] = a.id
                    self.tax.changed = True
                    self.log("category_linked", cid, f"top-level category now maps to area '{a.title}'")
        for a in areas:
            linked = [k for k, c in self.tax.categories.items() if c.get("area") == a.id]
            if linked:
                continue
            cid = self.tax.resolve(a.title) or self.tax.resolve(slugify(a.title.split(" and ")[0]))
            if not cid:  # an area named in its own words: find the top-level category it overlaps most
                words = {stem(w) for w in re.findall(r"[a-z]{3,}", a.title.lower())} - {"and", "the"}
                name_words = lambda k: {stem(w) for w in re.findall(r"[a-z]{3,}", self.tax.name(k).lower())}
                scored = sorted(((2 * len(words & name_words(k)) + len(words & self.tax.keywords(k)), k)
                                 for k in self.tax.live()
                                 if k != UNSORTED and not self.tax.parent(k)
                                 and not self.tax.categories[k].get("area")), reverse=True)
                if scored and scored[0][0] > 0 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
                    cid = scored[0][1]
            if cid and cid != UNSORTED and not self.tax.parent(cid):
                self.tax.categories[cid]["area"] = a.id
                self.tax.changed = True
                self.log("category_linked", cid, f"top-level category now maps to area '{a.title}'")
            else:
                kws = [w for w in tokens(a.title + " " + a.body[:600]) if w not in LABEL_STOP][:12]
                cid = self.tax.create(a.title, None, kws, by="area", now=self.now, status="established", area=a.id)
                self.report["taxonomy"].append(f"new category '{a.title}' from your area")
                self.log("category_created", cid, f"from area '{a.title}'")
            if not a.fm.get("category"):
                a.set("category", cid)
                self.vault.save(a)

    # ------------------------------------------------------------ 5. taxonomy healing
    def members(self) -> dict[str, list]:
        out: dict[str, list] = {}
        for n in self.vault.live():
            if n.archived or self.vault.charter(n).raw or self.vault.temporary(n):
                continue
            cid = self.tax.resolve(n.fm.get("category"))
            if cid:
                out.setdefault(cid, []).append(n)
        return out

    def _recategorize(self, n, cid, why):
        rec = self.rec(n.id)
        n.set("category", cid)
        rec["auto_category"] = cid
        self.vault.save(n)
        self.log("recategorized", n.id, f"→ {cid} ({why})")

    def grow_categories(self):
        """Unsorted items that share a theme found a new category together."""
        min_items = int(self.tcfg.get("new_category_min_items", 2))
        pool = [n for n in self.members().get(UNSORTED, []) if not self.rec(n.id).get("category_locked")]
        if len(pool) < min_items:
            return
        words = {}
        for n in pool:
            ws = {w for w in tokens(n.title + " " + n.body[:800]) if w not in LABEL_STOP and len(w) >= 4}
            ws |= {stem(str(t)) for t in n.fm.get("tags") or []}
            words[n.id] = ws
        counts = Counter(w for ws in words.values() for w in ws)
        taken = set()
        for word, c in counts.most_common():
            if c < min_items:
                break
            group = [n for n in pool if n.id not in taken and word in words[n.id]]
            if len(group) < min_items:
                continue
            cid = self.tax.create(word, None, [word], by=ACTOR, now=self.now)
            self.report["taxonomy"].append(f"new category '{self.tax.name(cid)}' from {len(group)} unsorted items")
            self.log("category_created", cid, f"{len(group)} unsorted items share '{word}'")
            for n in group:
                self._recategorize(n, cid, f"shares '{word}'")
                taken.add(n.id)

    def heal_taxonomy(self):
        members = self.members()
        now = self.now
        # promote: anything in use is established
        for cid, c in list(self.tax.categories.items()):
            st = c.get("status", "established")
            n = len(members.get(cid, []))
            if st in ("seed", "emerging") and n >= (1 if st == "seed" else 2):
                self.tax.set_status(cid, "established", now)
                self.report["taxonomy"].append(f"'{self.tax.name(cid)}' is now established ({n} items)")
                self.log("category_promoted", cid, f"{n} items")
        # merge near-duplicate categories under the same parent
        live = [k for k in self.tax.live() if k != UNSORTED]
        for i, a in enumerate(live):
            for b in live[i + 1:]:
                if a not in self.tax.live() or b not in self.tax.live():
                    continue
                same_parent = self.tax.parent(a) == self.tax.parent(b)
                sa, sb = stem(a.split("/")[-1]), stem(b.split("/")[-1])
                if same_parent and (sa == sb or slugify(self.tax.name(a)) == slugify(self.tax.name(b))):
                    keep, fold = sorted([a, b], key=lambda k: (str(self.tax.categories[k].get("created", "")), k))
                    self.merge_category(fold, keep, members)
        # split crowded categories along a strong shared theme
        split_at = int(self.tcfg.get("split_at", 20))
        for cid, nodes in list(members.items()):
            if cid == UNSORTED or len(nodes) <= split_at:
                continue
            movable = [n for n in nodes if not self.rec(n.id).get("category_locked")]
            own = self.tax.keywords(cid) | {stem(k.split("/")[-1]) for k in self.tax.children(cid)}
            counts = Counter()
            for n in movable:
                counts.update({w for w in tokens(n.title + " " + " ".join(map(str, n.fm.get("tags") or [])))
                               if w not in LABEL_STOP and w not in own and len(w) >= 4})
            for word, c in counts.most_common(3):
                if c >= max(4, len(nodes) // 4):
                    child = self.tax.create(word, cid, [word], by=ACTOR, now=now, status="established")
                    moved = [n for n in movable if word in tokens(n.title + " " + " ".join(map(str, n.fm.get("tags") or [])))]
                    for n in moved:
                        self._recategorize(n, child, f"split from {cid}")
                    self.report["taxonomy"].append(f"split '{self.tax.name(cid)}': {len(moved)} items into '{child}'")
                    self.log("category_split", cid, f"{len(moved)} items → {child}")
                    break
        # retire engine-made categories that stayed empty
        members = self.members()
        after = int(self.tcfg.get("retire_empty_after_days", 30))
        for cid, c in list(self.tax.categories.items()):
            if c.get("status") in ("emerging", "established") and c.get("created_by") not in (None, "you", "seed", "area") \
                    and not members.get(cid) and not self.tax.children(cid):
                since = parse_dt(c.get("status_since") or c.get("created"), self.brain.tz)
                if since and (now - since).days >= after:
                    self.tax.set_status(cid, "retired", now)
                    self.report["taxonomy"].append(f"retired empty category '{self.tax.name(cid)}'")
                    self.log("category_retired", cid, f"empty for {after}+ days")
        self.merge_tag_variants()
        self.suggest_structure(members)

    def merge_category(self, fold, keep, members):
        self.tax.set_status(fold, "merged", self.now, merged_into=keep)
        aliases = self.tax.categories[keep].setdefault("aliases", [])
        if fold not in aliases:
            aliases.append(fold)
        kws = set(self.tax.categories[keep].get("keywords") or []) | set(self.tax.categories[fold].get("keywords") or [])
        self.tax.categories[keep]["keywords"] = sorted(kws)
        for n in members.get(fold, []):
            n.set("category", keep)
            if self.rec(n.id).get("auto_category") == fold:
                self.rec(n.id)["auto_category"] = keep
            self.vault.save(n)
        self.report["taxonomy"].append(f"merged '{fold}' into '{keep}'")
        self.log("category_merged", fold, f"→ {keep}")

    def merge_tag_variants(self):
        use = Counter()
        for n in self.vault.live():
            use.update(str(t) for t in n.fm.get("tags") or [])
        by_stem: dict[str, list[str]] = {}
        for t in set(use) | set(self.tax.tags):
            by_stem.setdefault(stem(t.replace("-", "")), []).append(t)
        for variants in by_stem.values():
            variants = [v for v in variants if not (self.tax.tags.get(v) or {}).get("merged_into")]
            if len(variants) < 2:
                continue
            keep = sorted(variants, key=lambda v: (-use.get(v, 0), len(v), v))[0]
            for v in variants:
                if v == keep:
                    continue
                self.tax.tags.setdefault(v, {})["merged_into"] = keep
                self.tax.tags.setdefault(keep, {"created": iso(self.now), "created_by": ACTOR})
                aliases = self.tax.tags[keep].setdefault("aliases", [])
                if v not in aliases:
                    aliases.append(v)
                self.tax.changed = True
                for n in self.vault.live():
                    tags = list(n.fm.get("tags") or [])
                    if v in tags:
                        new = list(dict.fromkeys(keep if t == v else t for t in tags))
                        n.set("tags", new)
                        rec = self.rec(n.id)
                        if rec.get("auto_tags") is not None and v in rec["auto_tags"]:
                            rec["auto_tags"] = list(dict.fromkeys(keep if t == v else t for t in rec["auto_tags"]))
                        self.vault.save(n)
                self.report["taxonomy"].append(f"merged tag '{v}' into '{keep}'")
                self.log("tag_merged", v, f"→ {keep}")

    def suggest_structure(self, members):
        """New compartments and areas change the structure, so they are proposals."""
        pending = pending_proposals(self.brain, self.vault)
        open_keys = {str(p.get("suggestion_key")) for p in pending}
        threshold = int(self.tcfg.get("suggest_compartment_at", 8))
        for cid, nodes in members.items():
            if cid == UNSORTED:
                continue
            notes = [n for n in nodes if n.type == "note"]
            key = f"compartment:{cid}"
            name = slugify(self.tax.name(cid), 30)
            if len(notes) >= threshold and key not in open_keys and name not in self.brain.charters \
                    and not self.tax.categories[cid].get("compartment_suggested"):
                pid = new_proposal(self.brain, ACTOR, "organize",
                                   f"{len(notes)} notes are about '{self.tax.name(cid)}'. They may deserve their own compartment.",
                                   [{"op": "create_compartment", "name": name, "from_category": cid}])
                self._tag_proposal(pid, key)
                self.tax.categories[cid]["compartment_suggested"] = iso(self.now)
                self.tax.changed = True
                self.report["taxonomy"].append(f"suggested a new compartment '{name}' (waiting for you)")
            if not self.tax.parent(cid) and len(nodes) >= int(self.tcfg.get("suggest_area_at", 8)) \
                    and not self.tax.categories[cid].get("area") \
                    and not self.tax.categories[cid].get("area_suggested") and f"area:{cid}" not in open_keys:
                pid = new_proposal(self.brain, ACTOR, "organize",
                                   f"{len(nodes)} items are about '{self.tax.name(cid)}' but no area covers it.",
                                   [{"op": "create_node", "type": "area", "title": self.tax.name(cid),
                                     "fields": {"category": cid}}])
                self._tag_proposal(pid, f"area:{cid}")
                self.tax.categories[cid]["area_suggested"] = iso(self.now)
                self.tax.changed = True
                self.report["taxonomy"].append(f"suggested an area for '{self.tax.name(cid)}' (waiting for you)")

    def _tag_proposal(self, pid, key):
        p = self.brain.path("system", "proposals", "pending", f"{pid}.md")
        fm, body, _, _ = parse_markdown(p.read_text(encoding="utf-8"))
        fm["suggestion_key"] = key
        from .model import render_markdown
        p.write_text(render_markdown(fm, body, ["proposal", "actor", "protocol", "rationale", "decision"]), encoding="utf-8", newline="\n")


def organize(vault, journal, classifier=None, only=None, ready=None) -> dict:
    return Organizer(vault, journal, classifier, ready).run(only)


def describe(report: dict) -> list[str]:
    lines = []
    for f in report["filed"]:
        tags = f" · tags {', '.join(f['tags'])}" if f["tags"] else ""
        sure = "" if f["confidence"] >= 0.5 else f"  (unsure, {f['confidence']:.0%}: check it)"
        if f["kind"] == "log":
            sure = "  (unsure, so it is on a temporary page: add #keep there to keep it)" if f.get("unsure") else ""
        if f.get("private"):
            sure += f"  (marked private: it looks like {f['private']})"
        lines.append(f"  filed  {f['kind']:15} '{f['title']}' → {f['where']} · [{f['category']}]{tags}{sure}")
    for e in report.get("evolved", []):
        lines.append(f"  update '{e['text'][:60]}' → {e['did']}")
    for c in report.get("checked", []):
        lines.append(f"  habit  {c['habit']}: {'done' if c['state'] == 'done' else 'skipped'} (today's page)")
    for k in report.get("kept", []):
        lines.append(f"  kept   '{k[:60]}' from a day page → filed into the brain")
    for a in report.get("asked", []):
        lines.append(f"  asked  {a}")
    for h in report["held"]:
        lines.append(f"  held   '{h['title']}': {h['why']}")
    for t in report["taxonomy"]:
        lines.append(f"  taxonomy: {t}")
    for l in report["learned"]:
        lines.append(f"  learned: {l}")
    if report["labelled"]:
        lines.append(f"  labelled {len(report['labelled'])} existing item(s)")
    return lines
