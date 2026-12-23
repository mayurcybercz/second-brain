"""What the panel by the clock asks the brain, and tells it to do.

The panel (app/Panel.cs) only draws. It starts this file for every look and every click, and gets one line of
JSON back. Everything here goes through what the brain already has (live.py, helper.py, backup.py, phone.py):
no file of the brain is written from here, and without this folder the brain works exactly the same.

    python bridge.py status
    python bridge.py open | start | off | backup | connect | disconnect | tailscale | drive | renew
    python bridge.py pause 60          minutes, or: pause morning

A pause can not get stuck: it is a small program that holds the brain's own "somebody is at work" lock, so the
half-hourly look leaves the brain alone. When that program ends, for whatever reason, the next look starts the
brain again, and so does signing in to Windows.
"""
from __future__ import annotations

import sys
sys.dont_write_bytecode = True                  # not even a cache file in the brain's folder

import hashlib
import json
import os
import socket
import subprocess
import time
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
BRAIN = HERE.parent
STATE = HERE / "state"
MACHINES = "https://login.tailscale.com/admin/machines"
SOON = 14                                       # days before Tailscale signs a device out that the panel says so
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
MONTHS = "January February March April May June July August September October November December".split()

helper = live = backup = phone = lock = Brain = parse_dt = None


def load(root: Path):
    """The brain's own code, from the brain it is about."""
    global helper, live, backup, phone, lock, Brain, parse_dt, STATE
    if not (root / "system" / "config.yaml").is_file():
        raise ValueError(f"there is no brain in {root}")
    engine = root / "system" / "engine"         # a practice brain has notes and settings only, and borrows the code
    sys.path.insert(0, str(engine if (engine / "brain").is_dir() else BRAIN / "system" / "engine"))
    from brain import backup as b, helper as h, live as li, lock as lo, phone as p
    from brain.config import Brain as B
    from brain.util import parse_dt as pd
    helper, live, backup, phone, lock, Brain, parse_dt = h, li, b, p, lo, B, pd
    if root != BRAIN:                           # a practice brain's pause is not the real one's
        STATE = HERE / "state" / hashlib.sha256(str(root).lower().encode()).hexdigest()[:8]
    return Brain(root)


# ---------------------------------------------------------------- looking
def tailscale() -> dict:
    """{"state": Running, Stopped, NeedsLogin... or None, "ends": the first sign-in to run out, "online": is a phone there}"""
    try:
        s = json.loads(phone.tailscale("status", "--json", wait=8))
    except ValueError:
        return {"state": None, "ends": None, "online": False}
    phones = [d for d in (s.get("Peer") or {}).values() if str(d.get("OS")).lower() in ("android", "ios")]
    ends = [t for t in (parse_dt(d.get("KeyExpiry"), None) for d in [s.get("Self") or {}, *phones]) if t]
    return {"state": s.get("BackendState"), "ends": min(ends) if ends else None, "online": any(d.get("Online") for d in phones)}


def answers(brain) -> bool:
    return helper.ask(helper.settings(brain), "v", wait=4) is not None


def listens(brain) -> bool:
    """Is it open? Without asking it anything: a question counts as use, and a switched-off brain would never go to sleep."""
    try:
        socket.create_connection((helper.HOST, helper.settings(brain)["port"]), timeout=1).close()
        return True
    except OSError:
        return False


def facts(brain) -> dict:
    s = phone.state(brain)
    try:
        copies = len(backup.copies(backup.folder(brain)))
    except (ValueError, OSError):               # no place was chosen, or its drive is away
        copies = None
    seen = [t for t in (parse_dt(d.get("seen"), brain.tz) for d in s.get("devices") or []) if t]
    due = live.on(brain) and bool({"daily", "weekly"} & set(live.due(brain)))
    return {"live": live.status(brain), "due": due, "answers": (answers if live.on(brain) else listens)(brain), "paused": paused(), "tailscale": tailscale(),
            "phones": len(s.get("devices") or []), "link": bool(s.get("on")), "seen": max(seen) if seen else None,
            "backup": backup.status(brain), "copies": copies, "drive": str(backup.config(brain).get("folder")).strip().lower() == "google drive"}


