"""Going live: the brain looks after itself on this computer.

It is off until you say `brain live on`, and it works on Windows only (README.md says what to do elsewhere).
Windows gets two small tasks (Task Scheduler, for this account only, no administrator needed):

- `brain live start`, when you sign in: the page's helper, so the phone can always reach it, and the programs
  that `live: open:` names, because the phone or the backup need them;
- `brain live run`, every half hour: looks whether anything is due, and does it. Today's page in the morning; the
  upkeep in the evening, once a week with the weekly review, and the backup, if you set one up; a test of the newest
  backup once a month.

What was missed because the computer was off, a game was running or the backup's drive was away is simply still due at
the next look. `brain live off` takes both tasks away again. Whether this computer is live is kept beside the brain and never
travels with it: a brain put back on another computer starts out quiet.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from . import ai, backup, days, derive, helper
from .journal import QUIET, Journal, commit
from .lint import lint
from .lock import turn, writing
from .util import iso, parse_dt, replace
from .vault import Vault

WINDOWS = os.name == "nt"
ONLY = "this works on Windows only. On a Mac or on Linux one line in your crontab does the same: see “Let it look after itself” in README.md"
STATE = ("system", "state", "live.json")        # private to this computer, not in git and not in a backup
LOOK = 30                                       # minutes between two looks
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
PROOF_DAYS = 30                                 # a backup is opened and compared this often
DRIVE = Path(r"C:\Program Files\Google\Drive File Stream")
TAILSCALE = Path(r"C:\Program Files\Tailscale\tailscale-ipn.exe")


# ---------------------------------------------------------------- what is remembered
def state(brain) -> dict:
    try:
        data = json.loads(brain.path(*STATE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(brain, **what) -> dict:
    data = {k: v for k, v in {**state(brain), **what}.items() if v is not None}
    p = brain.path(*STATE)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    replace(tmp, p)
    return data


def on(brain) -> bool:
    return bool(state(brain).get("on"))


def config(brain) -> dict:
    c = {"morning": "06:00", "evening": "21:30", "weekly": "saturday", "open": [],
         **(brain.config.get("live") or {})}
    for k in ("morning", "evening"):
        c[k] = clock(c[k], k)
    c["weekly"] = str(c["weekly"]).strip().lower()
    if c["weekly"] not in WEEKDAYS:
        raise ValueError(f"live: weekly: {c['weekly']!r} in system/config.yaml is not a day of the week")
    return c


def clock(value, name="") -> tuple[int, int]:
    """"21:30" as (21, 30). YAML reads a bare 21:30 as the number 1290, so that is understood too."""
    try:
        h, m = divmod(value, 60) if isinstance(value, int) else map(int, str(value).split(":"))
        if 0 <= h < 24 and 0 <= m < 60:
            return h, m
    except ValueError:
        pass
    raise ValueError(f"live: {name}: {value!r} in system/config.yaml is not a time like 21:30")


def status(brain) -> dict:
    """What the page says about it. No reasons in here: they can hold words from a note."""
    s = state(brain)
    if not s.get("on"):
        return {"on": False}
    try:
        at = "{:02d}:{:02d}".format(*config(brain)["evening"])
    except ValueError:
        at = None
    return {"on": True, "at": at, "last": s.get("upkeep"), "problem": bool(s.get("problem") or s.get("missing"))}


# ---------------------------------------------------------------- what is due
def latest(now: datetime, at: tuple[int, int], weekday: str | None = None) -> datetime:
    """The last time the clock showed `at` (on that weekday)."""
    t = now.replace(hour=at[0], minute=at[1], second=0, microsecond=0)
    while t > now or (weekday and WEEKDAYS[t.weekday()] != weekday):
        t -= timedelta(days=1)
    return t


def backs_up(brain) -> bool:
    """Is there a backup to make: a folder for the copies, and a password?"""
    s = backup.status(brain)
    return bool(s["ready"]) and not s["off"]


def due(brain) -> list[str]:
    s, now, c = state(brain), brain.clock.now(), config(brain)
    began = parse_dt(s.get("on"), brain.clock.tz) or now
    done = lambda k: max(parse_dt(s.get(k), brain.clock.tz) or began, began)
    asked, jobs = s.get("asked") or [], []
    if s.get("day") != now.date().isoformat() and (now.hour, now.minute) >= c["morning"]:
        jobs.append("today")
    if latest(now, c["evening"], c["weekly"]) > done("weekly"):
        jobs.append("weekly")
    elif latest(now, c["evening"]) > done("upkeep") or "upkeep" in asked:
        jobs.append("daily")
    if not backs_up(brain):
        return jobs
    if latest(now, c["evening"]) > done("backup") or "backup" in asked:
        jobs.append("backup")
    checked = parse_dt(backup.state(brain).get("checked"), brain.clock.tz)
    if "proof" in asked or ("backup" in jobs and (checked is None or now - checked > timedelta(days=PROOF_DAYS))):
        jobs.append("proof")
    return jobs


# ---------------------------------------------------------------- doing it
def _today(brain):
    with writing(brain):
        commit(brain, "brain: checkpoint before today", actor="you")
        journal, vault = Journal(brain), Vault(brain)
        vault.sync_registry(journal)
        if days.enabled(brain) and days.open_today(vault, journal):
            vault.reload()
            vault.sync_registry(journal)
            derive.generate(vault, lint(vault), journal)
            commit(brain, "brain: today's page", actor="engine")
    remember(brain, day=brain.clock.today().isoformat())


def _upkeep(brain, kind):
    from .cli import cycle
    began = iso(brain.clock.now())
    with writing(brain):
        cycle(brain, kind, quiet=True)
    remember(brain, upkeep=began, **({"weekly": began} if kind == "weekly" else {}))


def _backup(brain):
    began = iso(brain.clock.now())
    backup.make(brain, writing)
    remember(brain, backup=began)


def _proof(brain):
    try:
        backup.check(brain)
    except backup.Trouble:                          # it does not open, or is not whole: make a new one at the next look
        backup.remember(brain, sig=None)
        remember(brain, backup=None)
        raise


JOBS = {"today": (_today, "today's page"), "daily": (lambda b: _upkeep(b, "daily"), "the upkeep"),
        "weekly": (lambda b: _upkeep(b, "weekly"), "the upkeep with the weekly review"),
        "backup": (_backup, "the backup"), "proof": (_proof, "the test of the newest backup")}


def run(make_brain) -> dict:
    """One look: what is due gets done. {"did": [...], "failed": {what: why}, "why": why nothing was done}"""
    brain = make_brain()
    out = {"did": [], "failed": {}, "why": ""}
    if not on(brain):
        return {**out, "why": "this brain is not live"}
    try:
        with turn(brain, "live.lock", wait=0):
            if helper.start(brain) is None:
                helper.note(brain, "live: the page's helper could not be started")
            if state(brain).get("missing"):
                _open(brain, patience=5)
            jobs = due(brain)
            if not jobs:
                return {**out, "why": "nothing is due"}
            if ai.card_busy():
                return {**out, "why": "a game is running, so this waits"}
            _step_back()
            for job in jobs:
                work, name = JOBS[job]
                try:
                    work(make_brain())                      # a fresh one: the clock moves on, and so do the settings
                    out["did"].append(name)
                except Exception as e:  # noqa: BLE001      # one that fails never stops the others; the next look tries again
                    out["failed"][name] = str(e) or type(e).__name__
                    helper.note(brain, f"live: {name}: " + (str(e) if isinstance(e, (ValueError, TimeoutError)) else traceback.format_exc()))
            remember(brain, asked=None, problem=" and ".join(out["failed"]) or None)
    except TimeoutError:
        out["why"] = "it is already at work"
    return out


def _step_back():
    """Whatever you are doing on this computer goes first."""
    if os.name == "nt":
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)                   # BELOW_NORMAL


# ---------------------------------------------------------------- when you sign in
def start(brain) -> list[str]:
    """The helper first, then the programs the phone and the backup need. Returns what was opened."""
    if not on(brain):
        return []
    if helper.start(brain) is None:
        helper.note(brain, "live: the page's helper could not be started")
    return _open(brain, patience=180)


def _open(brain, patience: int) -> list[str]:
    """Opens what is not running and looks whether it came up. What did not is tried again at the next look;
    what you close later stays closed."""
    opened, missing, ready = [], [], None
    for name in (str(n).strip().lower() for n in config(brain)["open"] or []):
        found = program(name)
        if found is None:
            helper.note(brain, f"live: {name} is not installed where I look for it")
        elif not works(name, found):
            if ready is None:
                ready = _wait(taskbar, patience)
            if ready and _comes_up(name, found):
                opened.append(name)
            else:
                missing.append(name)
                helper.note(brain, f"live: {name} did not start" + ("" if ready else ", because the taskbar was not there yet"))
    remember(brain, missing=missing or None)
    return opened


def _wait(there_, seconds: int) -> bool:
    for _ in range(seconds):
        if there_():
            return True
        time.sleep(1)
    return bool(there_())


def _comes_up(name: str, found: list[str]) -> bool:
    p = None                                        # it may be open already, and still be starting
    if not running(Path(found[0]).name):
        p = subprocess.Popen(found, cwd=Path(found[0]).parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, close_fds=True)
    if _wait(lambda: works(name, found), 60):
        return True
    if p and p.poll() is None:
        p.terminate()                               # started here, and it only shows an error
    return False


def works(name: str, found: list[str]) -> bool:
    if name != "tailscale" or not running(Path(found[0]).name):
        return running(Path(found[0]).name)
    try:                                            # open is not enough: its service connects only for a window program that works
        r = subprocess.run([str(Path(found[0]).with_name("tailscale.exe")), "status", "--json"], capture_output=True, timeout=10,
                           stdin=subprocess.DEVNULL, **QUIET)
        return json.loads(r.stdout).get("BackendState") not in (None, "", "NoState")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def taskbar() -> bool:
    """Does Windows take an icon beside the clock yet? In the first seconds after signing in it does not, and
    Tailscale gives up with an error when it is refused. So this asks the same thing, with an icon nobody sees."""
    if os.name != "nt":
        return True
    import ctypes as c
    from ctypes import wintypes as w

    class Icon(c.Structure):                        # NOTIFYICONDATAW
        _fields_ = [("size", w.DWORD), ("window", w.HWND), ("id", w.UINT), ("flags", w.UINT), ("message", w.UINT), ("icon", w.HICON),
                    ("tip", w.WCHAR * 128), ("state", w.DWORD), ("mask", w.DWORD), ("info", w.WCHAR * 256), ("version", w.UINT),
                    ("title", w.WCHAR * 64), ("look", w.DWORD), ("guid", c.c_byte * 16), ("balloon", w.HICON)]
    user, shell = c.WinDLL("user32"), c.WinDLL("shell32")
    user.CreateWindowExW.restype = w.HWND
    user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[c.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    user.DestroyWindow.argtypes = [w.HWND]
    shell.Shell_NotifyIconW.argtypes = [w.DWORD, c.POINTER(Icon)]
    window = user.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
    icon = Icon(size=c.sizeof(Icon), window=window, id=1, flags=8, state=1, mask=1)      # NIF_STATE, NIS_HIDDEN
    try:
        taken = bool(shell.Shell_NotifyIconW(0, c.byref(icon)))                         # NIM_ADD
        if taken:
            shell.Shell_NotifyIconW(2, c.byref(icon))                                   # NIM_DELETE
        return taken
    finally:
        user.DestroyWindow(window)


def program(name: str) -> list[str] | None:
    if name == "tailscale":
        return [str(TAILSCALE)] if TAILSCALE.is_file() else None
    if name == "google drive":
        number = lambda p: [int(x) if x.isdigit() else 0 for x in p.parent.name.split(".")]
        found = sorted(DRIVE.glob("*/GoogleDriveFS.exe"), key=number)       # it keeps each version in its own folder
        return [str(found[-1]), "--startup_mode"] if found else None
    return None


def running(exe: str) -> bool:
    r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe}", "/NH", "/FO", "CSV"], capture_output=True, text=True,
                       errors="replace", **QUIET)
    return exe.lower() in r.stdout.lower()


# ---------------------------------------------------------------- Windows' Task Scheduler
def tasks(brain) -> dict[str, str]:
    """Named after the folder, so that a practice brain never touches the real one's."""
    mark = hashlib.sha256(str(brain.root).lower().encode("utf-8")).hexdigest()[:6]
    return {"start": f"Second brain {mark} (when you sign in)", "run": f"Second brain {mark} (every half hour)"}


