"""The page's helper: a tiny local program that lets the visual page save.

`brain ui` starts it in the background and opens the page through it. It answers
only this computer (127.0.0.1), saves what you click, add and edit, rebuilds the page when a
file changes (so an edit in Obsidian shows up by itself), and stops on its own
some time after the page is closed. Nothing goes online; Python's standard
library only.

Any website open in the browser could try to talk to a program on this computer,
and the page holds private notes, so every request has to get past all of these:

- the address contains a random key that only this brain's files know;
- the Host header must be this address (a web address pointed at 127.0.0.1 fails);
- a request that changes something must come from the page itself (Origin) and be
  small JSON; nothing is shared across origins, and no other page may frame it.

The owner's phone comes in by another door with its own locks: phone.py.

A click can only be one of the things clicks.py knows; edits.py decides what an edit
may touch. Asking an AI takes seconds, so it never happens while the brain is locked:
something added is saved first and filed a moment later, and the page waits for that.
"""
from __future__ import annotations

import gzip
import hashlib
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

from . import ai, ask as asking, backup, change, clicks, days, derive, edits, homes, phone, pictures, privacy, proposals, ui
from .journal import Journal, commit
from .lint import lint
from .lock import turn, writing
from .ui import PAGE, Page
from .util import ME, parse_dt
from .vault import Vault

STATE = ("system", "state", "helper.json")      # {port, key}: private to this computer, not in git
LOG = ("system", "state", "helper.log")
HOST = "127.0.0.1"
PORT = 8377
MAX_BODY = {"click": 8_192, "add": 400_000, "change": 400_000, "decide": 1_024, "edit": 2_000_000, "picture": 32_000_000, "ask": 4_096, "backup": 1_024, "bye": 1_024, "stop": 1_024, "phone": 1_024, "unlock": 256, "lock": 256}
SPILL = 8_000_000           # how much of a refused message is read to its end, so that the page hears why
TICK = 10                   # seconds between idle checks
IDLE_TICKS = 180            # 30 minutes without a request: stop (ticks, so a sleeping laptop does not count)
PHONE_TICKS = 4320          # with a phone connected: 12 hours after the last request
ALWAYS = float("inf")       # live (live.py): it stays until the computer goes off
BYE_TICKS = 6               # the page said it was closed: stop after a minute
FILING_WAIT = 150           # seconds the page waits to hear where something went
DATA_RX = re.compile(rb'<script id="data" type="application/json">(.*?)</script>', re.DOTALL)
FORWARDED = ("Tailscale-User-Login", "X-Forwarded-For", "X-Forwarded-Host", "Forwarded")     # came through something else: not from this computer
UNDOS = 10                  # changes that can still be taken back with one click
REREAD = 300                # seconds between tries to read what the AI on this computer could not read yet
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
           "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
           "Cross-Origin-Opener-Policy": "same-origin"}


def code_version() -> str:
    """Changes when the engine's own files change, so an old helper is replaced."""
    here = Path(__file__).parent
    stamp = [(p.name, p.stat().st_mtime_ns) for p in sorted([*here.glob("*.py"), *here.glob("page/*")])]
    return hashlib.sha256(repr(stamp).encode()).hexdigest()[:12]


def settings(brain) -> dict:
    """The port and the secret key. Made once, then kept, so a bookmark keeps working."""
    p = brain.path(*STATE)
    data = {}
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            pass
    if not isinstance(data.get("key"), str) or len(data["key"]) < 20:
        data = {"port": int((brain.config.get("page") or {}).get("port", PORT)), "key": secrets.token_urlsafe(24)}
        save_settings(brain, data)
    return data


def save_settings(brain, data):
    p = brain.path(*STATE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data) + "\n", encoding="utf-8", newline="\n")


def address(s) -> str:
    return f"http://{HOST}:{s['port']}/{s['key']}/"