def day(t: datetime, now: datetime) -> str:
    t = t.astimezone(now.tzinfo)
    gone = (now.date() - t.date()).days
    return {0: "today", 1: "yesterday", -1: "tomorrow"}.get(gone) or f"{t.day} {MONTHS[t.month - 1]}" + (f" {t.year}" if t.year != now.year else "")


def when(t: datetime, now: datetime) -> str:
    return f"{day(t, now)} at {t.astimezone(now.tzinfo):%H:%M}"


def row(id, tone, text, sub, label=None, do=None):
    return {"id": id, "tone": tone, "text": text, "sub": sub, "label": label, "do": do}


def panel(f: dict, now: datetime) -> dict:
    """The words on the panel. tone: ok, warn (needs a look) or off (as you left it)."""
    rows = [_brain(f, now), _phone(f, now), _backup(f, now), _signin(f, now)]
    rows = [r for r in rows if r]
    warn = [r for r in rows if r["tone"] == "warn"]
    tone = "off" if rows[0]["tone"] == "off" else "warn" if warn else "ok"
    tip = rows[0]["text"] + (f". {warn[0]['text']}" if warn and warn[0] is not rows[0] else "")
    return {"ok": True, "tone": tone, "tip": tip, "rows": rows}


def _brain(f, now):
    li, up = f["live"], f["answers"]
    if f["paused"] and not up:
        return row("brain", "off", "Second brain paused", f"Until {when(f['paused'], now).replace('today at ', '')}", "Start", "start")
    if not li["on"]:
        if up:
            return row("brain", "off", "Second brain open", "Switched off: no upkeep, no backup", "Start", "start")
        return row("brain", "off", "Second brain switched off", "No upkeep, no backup", "Start", "start")
    if not up:
        return row("brain", "warn", "Second brain not answering", "It also tries again by itself", "Start", "start")
    if li["problem"]:
        return row("brain", "warn", "Second brain active", "Something did not finish. It tries again", "Pause", "pause")
    return row("brain", "ok", "Second brain active", _upkeep(li, f["due"], now), "Pause", "pause")


def _upkeep(li, due, now):
    if not li.get("at"):
        return "Looks after itself"
    h, m = map(int, li["at"].split(":"))
    if due:                                     # the brain says so itself: missed while the computer was off, or a game is running
        return "Upkeep is due and runs soon"
    if now < now.replace(hour=h, minute=m, second=0, microsecond=0):
        return f"Upkeep {'tonight' if h >= 17 else 'today'} at {li['at']}"
    return f"Next upkeep tomorrow at {li['at']}"


def _phone(f, now):
    state, seen = f["tailscale"]["state"], f["seen"]
    last = f"Last seen {when(seen, now)}" if seen else "Not seen yet"
    if not f["phones"] or not f["link"]:
        return row("phone", "off", "No phone connected", "Connect one in your brain, under Sync", "Open", "open")
    if state == "Stopped":
        return row("phone", "off", "Phone disconnected", "Its changes wait until you connect", "Connect", "connect")
    if state != "Running":
        return row("phone", "warn", "Phone can’t reach your brain", "Tailscale is not connected", *(() if state == "NeedsLogin" else ("Connect", "connect")))
    if not f["answers"]:
        return row("phone", "off", "Phone waits", "Its changes come when your brain is back")
    if not f["tailscale"]["online"]:
        return row("phone", "off", "Phone not in reach", last, "Disconnect", "disconnect")
    return row("phone", "ok", "Phone connected", last, "Disconnect", "disconnect")


def _backup(f, now):
    b, n = f["backup"], f["copies"]
    at, tested = parse_dt(b.get("at"), now.tzinfo), parse_dt(b.get("checked"), now.tzinfo)
    if b["off"]:                                # how it starts out: it was never asked for
        return row("backup", "off", "No backup set up", "See “Backups” in your brain’s README")
    if not b["ready"]:
        return row("backup", "warn", "No backup yet", "It needs a password first: open Sync", "Open", "open")
    good = f"Last good copy {when(at, now)}" if at else "There is no copy yet"
    if b["problem"]:
        return row("backup", "warn", "The last backup did not work", good, "Try again", "backup")
    if not at:
        return row("backup", "warn", "No backup yet", "Make the first one now", "Back up", "backup")
    if b["late"]:
        return row("backup", "warn", "Your backup is late", good, "Back up", "backup")
    if n is None:
        if not f["drive"]:
            return row("backup", "warn", "The backup folder is not there", "Is its drive plugged in? " + good)
        return row("backup", "warn", "Google Drive is closed", good, "Open it", "drive")
    more = f"{n} {'copy' if n == 1 else 'copies'}" + (f", tested {day(tested, now)}" if tested else "")
    return row("backup", "ok", f"Backed up {when(at, now)}", more, "Back up", "backup")


