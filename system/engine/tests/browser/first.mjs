// Checks how private notes get onto a phone whose PIN is older than that: the app has to ask for it once.
import { open, PY } from "./chrome.mjs"; import { spawn } from "node:child_process"; import { readFileSync, writeFileSync } from "node:fs";
const D = import.meta.dirname, H = process.env.BRAIN_CHECKS, [, , name, port, out] = process.argv, B = H + "/" + name, wait = ms => new Promise(r => setTimeout(r, ms));
const srv = spawn(PY, [D + "/pc_phone.py", B, port, out], { env: { ...process.env, PYTHONIOENCODING: "utf-8" } }); srv.stderr.on("data", d => console.log(String(d).slice(0, 600)));
const pc = await new Promise(r => { let s = ""; srv.stdout.on("data", d => { s += d; const m = /http\S+/.exec(s); if (m) r(m[0]); }); }); const U = `http://127.0.0.1:${out}/`; let b;
const post = (w, x) => fetch(pc + w, { method: "POST", headers: { "Content-Type": "application/json", Origin: new URL(pc).origin }, body: JSON.stringify(x) }).then(r => r.json()), sw = x => fetch(U + "__" + x);
const ok = (n, c, x = "") => console.log((c ? "ok   " : "FAIL ") + n, c ? "" : String(x).slice(0, 600)), stop = setTimeout(() => { console.log("STOPPED: too long"); srv.kill(); process.exit(1); }, 170000);
const until = async (e, ms = 12000) => { for (let i = 0; i < ms / 100; i++) { try { if (await b.run(e)) return true; } catch {} await wait(100); } return false; };
const S = B + "/system/state/phone.json", older = () => { const { box, ...rest } = JSON.parse(readFileSync(S, "utf8")); writeFileSync(S, JSON.stringify(rest)); }, card = "($('.slab.once')?.innerText||'')", boxed = "!!((await Waiting.copy())||{data:{}}).data.box";
const pin = async s => { if (!await until("!!$('.pinpad[open]')", 4000)) return false; await b.run(`(()=>{ for (const d of "${s}") [...document.querySelectorAll('.pinpad[open] .keys button')].find(x=>x.textContent===d).click(); [...document.querySelectorAll('.pinpad[open] .keys button')].at(-1).click(); })()`); return true; };
const press = (where, label) => b.run(`(()=>{ const x=[...document.querySelectorAll('${where} button')].find(x=>${label}.test(x.textContent)); if(x) x.click(); return !!x; })()`), ready = "typeof view!=='undefined' && view==='daily' && !$('.gate')";
const note = async id => { await b.run(`location.hash='#note/${id}';1`); await until(`$('.reader').classList.contains('open') && $('.reader').dataset.id==='${id}'`); await wait(150); };
try {
  await wait(400); await post("phone", { do: "pin", pin: "2580" }); older(); const inv = await post("phone", { do: "connect" });
  b = await open(U + "#pair=" + inv.code, { width: 412, height: 892 }); await b.send("Emulation.setDeviceMetricsOverride", { width: 412, height: 892, deviceScaleFactor: 1, mobile: true });
  await until(ready); await b.run("Look.set('calm',true); Look.set('sky','day');1"); await until("!!(await Waiting.copy())"); await until("!!navigator.serviceWorker.controller && !!(await caches.match('/'))"); ok("(control: an older PIN, so no private notes in the copy)", !await b.run(boxed));
  ok("Daily life asks for the PIN, once", await until("/private notes/i.test(" + card + ") && /PIN/.test(" + card + ")"), await b.run("main.innerText.slice(0,300)")); await b.shot(H + "/see/f1.png");
  // without the computer, before they came
  await sw("off"); await b.go(U); await until(ready); await until("!$('.reach').hidden"); ok("without the computer it says what is missing and what to do", await until("/Tailscale/.test(" + card + ")") && !await b.run("!!$('.slab.once button')"), await b.run(card)); await b.shot(H + "/see/f2.png");
  // Tailscale goes off while the page is open: the names are there, the text is not
  await sw("on"); await b.go(U); await until(ready + " && $('.reach').hidden && !!node.get('self')"); await wait(400); await sw("off"); await b.run("Phone.missed();1"); await until("!$('.reach').hidden");
  await note("self"); await press(".reader", "/Show it/"); ok("a private note says the same", await until("/not on this phone yet/.test($('.toast')?.innerText||'') && /Tailscale/.test($('.toast').innerText)"), await b.run("$('.toast')?.innerText"));
  // the computer is back, but the page has not noticed yet
  await wait(600); await sw("on"); ok("(control: the page still thinks the computer is away)", await b.run("!$('.reach').hidden")); await press(".reader", "/Show it/"); ok("a private note asks the computer first, and opens at once", await pin("2580") && await until("/zqsecret/.test($('.reader').innerText)", 4000), await b.run("($('.toast')?.innerText||'')+' | '+$('.reader').innerText.slice(0,200)"));
  ok("and from then on they are on the phone, and it says so", await until(boxed) && await until("/on this phone now/.test($('.toast')?.innerText||'')"), await b.run("$('.toast')?.innerText")); await b.run("closeNote();1"); ok("Daily life stops asking", await until("!$('.slab.once')", 3000));
  // the same from Daily life
  older(); await until("!(" + boxed + ")", 20000); await b.go(U); await until(ready); await until("!!$('.slab.once button')"); await press(".slab.once", "/PIN/"); await pin("1357"); ok("a wrong PIN is refused there too", await until("/4 more tries/.test($('.pinpad[open] .warn')?.textContent||'')")); await pin("2580");
  ok("the right one brings them", await until(boxed) && await until("!$('.slab.once') && /on this phone now/.test($('.toast')?.innerText||'')"), await b.run("(await Waiting.copy()).at+' '+$('.toast')?.innerText+' '+" + card)); await b.shot(H + "/see/f3.png"); ok("and nothing stays open", !await b.run("Pin.has('copy')"));
  await sw("off"); await b.go(U); await until(ready); await until("!$('.reach').hidden"); await note("self"); await press(".reader", "/Show it/"); ok("without the computer a private note opens now", await pin("2580") && await until("/zqsecret/.test($('.reader').innerText)"), await b.run("$('.toast')?.innerText"));
  ok("nothing stray, no errors", !/undefined|\[object|NaN/.test(await b.run("document.body.innerText")) && !b.errors.filter(x => !/Failed to load resource|ERR_/.test(x)).length, b.errors.join());
} catch (e) { console.log("STOPPED", e.message); } finally { clearTimeout(stop); srv.kill(); if (b) await Promise.race([b.close(), wait(3000)]); process.exit(0); }
