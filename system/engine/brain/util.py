"""Small shared helpers: YAML without date magic, time, ids, slugs, hashes."""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import time as time_module
import unicodedata
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

# ---------------------------------------------------------------- YAML
# Dates and timestamps stay plain strings in both directions, so a file
# round-trips byte-for-byte and no tool silently converts time zones.

_TS_TAG = "tag:yaml.org,2002:timestamp"


class _Loader(yaml.SafeLoader):
    pass


class _Dumper(yaml.SafeDumper):
    def increase_indent(self, flow=False, indentless=False):  # indent list items under keys
        return super().increase_indent(flow, False)


for _cls in (_Loader, _Dumper):
    _cls.yaml_implicit_resolvers = {
        k: [(tag, rx) for tag, rx in v if tag != _TS_TAG]
        for k, v in _cls.yaml_implicit_resolvers.items()
    }


def load_yaml(text: str):
    return yaml.load(text, Loader=_Loader)


def dump_yaml(data) -> str:
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True,
                     default_flow_style=False, width=1000)


# how the owner starts the engine, for messages and the page
ME = ".\\brain.cmd" if os.name == "nt" else "./brain"


# ---------------------------------------------------------------- time
DATE_RX = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def replace(src, dst, patience: float = 3.0):
    """Put a file in the place of another. Windows refuses while any program is reading the old one (a
    virus scan, Google Drive, another thread), which lasts a moment: so try again for a while."""
    end = time_module.monotonic() + patience
    while True:
        try:
            return os.replace(src, dst)
        except PermissionError:
            if time_module.monotonic() > end:
                raise
            time_module.sleep(0.02)


class ComputerZone(tzinfo):
    """The time zone this computer is set to, summer time included, without having to know its name."""

    def _here(self, dt: datetime) -> datetime:
        try:
            return dt.replace(tzinfo=None).astimezone()
        except (OSError, OverflowError, ValueError):        # long ago: Windows has no local time for it
            return datetime.now().astimezone()

    def utcoffset(self, dt):
        return self._here(dt or datetime.now()).utcoffset()

    def dst(self, dt):
        return None

    def tzname(self, dt):
        return self._here(dt or datetime.now()).tzname()

    def fromutc(self, dt):
        here = dt.replace(tzinfo=timezone.utc).astimezone()
        out = here.replace(tzinfo=self)
        return out if out.utcoffset() == here.utcoffset() else out.replace(fold=1)      # the hour that comes twice in autumn


class Clock:
    """Wall clock in the brain's time zone: the one named in config.yaml, or the computer's own.
    `fixed` pins time for tests and demos."""

    def __init__(self, tz: str | None = None, fixed: datetime | None = None):
        try:
            self.tz = ZoneInfo(tz) if tz else ComputerZone()
        except ZoneInfoNotFoundError:
            raise SystemExit(f"No time zone data for {tz!r}. On Windows run: pip install tzdata") from None
        self.fixed = fixed.astimezone(self.tz) if fixed else None

    def now(self) -> datetime:
        return self.fixed or datetime.now(self.tz).replace(microsecond=0)

    def today(self) -> date:
        return self.now().date()


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def parse_dt(value, tz: tzinfo) -> datetime | None:
    """Parse a date or datetime string (or object) into an aware datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=tz)
    if isinstance(value, date):
        return datetime.combine(value, time(0, 0), tzinfo=tz)
    s = str(value).strip()
    try:
        if DATE_RX.match(s):
            return datetime.combine(date.fromisoformat(s), time(0, 0), tzinfo=tz)
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=tz)
    except ValueError:
        return None


def parse_date(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()[:10]
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def days_between(a: datetime, b: datetime) -> float:
    return (b - a) / timedelta(days=1)


# ---------------------------------------------------------------- ids & names
ID_ALPHABET = "23456789abcdefghjkmnpqrstuvwxyz"  # no 0/o, 1/l/i


def new_id(now: datetime, taken: set[str] | None = None) -> str:
    """Zettelkasten-style id: date + 4 random chars, e.g. 20261212-k3f9."""
    taken = taken or set()
    while True:
        nid = f"{now:%Y%m%d}-" + "".join(secrets.choice(ID_ALPHABET) for _ in range(4))
        if nid not in taken:
            return nid


# Names Windows refuses as file names, whatever the extension.
WINDOWS_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def slugify(text: str, max_len: int = 60) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    text = text[:max_len].rstrip("-") or "untitled"
    return text + "-note" if text in WINDOWS_RESERVED else text


def humanize(stem: str) -> str:
    words = re.sub(r"[-_]+", " ", stem).strip()
    return words[:1].upper() + words[1:] if words else "Untitled"


def text_hash(text: str) -> str:
    norm = text.replace("\r\n", "\n").strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def norm_key(text: str) -> str:
    """Case-, accent- and punctuation-insensitive key for matching names."""
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()
