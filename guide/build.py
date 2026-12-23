"""Builds the guide: one page that explains the brain and holds a sample of it to click through.

    python guide/build.py [--out FILE] [--repo ADDRESS]     writes one file with everything in it
    python guide/build.py --check                           does sorter.js find the same places as the engine?

The page is the engine's own: its island, web, styles and scripts, on the example notes in system/example/. What the helper
does on a real computer, helper.js imitates here in memory. The place of a sentence is found by the engine's own rules
(sorter.js), and what an approved suggestion changes was worked out beforehand by the engine, on a copy."""
from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "system" / "engine"))
from brain import classify, days, derive, edits, evolve, example, homes, privacy, proposals, scenes, textparse, ui  # noqa: E402
from brain.cli import cycle  # noqa: E402
from brain.config import Brain  # noqa: E402
from brain.graph import STOP  # noqa: E402
from brain.journal import Journal  # noqa: E402
from brain.lock import writing  # noqa: E402
from brain.util import load_yaml  # noqa: E402
from brain.vault import Vault  # noqa: E402

PARTS = ROOT / "system" / "engine" / "brain" / "page"
read = lambda p: p.read_text(encoding="utf-8")


def page_of(brain):
    vault = Vault(brain)
    vault.sync_registry(Journal(brain))
    return vault, ui.Page(derive.Deriver(vault, [], Journal(brain)))


def make(folder: Path) -> Brain:
    brain = Brain(example.build(folder, ROOT, git=False))
    with writing(brain):
        cycle(brain, "weekly", quiet=True)
    return brain


def approvals(brain, props, before, spare: Path) -> dict:
    """What each suggestion changes when it is approved: done by the engine, each on its own copy."""
    out = {}
    for p in props:
        copy = Path(shutil.copytree(brain.root, spare / p["id"]))
        b = Brain(copy)
        with writing(b):
            vault, journal = Vault(b), Journal(b)
            said, _ = proposals.settle(vault, journal, p["id"], "approve")
            _, page = page_of(b)
            after = page.model()
        was = {n["id"]: n for n in before["nodes"]}
        out[p["id"]] = {"did": said, "nodes": [n for n in after["nodes"] if n != was.get(n["id"])]}
        assert out[p["id"]]["nodes"], f"approving {p['id']} changed nothing"
    return out


def webp(path) -> str:
    return "data:image/webp;base64," + base64.b64encode(path.read_bytes()).decode()


def plain_rx(p) -> str:
    """A pattern as JavaScript reads it."""
    return re.sub(r"\(\?-i:", "(?:", p.pattern if hasattr(p, "pattern") else p)


def kit(brain, spare: Path) -> dict:
    vault, page = page_of(brain)
    model = {**page.model(), "root": "", "ai": True}
    clf = classify.HeuristicClassifier(vault)
    tax, conf = clf.tax, brain.config
    live = [n for n in vault.live() if not n.archived]
    kept = {n["id"] for n in model["nodes"]}
    rules = load_yaml(read(brain.path("system", "classify", "rules.yaml")))
    todo = days.default_worklist(vault, brain.clock.now())
    lists = {c: homes.list_for(vault, "", c, todo.title, tax).id for c in tax.live()}
    shop = homes.list_for(vault, "buy it", None, todo.title, tax).id
    area = lambda cid: next((page.covered.get(c) or (tax.categories.get(c) or {}).get("area") for c in _up(tax, cid)
                             if page.covered.get(c) or (tax.categories.get(c) or {}).get("area")), None)
    charter = {n.type: vault.charter(n) for n in live}
    return {
        "built": model["today"], "model": model, "rules": [[r["kind"], r["weight"], r["pattern"]] for r in rules["rules"]],
        "kinds": classify.KINDS, "typekind": classify.TYPE_KIND, "labels": classify.EXPLICIT, "match": clf.match,
        "words": {"stop": sorted(STOP), "nolabel": sorted(classify.LABEL_STOP), "noupdate": sorted(evolve.UPDATE_STOP),
                  "time": sorted(evolve.TIME_WORDS), "kinds": {k: sorted(v) for k, v in evolve.KIND_WORDS.items()}},
        "patterns": {"label": plain_rx(textparse.LABEL_PREFIX), "tail": plain_rx(textparse.CONNECTOR_TAIL),
                     **{"is_" + k: plain_rx(v) for k, v in textparse.KIND_PREFIX.items()}},
        "categories": {c: {"name": tax.name(c), "parent": tax.parent(c), "area": area(c), "words": sorted(clf._kw[c])} for c in clf._kw},
        "collections": {k: {"title": c["title"], "words": c["words"],
                            "node": getattr(homes.collection_for(vault, k, c), "id", None)}
                        for k, c in rules["collections"].items()},
        "cat": {n.id: tax.resolve(n.fm.get("category")) for n in live if n.id in kept and tax.resolve(n.fm.get("category"))},
        "listwords": {n.id: sorted(set((rules["collections"].get(n.fm.get("kind")) or {}).get("words") or []) | ({"reading", "finished"} if n.fm.get("kind") == "books" else set()))
                      for n in live if n.type == "collection"},
        "lists": {c: i for c, i in lists.items() if i != todo.id}, "todo": todo.id,
        "homes": {"idle": sorted(homes.IDLE), "types": sorted(homes.HOMES), "shop": shop if shop != todo.id else None, "named": plain_rx(homes.NAMED),
                  "buying": plain_rx(homes.BUYING), "shopping": plain_rx(homes.SHOPPING), "later": plain_rx(homes.LATER)},
        "boards": {t: c.board for t, c in charter.items()},
        "statuses": {t: c.statuses for t, c in charter.items() if t not in ("day", "area")}, "first": {t: c.initial_status for t, c in charter.items()},
        "ended": {t: [s for s in c.statuses if c.is_terminal(s)] for t, c in charter.items()},
        "often": {n.id: edits.often(n) for n in live if n.type == "habit"},
        "progress": [[k, plain_rx(p)] for k, p in evolve.PROGRESS], "moves": evolve.NODE_STATUS,
        "evolve": {"auto": conf["evolve"]["auto_at"], "ask": conf["evolve"]["ask_at"], "margin": conf["evolve"]["margin"]},
        "checkin": {"stop": sorted(days.CHECKIN_STOP), "done": sorted(days.CHECKIN_DONE), "filler": sorted(days.CHECKIN_FILLER), "irregular": days.IRREGULAR,
                    "skip": plain_rx(days.CHECKIN_SKIP), "end": plain_rx(days.CLAUSE_END), "not": plain_rx(days.NOT_CHECKIN)},
        "private": [[why, plain_rx(p)] for why, p in privacy.RULES], "say": edits.KIND,
        "approved": approvals(brain, model["waiting"]["props"], model, spare),
        "pictures": {p.name: webp(p) for p in sorted(brain.path("pictures").glob("*.webp")) if not p.stem.endswith("-s")},
    }


