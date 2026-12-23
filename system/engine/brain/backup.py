"""Locked copies of the whole project: the software, the notes and their history.

    brain backup                    make today's copy now
    brain backup --set-password     choose the password (typed by the owner, never shown)
    brain backup --check            open the newest copy and compare it with the brain
    brain backup --restore FILE --to FOLDER

Off until `backup: folder:` in config.yaml names a place. One file a day,
`brain-2026-12-19.gpg`, goes there: a folder that Google Drive, Dropbox or iCloud
uploads, or a USB drive. It is locked here, before it is put there, with AES-256 by
the free program gpg, so any computer with gpg and the password can open it, with or
without this engine.

Inside is a zip:
    files/...       every file of the project folder as it was (git's own folders aside)
    brain.bundle    the brain's complete git history
    manifest.json   a fingerprint of every file, checked on every restore

A copy is opened again before it counts as made. Old copies are thinned out: the
last 14 stay, and the newest of each month for a year. That is the only thing the
engine ever removes, and it only touches files with this exact kind of name.

The password is kept in `system/state/backup.key`, so a copy can be made without
asking: on Windows locked for this user account (DPAPI) and useless on another
computer, elsewhere as a file only this user may read. It is never in git or in a backup.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

from .journal import QUIET, is_git_repo
from .util import iso, replace

KEY = ("system", "state", "backup.key")
STATE = ("system", "state", "backup.json")
NAME = re.compile(r"brain-(\d{4}-\d{2}-\d{2})\.gpg")
KEEP_DAYS, KEEP_MONTHS = 14, 12
MIN_PASSWORD = 12
FOLDER = "Brain backup"
GUIDE = "HOW TO RESTORE.txt"
WARN_AFTER = 3                      # days without a copy before the page says so

# rebuilt by the engine, or private to this computer
SKIP_DIRS = {".git", "__pycache__", "node_modules"}
SKIP_FILES = {"derived/brain.html", "system/state/helper.json", "system/state/helper.log", "system/state/writer.lock",
              "system/state/backup.key", "system/state/backup.json", "system/state/phone.json", "system/state/ask.json", "system/state/ai.json",
              "system/state/live.json", "system/state/live.lock", "system/state/helper.lock", "panel/client.json", "panel/Second brain.exe"}
SKIP_UNDER = ("panel/state/", "panel/out/")      # the panel by the clock: a paused brain keeps a locked file there that cannot be read
# these change on every run without the owner's words changing
NOISE = ("derived/", "system/state/", "system/log/", "system/health/")

HOW = """How to get your brain back on another computer
==============================================

Each brain-DATE.gpg file here is a complete copy of your brain: the software,
every note and its history. It is locked with the password you chose.

You need: Git (git-scm.com), Python 3.10 or newer (python.org), gpg and the password.
gpg comes with Git for Windows. On a Mac: brew install gnupg. Linux usually has it.

ON WINDOWS
1. Copy the newest brain-DATE.gpg to an empty folder, for example C:\\restore
2. In that folder, right-click and choose "Open Git Bash here", then type:
       gpg --pinentry-mode loopback -o brain.zip -d brain-DATE.gpg
   It asks for the password.
3. Unzip brain.zip into C:\\restore\\open
   Your notes are already readable now: look in open\\files.
4. To put everything back with its history, open PowerShell and type (one line each):
       python -m pip install pyyaml tzdata
       python "C:\\restore\\open\\files\\{win}brain" backup --restore "C:\\restore\\open" --to "C:\\my-brain"
5. Start it: open C:\\my-brain{winto} and run  .\\brain.cmd ui

ON A MAC OR LINUX, in a terminal (use the real date for DATE)
1.     mkdir ~/restore && cp brain-DATE.gpg ~/restore && cd ~/restore
2.     gpg --pinentry-mode loopback -o brain.zip -d brain-DATE.gpg
3.     unzip -q brain.zip -d open
   Your notes are already readable now: look in open/files.
4. To put everything back with its history:
       python3 -m pip install pyyaml
       python3 open/files/{unix}brain backup --restore open --to ~/my-brain
5. Start it:  cd ~/my-brain{unixto} && ./brain ui

