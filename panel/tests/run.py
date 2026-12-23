"""python panel/tests/run.py      every test in a program of its own, up to six at a time (Windows only)"""
import os
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D))


def names(s):
    for t in s:
        yield from names(t) if isinstance(t, unittest.TestSuite) else [t.id()]


def one(name):
    try:
        r = subprocess.run([sys.executable, "-B", "-W", "ignore", "-m", "unittest", name], cwd=D, capture_output=True, text=True, timeout=120)
        return name, r.returncode == 0 and "OK" in r.stderr, r.stderr
    except subprocess.TimeoutExpired:
        return name, False, "too long"


if __name__ == "__main__":
    if os.name != "nt":
        sys.exit(print("skipped: the panel is for Windows"))
    todo = [n for n in names(unittest.defaultTestLoader.discover(str(D))) if ".Base." not in n and all(w in n for w in sys.argv[1:])]
    bad = 0
    with ThreadPoolExecutor(min(6, os.cpu_count() or 2)) as pool:
        for name, ok, said in pool.map(one, todo):
            bad += not ok
            if not ok:
                print("FAIL", name, "\n", said[-1500:])
    print(f"{len(todo) - bad} of {len(todo)} tests are fine")
    sys.exit(bool(bad))
