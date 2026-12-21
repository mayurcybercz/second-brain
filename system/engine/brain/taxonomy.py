"""The living taxonomy: a category tree (what things are about) and a tag
vocabulary (free labels), stored in system/taxonomy.yaml.

Category ids are paths: `fitness`, `fitness/running`. Statuses:
  system       built in (unsorted)
  seed         shipped starter category, dormant until used
  emerging     created by the engine, not yet confirmed by enough members
  established  in use
  retired      empty for a long time; kept for history
  merged       folded into another category (`merged_into`); acts as an alias
"""
from __future__ import annotations

import re

from .util import dump_yaml, iso, load_yaml, slugify

PATH = ("system", "taxonomy.yaml")
LIVE = ("system", "seed", "emerging", "established")
UNSORTED = "unsorted"
_PLURAL_KEEP = ("ss", "us", "is", "ics", "news")


def stem(word: str) -> str:
    """A deliberately small stemmer: plurals and a few common endings."""
    w = word.lower()
    if w in ("series", "species"):   # singular already: not "sery"
        return w
    if len(w) > 5 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith(_PLURAL_KEEP):
        return w[:-1]
    return w


def tag_slug(text: str) -> str:
    s = slugify(str(text), 40)
    return s if s != "untitled" else ""


class Taxonomy:
    def __init__(self, brain):
        self.brain = brain
        p = brain.path(*PATH)
        data = load_yaml(p.read_text(encoding="utf-8")) if p.exists() else {}
        data = data or {}
        self.version = data.get("version", 1)
        self.categories: dict[str, dict] = {str(k): dict(v or {}) for k, v in (data.get("categories") or {}).items()}
        self.tags: dict[str, dict] = {str(k): dict(v or {}) for k, v in (data.get("tags") or {}).items()}
        self.categories.setdefault(UNSORTED, {"name": "Unsorted", "status": "system", "keywords": []})
        self.changed = False
        self._header = self._read_header(p)

    @staticmethod
    def _read_header(p):
        if not p.exists():
            return "# The living taxonomy. See system/engine/brain/taxonomy.py.\n"
        lines = []
        for line in p.read_text(encoding="utf-8").split("\n"):
            if line.startswith("#") or not line.strip():
                lines.append(line)
            else:
                break
        return "\n".join(lines).rstrip() + "\n"

    def save(self):
        if not self.changed:
            return
        body = dump_yaml({"version": self.version, "categories": self.categories, "tags": self.tags})
        self.brain.path(*PATH).write_text(self._header + body, encoding="utf-8", newline="\n")
        self.changed = False

    # ------------------------------------------------------------ categories
    def resolve(self, cid) -> str | None:
        """Canonical id for a category reference (follows merges and aliases)."""
        if not cid:
            return None
        cid = str(cid).strip().strip("/").lower()
        seen = set()
        while cid in self.categories and self.categories[cid].get("merged_into") and cid not in seen:
            seen.add(cid)
            cid = self.categories[cid]["merged_into"]
        if cid in self.categories:
            return cid
        for k, c in self.categories.items():
            if cid in [str(a).lower() for a in c.get("aliases") or []]:
                return self.resolve(k)
        slug = "/".join(slugify(part) for part in cid.split("/"))
        if slug in self.categories:
            return self.resolve(slug)
        for k, c in self.categories.items():  # a name typed instead of an id
            if slugify(c.get("name", "")) == slugify(cid):
                return self.resolve(k)
        return None

    def live(self) -> dict[str, dict]:
        return {k: c for k, c in self.categories.items() if c.get("status", "established") in LIVE}

    def name(self, cid) -> str:
        c = self.categories.get(cid) or {}
        return c.get("name") or (cid.split("/")[-1].replace("-", " ").capitalize() if cid else "")

    def parent(self, cid) -> str | None:
        c = self.categories.get(cid) or {}
        return c.get("parent") or ("/".join(cid.split("/")[:-1]) or None if "/" in cid else None)

    def top(self, cid) -> str:
        p = self.parent(cid)
        return self.top(p) if p else cid

    def children(self, cid) -> list[str]:
        return [k for k in self.live() if self.parent(k) == cid]

    def keywords(self, cid) -> set[str]:
        c = self.categories.get(cid) or {}
        words = set(stem(w) for w in c.get("keywords") or [])
        for part in re.findall(r"[a-z0-9]+", (c.get("name") or "").lower() + " " + cid.replace("/", " ")):
            if len(part) > 2 and part not in ("and", "the"):
                words.add(stem(part))
        return words

    def create(self, name: str, parent: str | None, keywords: list[str], by: str, now,
               status: str = "emerging", area: str | None = None) -> str:
        slug = slugify(name, 40)
        cid = f"{parent}/{slug}" if parent else slug
        existing = self.resolve(cid)
        if existing:
            return existing
        entry = {"name": name[:1].upper() + name[1:], "status": status,
                 "keywords": sorted(set(keywords)), "created": iso(now), "created_by": by}
        if parent:
            entry["parent"] = parent
        if area:
            entry["area"] = area
        self.categories[cid] = entry
        self.changed = True
        return cid

    def set_status(self, cid, status, now, **extra):
        c = self.categories[cid]
        if c.get("status") != status or any(c.get(k) != v for k, v in extra.items()):
            c["status"] = status
            c["status_since"] = iso(now)
            c.update(extra)
            self.changed = True

    # ------------------------------------------------------------ tags
    def canon_tag(self, tag) -> str:
        t = tag_slug(tag)
        if not t:
            return ""
        if t in self.tags and self.tags[t].get("merged_into"):
            return self.tags[t]["merged_into"]
        for k, v in self.tags.items():
            if t in (v.get("aliases") or []):
                return v.get("merged_into") or k
        return t

    def add_tag(self, tag, by, now) -> str:
        t = self.canon_tag(tag)
        if t and t not in self.tags:
            self.tags[t] = {"created": iso(now), "created_by": by}
            self.changed = True
        return t

    def vocabulary(self) -> dict[str, str]:
        """Every known spelling (tag, alias, stem) → canonical tag."""
        out = {}
        for k, v in self.tags.items():
            target = v.get("merged_into") or k
            for form in [k, *(v.get("aliases") or [])]:
                out[form] = target
                out[stem(form)] = target
        return out
