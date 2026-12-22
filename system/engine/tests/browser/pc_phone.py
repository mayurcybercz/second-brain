"""A demo brain, its helper, and a stand-in for Tailscale: http://127.0.0.1:<out>/ behaves like the private address.
GET /__off and /__on switch the "PC" off and on; /__fail makes the computer take a click but lose the answer."""
import http.client, json, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
E = Path(__file__).resolve().parents[4]; sys.path.insert(0, str(E / "system/engine"))
from brain import ai, change, classify, demo, helper, phone, privacy
from brain.config import Brain
B = Path(sys.argv[1]).resolve(); port, out = int(sys.argv[2]), int(sys.argv[3])
demo.build(B, E)
c = B / "system/config.yaml"; t = c.read_text(encoding="utf-8")
c.write_text(t.replace("backend: heuristic", "backend: ai").replace("  enabled: false", "  enabled: true").replace("port: 8377", f"port: {port}"), encoding="utf-8")
def put(folder, nid, kind, title, body, more=""):
    (B / folder / f"{nid}.md").write_text(f"---\nid: {nid}\ntype: {kind}\ntitle: {title}\nstatus: active\ncreated: 2026-12-01\nupdated: 2026-12-01\nauthor: human\n{more}---\n\n# {title}\n\n{body}\n", encoding="utf-8", newline="\n")
put("worklists", "buy", "worklist", "Grocery list", "- [ ] Desk lamp\n- [ ] Umbrella\n- [ ] Olive soap", "board: daily\ncategory: home\n")
put("notes", "self", "note", "Quiet wishes", "- Stop losing the umbrella\n- zqsecret words", "sensitive: true\n")
put("notes", "plain", "note", "Plan the trip", "- book the train\n- pack the tent", "category: home\ntags: [travel]\n")
put("notes", "mixed", "note", "Mixed note", "- an open line\n- zqline is private #private", "category: home\n")
if B.name == "b-private":
    put("worklists", "gifts", "worklist", "Gift list", "- [ ] zqring\n- [ ] zqbook", "board: daily\nsensitive: true\n")
    put("notes", "bank", "note", "Bank things", "- password: zqhunter2", "sensitive: true\n")
NET = {"BackendState": "Running", "Self": {"DNSName": "home.tail0.ts.net.", "UserID": 7, "HostName": "home", "TailscaleIPs": ["100.1.1.1"]}, "User": {"7": {"LoginName": "me@example.com"}},
       "Peer": {"a": {"HostName": "Galaxy", "TailscaleIPs": ["100.1.1.2"]}}}
phone.tailscale = lambda *a, wait=0: json.dumps(NET) if a[0] == "status" else ""
def items(t, tag): return [p.split("\n", 1)[1].split("\n</" + tag)[0] for p in t.split(f"<{tag} ")[1:]]
def local(brain, system, text, schema=None, timeout=60, longest=700):
    time.sleep(.2)
    if system == change.ASK: return {"changes": []}
    if system == privacy.SCREEN: return {"items": [{"about": "nothing"} for _ in items(text, "note")]}
    if schema is classify.FILE_SHAPE: return {"items": [{"kind": "idea", "title": x[:60], "category": "home", "tags": ["home"], "confidence": .9} for x in items(text, "item")]}
    return {"found": True, "answer": "Umbrella and soap [1]."}
def away(*a, **k): raise ai.Away("signed out")
ai.claude = away; ai.local = local; ai.embed = away
FAR, SW = "home.tail0.ts.net:8443", {"off": False, "fail": False, "code": helper.code_version()}
helper.Keeper.code = property(lambda s: SW["code"], lambda s, v: None)
class Link(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def go(self):
        if self.path.startswith("/__"):
            SW["off"] = self.path == "/__off"; SW["fail"] = self.path == "/__fail"; SW["code"] = "newer1234567" if self.path == "/__code" else SW["code"]
            self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers(); return
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if SW["off"]: self.close_connection = True; self.connection.close(); return
        head = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "origin", "connection")}
        head |= {"Host": FAR, "Tailscale-User-Login": "me@example.com", "X-Forwarded-For": "100.1.1.2"}
        if self.headers.get("Origin") == f"http://127.0.0.1:{out}": head["Origin"] = "https://" + FAR
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=60); c.request(self.command, self.path, body or None, head); r = c.getresponse(); data = r.read()
        except OSError:
            self.send_response(502); self.send_header("Content-Length", "0"); self.end_headers(); return
        if SW["fail"] and self.command == "POST" and self.path in ("/click", "/add", "/edit"): SW["fail"] = False; self.close_connection = True; self.connection.close(); return
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("transfer-encoding", "connection", "server", "date"): self.send_header(k, v)
        self.end_headers(); self.wfile.write(data)
    do_GET = do_POST = go
mk = lambda: Brain(B)
class Net(ThreadingHTTPServer):
    def server_bind(self): TCPServer.server_bind(self); self.server_name, self.server_port = self.server_address[:2]      # without asking the network for this computer's name: slow on a Mac
link = Net(("127.0.0.1", out), Link); link.daemon_threads = True; threading.Thread(target=link.serve_forever, daemon=True).start()
print(helper.address(helper.settings(mk())), flush=True); helper.serve(mk, tick=3)
