"""A demo brain behind a real helper, with stand-ins for both AIs."""
import os, sys, time, shutil, threading, subprocess, re
from pathlib import Path
E=Path(__file__).resolve().parents[4]; sys.path.insert(0,str(E/"system/engine"))
from brain import ai, ask, backup, classify, demo, helper, privacy
from brain.config import Brain
B=Path(sys.argv[1]).resolve(); D=B.parent/(B.name+"-drive")
for p in (B,D):
    if p.exists(): shutil.rmtree(p, onerror=lambda f, q, _: (os.chmod(q, 0o700), f(q)))
D.mkdir(); demo.build(B,E)
c=B/"system/config.yaml"; t=c.read_text(encoding="utf-8")
c.write_text(re.sub(r"(?m)^(  (?:filing|answers):) \[.*?\]",r"\1 [claude, local]",t).replace("backend: heuristic","backend: ai").replace("  enabled: false","  enabled: true").replace('folder: ""',"folder: "+D.as_posix()).replace("port: 8377","port: 8391"),encoding="utf-8")
def items(t,tag): return [p.split("\n",1)[1].split("\n</"+tag)[0] for p in t.split(f"<{tag} ")[1:]]
def sort(t): return {"kind":"task" if re.match("(?i)pay|buy",t) else "idea","title":t.split("\n")[0][:60],"category":"home","tags":["lamp"],"confidence":.9}
def placed(text):      # "breeze" belongs in the first idea that is there
    m=re.search(r"(?m)^(\d+) \| idea \| ",text)
    return [{**sort(t),**({"kind":"idea","home":int(m.group(1)),"under":None} if m and "breeze" in t else {})} for t in items(text,"item")]
def say(text):
    q=text.rsplit("Question: ",1)[-1]
    if "gravity" in q: return {"found":False,"answer":""}
    return {"found":True,"answer":"The garden metaphor **matters** [1].\n- Notes need a compost heap [2]\n- <img src=x onerror=alert(1)> stays text [1]"}
away={"claude":None}
def claude(brain,system,text,schema=None,job="answers",timeout=60):
    time.sleep(.5)
    if (B/"claude-away").exists(): raise ai.Away("your Claude allowance is used up for now")
    return {"items":placed(text)} if schema is classify.FILE_SHAPE else say(text)
def local(brain,system,text,schema=None,timeout=60,longest=700):
    time.sleep(.2)
    if system==privacy.SCREEN: return {"items":[{"about":"personal" if "marigold" in t else "nothing"} for t in items(text,"note")]}
    return {"items":[sort(t) for t in items(text,"item")]} if schema is classify.FILE_SHAPE else say(text)
ai.claude,ai.local,ai.embed=claude,local,lambda *a,**k:(_ for _ in ()).throw(ai.Away("none"))
mk=lambda: Brain(B)
print(helper.address(helper.settings(mk())),flush=True)
if len(sys.argv)>2: backup.set_password(mk(),"correct horse battery staple")
helper.serve(mk,tick=3)
