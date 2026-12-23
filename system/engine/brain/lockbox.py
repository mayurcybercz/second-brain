"""The lock on what is private in the copy the owner's phone keeps (phone.py puts it in, page/lockbox.js opens it).

Private text goes to the phone's memory only as sealed text. The key is 32 random bytes that this computer makes. The phone
gets that key too, but sealed with the PIN (`lid`), and the PIN is not on the phone: without it there is nothing to read.
What is changed on the phone comes back sealed with the same key, which shows that the PIN was given there.

Python has no AES without an extra package, so the parts it does have are put together in the usual way: HMAC-SHA256
over a counter makes the key stream, a second HMAC-SHA256 over the result notices any change (encrypt, then
authenticate). `about` says what a sealed text is for, so that one can't be put in the place of another.

A PIN is short. PBKDF2 makes every guess slow (ROUNDS), but somebody who gets the storage out of the phone can try them on
a graphics card, thousands a second: 4 digits in seconds, 8 in hours, 12 in years. This lock stops a finder; against an
expert it is the phone's own encryption that counts. That is why a note with a password in it never goes there.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets

ROUNDS = 1_000_000
OLDER = 4                                       # keys from before a new PIN: a change may still be on its way


def _keys(key: bytes, about: str) -> tuple[bytes, bytes]:
    return hmac.digest(key, b"text|" + about.encode(), "sha256"), hmac.digest(key, b"seal|" + about.encode(), "sha256")


def _mix(key: bytes, nonce: bytes, data: bytes) -> bytes:
    stream = b"".join(hmac.digest(key, nonce + i.to_bytes(4, "big"), "sha256") for i in range((len(data) + 31) // 32))[:len(data)]
    return (int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")).to_bytes(len(data), "big")


def seal(key: bytes, data: bytes, about: str) -> str:
    text, mark = _keys(key, about)
    nonce = secrets.token_bytes(16)
    body = nonce + _mix(text, nonce, data)
    return base64.b64encode(body + hmac.digest(mark, body, "sha256")).decode()


def unseal(key: bytes, sealed: str, about: str) -> bytes:
    """Raises ValueError when the key is another one, or anything was changed."""
    try:
        raw = base64.b64decode(str(sealed).encode(), validate=True)
    except ValueError:
        raw = b""
    text, mark = _keys(key, about)
    body, tag = raw[:-32], raw[-32:]
    if len(raw) < 48 or not hmac.compare_digest(hmac.digest(mark, body, "sha256"), tag):
        raise ValueError("this can't be opened: the PIN has changed since, or it was damaged")
    return _mix(text, body[:16], body[16:])


def from_pin(pin: str, salt: bytes, rounds: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", str(pin).encode(), salt, rounds)


def make(pin: str, before: dict | None = None) -> dict:
    """A new box for this PIN, as phone.json remembers it. `before`: the last one, whose key still opens what is on its way."""
    key, salt = secrets.token_bytes(32), secrets.token_bytes(16)
    old = {**(before or {}).get("old", {}), **({before["id"]: before["key"]} if before else {})}
    return {"id": secrets.token_hex(4), "key": key.hex(), "salt": salt.hex(), "rounds": ROUNDS,
            "lid": seal(from_pin(pin, salt, ROUNDS), key, "lid"), "old": dict(list(old.items())[-OLDER:])}


def pack(box: dict, notes: dict[str, dict]) -> dict:
    """What the phone keeps: each note sealed on its own, and nothing that opens them without the PIN."""
    key = bytes.fromhex(box["key"])
    return {**{k: box[k] for k in ("id", "salt", "rounds", "lid")},
            "old": {i: seal(key, bytes.fromhex(k), "old:" + i) for i, k in box["old"].items()},
            "notes": {i: seal(key, json.dumps(n, ensure_ascii=False).encode(), "note:" + i) for i, n in notes.items()}}


def mark(box: dict, name: str) -> str:
    """What a private picture is called where it can be seen: nothing about the picture can be read from it."""
    return hmac.digest(bytes.fromhex(box["key"]), b"picture|" + name.encode(), "sha256").hex()[:16]


def change(box: dict | None, ev: dict) -> dict:
    """A change to a private note as it was made on the phone. Only what is inside the seal counts."""
    keys = {**box["old"], box["id"]: box["key"]} if box else {}
    key = keys.get(str(ev.get("box")))
    if key is None:
        raise ValueError("this was locked with an older PIN, and your computer can't open it any more")
    inside = json.loads(unseal(bytes.fromhex(key), ev.get("sealed"), "edit:" + str(ev.get("id"))))
    return {**{k: inside.get(k) for k in ("node", "was", "prev", "title", "text", "set", "base")}, "id": ev.get("id")}
