"""The two AIs, and what each may see.

    local    a model run by Ollama on this computer. It may read anything.
    claude   Claude, through the owner's own Claude plan (the installed `claude`
             program, signed in once). It never gets private text.

Everything that leaves the computer goes through `claude()`, and everything handed to it
has first been through `privacy.screen()` or comes from a note that is not private. When one
cannot answer, the next one does, and the built-in rules are always there at the end.

Claude is started with no tools, no settings, no memory and an empty folder: it
gets a piece of text and returns a piece of text, so a note that tries to give it
orders has nothing to work with. Answers are data too: the engine checks every
field before using it (classify.AiClassifier, ask.py).
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from .journal import QUIET

STATE = ("system", "state", "ai.json")
OLLAMA = "http://127.0.0.1:11434"
DEFAULTS = {
    "enabled": False,
    "filing": ["claude", "local"],          # who files, first to last; the rules come after
    "answers": ["claude", "local"],
    "claude": {"filing": "haiku", "answers": "sonnet"},
    "local": {"model": "qwen3:8b", "search": "nomic-embed-text", "address": OLLAMA},
}
GAME_CARD = 15                              # percent: a full-screen window using this much is a game, even in its menu
NOT_A_GAME = ("Progman", "WorkerW", "Shell_", "Windows.UI.Core", "XamlExplorerHost", "Chrome_", "Mozilla")
_turn = threading.Lock()                    # one question at a time for the model on this computer


class Away(Exception):
    """This AI cannot answer now; the message says why, for the owner."""


def config(brain) -> dict:
    mine = brain.config.get("ai") or {}
    out = {**DEFAULTS, **mine}
    for k in ("claude", "local"):
        out[k] = {**DEFAULTS[k], **(mine.get(k) or {})}
    return out


def enabled(brain) -> bool:
    return config(brain).get("enabled") is True


# ---------------------------------------------------------------- resting
def _read(brain) -> dict:
    try:
        data = json.loads(brain.path(*STATE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def rest(brain, who: str, why: str, minutes: float):
    """Do not ask this one again for a while, so nobody waits for the same failure twice."""
    data = _read(brain)
    data[who] = {"why": why, "until": time.time() + minutes * 60}
    p = brain.path(*STATE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data) + "\n", encoding="utf-8", newline="\n")


def resting(brain, who: str) -> str | None:
    r = _read(brain).get(who) or {}
    return r.get("why") if float(r.get("until") or 0) > time.time() else None


def wake(brain, who: str | None = None):
    data = _read(brain)
    if who is None or data.pop(who, None) is not None:
        brain.path(*STATE).write_text(json.dumps({} if who is None else data) + "\n", encoding="utf-8", newline="\n")


# ---------------------------------------------------------------- the model on this computer
def _address(brain) -> str:
    """Only ever this computer: private notes are sent here."""
    a = str(config(brain)["local"]["address"]).rstrip("/")
    u = urlsplit(a)
    if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise Away("the address of the AI on this computer does not point at this computer")
    return a


def _post(brain, path: str, data: dict | None, timeout: float) -> dict:
    req = urllib.request.Request(_address(brain) + path, data=None if data is None else json.dumps(data).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        why = e.read().decode("utf-8", "replace")[:200]
        raise Away("the AI on this computer does not have its model yet" if e.code == 404 else f"the AI on this computer had a problem: {why}") from None
    except TimeoutError:
        raise Away("the AI on this computer took too long") from None
    except (OSError, ValueError):
        raise Away("the AI on this computer (Ollama) is not running") from None


def _ours(brain, model: str):
    """Ollama can also pass a question on to a hosted model. Never use one of those."""
    if "cloud" in model.lower():
        raise Away(f"{model} does not run on this computer")
    for m in _post(brain, "/api/tags", None, 5).get("models") or []:
        if m.get("name") in (model, model + ":latest") and (m.get("remote_host") or m.get("remote_model")):
            raise Away(f"{model} does not run on this computer")


def card_use() -> int | None:
    """How hard the graphics card works right now, in percent, or None when there is no card to ask."""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=5, **QUIET)
        return int(r.stdout.split()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def fills(kind: str, window: tuple, screen: tuple) -> bool:
    """A window that covers its whole screen and is not the desktop or a browser."""
    return not kind.startswith(NOT_A_GAME) and all(abs(a - b) <= 2 for a, b in zip(window, screen))


def game_in_front() -> bool:
    """Looks at the window in front. Windows' own "something is full screen" flag will not do:
    a moving wallpaper or an overlay keeps it on all day."""
    if os.name != "nt":
        return False
    from ctypes import wintypes as w

    class Info(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("screen", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]

    u = ctypes.WinDLL("user32")
    u.GetForegroundWindow.restype, u.MonitorFromWindow.restype = w.HWND, w.HMONITOR
    u.MonitorFromWindow.argtypes = [w.HWND, w.DWORD]
    u.GetMonitorInfoW.argtypes = [w.HMONITOR, ctypes.POINTER(Info)]
    u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    front = u.GetForegroundWindow()
    if not front:
        return False
    r, info, kind = w.RECT(), Info(), ctypes.create_unicode_buffer(120)
    info.size = ctypes.sizeof(info)
    if not u.GetWindowRect(front, ctypes.byref(r)) or not u.GetMonitorInfoW(u.MonitorFromWindow(front, 2), ctypes.byref(info)):
        return False
    u.GetClassNameW(front, kind, 120)
    return fills(kind.value, (r.left, r.top, r.right, r.bottom),
                 (info.screen.left, info.screen.top, info.screen.right, info.screen.bottom))


def card_busy() -> bool:
    """A game is being played. How busy the card is says little by itself: a moving wallpaper
    can fill it, and the model answers well beside one."""
    if not game_in_front():
        return False
    use = card_use()
    return use is None or use >= GAME_CARD


def local(brain, system: str, text: str, schema: dict | None = None, timeout: float = 60, longest: int = 700):
    """Ask the model on this computer. Returns text, or the parsed JSON when a schema is given."""
    c = config(brain)["local"]
    why = resting(brain, "local")
    if why:
        raise Away(why)
    with _turn:
        _ours(brain, c["model"])
        if card_busy():
            raise Away("a game is using the graphics card, so the AI on this computer is standing aside")
        ask = {"model": c["model"], "stream": False, "think": False, "keep_alive": "3m",
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
               "options": {"temperature": 0, "num_ctx": 8192, "num_predict": longest}}
        if schema:
            ask["format"] = schema
        out = (_post(brain, "/api/chat", ask, timeout).get("message") or {}).get("content") or ""
    out = re.sub(r"<think>.*?</think>", "", out, flags=re.DOTALL).strip()
    return _parse(out, "the AI on this computer") if schema else out


def embed(brain, texts: list[str], timeout: float = 90) -> list[list[float]]:
    """Numbers that place texts by meaning, made on this computer. Light work: a busy card does not stop it."""
    c = config(brain)["local"]
    _ours(brain, c["search"])
    return _post(brain, "/api/embed", {"model": c["search"], "input": texts, "keep_alive": "3m"}, timeout).get("embeddings") or []


# ---------------------------------------------------------------- Claude
def claude_program() -> str | None:
    found = shutil.which("claude")
    if found:
        return found
    p = Path.home() / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    return str(p) if p.is_file() else None


def _clean_env() -> dict:
    """Only the owner's own sign-in may be used, never a key or a setting left behind by another program."""
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(("ANTHROPIC_", "CLAUDE"))}


