"""Loads the brain's configuration, global schema and compartment charters.

The engine is data-driven: everything it knows about a compartment comes from
that compartment's `_charter.md`. Adding a compartment means adding a folder
with a charter; no code changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .model import parse_markdown
from .util import Clock, load_yaml

SYSTEM_DIR = "system"
DERIVED_DIR = "derived"
ARCHIVE_DIR = "archive"


@dataclass
class Charter:
    name: str
    node_type: str
    description: str = ""
    raw: bool = False
    required: list = field(default_factory=list)
    fields: dict = field(default_factory=dict)
    statuses: list = field(default_factory=list)
    initial_status: str | None = None
    terminal_statuses: list = field(default_factory=list)
    transitions: dict = field(default_factory=dict)
    owner: str = "human"
    ai_policy: str = "propose"
    ai_create: str = "propose"
    expects_links: list = field(default_factory=list)
    orphan_ok: bool = False
    review_days: int | None = None
    stale_days: int | None = None
    stale_statuses: list | None = None
    half_life_days: float = 30
    archive_after_days: int | None = None
    archive_auto: bool = False
    resurface: bool = False
    sweep_done_after_days: int | None = None
    temporary: bool = False     # day pages: closed and archived on their own, never shape the permanent brain
    board: str = "brain"        # which board its nodes show on by default: daily | brain
    body_template: str = ""

    @property
    def folder(self) -> str:
        return self.name

    def is_terminal(self, status) -> bool:
        return status in self.terminal_statuses

    def stale_applies(self, status) -> bool:
        if self.stale_statuses is not None:
            return status in self.stale_statuses
        return not self.is_terminal(status)

    @classmethod
    def from_frontmatter(cls, fm: dict, folder: str) -> "Charter":
        cadence = fm.get("cadence") or {}
        archive = fm.get("archive") or {}
        return cls(
            name=fm.get("compartment") or folder,
            node_type=fm["node_type"],
            description=fm.get("description", ""),
            raw=bool(fm.get("raw", False)),
            required=list(fm.get("required") or []),
            fields=dict(fm.get("fields") or {}),
            statuses=list(fm.get("statuses") or []),
            initial_status=fm.get("initial_status") or (fm.get("statuses") or [None])[0],
            terminal_statuses=list(fm.get("terminal_statuses") or []),
            transitions=dict(fm.get("transitions") or {}),
            owner=fm.get("owner", "human"),
            ai_policy=fm.get("ai_policy", "propose"),
            ai_create=fm.get("ai_create", "propose"),
            expects_links=list(fm.get("expects_links") or []),
            orphan_ok=bool(fm.get("orphan_ok", False)),
            review_days=cadence.get("review_days"),
            stale_days=cadence.get("stale_days"),
            stale_statuses=cadence.get("stale_statuses"),
            half_life_days=float(cadence.get("half_life_days", 30)),
            archive_after_days=archive.get("after_terminal_days"),
            archive_auto=bool(archive.get("auto", False)),
            resurface=bool(fm.get("resurface", False)),
            sweep_done_after_days=fm.get("sweep_done_after_days"),
            temporary=bool(fm.get("temporary", False)),
            board="daily" if fm.get("board") == "daily" else "brain",
        )


class Brain:
    """Everything static about one brain: root, config, schema, charters, clock."""

    def __init__(self, root: Path | str, now: datetime | None = None):
        self.root = Path(root).resolve()
        self.config = self._load_yaml(Path(SYSTEM_DIR) / "config.yaml")
        self.schema = self._load_yaml(Path(SYSTEM_DIR) / "schema.yaml")
        self.clock = Clock(self.config.get("timezone"), fixed=now)
        self.said = None            # the day the words being read were written; None: today
        self.charters: dict[str, Charter] = {}
        self._load_charters()
        self.by_type = {c.node_type: c for c in self.charters.values()}

    def day_of_words(self):
        """“Tomorrow” counts from the day something was written, not from the day it is filed."""
        return self.said or self.clock.today()

    def reload_charters(self):
        self.charters = {}
        self._load_charters()
        self.by_type = {c.node_type: c for c in self.charters.values()}

    # -- loading -------------------------------------------------------
    def _load_yaml(self, rel: Path) -> dict:
        p = self.root / rel
        if not p.exists():
            raise FileNotFoundError(f"{rel} not found: is {self.root} a brain?")
        return load_yaml(p.read_text(encoding="utf-8")) or {}

    def _load_charters(self):
        order = self.config.get("compartment_order") or []
        found = {}
        for d in sorted(self.root.iterdir()):
            charter_file = d / "_charter.md"
            if d.is_dir() and charter_file.exists():
                fm, _body, err, _ = parse_markdown(charter_file.read_text(encoding="utf-8"))
                if err:
                    raise ValueError(f"{charter_file}: {err}")
                ch = Charter.from_frontmatter(fm, d.name)
                tpl = self.root / SYSTEM_DIR / "templates" / f"{ch.node_type}.md"
                if tpl.exists():
                    ch.body_template = tpl.read_text(encoding="utf-8")
                found[d.name] = ch
        for name in order:
            if name in found:
                self.charters[name] = found.pop(name)
        self.charters.update(found)  # any compartment not in the configured order

    # -- convenience ---------------------------------------------------
    @property
    def tz(self):
        return self.clock.tz

    def path(self, *parts) -> Path:
        return self.root.joinpath(*parts)

    @property
    def relations(self) -> dict:
        return self.schema.get("relations") or {}

    def charter_for_folder(self, folder: str) -> Charter | None:
        return self.charters.get(folder)

    def field_spec(self, charter: Charter | None, name: str) -> dict | None:
        if charter and name in charter.fields:
            return charter.fields[name] or {}
        return (self.schema.get("common_fields") or {}).get(name)
