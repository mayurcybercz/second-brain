"""One writer at a time: the page's helper and a command in the terminal take turns.

The lock belongs to the process, not to the file: if a program crashes, the
operating system releases it. Inside one process it can be taken again by the
thread that holds it.
"""
from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager

STATE = ("system", "state")
_threads = threading.RLock()
_held: dict[str, int] = {}


def _try(fd) -> bool:
    try:
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _release(fd):
    if os.name == "nt":
        import msvcrt
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)


def writing(brain, wait: float = 30.0):
    """Hold the brain's write lock; raises TimeoutError if another writer keeps it."""
    return turn(brain, "writer.lock", wait)


@contextmanager
def turn(brain, name: str, wait: float):
    """One program at a time for whatever `name` stands for; raises TimeoutError if it stays taken."""
    p = brain.path(*STATE, name)
    key = str(p)
    with _threads:
        if _held.get(key):
            _held[key] += 1
            try:
                yield
            finally:
                _held[key] -= 1
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(p, os.O_RDWR | os.O_CREAT)
        try:
            end = time.monotonic() + wait
            while not _try(fd):
                if time.monotonic() > end:
                    raise TimeoutError("another brain command is still running; try again in a moment")
                time.sleep(0.05)
            _held[key] = 1
            try:
                yield
            finally:
                _held.pop(key, None)
                _release(fd)
        finally:
            os.close(fd)
