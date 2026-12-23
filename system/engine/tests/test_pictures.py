"""Pictures on notes: what is taken, where it is shown, and who has to give the PIN for it."""
import base64
import json
import struct
import unittest
import urllib.error
import urllib.request
import zlib

from test_phone import PhoneBase

from brain import ask, homes, lint, lockbox, phone, pictures
from brain.vault import Vault


def png(wide=4, high=3, tint=0) -> bytes:
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + bytes([tint] * wide * 3)) * high)) + part(b"IEND", b"")


def sent(*tints, small=True) -> list:
    b = lambda data: base64.b64encode(data).decode()
    return [{"full": b(png(40, 30, t)), **({"small": b(png(8, 6, t))} if small else {})} for t in tints]


class What(unittest.TestCase):
    def test_only_real_pictures_and_their_size(self):
        jpg = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08\x00\x20\x00\x40\x03" + b"\0" * 20
        webp = b"RIFF\0\0\0\0WEBPVP8X\x0a\0\0\0\0\0\0\0" + (639).to_bytes(3, "little") + (479).to_bytes(3, "little")
        self.assertEqual(pictures.look(png(7, 9)), ("png", 7, 9))
        self.assertEqual(pictures.look(jpg), ("jpg", 64, 32))
        self.assertEqual(pictures.look(webp), ("webp", 640, 480))
        for no in (b"", b"<svg onload=alert(1)>", b"GIF89a....", b"\xff\xd8\xff", png(1, 1)[:10], png(20_000, 1), b"RIFF\0\0\0\0WEBPVP8 "):
            with self.assertRaises(ValueError):
                pictures.look(no)

    def test_only_its_own_names(self):
        for no in ("../system/state/helper.json", "x.png", "2026-12-23-0123456789ab.svg", "2026-12-23-0123456789ab.png/..", "", "2026-12-23-0123456789ab.png\n"):
            self.assertIsNone(pictures.NAME.fullmatch(no))


class OnThePC(PhoneBase):
    def put(self, **ev):
        return self.post("picture", {"do": "add", **ev})

    def raw(self, path):
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{self.port}/{self.key}/{path}", timeout=20) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def shown(self, nid):
        return next(n for n in json.loads(self.raw("data")[1])["data"]["nodes"] if n["id"] == nid)

    def test_a_picture_goes_on_a_note_and_is_kept_once(self):
        self.note("notes/a.md", "n-a", "note", "Games", "words")
        r = self.put(node="n-a", pics=sent(1))
        self.assertEqual((r["ok"], [p[1:] for p in r["pics"]]), (True, [[40, 30]]))
        name = r["pics"][0][0]
        self.assertEqual(self.shown("n-a")["pics"], r["pics"])
        status, body, head = self.raw("picture/" + name)
        self.assertEqual((status, body, head["Content-Type"]), (200, png(40, 30, 1), "image/png"))
        self.assertIn("immutable", head["Cache-Control"])
        self.assertEqual(self.raw("picture/" + pictures.small(name))[1], png(8, 6, 1))
        self.put(node="n-a", pics=sent(1))                          # the same one again
        self.assertEqual(len(self.shown("n-a")["pics"]), 1)
        self.assertEqual(len(list((self.root / "pictures").iterdir())), 2)
        self.assertIn("words", self.read("notes/a.md"))
        self.assertEqual(self.raw("picture/2026-12-23-0123456789ab.png")[0], 404)
        self.assertEqual(self.raw("picture/../system/config.yaml")[0], 404)

    def test_on_top_off_and_back(self):
        self.note("notes/a.md", "n-a", "note", "Games", "words")
        a, b, c = (p[0] for p in self.put(node="n-a", pics=sent(1, 2, 3))["pics"])
        names = lambda: [p[0] for p in self.shown("n-a").get("pics", [])]
        self.post("picture", {"do": "top", "node": "n-a", "name": c})
        self.assertEqual(names(), [c, a, b])
        r = self.post("picture", {"do": "off", "node": "n-a", "name": a})
        self.assertEqual((r["at"], names()), (1, [c, b]))
        self.assertTrue((self.root / "pictures" / a).exists())      # nothing is deleted
        self.assertEqual(self.raw("picture/" + a)[0], 404)          # but it is on no note, so it is not shown
        self.post("picture", {"do": "back", "node": "n-a", "name": a, "at": 1})
        self.assertEqual(names(), [c, a, b])
        self.assertFalse(self.post("picture", {"do": "back", "node": "n-a", "name": "2026-12-23-0123456789ab.png"})["ok"])
        self.assertFalse(self.post("picture", {"do": "top", "node": "n-a", "name": "../../x"})["ok"])

    def test_what_is_refused_leaves_nothing_behind(self):
        self.note("notes/a.md", "n-a", "note", "Games", "words")
        self.note("inbox/raw.md", "c-1", "capture", "raw", "words")
        for ev in ({"node": "nobody", "pics": sent(1)}, {"node": "c-1", "pics": sent(1)}, {"node": "n-a", "pics": []}, {"node": "n-a", "pics": "x"}, {"node": "n-a"},
                   {"node": "n-a", "pics": [*sent(1), {"full": "PHN2Zz4="}]}, {"node": "n-a", "pics": [{"full": "%%%"}]}, {"node": "n-a", "pics": sent(1) * 13}):
            self.assertFalse(self.put(**ev)["ok"], ev)
        self.assertFalse((self.root / "pictures").exists())

    def test_one_on_its_own_is_a_card_and_has_nothing_to_file(self):
        self.note("areas/mind.md", "a-mind", "area", "Mind", "x", "category: mind\n")
        first, second = self.put(pics=sent(1), area="a-mind"), self.put(pics=sent(2))
        n = self.shown(first["node"])
        self.assertEqual((n["bare"], n["area"], n["type"]), (True, "a-mind", "note"))
        v = Vault(self.brain)
        self.assertNotIn("D001", {f.code for f in lint.lint(v) if f.path in {str(v.by_id[x["node"]].path) for x in (first, second)}})
        self.assertNotIn(first["node"], {p["node"] for p in ask.passages(v)})
        self.assertNotIn(first["node"], {x.id for x in homes._all(v, "note")})
        self.run_organize()
        self.assertEqual(Vault(self.brain).by_id[first["node"]].fm["category"], "mind")

    def test_words_that_come_with_it_stay_one_note(self):
        r = self.put(text="buy this lamp for the desk\n\n- warm light\n- not too tall", pics=sent(1, 2))
        told = json.loads(self.raw("filed/" + r["id"])[1])["told"]
        n = self.shown(told[0]["node"])
        self.assertEqual((n["type"], len(n["pics"])), ("note", 2))
        self.assertIn("- not too tall", n["body"])
        r = self.put(text="idea: a lamp made of old books", pics=sent(3))
        self.assertEqual(self.shown(json.loads(self.raw("filed/" + r["id"])[1])["told"][0]["node"])["type"], "idea")

    def test_a_lost_file_is_noticed(self):
        self.note("notes/a.md", "n-a", "note", "Games", "words", "pictures: [2026-12-23-0123456789ab.png]\n")
        self.assertIn("F012", {f.code for f in lint.lint(Vault(self.brain))})
        self.assertNotIn("pics", self.shown("n-a"))

    def test_an_ai_can_not_move_a_picture(self):
        self.assertIn("pictures", self.brain.schema["protected_fields"])