def _signin(f, now):
    t = f["tailscale"]
    if not f["phones"]:
        return None                             # nothing here needs it
    if t["state"] == "NeedsLogin":
        return row("tailscale", "warn", "Tailscale signed you out", "Sign in with its own icon by the clock", "Open it", "tailscale")
    if t["state"] in (None, "NoState"):
        return row("tailscale", "warn", "Tailscale does not answer", "Your phone needs it", "Open it", "tailscale")
    if not t["ends"]:
        return row("tailscale", "ok", "Tailscale signed in", "Without an end date")
    left = (t["ends"].astimezone(now.tzinfo).date() - now.date()).days
    if left > SOON:
        return row("tailscale", "ok", "Tailscale signed in", f"Until {day(t['ends'], now)}")
    much = "today" if left <= 0 else "tomorrow" if left == 1 else f"in {left} days"
    end = t["ends"].astimezone(now.tzinfo)
    on = "" if left <= 1 else f"On {end.day} {MONTHS[end.month - 1]}, "
    return row("tailscale", "warn", "Tailscale signs you out soon", (on + much)[0].upper() + (on + much)[1:], "Renew", "renew")


# ---------------------------------------------------------------- pausing
class _Here:
    """So that the brain's own lock code can lock a file of this folder."""
    @staticmethod
    def path(*parts):
        return STATE / parts[-1]


