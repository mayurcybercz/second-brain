"""The vault: every node on disk, the identity registry, and link resolution."""
from __future__ import annotations

import json
from pathlib import Path, PurePosixPath

from .config import ARCHIVE_DIR, Brain, Charter
from .model import Node, parse_markdown
from .util import iso, norm_key, replace, text_hash

REGISTRY_PATH = ("system", "state", "registry.json")
SKIP_NAMES = {"README.md"}


class Vault:
    def __init__(self, brain: Brain):
        self.brain = brain
        self.registry = self._load_registry()
        self.reload()

    # ------------------------------------------------------------ loading
    def reload(self):
        self.nodes: list[Node] = []
        for folder in self.brain.charters:
            for base in (self.brain.path(folder), self.brain.path(ARCHIVE_DIR, folder)):
                if not base.exists():
                    continue
                for p in sorted(base.rglob("*.md")):
                    if p.name.startswith("_") or p.name in SKIP_NAMES:
                        continue
                    if any(part.startswith(".") for part in p.relative_to(self.brain.root).parts):
                        continue
                    self.nodes.append(self._read(p))
        self._index()

    def _read(self, p: Path) -> Node:
        text = p.read_text(encoding="utf-8")
        fm, body, err, had = parse_markdown(text)
        rel = PurePosixPath(p.relative_to(self.brain.root).as_posix())
        return Node(path=rel, fm=fm, body=body, parse_error=err, had_frontmatter=had,
                    mtime=p.stat().st_mtime)

    def _index(self):
        """Build lookup tables. With duplicate ids, the registry's holder wins."""
        groups: dict[str, list[Node]] = {}
        for n in self.nodes:
            if n.id:
                groups.setdefault(n.id, []).append(n)
        self.by_id: dict[str, Node] = {}
        self.duplicates: dict[str, list[Node]] = {}
        for nid, group in groups.items():
            if len(group) == 1:
                self.by_id[nid] = group[0]
                continue
            reg_path = (self.registry["nodes"].get(nid) or {}).get("path")
            holder = next((g for g in group if str(g.path) == reg_path), None)
            if holder is None:
                holder = sorted(group, key=lambda g: (str(g.fm.get("created", "")), g.mtime, str(g.path)))[0]
            self.by_id[nid] = holder
            self.duplicates[nid] = [g for g in group if g is not holder]

        self._stems: dict[str, list[str]] = {}
        self._titles: dict[str, list[str]] = {}
        self._aliases: dict[str, list[str]] = {}
        for nid, n in self.by_id.items():
            self._stems.setdefault(norm_key(n.stem), []).append(nid)
            self._stems.setdefault(norm_key(str(n.path.with_suffix(""))), []).append(nid)
            self._titles.setdefault(norm_key(n.title), []).append(nid)
            for a in n.fm.get("aliases") or []:
                self._aliases.setdefault(norm_key(a), []).append(nid)
        for nid, rec in self.registry["nodes"].items():
            if nid in self.by_id:
                # previous names count as aliases even before the next sync records them
                # (the bare stem and the folder path, so [[habits/old-name|...]] links still resolve)
                former = [rec.get("title")]
                if rec.get("path"):
                    former += [PurePosixPath(rec["path"]).stem, str(PurePosixPath(rec["path"]).with_suffix(""))]
                for a in [*(rec.get("aliases") or []), *[f for f in former if f]]:
                    bucket = self._aliases.setdefault(norm_key(a), [])
                    if nid not in bucket:
                        bucket.append(nid)

    # ------------------------------------------------------------ lookup
    def charter(self, node: Node) -> Charter | None:
        return self.brain.charter_for_folder(node.folder)

    def temporary(self, node: Node) -> bool:
        """True for day pages: material that is closed and archived on its own and
        never shapes the permanent brain (Constitution, Article 12)."""
        ch = self.charter(node)
        return bool(ch and ch.temporary)

    def policy(self, node: Node) -> str:
        """Effective AI policy: the node's own override, else its charter's."""
        own = node.fm.get("ai_policy")
        if own in ("propose", "edit"):
            return own
        ch = self.charter(node)
        return ch.ai_policy if ch else "propose"

    def resolve(self, text: str) -> tuple[Node | None, str]:
        """Find the node a link points at. Returns (node, how) where how is
        id | stem | title | alias | ambiguous | missing."""
        t = str(text).strip()
        if t.endswith(".md"):
            t = t[:-3]
        if t in self.by_id:
            return self.by_id[t], "id"
        k = norm_key(t)
        for how, table in (("stem", self._stems), ("title", self._titles), ("alias", self._aliases)):
            ids = table.get(k) or []
            if len(ids) == 1:
                return self.by_id[ids[0]], how
            if len(ids) > 1:
                return None, "ambiguous"
        return None, "missing"

    def all_ids(self) -> set[str]:
        return {n.id for n in self.nodes if n.id} | set(self.registry["nodes"].keys())

    def live(self):
        """Nodes that have a usable identity (parsed, with an id, not a duplicate)."""
        return [n for n in self.by_id.values()]

    # ------------------------------------------------------------ writing
    def save(self, node: Node):
        p = self.brain.root / node.path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(node.render(self.brain.schema.get("field_order", [])), encoding="utf-8", newline="\n")
        node.dirty = False
        node.mtime = p.stat().st_mtime

    def move(self, node: Node, new_rel: PurePosixPath):
        src = self.brain.root / node.path
        dst = self.brain.root / new_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            raise FileExistsError(f"{new_rel} already exists")
        replace(src, dst)
        node.path = new_rel

    def unique_path(self, folder: str, slug: str) -> PurePosixPath:
        rel = PurePosixPath(folder) / f"{slug}.md"
        i = 2
        while (self.brain.root / rel).exists():
            rel = PurePosixPath(folder) / f"{slug}-{i}.md"
            i += 1
        return rel

    # ------------------------------------------------------------ registry
    def _load_registry(self) -> dict:
        p = self.brain.path(*REGISTRY_PATH)
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            data.setdefault("nodes", {})
            return data
        return {"version": 1, "nodes": {}}

    def save_registry(self):
        p = self.brain.path(*REGISTRY_PATH)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.registry, indent=1, ensure_ascii=False, sort_keys=True) + "\n",
                     encoding="utf-8", newline="\n")

    def _tick(self) -> int:
        """A counter that orders events even within the same second."""
        self.registry["seq"] = int(self.registry.get("seq", 0)) + 1
        return self.registry["seq"]

    def sync_registry(self, journal=None) -> list[dict]:
        """Reconcile the registry with what is on disk.

        Detects renames, moves, retitles, status changes and disappearances.
        Old names become aliases, which is how links survive renames.
        """
        now = iso(self.brain.clock.now())
        events = []
        reg = self.registry["nodes"]
        seen = set()

        def note(op, nid, detail):
            events.append({"op": op, "target": nid, "detail": detail})
            if journal:
                journal.log("engine", op, nid, detail)

        for nid, n in self.by_id.items():
            seen.add(nid)
            ch = self.charter(n)
            rec = reg.get(nid)
            if rec is None:
                rec = {"path": str(n.path), "title": n.title, "type": n.type, "status": n.status,
                       "status_since": now, "first_seen": now, "last_seen": now, "aliases": []}
                if ch and ch.raw:
                    rec["raw_hash"] = text_hash(n.body)
                reg[nid] = rec
                note("registered", nid, str(n.path))
                continue
            aliases = list(rec.get("aliases") or [])
            if rec.get("tombstone"):
                rec.pop("tombstone", None)
                note("reappeared", nid, str(n.path))
            if rec.get("path") != str(n.path):
                old_stem = PurePosixPath(rec["path"]).stem
                if old_stem != n.stem and old_stem not in aliases:
                    aliases.append(old_stem)
                old_path = str(PurePosixPath(rec["path"]).with_suffix(""))
                if old_path not in aliases:
                    aliases.append(old_path)   # links written as [[folder/old-name|...]] keep resolving
                note("moved", nid, f"{rec.get('path')} -> {n.path}")
                rec["prev_path"] = rec.get("path")
                rec["moved_at"] = now
                rec["moved_seq"] = self._tick()
                rec["path"] = str(n.path)
            if rec.get("title") and rec["title"] != n.title:
                if rec["title"] not in aliases:
                    aliases.append(rec["title"])
                note("retitled", nid, f"{rec['title']!r} -> {n.title!r}")
                rec["title"] = n.title
            if rec.get("status") != n.status:
                rec["prev_status"] = rec.get("status")
                rec["status"] = n.status
                rec["status_since"] = now
                note("status_changed", nid, f"{rec['prev_status']} -> {n.status}")
            if rec.get("type") and n.type and rec["type"] != n.type:
                rec["prev_type"] = rec["type"]
                rec["retyped_at"] = now
                rec["retyped_seq"] = self._tick()
                note("retyped", nid, f"{rec['type']} -> {n.type}")
            rec["type"] = n.type
            rec["aliases"] = [a for a in aliases if a.lower() not in (n.title.lower(), n.stem.lower())]
            rec["last_seen"] = now
            if ch and ch.raw and "raw_hash" not in rec:
                rec["raw_hash"] = text_hash(n.body)
        for nid, rec in reg.items():
            if nid not in seen and not rec.get("tombstone"):
                rec["tombstone"] = True
                rec["gone_since"] = now
                note("disappeared", nid, f"{rec.get('path')} no longer exists (recoverable from git)")
        self.save_registry()
        self._index()
        return events