def _up(tax, cid):
    while cid:
        yield cid
        cid = tax.parent(cid)


def swap(text: str, *pairs) -> str:
    """Replaces what must be there exactly once: if the page changes, the build says so."""
    for a, b in pairs:
        if text.count(a) != 1:
            raise SystemExit(f"the page no longer has this exactly once: {a}")
        text = text.replace(a, b)
    return text


def assemble(data: dict, repo: str) -> str:
    html = read(PARTS / "page.html")
    icons = re.search(r'(<symbol id="i-lock".*?)</svg>\s*<a class="skip"', html, re.S)[1]
    shell = re.search(r'(<header class="top">.*?)<noscript>', html, re.S)[1]
    page = swap(read(PARTS / "page.js"), ('const LIVE = location.protocol.startsWith("http");', "const LIVE = true;"), ("function stage() {\n", "function stage() {\n  if (away()) return;\n"))
    js = lambda s: re.sub(r"</(script)", r"<\\/\1", s, flags=re.I)
    embed = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    pics = swap(read(PARTS / "pictures.js"), ('(PHONE ? "/picture/" : "picture/") + (small ? smallOf(name) : name)', "sampled(name)"),
                ("(PHONE ? { sizes: pics.map(p => [p.w, p.h]) } : {})", "{ sizes: pics.map(p => [p.w, p.h]) }"), ('document.addEventListener("paste"', 'addEventListener("paste"'))
    tree = re.search(r"^function tree\(.*?^}$", read(PARTS / "grove.js"), re.S | re.M)[0]      # the guide draws it too
    scripts = "\n".join([*(read(p) for p in (PARTS / "stage.js", HERE / "sorter.js", HERE / "helper.js", PARTS / "island.js", PARTS / "web.js")), tree])
    parts = "\n".join([read(PARTS / "pin.js"), pics, *(read(PARTS / name) for name in ("wall.js", "grove.js", "review.js")), page])
    sample = f"/* the engine's own page, with a stand-in for its helper */\nfunction openSample(fetch, navigator, confirm, addEventListener, setInterval, away, sampled) {{\n{parts}\nreturn {{ refresh, look }};\n}}"
    out = read(HERE / "guide.html")
    for slot, value in {"SCENES": scenes.symbols() + icons, "SHELL": shell, "CSS": scenes.css() + read(PARTS / "page.css") + read(HERE / "guide.css"),
                        "PHONE": webp(HERE / "phone.webp"), "PIN": webp(HERE / "phone-pin.webp"), "ICON": "data:image/png;base64," + base64.b64encode((PARTS / "icon-192.png").read_bytes()).decode(), "KIT": embed, "THREE": js(read(PARTS / "three.min.js")), "SCRIPT": js(scripts + "\n" + sample + "\n" + read(HERE / "guide.js")),
                        "REPO": repo}.items():
        assert "{{" + slot + "}}" in out, slot
        out = out.replace("{{" + slot + "}}", value)
    return out