def schtasks(*args) -> str:
    r = subprocess.run(["schtasks", *args], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, **QUIET)
    if r.returncode:
        raise ValueError("Windows' Task Scheduler said: " + " ".join((r.stderr or r.stdout).split())[:200])
    return r.stdout


def there(name: str) -> bool:
    try:
        return bool(schtasks("/query", "/tn", name))
    except ValueError:
        return False


def sheet(brain, job: str) -> str:
    """One task, the way Windows wants it written down."""
    who = escape("\\".join(x for x in (os.environ.get("USERDOMAIN"), os.environ.get("USERNAME")) if x))
    quiet = Path(sys.executable).with_name("pythonw.exe")       # the Python without a window
    program_ = escape(str(quiet if quiet.is_file() else sys.executable))
    launcher = brain.root / "brain" if (brain.root / "brain").exists() else Path(__file__).resolve().parents[3] / "brain"
    words = escape(f'"{launcher}" --root "{brain.root}" live {job}')
    if job == "start":
        when = f"<LogonTrigger><Enabled>true</Enabled><UserId>{who}</UserId></LogonTrigger>"
        what = "Starts your second brain when you sign in."
    else:
        h, m = config(brain)["evening"]
        first = datetime.now().replace(hour=h, minute=m, second=0, microsecond=0) - timedelta(days=1)       # on this computer's own clock
        when = (f"<TimeTrigger><Repetition><Interval>PT{LOOK}M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>"
                f"<StartBoundary>{first:%Y-%m-%dT%H:%M:%S}</StartBoundary><Enabled>true</Enabled></TimeTrigger>")
        what = "Looks whether your second brain has anything to do: today's page, the evening upkeep, the backup."
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>{what} Switch it off with: brain live off</Description></RegistrationInfo>
  <Triggers>{when}</Triggers>
  <Principals><Principal id="Author"><UserId>{who}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT1H</ExecutionTimeLimit>
    <Priority>5</Priority>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>{program_}</Command><Arguments>{words}</Arguments><WorkingDirectory>{escape(str(brain.root))}</WorkingDirectory></Exec></Actions>
