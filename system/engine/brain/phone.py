"""The owner's phone: who may come in from outside this computer, and what it gets to see. And the PIN, on both.

The page's helper goes on listening to this computer only. Tailscale, a private network
between the owner's own devices, carries the phone's requests to it (`tailscale serve`,
never the public `funnel`). A request from there has to get past all of these:

- it came over that link, for this address, and Tailscale says it is the owner's account
  (Tailscale removes such a header when a visitor sends one, and adds the true one);
- it carries the secret cookie of a phone that was connected with a one-time code shown on
  the computer, and it comes from that same phone;
- a request that changes something comes from the page itself (Origin).

What is private needs the PIN as well: notes marked `sensitive`, day pages, lines marked
`#private` and lines that hold a password or the like. Today's tasks and the habits show
without it and work without the computer (a choice, see DESIGN.md). This file takes them out before anything is sent (`trim`).
The copy a phone keeps for when the computer is out of reach has them locked, with the PIN as the
key (`kept`, lockbox.py), except notes that hold a password or the like: those never go into it.
The lists of what may be sent are lists of what is allowed, so something new in the page's data
stays here until it is added to them.

The page on this computer asks for the same PIN before it shows a private note (`cover`).
That guards the page, not the files, which any program on this
computer can read. The PIN opens one thing at a time: a note, a question, a change.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time

from . import edits, lockbox, pictures, qr
from .model import WIKILINK_RX
from .privacy import SECRET, TAG_RX, truthy
from .proposals import pending_proposals
from .util import iso, parse_dt, replace

STATE = ("system", "state", "phone.json")       # connected phones, the PIN's fingerprint: this computer only, not in git or backups
PORT = 8443                                     # the port of the private address; 443 may be in use for something else
COOKIE = "__Host-brain"
COOKIE_DAYS = 390
CODE_MINUTES, CODE_TRIES = 10, 5
PIN_TRIES, PIN_WAIT = 5, 15 * 60
OPEN_FOR = 5 * 60                               # seconds that private notes stay open after the PIN
SENT = 800                                      # how many things already received are remembered, so nothing arrives twice
FIELDS = {"click": 8_192, "add": 400_000, "change": 400_000, "decide": 1_024, "edit": 2_000_000, "picture": 32_000_000, "ask": 4_096, "backup": 1_024,
          "pair": 256, "unlock": 256, "lock": 256, "forget": 256}
HIDDEN_LINE = "(private line)"


class Locked(Exception):
    """The PIN is needed first. Its argument says for what: a note's id, "ask" or "change"."""


TAILSCALE = (r"C:\Program Files\Tailscale\tailscale.exe", "/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/usr/local/bin/tailscale", "/opt/homebrew/bin/tailscale")
PC = {"id": "pc", "near": True}                 # the page on this computer, asking like a phone does


# ---------------------------------------------------------------- what is remembered on this computer
_file = threading.RLock()                       # one at a time: a file that is being read can't be replaced on Windows


def state(brain) -> dict:
    p = brain.path(*STATE)
    with _file:
        try:
            s = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        except ValueError:
            s = {}
    return s if isinstance(s, dict) else {}