# sentences for what is there already (homes.py)
THERE = ["add lemons to my groceries", "Add oat milk to my shopping", "put the red teapot on the spring fair checklist", "- [ ] Buy a kettle", "I need to buy new pencils",
         "add a lamp to the garden", "movie: Paterson", "add salt to the water", "todo: add string to my to-dos", "Add Lisbon to places to go", "note: add it to my list", "save the lentil soup in recipes"]


def check(brain, data) -> int:
    """The same sentences, sorted by the engine and by sorter.js."""
    texts = [s["text"] for f in ("samples.yaml", "heldout.yaml") for s in load_yaml(read(ROOT / "system" / "engine" / "tests" / f))["samples"]] + THERE
    vault = Vault(brain)
    clf = classify.HeuristicClassifier(vault)
    ours = [clf.classify(t) for t in texts]
    kinds = load_yaml(read(brain.path("system", "classify", "rules.yaml")))["collections"]
    todo = days.default_worklist(vault, brain.clock.now())

    def home(t, c):
        told = homes.named(vault, t)
        if told:
            return [told[0], told[1].id]
        n = homes.list_for(vault, c.text, c.category, todo.title, clf.tax) if c.kind == "task" else \
            homes.collection_for(vault, c.collection, kinds[c.collection]) if c.kind == "collection_item" and c.collection in kinds else None
        return [None, n and n.id]
    script = "const { Sorter } = require(process.argv[1]), { kit, texts } = JSON.parse(require('fs').readFileSync(0, 'utf8')); const notes = kit.model.nodes.map(n => ({ ...n, body: n.body || '', cat: kit.cat[n.id] })); const s = Sorter(kit, () => notes); console.log(JSON.stringify(texts.map(t => { const c = s.read(t), to = s.named(t); return { ...c, home: to ? [to.what, to.node.id] : [null, c.kind === 'task' ? s.list(c) : c.kind === 'collection_item' ? (kit.collections[c.list] || {}).node || null : null] }; })));"
    r = subprocess.run(["node", "-e", script, str(HERE / "sorter.js")], input=json.dumps({"kit": data, "texts": texts}), capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(r.stderr)
    theirs, bad = json.loads(r.stdout), 0
    for t, a, b in zip(texts, ours, theirs):
        x = (a.kind, a.category, a.title, a.due and a.due.isoformat(), a.when, a.recurrence, a.per_week, a.cue, home(t, a))
        y = (b["kind"], b["cat"], b["title"], b.get("due"), b.get("when"), b.get("repeats"), b.get("perWeek"), b.get("cue"), b["home"])
        if x != y:
            bad += 1
            print(f"differs: {t[:70]!r}\n   engine {x}\n   guide  {y}")
    print(f"{len(texts) - bad} of {len(texts)} sentences find the same place, title and time")
    return 1 if bad + check_habits(data) + check_panel() else 0


def check_habits(data) -> int:
    """The record of each habit, counted by the engine and by helper.js."""
    script = "global.Sorter = require(process.argv[1]).Sorter; const { Helper } = require(process.argv[2]); console.log(JSON.stringify(Helper(JSON.parse(require('fs').readFileSync(0, 'utf8'))).data().day.habits))"
    r = subprocess.run(["node", "-e", script, str(HERE / "sorter.js"), str(HERE / "helper.js")], input=json.dumps(data), capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(r.stderr)
    bad = [(x["title"], x["run"], x["more"], y["run"], y["more"]) for x, y in zip(data["model"]["day"]["habits"], json.loads(r.stdout)) if (x["run"], x["more"]) != (y["run"], y["more"])]
    for b in bad:
        print("counts differently: {}\n   engine {} {}\n   guide  {} {}".format(*b))
    print(f"{len(data['model']['day']['habits']) - len(bad)} of {len(data['model']['day']['habits'])} habits have the same record")
    return len(bad)


def check_panel() -> int:
    """The panel by the clock says in the guide what it says in real life. Days, hours and numbers are the guide's own."""
    part = re.search(r"const lines = .*?(?=  function beside)", read(HERE / "guide.js"), re.S)[0]
    said = {w for w in re.findall(r'"([^"]*)"', part) if re.search("[A-Z]", w)} | {"After a pause it starts by itself. Switched off, it stays off until you start it: no upkeep and no backup."}
    real = "".join(read(ROOT / "panel" / f) for f in ("bridge.py", "app/Panel.cs"))
    bad = [w for w in sorted(said) if re.split(r"tomorrow at|today at|\d(?! hour)", w)[0].strip() not in real]
    for w in bad:
        print(f"the real panel does not say: {w}")
    print(f"{len(said) - len(bad)} of {len(said)} lines of the panel are the real ones")
    return len(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(HERE / "out" / "index.html"))
    ap.add_argument("--repo", default="https://github.com/mayurcybercz/second-brain", help="the address of the public repository, for the link at the end")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="brain-guide-", ignore_cleanup_errors=True) as tmp:
        brain = make(Path(tmp) / "brain")
        data = kit(brain, Path(tmp))
        if a.check:
            raise SystemExit(check(brain, data))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(assemble(data, a.repo), encoding="utf-8", newline="\n")
    print(f"{out}: {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