Without the password nobody can open these files, and nobody can reset it.
"""


class Trouble(ValueError):
    """Something the owner can fix; the message says what."""


# ---------------------------------------------------------------- settings
def config(brain) -> dict:
    return brain.config.get("backup") or {}


def project_of(brain) -> Path:
    """The folder a copy covers: the project around the brain if there is one, else the brain."""
    wanted = config(brain).get("project")
    if wanted:
        p = (brain.root / str(wanted)).resolve()
        # never a folder that merely happens to be above this brain (a demo in C:\\temp)
        if (p / "DESIGN.md").is_file() and p in brain.root.parents:
            return p
    return brain.root


def drive() -> Path | None:
    """Google Drive's folder on this computer, if its app is running."""
    for letter in "GHIJKLMNOPQRSTUVWXYZDEF" if os.name == "nt" else "":
        p = Path(f"{letter}:/My Drive")
        try:
            if p.is_dir():
                return p
        except OSError:
            continue
    mac = sorted((Path.home() / "Library" / "CloudStorage").glob("GoogleDrive-*/My Drive"))
    for p in (Path.home() / "My Drive", *mac):              # the "mirror files" setting keeps it in the home folder
        if p.is_dir():
            return p
    return None


def off(brain) -> bool:
    """No place for the copies has been chosen."""
    return not str(config(brain).get("folder") or "").strip()


def folder(brain) -> Path:
    if off(brain):
        raise Trouble("Choose a place for the copies first: `folder:` under `backup:` in system/config.yaml")
    where = str(config(brain).get("folder")).strip()
    if where.lower() != "google drive":
        p = Path(where).expanduser()
        if not p.is_dir():
            raise Trouble(f"the backup folder {where} is not there. Is the drive plugged in?")
        return p
    d = drive()
    if d is None:
        raise Trouble("Google Drive is not running on this computer. Start it, sign in, then try again.")
    return d / FOLDER