class Private(PhoneBase):
    """The pictures of a private note show and its words do not. Beside a password, and on a day page, the PIN covers both."""
    def setUp(self):
        super().setUp()
        self.note("notes/open.md", "n-open", "note", "Open one", "words")
        self.note("notes/hid.md", "n-hid", "note", "Hidden title", "zqbody", "sensitive: true\ntags: [zqtag]\n")
        self.note("notes/pass.md", "n-pass", "note", "Another", "wifi password: zqpass1", "sensitive: true\n")
        self.post("phone", {"do": "pin", "pin": "2580"})
        self.cookie = self.connect()
        self.free = self.post("picture", {"do": "add", "node": "n-open", "pics": sent(1)})["pics"][0][0]
        self.seen = self.post("picture", {"do": "add", "node": "n-hid", "pics": sent(2)})["pics"][0][0]
        answer = self.post("picture", {"do": "add", "node": "n-pass", "pics": sent(3)})
        self.assertEqual(set(answer), {"ok", "node"})               # adding shows nothing of a note that holds its pictures back
        self.held = pictures.named(next(n for n in Vault(self.brain).live() if n.id == "n-pass"))[0]

    def get(self, path):
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{self.port}/{self.key}/{path}", timeout=20) as r:
            return r.read(), r.headers

    def of(self, data, nid):
        return next(n for n in data["nodes"] if n["id"] == nid)

    def test_on_this_pc_its_words_stay_shut_and_its_pictures_show(self):
        page = self.get("")[0].decode()
        for word in ("zqbody", "zqpass1", self.held):
            self.assertNotIn(word, page)
        data = json.loads(self.get("data")[0])["data"]
        n = self.of(data, "n-hid")
        self.assertEqual((n["pics"], n["cov"], "body" in n, "held" in n), ([[self.seen, 40, 30]], True, False, False))
        self.assertEqual((self.of(data, "n-pass")["held"], "pics" in self.of(data, "n-pass")), (True, False))
        body, head = self.get("picture/" + self.seen)
        self.assertEqual((body, head["Content-Type"]), (png(40, 30, 2), "image/png"))
        self.assertIn("locked", json.loads(self.get("private/n-hid")[0]))

    def test_beside_a_password_the_pin_comes_first(self):
        for name in (self.held, pictures.small(self.held)):
            self.assertEqual(json.loads(self.get("picture/" + name)[0])["locked"], "n-pass")
        self.assertFalse(self.post("picture", {"do": "off", "node": "n-pass", "name": self.held})["ok"])
        self.post("unlock", {"pin": "2580", "for": "n-pass"})
        self.assertEqual(json.loads(self.get("private/n-pass")[0])["pics"][0][0], self.held)
        body, head = self.get("picture/" + self.held)
        self.assertEqual((body, head["Cache-Control"]), (png(40, 30, 3), "no-store"))
        self.post("lock", {"for": "n-pass"})
        self.assertIn("locked", json.loads(self.get("picture/" + self.held)[0]))

    def test_on_the_phone_too(self):
        for where in ("data", "keep"):
            text = self.far(where)[1].decode()
            for word in ("zqbody", "zqtag", "zqpass1", self.held):
                self.assertNotIn(word, text)
            n = self.of(json.loads(text)["data"], "n-hid")
            self.assertEqual((n["pics"], n["cov"], n["sens"]), ([[self.seen, 40, 30]], True, True))
            self.assertLessEqual(set(n), {*phone.SHUT_NODE, "sens", "cov", "pics"})
        for name, made in ((self.free, 1), (self.seen, 2)):
            status, body, head = self.far("picture/" + name)
            self.assertEqual((status, body, head["X-Keep"], head["Cache-Control"]), (200, png(40, 30, made), "1", "no-store"))
        self.assertIn("locked", self.ask("picture/" + self.held))
        self.ask("unlock", {"pin": "2580", "for": "n-pass"})
        _, body, head = self.far("picture/" + self.held)
        self.assertEqual((body, head["X-Keep"]), (png(40, 30, 3), None))
        for name in (self.free, self.seen):
            self.assertEqual(self.far("picture/" + name, cookie="__Host-brain=nobody")[0], 401)

    def test_a_day_page_keeps_its_own_locked_on_the_phone(self):
        day = json.loads(self.get("data")[0])["data"]["day"]["page"]
        name = self.post("picture", {"do": "add", "node": day, "pics": sent(4)})["pics"][0][0]      # on this computer a day page is open
        d = self.ask("keep")["data"]
        self.assertNotIn(name, json.dumps(d))
        self.assertIn("locked", self.ask("picture/" + name))
        box = d["box"]
        key = lockbox.unseal(lockbox.from_pin("2580", bytes.fromhex(box["salt"]), box["rounds"]), box["lid"], "lid")
        got, wide, high, mark = json.loads(lockbox.unseal(key, box["notes"][day], "note:" + day))["pics"][0]
        self.assertEqual((got, wide, high, d["sealed"]), (name, 40, 30, [mark]))        # and not the one beside a password
        r = self.ask("sealed/" + mark)
        self.assertEqual(lockbox.unseal(key, r["sealed"], "picture:" + mark), png(8, 6, 4))
        for no in (name, "0" * 16, *(lockbox.mark(phone.state(self.brain)["box"], x) for x in (self.held, self.seen))):
            self.assertEqual(self.far("sealed/" + no)[0], 404)

    def test_a_password_written_into_it_later_covers_them_at_once(self):
        def write(text):
            note = self.post_get("note/n-open")
            self.assertTrue(self.post("edit", {"node": "n-open", "was": note["was"], "title": note["title"], "text": text, "set": {"private": True}})["ok"])
        write("words")
        self.assertEqual(self.far("picture/" + self.free)[0:2], (200, png(40, 30, 1)))
        self.post("unlock", {"pin": "2580", "for": "n-open"})
        write("the wifi password: zqpass2")
        self.assertIn("locked", self.ask("picture/" + self.free))
        self.post("lock", {"for": "n-open"})
        self.assertIn("locked", json.loads(self.get("picture/" + pictures.small(self.free))[0]))

    def post_get(self, path):
        return json.loads(self.get(path)[0])["note"]

    def test_a_picture_the_phone_sent_twice_is_taken_once(self):
        ev = {"id": "p-1", "do": "add", "pics": sent(7)}
        first, again = self.ask("picture", ev), self.ask("picture", ev)
        self.assertTrue(first["ok"] and again["again"])
        self.assertEqual(sum(bool(n.fm.get("pictures")) for n in Vault(self.brain).live()), 4)
        ev = {"id": "p-2", "do": "add", "pics": sent(8), "text": "a lamp I like"}
        first, again = self.ask("picture", ev), self.ask("picture", ev)
        self.assertEqual(first["id"], again["id"])
        self.ask("filed/" + first["id"])            # wait for it: the next test takes the folder away


if __name__ == "__main__":
    unittest.main()