def save(brain, s: dict):
    p = brain.path(*STATE)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    with _file:
        tmp.write_text(json.dumps(s, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        replace(tmp, p)


# ---------------------------------------------------------------- Tailscale
def program() -> str | None:
    return shutil.which("tailscale") or next((p for p in TAILSCALE if os.path.isfile(p)), None)


def tailscale(*args, wait: float = 25) -> str:
    exe = program() or "tailscale"
    quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        r = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=wait, stdin=subprocess.DEVNULL, **quiet)
    except FileNotFoundError:
        raise ValueError("Tailscale is not installed on this computer") from None
    except subprocess.TimeoutExpired:
        raise ValueError("Tailscale did not answer. Open its app on this computer and look there") from None
    if r.returncode:
        raise ValueError("Tailscale said: " + " ".join((r.stderr or r.stdout).split())[:200])
    return r.stdout


def network() -> dict:
    """This computer's private name, the owner's account, and which address belongs to which device."""
    try:
        s = json.loads(tailscale("status", "--json"))
    except ValueError as e:
        raise ValueError(str(e) if "Tailscale" in str(e) else "Tailscale gave an answer I can't read") from None
    me = s.get("Self") or {}
    if s.get("BackendState") != "Running" or not me.get("DNSName"):
        raise ValueError("Tailscale is not connected. Open its app on this computer and sign in")
    owner = ((s.get("User") or {}).get(str(me.get("UserID"))) or {}).get("LoginName")
    if not owner:
        raise ValueError("Tailscale does not say whose computer this is")
    devices = [me, *(s.get("Peer") or {}).values()]
    return {"name": me["DNSName"].rstrip("."), "owner": owner,
            "devices": {ip: {"name": str(d.get("HostName") or "a phone"), "ips": d.get("TailscaleIPs") or []} for d in devices for ip in d.get("TailscaleIPs") or []}}


# ---------------------------------------------------------------- the door
class Phones:
    """Lives as long as the helper does. The code and what is unlocked are never written down."""

    def __init__(self, make_brain):
        self.brain = make_brain()       # only for where the files are, and the clock
        self.lock = threading.RLock()
        self.code = None                # {code, until, tries}
        self.seen: dict[str, object] = {}       # what arrived, should the file refuse to be written
        self.opened: dict[tuple, float] = {}    # {(phone id, what): until}, by the clock that only goes forward

    # ---- on this computer
    def switch_on(self, port: int) -> dict:
        net = network()
        tailscale("serve", "--bg", f"--https={PORT}", f"http://127.0.0.1:{port}")
        with self.lock:
            brain = self.brain
            s = {**state(brain), "on": True, "host": f"{net['name']}:{PORT}", "owner": net["owner"], "port": port}
            save(brain, s)
        return s

    def switch_off(self):
        with self.lock:
            brain = self.brain
            s = state(brain)
            self.code = None
            if s.get("on"):
                save(brain, {**s, "on": False})         # first here: whatever Tailscale says, nobody comes in now
                tailscale("serve", f"--https={PORT}", "off")

    def follow(self, port: int):
        """The helper came back on another port: the private address has to lead there."""
        s = state(self.brain)
        if s.get("on") and s.get("port") != port:
            self.switch_on(port)

    def any(self) -> bool:
        s = state(self.brain)
        return bool(s.get("on") and s.get("devices"))

    def invite(self, port: int) -> dict:
        s = self.switch_on(port)
        code = f"{secrets.randbelow(10 ** 6):06d}"
        with self.lock:
            self.code = {"code": code, "until": time.monotonic() + CODE_MINUTES * 60, "tries": 0}
        address = f"https://{s['host']}/"
        return {"ok": True, "address": address, "code": code, "minutes": CODE_MINUTES, "qr": qr.make(f"{address}#pair={code}")}

    def status(self) -> dict:
        s = state(self.brain)
        with self.lock:
            waiting = bool(self.code and self.code["until"] > time.monotonic())
        return {"ok": True, "on": bool(s.get("on")), "pin": bool(s.get("pin")), "waiting": waiting,
                "devices": [{k: d.get(k) for k in ("id", "name", "since", "seen")} for d in s.get("devices") or []]}

    def drop(self, pid: str):
        with self.lock:
            brain = self.brain
            s = state(brain)
            left = [d for d in s.get("devices") or [] if d["id"] != pid]
            if len(left) == len(s.get("devices") or []):
                raise ValueError("that phone is not connected")
            self.shut({"id": pid})
            save(brain, {**s, "devices": left})

    def set_pin(self, pin: str, old=None, sure=False):
        """The page has to give the old PIN to change it, or the PIN would guard nothing. `sure`: from a terminal."""
        pin = str(pin or "")
        if not re.fullmatch(r"\d{4,12}", pin):
            raise ValueError("a PIN is 4 to 12 digits")
        steps = {(int(b) - int(a)) % 10 for a, b in zip(pin, pin[1:])}
        if len(steps) == 1 and steps <= {0, 1, 9}:
            raise ValueError("that one is too easy to guess, like 1111 or 1234")
        salt = secrets.token_bytes(16)
        with self.lock:
            brain = self.brain
            if state(brain).get("pin") and not sure:
                self._try(old)
            s = state(brain)
            save(brain, {**s, "pin": {"salt": salt.hex(), "hash": _mash(pin, salt)}, "wrong": None, "box": lockbox.make(pin, s.get("box"))})
            self.opened.clear()

    def manage(self, ev: dict, port: int) -> dict:
        """What the page on this computer may do about phones."""
        do = ev.get("do")
        if do == "connect":
            return self.invite(port)
        if do == "drop":
            self.drop(str(ev.get("id") or ""))
        elif do == "pin":
            self.set_pin(ev.get("pin"), ev.get("old"))
        elif do == "off":
            self.switch_off()
        elif do != "status":
            raise ValueError("not something this page can do")
        return self.status()

    # ---- from the phone
    def expects(self, headers) -> bool:
        """Did this come over the private link, from the owner's own account?"""
        s = state(self.brain)
        return bool(s.get("on") and s.get("owner")) and headers.get("Host") == s.get("host") \
            and hmac.compare_digest(str(headers.get("Tailscale-User-Login") or "").encode(), s["owner"].encode())

    @staticmethod
    def _from(headers) -> str:
        return str(headers.get("X-Forwarded-For") or "").split(",")[-1].strip()

    def pair(self, headers, code) -> str:
        """The one-time code for a phone's own secret. It works once, for ten minutes, for five tries."""
        with self.lock:
            c = self.code
            if c is None or c["until"] < time.monotonic() or c["tries"] >= CODE_TRIES:
                self.code = None
                raise ValueError("there is no code to use right now. Ask for a new one on your computer, under Sync")
            c["tries"] += 1
            if not hmac.compare_digest(re.sub(r"\D", "", str(code or "")).encode(), c["code"].encode()):
                raise ValueError("that is not the code on your computer")
            where = network()["devices"].get(self._from(headers))
            if where is None:
                raise ValueError("Tailscale does not know this phone")
            token, brain = secrets.token_urlsafe(32), self.brain
            s, now = state(brain), iso(brain.clock.now())
            new = {"id": secrets.token_hex(4), "name": where["name"][:60], "ips": where["ips"], "hash": _sum(token), "since": now, "seen": now}
            devices = [d for d in s.get("devices") or [] if not set(d.get("ips") or []) & set(where["ips"])]      # the same phone again
            save(brain, {**s, "devices": [*devices, new]})
            self.code = None                    # used up only now that the phone is really connected
            return token

    def device(self, headers) -> dict | None:
        """The connected phone this comes from, or None."""
        m = re.search(rf"(?:^|;\s*){re.escape(COOKIE)}=([\w-]+)", str(headers.get("Cookie") or ""))
        if not m:
            return None
        mine, ip = _sum(m.group(1)), self._from(headers)
        with self.lock:
            brain = self.brain
            s = state(brain)
            for d in s.get("devices") or []:
                if hmac.compare_digest(d["hash"], mine) and ip in d["ips"]:
                    now = brain.clock.now()
                    last = parse_dt(d.get("seen"), brain.tz)
                    if last is None or (now - last).total_seconds() > 120:
                        d["seen"] = iso(now)
                        save(brain, s)
                    return d
        return None

    def _try(self, pin):
        """Raises unless this is the PIN. Five wrong tries, wherever they were made: fifteen minutes' wait."""
        with self.lock:
            brain = self.brain
            s, now = state(brain), time.time()
            if not s.get("pin"):
                raise ValueError("there is no PIN yet. Choose one on your computer, under Sync")
            wrong = s.get("wrong") or {"n": 0, "until": 0}
            if wrong["until"] > now:
                raise ValueError(f"too many wrong tries. Wait {max(1, round((wrong['until'] - now) / 60))} minutes")
            if hmac.compare_digest(_mash(str(pin or ""), bytes.fromhex(s["pin"]["salt"])), s["pin"]["hash"]):
                if s.get("wrong"):
                    save(brain, {**s, "wrong": None})
                return
            n = wrong["n"] + 1
            save(brain, {**s, "wrong": {"n": 0, "until": now + PIN_WAIT} if n >= PIN_TRIES else {"n": n, "until": 0}})
            left = PIN_TRIES - n
            raise ValueError("wrong PIN. " + (f"{left} more {'tries' if left > 1 else 'try'}" if left > 0 else f"Wait {PIN_WAIT // 60} minutes"))

    def unlock(self, d: dict, pin, what) -> dict:
        """The PIN opens one thing on one device, for five minutes."""
        what = str(what or "")[:80]
        if not what:
            raise ValueError("it is not clear what to open")
        with self.lock:
            self._try(pin)
            s = state(self.brain)
            if not s.get("box"):                # a PIN from before the phone kept private notes: from now on it does
                save(self.brain, {**s, "box": lockbox.make(str(pin))})
            self.opened[(d["id"], what)] = time.monotonic() + OPEN_FOR
            return {"ok": True, "for": OPEN_FOR}

    def shut(self, d: dict, what=None):
        """Close one thing again, or everything."""
        with self.lock:
            for k in [k for k in self.opened if k[0] == d["id"] and (what is None or k[1] == what)]:
                self.opened.pop(k)

    def has_pin(self) -> bool:
        return bool(state(self.brain).get("pin"))

    def is_open(self, d: dict, what: str) -> int:
        """How many seconds this stays open on this device; 0 when it is shut."""
        if d.get("near") and not self.has_pin():
            return OPEN_FOR                     # on this computer the PIN counts from the moment there is one
        with self.lock:
            left = self.opened.get((d["id"], what), 0) - time.monotonic()
            if left <= 0:
                self.opened.pop((d["id"], what), None)
                return 0
            return int(left) + 1

    def need_open(self, d: dict, what: str):
        """Raises unless the PIN was given for this a short while ago; using it keeps it open."""
        with self.lock:
            if not self.is_open(d, what):
                raise Locked(what)
            self.opened[(d["id"], what)] = time.monotonic() + OPEN_FOR

    # ---- what a phone sent once is not taken twice
    def had(self, sid) -> object | None:
        return self.seen.get(str(sid), (state(self.brain).get("sent") or {}).get(str(sid))) if sid else None

    def note(self, sid, what):
        if not sid:
            return
        with self.lock:
            brain = self.brain
            s = state(brain)
            sent = {**(s.get("sent") or {}), str(sid)[:60]: what}
            self.seen[str(sid)[:60]] = what
            try:
                save(brain, {**s, "sent": dict(list(sent.items())[-SENT:])})
            except OSError:                     # it was saved: an error here would only make the phone send it again
                return
            self.seen.pop(str(sid)[:60], None)


def _sum(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _mash(pin: str, salt: bytes) -> str:
    return hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 15, r=8, p=1, maxmem=2 ** 26).hex()


# ---------------------------------------------------------------- what a phone may see
def is_shut(vault, n, far=True) -> bool:
    """The whole note needs the PIN. `far`: on the phone, where day pages do too."""
    ch = vault.charter(n)
    return truthy(n.fm.get("sensitive")) or ch is None or far and ch.temporary


def holds(vault, n, far=True) -> bool:
    """Its pictures need the PIN as well. The pictures of a private note show, and only its words stay shut: a choice, see
    DESIGN.md. Not beside a password or the like, which a picture may well show, and not a day page's on the phone. If the
    pictures of all your private notes should wait for the PIN: return is_shut(vault, n, far)."""
    ch = vault.charter(n)
    return is_shut(vault, n, far) and (ch is None or ch.temporary or bool(SECRET.search(n.title + "\n" + n.body)))


def _secret(text) -> bool:
    return bool(TAG_RX.search(str(text)) or SECRET.search(str(text)))


def needs(vault, nid, far=True) -> str | None:
    """What the PIN has to open before this note as a whole is read or changed; None: nothing."""
    n = vault.by_id.get(str(nid or ""))
    if n is None:
        return None                             # it will be refused for a reason that can be shown
    return n.id if is_shut(vault, n, far) or far and (any(_secret(l) for l in n.body.split("\n")) or _secret(n.title)) else None


def _lines(text: str) -> tuple[str, int]:
    """The text with every private line covered, and how many there were."""
    out, count = [], 0
    for line in str(text or "").split("\n"):
        if _secret(line):
            line, count = re.match(r"\s*(?:(?:[-*•]|\d+[.)])\s+)?", line).group(0) + HIDDEN_LINE, count + 1
        out.append(line)
    return "\n".join(out), count


NODE = ("id", "title", "type", "kind", "status", "board", "shelf", "area", "tags", "updated", "done", "total", "fin", "arch", "raw", "src", "out", "back", "names", "pics", "bare")
SHUT_NODE = ("id", "title", "type", "kind", "status", "board", "shelf", "area", "updated", "fin", "arch", "raw", "out", "back")        # and its pictures: holds()
PRIVATE_TASK = {"text": "Something private", "raw": "", "tick": False, "hid": True}
HABIT = ("id", "title", "dots", "at", "due", "week", "state", "sum", "star", "run", "focus", "past", "more", "tip")
TASK = ("text", "raw", "id", "tick", "late", "hid")
PLAIN = ("today", "made", "areas", "kinds", "hidden", "shelves", "ai")
pick = lambda rec, keys: {k: rec[k] for k in keys if k in rec}


def _touches(brain, vault) -> dict[str, set]:
    """{suggestion: the notes it is about}"""
    return {str(p.get("proposal")): {str(op[k]) for op in p.get("ops") or [] if isinstance(op, dict) for k in ("node", "to", "by") if op.get(k)}
            for p in pending_proposals(brain, vault)}


def _covered(p: dict, keys) -> dict:
    return {**pick(p, keys), "why": "A change to a private note", "hid": True, **({"ops": []} if "ops" in p else {})}


def cover(data: dict, vault) -> dict:
    """The page's data for this computer once there is a PIN: the text of private notes is not in it. `cov` marks where it was,
    and `held` that the pictures wait for the PIN too."""
    shut = {n.id for n in vault.nodes if is_shut(vault, n, far=False)}
    about, waits = _touches(vault.brain, vault), data["waiting"]
    mine = lambda p, keys: _covered(p, keys) if about.get(p["id"], set()) & shut else p
    return {**data, "nodes": [{**{k: v for k, v in n.items() if k not in ("body", "names", "bare") and not (k == "pics" and n.get("held"))}, "cov": True} if n["id"] in shut or n.get("sens") else n for n in data["nodes"]],
            "day": {**data["day"], "tasks": [{**t, **PRIVATE_TASK} if t.get("id") in shut else t for t in data["day"]["tasks"]]},
            "waiting": {**waits, "props": [mine(p, ("id", "by")) for p in waits["props"]], "later": [mine(p, ("id", "until")) for p in waits["later"]]}}


def _for_editing(vault, nid, hidden) -> dict:
    """What the phone needs to change this note without the computer. Not for raw material, nor when something in it needs the PIN."""
    n = vault.by_id[nid]
    if hidden or n.archived or vault.charter(n).raw or _secret(n.title):
        return {}
    return {"was": edits.version(n), **({"often": edits.often(n)} if n.type == "habit" else {})}


def trim(data: dict, vault) -> dict:
    """The page's data for a phone, with everything private taken out. `sens` marks what the PIN would show."""
    known = {n.id: is_shut(vault, n) for n in vault.nodes}
    shut = lambda i: known.get(str(i), True)            # a note this cannot find is not shown either
    nodes = []
    for n in data["nodes"]:
        if shut(n["id"]) or n.get("sens"):
            about = vault.by_id.get(n["id"])
            nodes.append({**pick(n, SHUT_NODE), "sens": True, "cov": True, **({"held": True} if about is None or holds(vault, about) else pick(n, ("pics",)))})
            continue
        body, count = _lines(n.get("body", ""))
        nodes.append({**pick(n, NODE), **({"body": body} if body else {}), **({"hid": count} if count else {}), "title": _lines(n["title"])[0], **_for_editing(vault, n["id"], count)})
    day = data["day"]
    tasks = [{**pick(t, TASK), **PRIVATE_TASK} if _secret(t["raw"]) or t.get("id") != day["page"] and shut(t.get("id")) else pick(t, TASK) for t in day["tasks"]]
    about, waits = _touches(vault.brain, vault), data["waiting"]
    private = lambda p: p.get("hid") or p["id"] not in about or any(shut(i) for i in about[p["id"]] if i in known) or any(o.get("node") and shut(o["node"]) for o in p.get("ops") or [])
    show = lambda p, keys: _covered(p, keys) if private(p) \
        else {**pick(p, keys), "why": _lines(p["why"])[0], **({"ops": [{k: _lines(v)[0] if isinstance(v, str) else v for k, v in pick(o, ("do", "node", "say", "before", "after", "title")).items()} for o in p["ops"]]} if "ops" in p else {})}
    week, today = data["week"], day["page"]
    asked = [pick(a, ("key", "id", "kind", "title", "why", "answers", "text")) for a in week.get("asks") or [] if not (a["id"] != today and shut(a["id"])) and not any(_secret(a.get(k, "")) for k in ("title", "why", "text"))]
    week = {**pick(week, ("at", "next", "over")), **({} if week.get("over") else {"asks": asked, "sum": pick(week["sum"], ("tasks", "before", "habits", "new")), **({"old": pick(week["old"], ("id", "since"))} if week.get("old") and not shut(week["old"]["id"]) else {})})}
    return {
        **pick(data, PLAIN), "week": week, "root": "", "nodes": nodes, "statuses": {c.node_type: c.statuses for c in vault.brain.charters.values() if c.node_type not in ("day", "area")}, "backup": pick(data["backup"], ("ready", "at", "late", "problem", "off")), "live": pick(data["live"], ("on", "at", "last", "problem")),
        "day": {"page": day["page"], "tasks": tasks, "schedule": [pick(s, ("at", "title", "id")) for s in day["schedule"]],
                "habits": [{**pick(x, HABIT), **({"tip": ""} if shut(x["id"]) else {})} for x in day["habits"]]},
        "waiting": {"props": [show(p, ("id", "by")) for p in waits["props"]], "later": [show(p, ("id", "until")) for p in waits["later"]], "more": waits["more"],
                    "calls": [{**pick(c, ("id", "title")), "say": "This private note needs a look. Open it on your computer." if c.get("id") and shut(c["id"]) else _lines(c["say"])[0]} for c in waits["calls"]]},
    }


def _packed(vault, n, box) -> dict | None:
    """A note as the phone locks it away: what the PIN shows, and what changing it takes. None: it holds a password or
    the like, and a short PIN is too weak a lock for that."""
    from .ui import clean_body
    if SECRET.search(n.title + "\n" + n.body):
        return None
    fixed = n.archived or vault.charter(n) is None or vault.charter(n).raw
    return {"body": clean_body(n), "private": truthy(n.fm.get("sensitive")), "tags": [str(t) for t in n.fm.get("tags") or []],
            "pics": [[*p, lockbox.mark(box, p[0])] for p in pictures.of(vault.brain, n)] if holds(vault, n) else [],
            **({} if fixed else {"was": edits.version(n)}), **({"often": edits.often(n)} if n.type == "habit" else {})}


def _locked_pictures(vault, box) -> dict[str, str]:
    """{mark: name} of the pictures a phone keeps locked, like the words of their notes. A mark says nothing about one."""
    return {lockbox.mark(box, name): name for n in vault.live() if vault.charter(n) and holds(vault, n) and not vault.charter(n).raw and _packed(vault, n, box)
            for name in pictures.named(n)}


def kept(trimmed: dict, vault=None, box: dict | None = None) -> dict:
    """The copy a phone keeps for when this computer is out of reach. What is private is locked in it, and only its names show, as
    when the computer is there. Before a PIN was ever given there is no lock: then private notes are not in it at all."""
    if box:
        waits = trimmed["waiting"]
        notes = {n["id"]: _packed(vault, vault.by_id[n["id"]], box) for n in trimmed["nodes"] if (n.get("cov") or n.get("hid")) and n["id"] in vault.by_id}
        return {**trimmed, "copy": True, "box": lockbox.pack(box, {i: n for i, n in notes.items() if n}), "sealed": sorted(p[3] for n in notes.values() if n for p in n["pics"]),
                "waiting": {**waits, "props": [p for p in waits["props"] if not p.get("hid")], "later": [p for p in waits["later"] if not p.get("hid")]}}
    gone = {n["id"]: n["title"] for n in trimmed["nodes"] if n.get("sens")}
    names = [t for i, t in gone.items()]
    here = lambda pairs: [p for p in pairs if p[0] not in gone]
    nodes = []
    for n in trimmed["nodes"]:
        if n["id"] in gone:
            continue
        n = dict(n)
        for k in ("out", "back"):
            if k in n:
                n[k] = here(n[k])
        away = {w for w, i in (n.get("names") or {}).items() if i in gone}
        if away:
            n["body"] = WIKILINK_RX.sub(lambda m: "(a private note)" if _target(m.group(0)) in away else m.group(0), n["body"])
            n["names"] = {w: i for w, i in n["names"].items() if w not in away}
        nodes.append(n)
    day, w = trimmed["day"], trimmed["waiting"]
    return {**trimmed, "nodes": nodes, "copy": True,
            "day": {**day, "tasks": [t for t in day["tasks"] if not t.get("hid")], "habits": [x for x in day["habits"] if x["id"] not in gone],
                    "schedule": [s for s in day["schedule"] if s["id"] not in gone]},
            "waiting": {**w, "props": [p for p in w["props"] if not p.get("hid")], "later": [p for p in w["later"] if not p.get("hid")],
                        "calls": [c for c in w["calls"] if c.get("id") not in gone and not any(t and t in c["say"] for t in names)]}}


def _target(link: str) -> str:
    return re.sub(r"^!?\[\[", "", link).rstrip("]").split("|")[0].split("#")[0].strip()


# ---------------------------------------------------------------- what a phone, and the page on this computer, may do
def answer(phones: Phones, keeper, d: dict, where: str, ev: dict | None):
    """One request from a connected phone, or from the page on this computer (`d` is PC). Returns what to
    send: a dict, or ready JSON as bytes. None: there is no such thing here."""
    far = not d.get("near")

    def guard(what):
        if what:
            phones.need_open(d, what)
    if ev is None:
        if where == "data" and not far:
            return keeper.data()
        if where in ("data", "keep") and far:
            return keeper.for_phone(kept_copy=where == "keep")
        if where == "v":
            return {"v": keeper.fresh(), "code": keeper.code}
        kind, _, nid = where.partition("/")
        if kind == "picture" and nid:
            return _picture(phones, keeper, d, nid, far)
        if kind == "sealed" and nid and far:    # a private picture for the phone's copy: only the PIN opens it, there
            return keeper.peek(lambda v: _sealed(v, state(phones.brain).get("box"), nid))
        if kind == "filed" and nid:
            r = keeper.filed(nid)
            if far:                             # where it went may be a private note: not even its name goes over
                hidden = keeper.peek(lambda v: {t["node"] for t in r["told"] if t.get("node") in v.by_id and is_shut(v, v.by_id[t["node"]], far)
                                                and v.by_id[t["node"]].type != "day"})
                r = {**r, "told": [{"say": "Added to a private note", "node": None} if t.get("node") in hidden and not t.get("private")
                                   and t["say"].startswith(("Added", "“")) else t for t in r["told"]]}
            return r
        if kind == "note" and nid:              # for the editor
            guard(keeper.peek(lambda v: needs(v, nid, far)))
            return keeper.load(nid)
        if kind == "private" and nid:           # what the PIN shows: a note's text, or a suggestion about one
            what = keeper.peek(lambda v: needs(v, nid, far)) or nid
            guard(what)
            return {**keeper.private(nid), "for": what}
        return None

    if where == "unlock":
        return phones.unlock(d, ev.get("pin"), ev.get("for"))
    if where == "lock":
        phones.shut(d, ev.get("for"))
        return {"ok": True}
    if where == "forget" and far:
        phones.drop(d["id"])
        return {"ok": True}
    if where == "backup":
        return keeper.backup()
    if where in ("add", "click"):
        before = phones.had(ev.get("id")) if far else None
        if before is not None:
            return {"ok": True, "again": True, **({"id": before} if isinstance(before, str) else {})}
        if where == "add":
            r = keeper.add(ev.get("text"), at=ev.get("at"))
        else:
            do, nid = ev.get("do"), str(ev.get("node") or "")
            if do == "open":                    # “not private” would open it for good
                guard(keeper.peek(lambda v: needs(v, nid, far)) or (nid if far else None))
            elif do in ("tick", "own") and nid:          # adding needs no PIN: it shows nothing
                guard(keeper.peek(lambda v: nid if nid in v.by_id and is_shut(v, v.by_id[nid], far) else None))
            if far:
                keeper.fresh()                  # it may have waited since yesterday: the new day comes first
            version = lambda: keeper.peek(lambda v: _for_editing(v, nid, 0).get("was") if nid in v.by_id and not needs(v, nid) else None) if far and nid else None
            was = version()
            r = keeper.click(ev)
            if far and nid and r["ok"]:         # the phone may change this note later without the computer: from which version?
                r["hash"], r["from"] = version(), was
        if far:                                 # a click that could not be applied will not work the second time either
            phones.note(ev.get("id"), r["id"] if where == "add" else True)
        return r
    if where == "picture":
        before, nid = phones.had(ev.get("id")) if far else None, str(ev.get("node") or "")
        if before is not None:
            return {"ok": True, "again": True, **({"id": before} if isinstance(before, str) else {})}
        shut = nid and keeper.peek(lambda v: nid in v.by_id and holds(v, v.by_id[nid], far))
        if shut and ev.get("do") != "add":      # adding needs no PIN: it shows nothing
            guard(nid)
        r = keeper.picture(ev)
        if shut and not phones.is_open(d, nid):
            r = {k: v for k, v in r.items() if k not in ("pics", "names")}
        if far:
            phones.note(ev.get("id"), r.get("id") or True)
        return r
    if where == "edit":
        if not far:
            guard(keeper.peek(lambda v: needs(v, ev.get("node"), far)))
            return keeper.edit(ev)
        if phones.had(ev.get("id")) is not None:        # it was saved, only the answer got lost
            return {"ok": True, "again": True}
        if ev.get("sealed"):                    # made without the computer, after the PIN: nobody else could have sealed it
            ev = lockbox.change(state(phones.brain).get("box"), ev)
        else:
            guard(keeper.peek(lambda v: needs(v, ev.get("node"))))
        before = phones.had(ev.get("prev"))     # an earlier change to the same note that arrived after all: this one builds on it
        if isinstance(before, str):
            ev = {**ev, "was": before}
        if ev.get("over") is True:              # the owner chose the phone's version: the other one stays in the history
            keeper.checkpoint()
        try:
            r = keeper.edit(ev)
        except ValueError as e:
            if str(e) != edits.CHANGED:
                raise
            if keeper.peek(lambda v: _same(v, ev)):
                r = {"ok": True, "again": True}     # both say the same by now: nothing to choose
            else:
                both = keeper.peek(lambda v: _both(v, ev))
                if both is None:
                    return {"ok": False, "clash": True, "why": str(e)}
                r = keeper.edit({**ev, **both})
                phones.note(ev.get("id"), True)     # the page is not what the phone thinks it is: a next change is put together again
                return r
        phones.note(ev.get("id"), keeper.peek(lambda v: edits.version(v.by_id[str(ev["node"])])))
        return r
    if where == "decide":
        def hot(v):
            ids = _touches(v.brain, v).get(str(ev.get("id")))
            return far if ids is None else any(i in v.by_id and is_shut(v, v.by_id[i], far) for i in ids)
        guard(str(ev.get("id")) if keeper.peek(hot) else None)
        return keeper.decide(ev)
    if where == "ask":
        if ev.get("private") is True:
            guard("ask")
        return keeper.ask(ev, far=far, shut=ev.get("private") is not True and (far or phones.has_pin()))
    if where == "change":
        rows, private = ev.get("rows"), lambda v, r: _hot_row(v, r, far)
        if isinstance(rows, list) and keeper.peek(lambda v: any(private(v, r) for r in rows if isinstance(r, dict))):
            guard("change")
        r = keeper.change(ev)
        if rows is None and ev.get("undo") is None and r.get("rows") and not phones.is_open(d, "change"):
            show = keeper.peek(lambda v: [x for x in r["rows"] if not (private(v, x) or far and (x.get("private") or _secret(x.get("text") or "")))])
            r = {**r, "rows": show, "hid": len(r["rows"]) - len(show)}
        return r
    return None


def _picture(phones, keeper, d, name, far):
    """(bytes, kind, headers), or None. One that is only on notes that hold theirs back needs the PIN of one of them, given a moment ago."""
    on = [(nid, away if far else here) for nid, away, here in keeper.on(name)]
    p = pictures.file(phones.brain, name) if on else None
    if p is None:
        return None
    free = any(not shut for _, shut in on)
    if not free:
        phones.need_open(d, next((nid for nid, _ in on if phones.is_open(d, nid)), on[0][0]))
    # the phone's worker keeps the free ones (sw.js); on this computer the browser may, since the file is there anyway
    return p.read_bytes(), pictures.KINDS[p.suffix[1:]], {"X_Keep": "1"} if free and far else {"Cache_Control": "private, max-age=31536000, immutable"} if free else {}


def _sealed(vault, box, mark):
    name = _locked_pictures(vault, box).get(mark) if box else None
    p = pictures.file(vault.brain, pictures.small(name)) if name else None
    return {"ok": True, "sealed": lockbox.seal(bytes.fromhex(box["key"]), p.read_bytes(), "picture:" + mark), "kind": pictures.KINDS[p.suffix[1:]]} if p else None


def _same(vault, ev) -> bool:
    from .ui import clean_body
    n = vault.by_id.get(str(ev.get("node") or ""))
    return n is not None and not ev.get("set") and str(ev.get("title") or "").strip() == n.title and str(ev.get("text") or "").strip() == clean_body(n).strip()


def _both(vault, ev) -> dict | None:
    """A day page changes by itself: a tick is written there, and the day is closed. A change to other lines goes in beside that."""
    from .ui import clean_body
    n = vault.by_id.get(str(ev.get("node") or ""))
    if n is None or n.type != "day" or n.archived or not isinstance(ev.get("base"), str):
        return None
    text = edits.merge(ev["base"], str(ev.get("text") or ""), clean_body(n))
    return None if text is None else {"was": edits.version(n), "text": text}


def _hot_row(vault, r, far) -> bool:
    n = vault.by_id.get(str(r.get("node") or ""))
    if n is None:
        return False                            # it will be refused for a reason that can be shown
    if is_shut(vault, n, far) or far and r.get("kind") in ("note", "title") and needs(vault, n.id):
        return True
    lines, i = n.body.split("\n"), r.get("line")
    return far and (_secret(r.get("old") or "") or isinstance(i, int) and 0 <= i < len(lines) and _secret(lines[i]))