def claude(brain, system: str, text: str, schema: dict | None = None, job: str = "answers", timeout: float = 60):
    """Ask Claude. `text` must hold nothing private: see privacy.py."""
    why = resting(brain, "claude")
    if why:
        raise Away(why)
    program = claude_program()
    if not program:
        raise Away("the claude program is not installed")
    args = [program, "-p", "--safe-mode", "--model", str(config(brain)["claude"].get(job) or "sonnet"), "--tools", "",
            "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands", "--no-session-persistence",
            "--output-format", "json", "--system-prompt", system]
    if schema:
        args += ["--json-schema", json.dumps(schema)]
    empty = Path(tempfile.gettempdir()) / "brain-ai-empty"
    empty.mkdir(exist_ok=True)
    try:
        r = subprocess.run(args, input=text, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, cwd=empty, env=_clean_env(), **QUIET)
    except subprocess.TimeoutExpired:
        raise Away("Claude took too long") from None
    except OSError as e:
        raise Away(f"Claude could not be started: {e.strerror or e}") from None
    try:
        out = json.loads(r.stdout[r.stdout.index("{"):])
    except ValueError:
        out = {"is_error": True, "result": (r.stderr or r.stdout)[:300]}
    if out.get("is_error") or r.returncode:
        raise Away(_claude_trouble(brain, str(out.get("result") or r.stderr or "")))
    if schema:
        got = out.get("structured_output")
        return got if isinstance(got, dict) else _parse(str(out.get("result") or ""), "Claude")
    return str(out.get("result") or "").strip()


def _claude_trouble(brain, said: str) -> str:
    low = said.lower()
    if any(w in low for w in ("authenticate", "log in", "login", "logged in", "oauth", "api key", "401")):
        why, minutes = "Claude is not signed in on this computer", 10
    elif "limit" in low or "429" in low or "credit" in low:
        why, minutes = "your Claude allowance is used up for now", 30
    elif any(w in low for w in ("connect", "network", "resolve", "offline", "timed out", "fetch failed")):
        why, minutes = "Claude can't be reached; check the internet", 2
    else:
        return "Claude had a problem: " + " ".join(said.split())[:160]
    rest(brain, "claude", why, minutes)
    return why


def _parse(text: str, who: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    try:
        out = json.loads(text[start:end + 1]) if start >= 0 else None
    except ValueError:
        out = None
    if not isinstance(out, dict):
        raise Away(f"{who} gave an answer that could not be read")
    return out


def status(brain) -> dict:
    """For the page: who is there. Quick: it does not ask Claude anything."""
    if not enabled(brain):
        return {"on": False}
    here = None
    try:
        _post(brain, "/api/version", None, 1.5)
    except Away as e:
        here = str(e)
    return {"on": True, "claude": resting(brain, "claude") or (None if claude_program() else "the claude program is not installed"),
            "local": here}
