"""A demo brain with a few known notes, behind a real helper; the AI is a stand-in."""
import sys, time, subprocess, re
from pathlib import Path
E=Path(__file__).resolve().parents[4]; sys.path.insert(0,str(E/"system/engine"))
from brain import ai, change, demo, helper, privacy, classify
from brain.config import Brain
B=Path(sys.argv[1]).resolve()
demo.build(B,E)
c=B/"system/config.yaml"; t=c.read_text(encoding="utf-8")
c.write_text(t.replace("backend: heuristic","backend: ai").replace("  enabled: false","  enabled: true").replace("port: 8377","port: 8393"),encoding="utf-8")
def put(folder,nid,kind,title,body,more=""):
    (B/folder/f"{nid}.md").write_text(f"---\nid: {nid}\ntype: {kind}\ntitle: {title}\nstatus: active\ncreated: 2026-12-01\nupdated: 2026-12-01\nauthor: human\n{more}---\n\n# {title}\n\n{body}\n",encoding="utf-8",newline="\n")
put("worklists","buy","worklist","Grocery list","- [ ] Desk lamp\n- [ ] Umbrella\n  - folding, green\n- [ ] Olive soap")
put("notes","meals","note","Meals","Cook more, and recieve enough sleep.\n\n- Muesli, milk, honey, one pinch cinnamon\n- Kefir\n- A very long line about the umbrella: "+"which goes on and on about nothing in particular "*6)
put("notes","subs","note","Streaming costs","| Service | Price | Remark |\n| --- | --- | --- |\n| Filmbox | 240 | |\n| Tunely | 110 | |")
put("notes","self","note","Quiet wishes","- Stop losing the umbrella","sensitive: true\n")
put("collections","game","collection","Board games","- Catan")
def items(t,tag): return [p.split("\n",1)[1].split("\n</"+tag)[0] for p in t.split(f"<{tag} ")[1:]]
def local(brain,system,text,schema=None,timeout=60,longest=700):
    time.sleep(.6)
    if (B/"away").exists(): raise ai.Away("a game is using the graphics card, so the AI on this computer is standing aside")
    if system==change.ASK: return {"changes":[{"n":1,"do":"rewrite","text":"Cook more, and receive enough sleep."},{"n":2,"do":"rewrite","text":"Muesli, milk, honey, one pinch of cinnamon"}]}
    if system==privacy.SCREEN: return {"items":[{"about":"nothing"} for _ in items(text,"note")]}
    return {"items":[{"kind":"task","title":x[:60],"category":"home","tags":["home"],"confidence":.9} for x in items(text,"item")]}
ai.claude=lambda *a,**k:(_ for _ in ()).throw(ai.Away("signed out")); ai.local=local; ai.embed=lambda *a,**k:(_ for _ in ()).throw(ai.Away("none"))
mk=lambda: Brain(B); print(helper.address(helper.settings(mk())),flush=True); helper.serve(mk,tick=3)