def state(brain) -> dict:
    try:
        data = json.loads(brain.path(*STATE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(brain, **what) -> dict:
    data = {**state(brain), **what}
    p = brain.path(*STATE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")
    return data


def status(brain) -> dict:
    """What the page and `brain status` say about backups."""
    s, now = state(brain), brain.clock.now()
    at = s.get("at")
    days = None
    if at:
        try:
            days = (now.date() - datetime.fromisoformat(at).date()).days
        except ValueError:
            at = None
    return {"ready": brain.path(*KEY).exists(), "at": at, "checked": s.get("checked"), "problem": s.get("problem"), "off": off(brain),
            "late": not off(brain) and (days is None or days >= int(config(brain).get("warn_after_days", WARN_AFTER)))}


# ---------------------------------------------------------------- the password
def _dpapi(name: str, data: bytes) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]
    inside = Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    if not getattr(ctypes.windll.crypt32, name)(ctypes.byref(inside), None, None, None, None, 0, ctypes.byref(out)):
        raise Trouble("Windows could not open the saved backup password. Choose it again: brain backup --set-password")
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        ctypes.windll.kernel32.LocalFree(out.p)


def weak(password: str) -> str | None:
    """Why a password will not do; anyone holding the file can try passwords for ever."""
    if password != password.strip() or any(ord(c) < 32 for c in password):
        return "it starts or ends with a space"
    if len(password) < MIN_PASSWORD:
        return f"it has fewer than {MIN_PASSWORD} characters. Four unrelated words make a good one"
    if len(set(password.lower())) < 6:
        return "it repeats the same few characters"
    return None


def set_password(brain, password: str):
    why = weak(password)
    if why:
        raise Trouble(f"That password will not do: {why}.")
    raw = password.encode("utf-8")
    p = brain.path(*KEY)
    p.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        p.write_bytes(_dpapi("CryptProtectData", raw))
    else:
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(raw)


def password_of(brain) -> str:
    p = brain.path(*KEY)
    if not p.exists():
        raise Trouble("Choose a backup password first: brain backup --set-password")
    raw = p.read_bytes()
    return (_dpapi("CryptUnprotectData", raw) if os.name == "nt" else raw).decode("utf-8")


# ---------------------------------------------------------------- the lock
def gpg() -> str:
    found = shutil.which("gpg")
    if found:
        return found
    try:
        core = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, **QUIET).stdout.strip()
    except OSError:
        core = ""
    for up in Path(core).parents if core else ():
        p = up / "usr" / "bin" / "gpg.exe"
        if p.is_file():
            return str(p)
    raise Trouble("gpg, the program that locks the copies, was not found. It comes with Git for Windows; on a Mac: brew install gnupg; on Linux: install gnupg.")


def _gpg(args, source: Path, to: Path, password: str) -> str | None:
    """One gpg call on a file; returns what went wrong. It works on plain names inside a throwaway
    folder (Git's gpg does not read Windows paths), and the password goes in through a pipe."""
    program = gpg()
    with scratch("brain-gpg-") as home:
        shutil.copyfile(source, home / "in")
        done = subprocess.run([program, "--homedir", ".", "--batch", "--yes", "--quiet", "--no-tty", "--pinentry-mode", "loopback",
                               "--passphrase-fd", "0", "--output", "out", *args, "in"],
                              input=password.encode("utf-8") + b"\n", capture_output=True, cwd=home, **QUIET)
        conf = Path(program).with_name("gpgconf" + Path(program).suffix)
        if conf.is_file():              # its background helper would keep the folder open
            subprocess.run([str(conf), "--homedir", ".", "--kill", "all"], capture_output=True, cwd=home, **QUIET)
        if done.returncode or not (home / "out").is_file():
            return done.stderr.decode(errors="replace").strip()[:200] or "no reason given"
        shutil.copyfile(home / "out", to)
    return None


def lock(plain: Path, locked: Path, password: str):
    why = _gpg(["--cipher-algo", "AES256", "--s2k-digest-algo", "SHA512", "--s2k-count", "65011712",
                "--compress-algo", "none", "--symmetric"], plain, locked, password)
    if why:
        raise Trouble(f"the copy could not be locked: {why}")


def unlock(locked: Path, plain: Path, password: str):
    if _gpg(["--decrypt"], locked, plain, password):
        raise Trouble(f"{locked.name} did not open: the password is wrong or the file is damaged.")


@contextmanager
def scratch(prefix="brain-backup-"):
    d = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        yield d
    finally:
        def writable(fn, path, _):      # git marks its own files read-only
            try:
                os.chmod(path, 0o700)
                fn(path)
            except OSError:
                pass
        shutil.rmtree(d, onerror=writable)


# ---------------------------------------------------------------- what goes in
def digest(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def contents(brain) -> dict[str, Path]:
    """{name inside the copy: file}, for the project folder."""
    project = project_of(brain)
    inner = brain.root.relative_to(project).as_posix()
    inner = "" if inner == "." else inner + "/"
    out = {}
    for base, dirs, files in os.walk(project):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            p = Path(base) / f
            rel = p.relative_to(project).as_posix()
            if f.endswith(".pyc") or (rel.startswith(inner) and (rel[len(inner):] in SKIP_FILES or rel[len(inner):].startswith(SKIP_UNDER))):
                continue
            out[rel] = p
    return out


def pack(brain, to: Path) -> dict:
    """Write the unlocked zip; returns its manifest. Hold the write lock around this."""
    project = project_of(brain)
    inner = brain.root.relative_to(project).as_posix()
    manifest = {"made": iso(brain.clock.now()), "brain": inner, "files": {}, "bundle": None}
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED, compresslevel=6, strict_timestamps=False) as z:
        for rel, p in contents(brain).items():
            data = p.read_bytes()       # read once, so the fingerprint is of exactly what went in
            manifest["files"][rel] = hashlib.sha256(data).hexdigest()
            z.writestr(zipfile.ZipInfo.from_file(p, "files/" + rel, strict_timestamps=False), data, zipfile.ZIP_DEFLATED)
        if is_git_repo(brain.root):
            with scratch() as d:
                b = d / "brain.bundle"
                r = subprocess.run(["git", "bundle", "create", str(b), "--all", "HEAD"], cwd=brain.root, capture_output=True, text=True, **QUIET)
                if r.returncode:
                    raise Trouble(f"the history could not be copied: {r.stderr.strip()[:200]}")
                manifest["bundle"] = digest(b)
                z.write(b, "brain.bundle", zipfile.ZIP_STORED)
        z.writestr("manifest.json", json.dumps(manifest, indent=1, ensure_ascii=False))
    return manifest


def signature(manifest) -> str:
    """Changes when the owner's words or the software change, not when the engine only counts again."""
    inner = "" if manifest["brain"] == "." else manifest["brain"] + "/"
    real = {k: v for k, v in manifest["files"].items() if not (k.startswith(inner) and k[len(inner):].startswith(NOISE))}
    return hashlib.sha256(json.dumps(real, sort_keys=True).encode()).hexdigest()


def open_zip(z: zipfile.ZipFile) -> dict:
    """Check every file in a copy against its fingerprint."""
    manifest = json.loads(z.read("manifest.json"))
    for rel, want in manifest["files"].items():
        if hashlib.sha256(z.read("files/" + rel)).hexdigest() != want:
            raise Trouble(f"{rel} is damaged in this copy")
    if manifest["bundle"] and hashlib.sha256(z.read("brain.bundle")).hexdigest() != manifest["bundle"]:
        raise Trouble("the history is damaged in this copy")
    return manifest


# ---------------------------------------------------------------- making one
def copies(where: Path) -> list[Path]:
    """The copies in a folder, newest first."""
    return sorted((p for p in where.glob("brain-*.gpg") if NAME.fullmatch(p.name)), reverse=True) if where.is_dir() else []


def surplus(names: list[str], today: date) -> list[str]:
    """Which copies may go: not among the newest 14, and not the newest of one of the last 12 months."""
    dated = sorted(((NAME.fullmatch(n).group(1), n) for n in names if NAME.fullmatch(n)), reverse=True)
    keep = {n for _, n in dated[:KEEP_DAYS]}
    first, months = (today.replace(day=1) - timedelta(days=KEEP_MONTHS * 30)).isoformat()[:7], set()
    for day, n in dated:
        if day[:7] > first and day[:7] not in months:
            months.add(day[:7])
            keep.add(n)
    return [n for _, n in dated if n not in keep]


def make(brain, writing, force=False) -> dict:
    """Make today's copy. `writing` is the write lock, held only while files are read."""
    try:
        password = password_of(brain)
        where = folder(brain)
        where.mkdir(exist_ok=True)
        now = brain.clock.now()
        name = f"brain-{now.date().isoformat()}.gpg"
        with scratch() as d:
            with writing(brain):
                manifest = pack(brain, d / "brain.zip")
            sig, last = signature(manifest), state(brain)
            if not force and last.get("sig") == sig and (where / str(last.get("name"))).is_file() and last.get("folder") == str(where):
                remember(brain, at=iso(now), problem=None)
                return {"made": False, "name": last["name"], "where": where}
            lock(d / "brain.zip", d / name, password)
            unlock(d / name, d / "again.zip", password)         # it only counts if it opens
            if digest(d / "again.zip") != digest(d / "brain.zip"):
                raise Trouble("the locked copy did not match what went in")
            part = where / (name + ".part")
            shutil.copyfile(d / name, part)
            if digest(part) != digest(d / name):
                raise Trouble(f"the copy did not arrive whole in {where}")
            replace(part, where / name)
            size = (where / name).stat().st_size
        unix = "" if manifest["brain"] == "." else manifest["brain"] + "/"
        win = unix.replace("/", "\\")
        guide = HOW.format(win=win, unix=unix, winto=win and "\\" + win[:-1], unixto=unix and "/" + unix[:-1])
        if not (where / GUIDE).exists() or (where / GUIDE).read_text(encoding="utf-8") != guide:
            (where / GUIDE).write_text(guide, encoding="utf-8")
        gone = surplus([p.name for p in copies(where)], now.date())
        for n in gone:
            (where / n).unlink()
        remember(brain, at=iso(now), name=name, sig=sig, folder=str(where), size=size, problem=None)
        return {"made": True, "name": name, "where": where, "size": size, "files": len(manifest["files"]), "thinned": gone}
    except Trouble as e:
        remember(brain, problem=str(e))
        raise
    except OSError as e:
        why = f"the copy could not be written: {e.strerror or e}"
        remember(brain, problem=why)
        raise Trouble(why) from e


# ---------------------------------------------------------------- getting it back
def restore(source: Path, to: Path, password=None) -> dict:
    """Put a copy (the locked file, or the folder it was unzipped into) back into an empty folder."""
    source, to = Path(source), Path(to)
    if to.exists() and (not to.is_dir() or any(to.iterdir())):
        raise Trouble(f"{to} is not empty. Choose a new folder, so nothing is overwritten.")
    with scratch() as d:
        if source.is_dir():
            if not (source / "manifest.json").is_file():
                raise Trouble(f"{source} is not an unzipped copy: manifest.json is missing")
            manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
            for rel, want in manifest["files"].items():
                if digest(source / "files" / rel) != want:
                    raise Trouble(f"{rel} is damaged in this copy")
            copy = lambda rel, p: shutil.copyfile(source / "files" / rel, p)
            bundle = source / "brain.bundle"
        else:
            if not source.is_file():
                raise Trouble(f"{source} is not there")
            unlock(source, d / "brain.zip", password() if callable(password) else password)
            with zipfile.ZipFile(d / "brain.zip") as z:
                manifest = open_zip(z)
                z.extractall(d / "open")
            copy = lambda rel, p: shutil.copyfile(d / "open" / "files" / rel, p)
            bundle = d / "open" / "brain.bundle"
        home = to.resolve()
        for rel in manifest["files"]:
            p = (home / rel).resolve()
            if home not in p.parents:
                raise Trouble(f"this copy names a file outside its folder: {rel}")
            p.parent.mkdir(parents=True, exist_ok=True)
            copy(rel, p)
        root = home if manifest["brain"] == "." else home / manifest["brain"]
        if manifest["bundle"]:
            if digest(bundle) != manifest["bundle"]:
                raise Trouble("the history is damaged in this copy")
            run = lambda *a: subprocess.run(["git", *a], cwd=root, capture_output=True, text=True, check=True, **QUIET)
            try:
                run("clone", "--quiet", "--no-checkout", str(bundle), str(d / "history"))
                shutil.move(str(d / "history" / ".git"), str(root / ".git"))
                run("remote", "remove", "origin")
                run("reset", "--quiet")     # the files are newer than the last commit, if anything
            except subprocess.CalledProcessError as e:
                raise Trouble(f"the history could not be put back: {e.stderr.strip()[:200]}") from e
    return {"files": len(manifest["files"]), "root": root, "made": manifest["made"], "manifest": manifest}


def check(brain, writing=None) -> dict:
    """Prove the newest copy works: open it, put it back in a spare folder, and compare."""
    from .config import Brain
    from .lint import lint
    from .vault import Vault
    found = copies(folder(brain))
    if not found:
        raise Trouble("there is no backup to check yet")
    with scratch() as d:
        r = restore(found[0], d / "back", password_of(brain))
        if is_git_repo(brain.root):
            ok = subprocess.run(["git", "fsck", "--no-dangling"], cwd=r["root"], capture_output=True, text=True, **QUIET)
            if ok.returncode:
                raise Trouble(f"the history in {found[0].name} has errors")
        again = Brain(r["root"])
        vault = Vault(again)
        errors = [f for f in lint(vault) if f.severity == "error"]
        now = {rel: digest(p) for rel, p in contents(brain).items()}
        old = r["manifest"]["files"]
        inner = "" if r["manifest"]["brain"] == "." else r["manifest"]["brain"] + "/"
        real = lambda k: not (k.startswith(inner) and k[len(inner):].startswith(NOISE))
        changed = sorted(k for k in {*now, *old} if real(k) and now.get(k) != old.get(k))
        out = {"name": found[0].name, "files": r["files"], "nodes": sum(1 for _ in vault.live()), "errors": len(errors),
               "changed": changed, "copies": len(found)}
    remember(brain, checked=iso(brain.clock.now()))
    return out
