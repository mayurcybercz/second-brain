"""A node is one markdown file: YAML frontmatter (structure) + body (content)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from .util import dump_yaml, load_yaml

FRONTMATTER_RX = re.compile(r"\A---[ \t]*\n(?:(.*?)\n)?---[ \t]*(?:\n|\Z)", re.DOTALL)
# [[target]], [[target|shown]], [[target#heading|shown]], also ![[embeds]]
WIKILINK_RX = re.compile(r"!?\[\[([^\[\]|#]+)(#[^\[\]|]*)?(\|[^\[\]]*)?\]\]")


def parse_markdown(text: str):
    """Return (frontmatter dict, body, error or None, had_frontmatter)."""
    text = text.replace("\r\n", "\n")
    m = FRONTMATTER_RX.match(text)
    if not m:
        return {}, text, None, False
    body = text[m.end():]
    try:
        fm = load_yaml(m.group(1) or "")
    except Exception as e:  # yaml.YAMLError and friends
        return {}, body, f"frontmatter is not valid YAML: {str(e).splitlines()[0]}", True
    if fm is None:
        fm = {}
    if not isinstance(fm, dict):
        return {}, body, "frontmatter is not a key: value mapping", True
    return fm, body, None, True


def render_markdown(fm: dict, body: str, field_order: list[str]) -> str:
    ordered = {k: fm[k] for k in field_order if k in fm}
    ordered.update({k: v for k, v in fm.items() if k not in ordered})
    if body and not body.startswith("\n"):
        body = "\n" + body
    return "---\n" + dump_yaml(ordered) + "---\n" + body


@dataclass
class Wikilink:
    raw: str          # the full [[...]] text
    target: str
    heading: str
    display: str


@dataclass
class Node:
    path: PurePosixPath            # relative to the brain root
    fm: dict
    body: str
    parse_error: str | None = None
    had_frontmatter: bool = True
    mtime: float = 0.0
    dirty: bool = field(default=False, compare=False)

    # -- identity -------------------------------------------------------
    @property
    def id(self) -> str | None:
        v = self.fm.get("id")
        return str(v) if v not in (None, "") else None

    @property
    def type(self) -> str | None:
        return self.fm.get("type")

    @property
    def title(self) -> str:
        return str(self.fm.get("title") or self.stem)

    @property
    def status(self):
        return self.fm.get("status")

    @property
    def stem(self) -> str:
        return self.path.stem

    @property
    def archived(self) -> bool:
        return self.path.parts[0] == "archive"

    @property
    def folder(self) -> str:
        """The compartment this file lives in (archive/<x>/... counts as <x>)."""
        parts = self.path.parts
        return parts[1] if parts[0] == "archive" and len(parts) > 2 else parts[0]

    # -- links ----------------------------------------------------------
    @property
    def links(self) -> list[dict]:
        out = []
        for item in self.fm.get("links") or []:
            if isinstance(item, dict) and item.get("to") not in (None, ""):
                out.append(item)
        return out

    def wikilinks(self) -> list[Wikilink]:
        found = []
        for m in WIKILINK_RX.finditer(self.body):
            found.append(Wikilink(
                raw=m.group(0),
                target=m.group(1).strip(),
                heading=(m.group(2) or ""),
                display=(m.group(3) or "")[1:],
            ))
        return found

    # -- mutation -------------------------------------------------------
    def set(self, key, value):
        if self.fm.get(key) != value:
            self.fm[key] = value
            self.dirty = True

    def set_body(self, body: str):
        if body != self.body:
            self.body = body
            self.dirty = True

    def render(self, field_order: list[str]) -> str:
        return render_markdown(self.fm, self.body, field_order)
