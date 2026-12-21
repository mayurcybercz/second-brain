"""A demo brain behind a real helper, with stand-ins for the AI. `stub` also stands in for island.js and web.js."""
import sys, time, shutil, re
from datetime import timedelta
from pathlib import Path
E = Path(__file__).resolve().parents[4]; sys.path.insert(0, str(E / "system/engine"))
from brain import ai, change, classify, demo, helper, privacy, ui
from brain.config import Brain
B = Path(sys.argv[1]).resolve(); port = sys.argv[2]; stub = len(sys.argv) > 3 and sys.argv[3] == "stub"
demo.build(B, E)
c = B / "system/config.yaml"; t = c.read_text(encoding="utf-8")
c.write_text(t.replace("backend: heuristic", "backend: ai").replace("  enabled: false", "  enabled: true").replace("port: 8377", f"port: {port}"), encoding="utf-8")
def put(folder, nid, kind, title, body, more=""):
    (B / folder / f"{nid}.md").write_text(f"---\nid: {nid}\ntype: {kind}\ntitle: {title}\nstatus: active\ncreated: 2026-12-01\nupdated: 2026-12-01\nauthor: human\n{more}---\n\n# {title}\n\n{body}\n", encoding="utf-8", newline="\n")
put("worklists", "buy", "worklist", "Grocery list", "- [ ] Desk lamp\n- [ ] Umbrella\n- [ ] Olive soap", "board: daily\ncategory: home\n")
put("notes", "self", "note", "Quiet wishes", "- Stop losing the umbrella", "sensitive: true\n")
if stub:
    parts = B.parent / (B.name + "-page"); shutil.copytree(ui.PARTS, parts, dirs_exist_ok=True)
    (parts / "island.js").write_text('const Island = { calls: [], open(el) { el.classList.add("flat"); return false; }, show(y) { $("#island").hidden = !y; }, set(s) { Island.last = s; $("#island").replaceChildren(...s.shelves.map(x => h("a", { class: "sign glass", href: x.href }, x.title))); }, cheer(k, i) { Island.calls.push([k, i]); } };\n', encoding="utf-8")
    (parts / "web.js").write_text('const Web = { open() {}, show(y) { $("#web").hidden = !y; }, set(s) { Web.last = s; $("#web").replaceChildren(...s.areas.map(a => h("a", { class: "hub", href: "#map/" + a.id }, a.title))); } };\n', encoding="utf-8")
    ui.PARTS = parts
def items(t, tag): return [p.split("\n", 1)[1].split("\n</" + tag)[0] for p in t.split(f"<{tag} ")[1:]]
def local(brain, system, text, schema=None, timeout=60, longest=700):
    time.sleep(.2)
    if system == change.ASK: return {"changes": []}
    if system == privacy.SCREEN: return {"items": [{"about": "nothing"} for _ in items(text, "note")]}
    if schema is classify.FILE_SHAPE: return {"items": [{"kind": "idea", "title": x[:60], "category": "home", "tags": ["home"], "confidence": .9} for x in items(text, "item")]}
    return {"found": True, "answer": "Umbrella and soap [1]."}
def away(*a, **k): raise ai.Away("signed out")
ai.claude = away; ai.local = local; ai.embed = away
mk = lambda: Brain(B); print(helper.address(helper.settings(mk())), flush=True); helper.serve(mk, tick=3)
