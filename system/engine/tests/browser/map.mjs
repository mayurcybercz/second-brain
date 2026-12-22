// Checks the mind map and the island come back to where they were.
import { open, PY } from "./chrome.mjs"; import { spawn } from "node:child_process";
const D = import.meta.dirname, H = process.env.BRAIN_CHECKS, [, , name, port, out, only] = process.argv, wait = ms => new Promise(r => setTimeout(r, ms));
const srv = spawn(PY, [D + "/pc_phone.py", H + "/" + name, port, out], { env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
const pc = await new Promise(r => { let s = ""; srv.stdout.on("data", d => { s += d; const m = /http\S+/.exec(s); if (m) r(m[0]); }); }); let b; setTimeout(() => { console.log("STOPPED: too long"); srv.kill(); process.exit(1); }, 140000);
const post = (w, x) => fetch(pc + w, { method: "POST", headers: { "Content-Type": "application/json", Origin: new URL(pc).origin }, body: JSON.stringify(x) }).then(r => r.json());
const where = () => b.run("JSON.stringify([...document.querySelectorAll('#web .hub')].map(e=>{const r=e.getBoundingClientRect();return [Math.round(r.left+r.width/2),Math.round(r.top+r.height/2),Math.round(r.width)]}))").then(JSON.parse);
const far = (a, b) => Math.max(...a.map((p, i) => Math.max(...p.map((v, k) => Math.abs(v - (b[i] || [])[k])))));
// a slow computer needs longer: wait for the thing itself, then until nothing moves
const there = async sel => { for (let i = 0; i < 100; i++) { if (await b.run(`!!$('${sel}')`)) return; await wait(100); } throw new Error(sel + " never came"); };
const still = async look => { let was = await look(), same = 0; for (let i = 0; i < 60 && same < 3; i++) { await wait(200); const now = await look(); same = now.length && now.length === was.length && far(was, now) <= 1 ? same + 1 : 0; was = now; } return was; };
let fails = 0; const say = (n, a, z, max = 3) => (fails += far(a, z) > max) + console.log((far(a, z) <= max ? "ok   " : "FAIL ") + n + ": off by " + far(a, z) + " px") || 0;
await wait(500); const inv = await post("phone", { do: "connect" });
for (const [size, url, w, h] of [["phone", `http://127.0.0.1:${out}/#pair=${inv.code}`, 412, 892], ["PC", pc, 1366, 768]].filter(x => x[0] === only)) {
  b = await open(url, { width: w, height: h }); if (size === "phone") await b.send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: true });
  for (let i = 0; i < 80 && !(await b.run("typeof view!=='undefined' && !!view").catch(() => 0)); i++) await wait(150);
  await b.run("Look.set('calm',false); $('[data-tab=map]').click(); 1"); await wait(3500); const start = await still(where);
  const area = await b.run("D.areas[1].id"); await b.run(`location.hash='#map/${area}';1`); await wait(2600); await there(".grown .round"); await b.run("$('.grown .round').click();1"); await wait(3200); say(size + ", life area opened and closed", start, await still(where));
  await b.run("(items.find(n=>!n.sens)&&(location.hash='#note/'+items.find(n=>!n.sens).id));1"); await wait(1200); await b.run("closeNote();1"); await wait(2600); say(size + ", note opened and closed", start, await still(where));
  await b.run(`location.hash='#map/${area}';1`); await wait(2000); await there(".grown a.row"); await b.run("$('.grown a.row').click();1"); await wait(1200); await b.run("closeNote();1"); await wait(1200); await there(".grown .round"); await b.run("$('.grown .round').click();1"); await wait(3200); say(size + ", area, a note in it, both closed", start, await still(where));
  await b.run("$('#web .tools button').click();1"); await wait(900); await b.run("$('#web .tools button').click();1"); await wait(900); await b.run("(items.find(n=>!n.sens)&&(location.hash='#note/'+items.find(n=>!n.sens).id));1"); await wait(900); await b.run("closeNote();1"); await wait(2600); say(size + ", zoomed by hand, note opened and closed", start, await still(where));
  await b.run("location.hash='#daily';1"); await wait(2500); const isl = () => b.run("JSON.stringify([...document.querySelectorAll('.sign:not(.small)')].map(e=>{const r=e.getBoundingClientRect();return [Math.round(r.left+r.width/2),Math.round(r.top)]}))").then(JSON.parse); await b.run("Look.set('calm',true); Motion.wake(3500); 1"); await wait(3800); const i0 = await still(isl);
  await b.run("location.hash='#daily/shopping';1"); await wait(2200); await there(".grown .round"); await b.run("$('.grown .round').click(); Motion.wake(3500); 1"); await wait(3800); say(size + ", island: shelf opened and closed", i0, await still(isl));
  await Promise.race([b.close(), wait(2500)]);
}
srv.kill(); process.exit(fails ? 1 : 0);