def _note() -> dict:
    try:
        d = json.loads((STATE / "pause.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(d: dict):
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / "pause.tmp"
    tmp.write_text(json.dumps(d), encoding="utf-8")
    os.replace(tmp, STATE / "pause.json")


def paused() -> datetime | None:
    """Until when, if the program that holds the pause is really there."""
    until = parse_dt(_note().get("until"), None)
    if not until or not _note().get("held") or until <= datetime.now(until.tzinfo):
        return None
    try:
        with lock.turn(_Here, "pause.lock", wait=0):
            return None                         # nobody holds it: the computer was restarted, or it was ended
    except TimeoutError:
        return until


def until(brain, how: str) -> datetime:
    now = brain.clock.now()
    if how == "morning":
        h, m = live.config(brain)["morning"]
        t = now.replace(hour=h, minute=m, second=0, microsecond=0)
        return t if t > now else t + timedelta(days=1)
    if not how.isdigit() or not 1 <= int(how) <= 1440:
        raise ValueError("a pause is 1 to 1440 minutes, or morning")
    return now + timedelta(minutes=int(how))


def pause(brain, how: str) -> dict:
    if not live.on(brain):
        raise ValueError("Your brain is switched off already")
    t = until(brain, how)
    unpause()
    _write({"until": t.isoformat()})
    subprocess.Popen([sys.executable, "-B", str(HERE / "bridge.py"), "--brain", str(brain.root), "hold"], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                     **({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}))
    for _ in range(200):
        time.sleep(0.1)
        n = _note()
        if n.get("busy") or not n:
            break
        if n.get("held") and not answers(brain):
            return {"ok": True}
    (STATE / "pause.json").unlink(missing_ok=True)
    raise ValueError("Your brain is busy with its upkeep. Try again in a few minutes")


def hold(brain, beat: float = 1.0):
    """The pause itself: keeps the brain's half-hourly look away until the time has come."""
    mine = _note().get("until")
    t = parse_dt(mine, None)
    if not t:
        return
    over = False
    try:
        with lock.turn(_Here, "pause.lock", wait=5), lock.turn(brain, "live.lock", wait=5):
            helper.stop(brain)
            _write({"until": mine, "held": True})
            looks = 0
            while _note().get("until") == mine:
                if datetime.now(t.tzinfo) >= t:
                    over = True
                    break
                looks += 1
                if looks % 10 == 0 and answers(brain):      # opened with the icon on the desktop: then it is not paused any more
                    break
                time.sleep(beat)
    except TimeoutError:
        _write({"until": mine, "busy": True})
        return
    if _note().get("until") == mine:
        (STATE / "pause.json").unlink(missing_ok=True)
    if over:
        wake(brain)


def unpause():
    """End a pause and wait until the one who held it is gone."""
    (STATE / "pause.json").unlink(missing_ok=True)
    try:
        with lock.turn(_Here, "pause.lock", wait=8):
            pass
    except TimeoutError:
        raise ValueError("The pause did not end. Try again") from None


# ---------------------------------------------------------------- doing
def wake(brain) -> bool:
    """Windows starts it, as it does when you sign in: then it does not depend on this panel. That also opens
    the programs that `live: open:` in system/config.yaml names."""
    if live.on(brain):
        try:
            live.schtasks("/run", "/tn", live.tasks(brain)["start"])
        except ValueError:                      # the task is gone: switching on makes it anew
            live.switch_on(brain)
    else:
        live.switch_on(brain)
    for _ in range(60):
        if answers(brain):
            return True
        time.sleep(0.5)
    return False


def start(brain) -> dict:
    unpause()
    if not wake(brain):
        raise ValueError("Your brain did not start. Try “Open second brain”")
    return {"ok": True}


def off(brain) -> dict:
    unpause()
    live.switch_off(brain)
    helper.stop(brain)
    return {"ok": True}


def show(brain) -> dict:
    """The page in the normal browser. A brain that is switched off stays switched off; it is only open."""
    if paused():
        unpause()
        wake(brain)
    running = helper.ask(helper.settings(brain), "v", wait=20)
    if running and running.get("code") == helper.code_version():
        webbrowser.open(helper.address(helper.settings(brain)))
        return {"ok": True}
    quiet = Path(sys.executable).with_name("pythonw.exe")       # exactly what the icon on the desktop does
    subprocess.Popen([str(quiet if quiet.is_file() else sys.executable), "-B", str(brain.root / "brain"), "--root", str(brain.root), "ui"],
                     cwd=brain.root, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **QUIET)
    return {"ok": True}


def back_up(brain) -> dict:
    if answers(brain):
        r = helper.ask(helper.settings(brain), "backup", post=True, wait=600)
        if r is None:
            raise ValueError("The backup did not answer. Look again in a minute")
        if not r.get("ok"):
            raise ValueError("The backup did not work: " + str(r.get("why") or "no reason given"))
    else:
        backup.make(brain, lock.writing)
    return {"ok": True}


def connect(brain) -> dict:
    app = live.program("tailscale")
    if app and not live.running(Path(app[0]).name):
        subprocess.Popen(app, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
        time.sleep(4)
    phone.tailscale("up", "--timeout=20s", wait=30)
    return {"ok": True}


def disconnect(brain) -> dict:
    phone.tailscale("down")
    return {"ok": True}


def open_program(name: str) -> dict:
    app = live.program(name)
    if not app:
        raise ValueError(f"{name.title()} is not installed on this computer")
    subprocess.Popen(app, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    return {"ok": True}


def renew(brain) -> dict:
    webbrowser.open(MACHINES)                   # both devices are on that page; what to do there is your choice
    return {"ok": True}


DO = {"open": show, "start": start, "off": off, "backup": back_up, "connect": connect, "disconnect": disconnect,
      "tailscale": lambda b: open_program("tailscale"), "drive": lambda b: open_program("google drive"), "renew": renew}


def main(args: list[str]) -> dict | None:
    root = BRAIN
    if args[:1] == ["--brain"]:
        root, args = Path(args[1]).resolve(), args[2:]
    what = args[0] if args else "status"
    brain = load(root)
    if what == "status":
        return panel(facts(brain), brain.clock.now())
    if what == "hold":
        return hold(brain)
    if what == "pause":
        return pause(brain, args[1] if len(args) > 1 else "60")
    if what not in DO:
        raise ValueError(f"there is no {what!r} here")
    return DO[what](brain)


if __name__ == "__main__":
    try:
        out = main(sys.argv[1:])
    except Exception as e:  # noqa: BLE001      # whatever it is, the panel can say it
        out = {"ok": False, "why": str(e) if isinstance(e, (ValueError, TimeoutError)) and str(e) else f"Something went wrong ({type(e).__name__})"}
    if out is not None:
        sys.stdout.buffer.write((json.dumps(out, ensure_ascii=False) + "\n").encode("utf-8"))