</Task>
"""


def switch_on(brain):
    if not WINDOWS:
        raise ValueError(ONLY)
    config(brain)                                               # a mistake in the settings shows now, not tonight
    names = tasks(brain)
    fresh = not on(brain)
    try:
        for job, name in names.items():
            fd, tmp = tempfile.mkstemp(suffix=".xml", prefix="brain-live-")
            os.close(fd)
            try:
                Path(tmp).write_text(sheet(brain, job), encoding="utf-16")
                schtasks("/create", "/tn", name, "/xml", tmp, "/f")
            finally:
                os.unlink(tmp)
    except ValueError:
        if fresh:
            _take_away(brain)                                   # all of it or nothing
        raise
    if fresh:
        remember(brain, on=iso(brain.clock.now()), upkeep=None, weekly=None, backup=None, problem=None, asked=None)
    schtasks("/run", "/tn", names["start"])


def _take_away(brain) -> list[str]:
    gone = []
    for name in tasks(brain).values():
        if there(name):
            schtasks("/delete", "/tn", name, "/f")
            gone.append(name)
    return gone


def switch_off(brain) -> bool:
    was = on(brain)
    gone = _take_away(brain) if WINDOWS else []
    remember(brain, on=None, problem=None, asked=None)
    helper.ask(helper.settings(brain), "v")                     # a running helper goes back to stopping by itself
    return was or bool(gone)


def now(brain):
    """Everything the evening does, at once, started by Windows just as it will be tonight."""
    if not on(brain):
        raise ValueError("this brain is not live yet: brain live on")
    remember(brain, asked=["upkeep", "backup", "proof"])
    schtasks("/run", "/tn", tasks(brain)["run"])