# ---------------------------------------------------------------- the work
class Keeper:
    """Owns the brain while the helper runs: applies clicks, keeps the page fresh."""

    def __init__(self, make_brain):
        self.make_brain = make_brain        # a fresh Brain each time: the date and the settings may have changed
        self.code = code_version()
        self.version = secrets.token_hex(4)
        self.sig = None
        self.day = None
        self.stale = threading.Event()      # clicks applied, page file not rebuilt yet
        self.uncommitted = 0
        self.lock = threading.RLock()
        self.filing: dict[str, dict] = {}   # {capture id: {done: Event, told or why}}
        self.back: dict[str, list] = {}     # how to undo the last few changes; gone when the helper stops (git has them)
        self.shown = None                   # which picture is on which note: (the files' state, when it was looked at, {name: notes})
        self.read_at = None                 # what the search index and the privacy check last saw, and when

    def signature(self, brain) -> str:
        """Names, times and sizes of every file the page is made from."""
        out = []
        folders = [brain.path(c) for c in brain.charters] + [brain.path("system", "proposals", "pending")]
        files = [brain.path("system", "config.yaml"), brain.path("system", "taxonomy.yaml"), brain.path(*backup.STATE), brain.path("system", "state", "live.json")]
        for f in folders:
            files += f.rglob("*.md") if f.exists() else []
        for p in files:
            try:
                st = p.stat()
                out.append((str(p), st.st_mtime_ns, st.st_size))
            except OSError:
                continue
        pin = phone.state(brain)
        out.append(("pin", bool(pin.get("pin")), (pin.get("box") or {}).get("id")))      # with the first PIN, private text leaves the page; a new one locks the phone's copy anew
        return hashlib.sha256(repr(sorted(map(str, out))).encode()).hexdigest()

    def rebuild(self, brain):
        journal, sig = Journal(brain), self.signature(brain)    # taken before reading: what changes meanwhile shows at the next look
        vault = Vault(brain)
        vault.sync_registry(journal)
        clicked = clicks.consume(vault, journal)["applied"]
        if days.enabled(brain) and days.open_today(vault, journal) or clicked:
            sig = self.signature(brain)                         # these changes are ours
            vault.reload()
            vault.sync_registry(journal)
        derive.generate(vault, lint(vault), journal)
        self.stale.clear()
        self.sig, self.day = sig, brain.clock.today()

    def fresh(self) -> str:
        """Rebuild if a file or the date changed behind the page's back. Returns the version:
        a new one tells an open page to load again."""
        with self.lock:
            brain = self.make_brain()
            changed = self.sig is None or brain.clock.today() != self.day or self.signature(brain) != self.sig
            if changed or self.stale.is_set():
                with writing(brain):
                    self.rebuild(brain)
                if changed:
                    self.version = secrets.token_hex(4)
            return self.version

    def page(self) -> bytes:
        with self.lock:
            v = self.fresh()
            html = self.make_brain().path(*PAGE.split("/")).read_bytes()
            mark = f'<html data-v="{v}" data-code="{self.code}" '.encode()       # which version this is, made by which code
            return html.replace(b"<html ", mark, 1).replace(b"<head>", b'<head><link rel="icon" href="icon-192.png">', 1)     # only here: the file on its own loads nothing

    def data(self) -> bytes:
        """What an open page needs to show everything as it is now, without loading again."""
        with self.lock:
            v = self.fresh()
            found = DATA_RX.search(self.make_brain().path(*PAGE.split("/")).read_bytes())
            return f'{{"v":"{v}","code":"{self.code}","data":'.encode() + found.group(1) + b"}"

    # ---- for the phone (phone.py): the same work, with what is private taken out first
    def for_phone(self, kept_copy=False) -> bytes:
        with self.lock:
            v = self.fresh()
            brain = self.make_brain()
            full = json.loads(DATA_RX.search(brain.path(*PAGE.split("/")).read_bytes()).group(1))
            with writing(brain):
                vault = Vault(brain)
                data = phone.trim(full, vault)
                if kept_copy:
                    data = phone.kept(data, vault, phone.state(brain).get("box"))
            return json.dumps({"v": v, "code": self.code, "data": data}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def checkpoint(self):
        """Everything as it is now goes into the history, before something is overwritten."""
        with self.lock:
            brain = self.make_brain()
            with writing(brain):
                commit(brain, "brain: as it was, before the phone's version of a note", actor="engine")

    def peek(self, look):
        """Look something up in the notes, changing nothing."""
        with self.lock:
            brain = self.make_brain()
            with writing(brain):
                return look(Vault(brain))

    def private(self, nid) -> dict:
        """What the PIN shows: a note's whole text, or a suggestion about a private note."""
        n = self.peek(lambda v: v.by_id.get(nid))
        if n is not None:
            return {"ok": True, "body": ui.clean_body(n), "pics": pictures.of(self.make_brain(), n)}
        with self.lock:
            brain = self.make_brain()
            with writing(brain):
                waits = self._page(brain, Journal(brain)).waiting()
        p = next((p for p in [*waits["props"], *waits["later"]] if p["id"] == nid), None)
        if p is None:
            raise ValueError("it is not there any more")
        return {"ok": True, "why": p["why"], "ops": p.get("ops") or []}

    def click(self, ev) -> dict:
        """Save one click and apply it. The page file itself is rebuilt a moment later."""
        with self.lock:
            self.shown = None
            brain = self.make_brain()
            outside, was = self.sig is not None and self.signature(brain) != self.sig, self.version
            with writing(brain):
                clicks.record(brain, ev)
                journal = Journal(brain)
                vault = Vault(brain)
                vault.sync_registry(journal)
                report = clicks.consume(vault, journal)
            self.stale.set()
            self.uncommitted += 1
            if not outside:                 # new to every other open page; the one that clicked already shows it
                self.sig, self.version = self.signature(brain), secrets.token_hex(4)
            if report["failed"]:
                return {"ok": False, "why": report["failed"][-1]}
            return {"ok": True, "did": report["did"][-1] if report["did"] else {}, **({} if outside else {"was": was, "v": self.version})}

    def _changed(self, brain):
        """Something the open page does not show yet: it has to load again."""
        self.stale.set()
        self.uncommitted += 1
        self.shown = None
        self.sig, self.version = self.signature(brain), secrets.token_hex(4)

    def _page(self, brain, journal) -> Page:
        vault = Vault(brain)
        vault.sync_registry(journal)
        return Page(derive.Deriver(vault, [], journal))

    def add(self, text, at=None) -> dict:
        """Save anything at once, then file it in the background, exactly as `brain add` does."""
        text = str(text or "").replace("\r\n", "\n").replace("\0", "").strip()
        if not text:
            raise ValueError("there is nothing to add yet")
        with self.lock:
            brain = self.make_brain()
            with writing(brain):
                nid, _, _ = edits.capture(Vault(brain), Journal(brain), text, file_it=False, at=parse_dt(at, brain.tz))
            self._changed(brain)
        return self._place(nid)

    def _place(self, nid) -> dict:
        job = self.filing[nid] = {"done": threading.Event()}
        threading.Thread(target=self._file, args=(nid, job), daemon=True).start()
        return {"ok": True, "id": nid}

    # ---- pictures (pictures.py)
    def picture(self, ev) -> dict:
        with self.lock:
            brain = self.make_brain()
            with writing(brain):
                vault = Vault(brain)
                did = pictures.change(vault, Journal(brain), ev)
                n = vault.by_id.get(did.get("node"))
                if n is not None:
                    did["pics"] = pictures.of(brain, n)
            self._changed(brain)
        return self._place(did["capture"]) if did.get("capture") else {"ok": True, **did}

    def on(self, name) -> list[tuple[str, bool, bool]]:
        """The notes a picture is on: [(note, needs the PIN on the phone, needs it here)]. A page asks for forty at
        once, so the notes are only read again when a file changed, and the files are looked at once a second."""
        with self.lock:
            now = time.monotonic()
            if self.shown is None or now - self.shown[1] > 1:
                brain = self.make_brain()
                sig = self.signature(brain)
                if self.shown is None or self.shown[0] != sig:
                    with writing(brain):
                        vault = Vault(brain)
                    self.shown = (sig, now, {k: [(n.id, phone.holds(vault, n), phone.holds(vault, n, far=False)) for n in v] for k, v in pictures.where(vault).items()})
                self.shown = (sig, now, self.shown[2])
            return self.shown[2].get(name, [])

    def _file(self, nid, job):
        try:
            ready = edits.read(self.make_brain(), nid)      # the AIs think here, with nothing locked
            with self.lock:
                brain = self.make_brain()
                with writing(brain):
                    journal = Journal(brain)
                    report = edits.file(Vault(brain), journal, nid, ready)
                    page = self._page(brain, journal)
                    titles = {a.id: a.title for a in page.areas}
                    job["told"] = edits.told(page.vault, report, lambda n: titles.get(page.area_of(n)))
                self._changed(brain)
        except Exception as e:  # noqa: BLE001  (it is saved in the inbox; the next pass files it)
            note(self.make_brain(), traceback.format_exc())
            job["why"] = str(e)
        finally:
            job["done"].set()

    def filed(self, nid) -> dict:
        """Where something went; waits while it is being filed."""
        job = self.filing.get(nid)
        if job is None:
            raise ValueError("that is not being filed")
        if not job["done"].wait(FILING_WAIT) or "told" not in job:
            return {"ok": True, "told": [{"say": "Saved in the inbox. It will be put in its place later", "node": None}]}
        self.filing.pop(nid, None)
        return {"ok": True, "told": job["told"]}

    def ask(self, ev, far=False, shut=False) -> dict:
        """Answer a question from the notes. Nothing about it is kept."""
        brain = self.make_brain()
        with self.lock, writing(brain):
            vault = Vault(brain)
            found = asking.passages(vault)
        if shut:                                # without the PIN: private notes are only counted, on the phone everything private
            hot = {n.id for n in vault.nodes if phone.is_shut(vault, n, far)}
            found = [{**p, "shut": far and p["private"] or p["node"] in hot} for p in found]
        return {"ok": True, **asking.answer(brain, found, str(ev.get("q") or ""), summary=ev.get("sum") is True, private=ev.get("private") is True)}

    def backup(self) -> dict:
        brain = self.make_brain()
        r = backup.make(brain, writing)
        with self.lock:
            self.sig = self.signature(self.make_brain())        # the page that asked shows it by itself
        return {"ok": True, "made": r["made"], "backup": backup.status(brain)}

    def catch_up(self):
        """In a quiet moment: read changed notes for search, and what is still unchecked."""
        brain = self.make_brain()
        if not ai.enabled(brain) or any(not j["done"].is_set() for j in self.filing.values()):
            return
        now, sig = time.monotonic(), self.signature(brain)
        with self.lock, writing(brain):
            vault = Vault(brain)
            todo = privacy.waiting(vault)
            if self.read_at and self.read_at[0] == sig and not (todo and now - self.read_at[1] > REREAD):
                return
            found = asking.passages(vault)
        self.read_at = (sig, now)
        at = asking.index(brain, found)
        near = homes.close(vault, found, at) if at else []      # which notes are about the same thing
        if near:
            with self.lock, writing(brain):
                if homes.kin(Vault(brain), near, Journal(brain)):
                    self.uncommitted += 1
        if not todo:
            return
        verdicts = dict(zip(todo, privacy.screen(brain, list(todo.values()))))
        if any(v != "" for v in verdicts.values()):
            with self.lock, writing(brain):
                said = privacy.settle(Vault(brain), verdicts, Journal(brain))
            if said:                                            # a note changed: the page shows it on its next look
                self.uncommitted += 1

    def change(self, ev) -> dict:
        """Correct or remove what is already there: {text} finds and changes nothing, {rows} does
        what was ticked, {undo} puts it back."""
        if ev.get("rows") is None and ev.get("undo") is None:
            brain = self.make_brain()
            with self.lock, writing(brain):
                vault = Vault(brain)
            return {"ok": True, **change.look(brain, vault, str(ev.get("text") or ""))}        # the AI may think here
        with self.lock:
            brain = self.make_brain()
            with writing(brain):
                journal, vault, key = Journal(brain), Vault(brain), None
                if ev.get("undo") is not None:
                    back = self.back.get(str(ev["undo"]))
                    if back is None:
                        raise ValueError("that can't be undone from here any more")
                    did = (proposals.unsettle if isinstance(back, dict) else change.undo)(vault, journal, back)
                    self.back.pop(str(ev["undo"]))
                else:
                    did, back = change.apply(vault, journal, ev["rows"])
                    key = secrets.token_hex(4)
                    self.back = dict([*self.back.items(), (key, back)][-UNDOS:])
            self._changed(brain)
            return {"ok": True, "did": did, "undo": key, "node": back[0]["node"] if isinstance(back, list) and len(back) == 1 else None}

    def decide(self, ev) -> dict:
        """The owner approves, puts off or refuses one suggestion. Only the page can ask this, never an AI."""
        with self.lock:
            brain = self.make_brain()
            with writing(brain):
                did, back = proposals.settle(Vault(brain), Journal(brain), str(ev.get("id") or ""), str(ev.get("do") or ""))
                key = secrets.token_hex(4) if back else None
                if back:
                    self.back = dict([*self.back.items(), (key, back)][-UNDOS:])
            self._changed(brain)
            return {"ok": True, "did": did, "undo": key}

    def load(self, nid) -> dict:
        with self.lock:
            brain = self.make_brain()
            with writing(brain):
                return {"ok": True, "note": edits.load(self._page(brain, Journal(brain)), nid)}

    def edit(self, ev) -> dict:
        with self.lock:
            brain = self.make_brain()
            with writing(brain):
                journal = Journal(brain)
                did = edits.edit(self._page(brain, journal), journal, ev)
            if did:
                self._changed(brain)
            return {"ok": True, "did": did}

    def tidy_up(self):
        """Between clicks: rebuild the page file, then commit."""
        with self.lock:
            brain = self.make_brain()
            if self.stale.is_set():
                with writing(brain):
                    self.rebuild(brain)
            if self.uncommitted:
                with writing(brain):
                    commit(brain, f"brain: {self.uncommitted} change(s) on the page", actor="you")
                self.uncommitted = 0


# ---------------------------------------------------------------- the door
class Door(BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = "brain", "", "HTTP/1.1"
    timeout = 60
    away = False                                # true while answering the phone

    def log_message(self, *a):
        pass

    def send(self, code, body=b"", kind="application/json", **more):
        if isinstance(body, tuple):             # a picture: what it is, and how long the browser may keep it
            body, kind, more = body
        if isinstance(body, dict):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        if self.away and len(body) > 2_000 and "gzip" in str(self.headers.get("Accept-Encoding")) and not kind.startswith("image/"):
            body, more = gzip.compress(body, 6), {**more, "Content-Encoding": "gzip"}
        self.send_response(code)
        for k, v in {**HEADERS, **{k.replace("_", "-"): v for k, v in more.items()}}.items():
            self.send_header(k, v)
        self.send_header("Content-Type", kind if kind.startswith("image/") else f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def route(self) -> str | None:
        """The part after the key, or None if the request may not come in."""
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"{HOST}:{port}", f"localhost:{port}") or any(self.headers.get(k) for k in FORWARDED):
            return None
        parts = self.path.split("?")[0].split("/", 2)
        if len(parts) < 3 or not hmac.compare_digest(parts[1].encode(), self.server.key.encode()):
            return None
        return parts[2]

    def spill(self):
        """Reads what is still under way and drops it: closing on it breaks the line on Windows, and the answer is lost."""
        size = self.headers.get("Content-Length", "")
        left = min(int(size), SPILL) if size.isdigit() else 0
        while left > 0 and (got := self.rfile.read(min(left, 65_536))):
            left -= len(got)
        self.close_connection = True

    def refuse(self, unread=False):
        if unread:
            self.spill()
        self.close_connection = True
        self.send(404, f"Nothing here. Open your brain with: {ME} ui\n".encode(), "text/plain")

    def guarded(self, work):
        self.server.idle = 0
        self.server.limit = self.server.patience()
        try:
            work()
        except phone.Locked as e:
            self.send(200, {"ok": False, "locked": str(e), "why": "it needs your PIN"})
        except ValueError as e:                 # a reason the owner can read
            self.send(200, {"ok": False, "why": str(e)})
        except (ConnectionError, TimeoutError) as e:
            if isinstance(e, TimeoutError) and not isinstance(e, ConnectionError):
                self.send(503, {"ok": False, "why": str(e)})
        except Exception as e:  # noqa: BLE001  (a bad note must not take the page down)
            note(self.server.keeper.make_brain(), traceback.format_exc())
            self.send(500, {"ok": False, "why": f"{type(e).__name__}: {e}"})

    # ---- the phone, over the private link
    def phone_get(self):
        self.away, where, phones = True, self.path.split("?")[0][1:], self.server.phones
        if where in ("", "sw.js", "manifest.json", "icon-192.png", "icon-512.png"):       # the empty page: nothing of the owner's is in it
            return self.guarded(lambda: self.send(200, *ui.phone_part(where, self.server.keeper.code)))
        d = phones.device(self.headers)
        if d is None:
            return self.send(401, {"ok": False, "pair": True, "why": "this phone is not connected"})

        def work():
            r = phone.answer(phones, self.server.keeper, d, where, None)
            self.refuse() if r is None else self.send(200, r)
        return self.guarded(work)

    def phone_post(self):
        self.away, where, phones = True, self.path.split("?")[0][1:], self.server.phones
        if where == "share":                    # only without the page's own worker; the page then says what to do
            self.close_connection = True
            return self.send(303, b"", "text/plain", Location="/#missed")
        size = self.headers.get("Content-Length", "")
        if where not in phone.FIELDS or self.headers.get("Origin") != "https://" + str(self.headers.get("Host")):
            return self.refuse(unread=True)
        if not size.isdigit() or int(size) > phone.FIELDS[where]:
            self.spill()
            return self.send(413, {"ok": False, "why": "too much at once"})
        body, d = self.rfile.read(int(size)), phones.device(self.headers)
        if d is None and where != "pair":
            return self.send(401, {"ok": False, "pair": True, "why": "this phone is not connected"})

        def work():
            try:
                ev = json.loads(body)
            except ValueError:
                ev = None
            if not isinstance(ev, dict):
                return self.send(400, {"ok": False, "why": "not something this page sends"})
            if where == "pair":
                token = phones.pair(self.headers, ev.get("code"))
                return self.send(200, {"ok": True}, Set_Cookie=cookie(token))
            r = phone.answer(phones, self.server.keeper, d, where, ev)
            self.server.wake.set()
            return self.send(200, r, **({"Set_Cookie": cookie("", 0)} if where == "forget" else {}))
        return self.guarded(work)

    def do_GET(self):
        if self.server.phones.expects(self.headers):
            return self.phone_get()
        where = self.route()
        if where == "":
            self.guarded(lambda: self.send(200, self.server.keeper.page(), "text/html"))
        elif where == "icon-192.png":
            self.guarded(lambda: self.send(200, *ui.phone_part(where, "")))
        elif where:
            def work():
                r = phone.answer(self.server.phones, self.server.keeper, phone.PC, where, None)
                self.refuse() if r is None else self.send(200, r)
            self.guarded(work)
        else:
            self.refuse()

    def do_POST(self):
        if self.server.phones.expects(self.headers):
            return self.phone_post()
        where = self.route()
        port = self.server.server_address[1]
        own = self.headers.get("Origin") in (f"http://{HOST}:{port}", f"http://localhost:{port}")
        if where not in MAX_BODY or not own:
            return self.refuse(unread=True)
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > MAX_BODY[where]:
            self.spill()
            return self.send(413, {"ok": False, "why": "too much at once"})
        body = self.rfile.read(int(size))
        if where == "bye":
            self.server.idle, self.server.limit = 0, BYE_TICKS if self.server.patience() == IDLE_TICKS else self.server.patience()
            return self.send(200, {"ok": True})
        if where == "stop":
            self.send(200, {"ok": True})
            self.server.over = True             # not `limit`: every request sets that anew, and an open page asks all the time
            self.server.wake.set()
            return None

        def work():
            try:
                ev = json.loads(body)
            except ValueError:
                ev = None
            if not isinstance(ev, dict):
                return self.send(400, {"ok": False, "why": "not something this page sends"})
            result = self.server.phones.manage(ev, port) if where == "phone" else phone.answer(self.server.phones, self.server.keeper, phone.PC, where, ev)
            self.server.wake.set()
            return self.send(200, result)
        self.guarded(work)


def cookie(token, days=phone.COOKIE_DAYS) -> str:
    return f"{phone.COOKIE}={token}; Max-Age={days * 86400}; Path=/; Secure; HttpOnly; SameSite=Strict"


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, reuse would let a second helper share the port. Elsewhere it only means that a
    # helper started again gets its old address back, so an open page and a bookmark still work.
    allow_reuse_address = os.name != "nt"

    def __init__(self, where, key, keeper):
        super().__init__(where, Door)
        self.key, self.keeper, self.phones = key, keeper, phone.Phones(keeper.make_brain)
        self.idle, self.limit, self.over = 0, IDLE_TICKS, False
        self.wake = threading.Event()

    def server_bind(self):
        """Python's own version asks the network for this computer's name first; on a Mac that can take half a minute."""
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def patience(self) -> float:
        from . import live                      # it starts helpers itself, so it cannot be imported at the top
        if live.on(self.keeper.make_brain()):
            return ALWAYS
        return PHONE_TICKS if self.phones.any() else IDLE_TICKS

    def lead_here(self):
        """If the port changed since a phone was connected, the private address has to follow."""
        try:
            self.phones.follow(self.server_address[1])
        except ValueError as e:
            note(self.keeper.make_brain(), f"the phone's address: {e}")

    def handle_error(self, request, client_address):
        """A browser that hangs up early is normal; anything else is written down."""
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            note(self.keeper.make_brain(), traceback.format_exc())


def note(brain, text):
    with open(brain.path(*LOG), "a", encoding="utf-8", newline="\n") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text.rstrip()}\n")


def make_server(make_brain) -> Server:
    brain = make_brain()
    s = settings(brain)
    for port in [s["port"], *range(PORT + 1, PORT + 30)]:
        try:
            server = Server((HOST, port), s["key"], Keeper(make_brain))
        except OSError:
            continue                    # taken by something else on this computer: use the next one
        if server.server_address[1] != s["port"]:
            save_settings(brain, {**s, "port": server.server_address[1]})
        return server
    raise SystemExit("no free port for the page's helper")


def serve(make_brain, tick: float = TICK):
    """Run until nobody needs it any more."""
    server = make_server(make_brain)
    server.limit = server.patience()
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
    threading.Thread(target=server.lead_here, daemon=True).start()
    try:
        while not server.over and server.idle <= server.limit:
            clicked = server.wake.wait(tick)
            server.wake.clear()
            if clicked and not server.over:
                while server.wake.wait(0.6):        # several clicks in a row: one rebuild
                    server.wake.clear()
            else:
                server.idle += 1
            try:
                if clicked:
                    if server.keeper.stale.is_set():
                        with server.keeper.lock, writing(make_brain()):
                            server.keeper.rebuild(make_brain())
                else:
                    server.keeper.tidy_up()         # a quiet moment: commit, then read what changed
                    server.keeper.catch_up()
            except Exception:  # noqa: BLE001
                note(make_brain(), traceback.format_exc())
    finally:
        server.shutdown()
        server.server_close()
        try:
            server.keeper.tidy_up()
        except Exception:  # noqa: BLE001
            note(make_brain(), traceback.format_exc())


# ---------------------------------------------------------------- starting it
def ask(s, what, post=False, wait=3.0):
    """Talk to a running helper; None if there is none."""
    req = urllib.request.Request(address(s) + what, data=b"{}" if post else None,
                                 headers={"Origin": f"http://{HOST}:{s['port']}", "Content-Type": "application/json"})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # never through a proxy
        with opener.open(req, timeout=wait) as r:
            return json.loads(r.read())
    except (OSError, ValueError, urllib.error.URLError):
        return None


def stop(brain) -> bool:
    s = settings(brain)
    if ask(s, "stop", post=True) is None:
        return False
    for _ in range(60):
        if ask(s, "v", wait=0.5) is None:
            return True
        time.sleep(0.1)
    return True


def start(brain) -> str | None:
    """The page's address, with a helper behind it; None if it could not be started.
    One at a time: the icon and Windows may both want one in the same second (live.py), and two would split the port."""
    try:
        with turn(brain, "helper.lock", wait=45):
            return _start(brain)
    except TimeoutError:
        return None


def _start(brain) -> str | None:
    running = ask(settings(brain), "v", wait=20)
    if running and running.get("code") == code_version():
        return address(settings(brain))
    if running:                          # an older engine: replace it
        stop(brain)
    launcher = brain.root / "brain" if (brain.root / "brain").exists() else Path(__file__).resolve().parents[3] / "brain"
    quiet = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" \
        else {"start_new_session": True}
    begun = subprocess.Popen([sys.executable, str(launcher), "--root", str(brain.root), "helper"], cwd=brain.root,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **quiet)
    end = time.monotonic() + 40          # a slow or busy computer
    while time.monotonic() < end and begun.poll() is None:
        time.sleep(0.1)
        if ask(settings(brain), "v", wait=10):
            return address(settings(brain))
    return None
