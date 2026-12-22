// Checks connecting a phone, seen from the computer, and choosing the PIN.
import { open, PY } from "./chrome.mjs"; import { spawn } from "node:child_process";
const D = import.meta.dirname, H = process.env.BRAIN_CHECKS, [, , name, port, out] = process.argv, wait = ms => new Promise(r => setTimeout(r, ms));
const srv = spawn(PY, [D + "/pc_phone.py", H + "/" + name, port, out], { env: { ...process.env, PYTHONIOENCODING: "utf-8" } }); srv.stderr.on("data", d => console.log(String(d).slice(0, 600)));
const pc = await new Promise(r => { let s = ""; srv.stdout.on("data", d => { s += d; const m = /http\S+/.exec(s); if (m) r(m[0]); }); }); const U = `http://127.0.0.1:${out}/`; const ok = (n, c, x = "") => console.log((c ? "ok   " : "FAIL ") + n, c ? "" : String(x).slice(0, 500));
const stop = setTimeout(() => { console.log("STOPPED: too long"); srv.kill(); process.exit(1); }, 150000); let b;
const until = async (e, ms = 12000) => { for (let i = 0; i < ms / 120; i++) { try { if (await b.run(e)) return true; } catch {} await wait(120); } return false; };
const btn = t => b.run(`[...document.querySelectorAll('.phones button')].find(x=>x.textContent==='${t}').click();1`);
try {
  await wait(500); b = await open(pc + "#sync", { width: 1366, height: 800 }); ok("Sync offers to connect a phone", await until("!!$('.phones .btn')")); await b.run("scrollTo(0,document.body.scrollHeight);1"); await wait(200); await b.shot(H + "/see/k1.png");
  await btn("Connect a phone"); ok("it shows a picture and a code", await until("!!$('.qr') && /^\\d{3} \\d{3}$/.test($('.code').textContent)")); await b.run("scrollTo(0,document.body.scrollHeight);1"); await wait(300); await b.shot(H + "/see/k2.png");
  await b.run("(()=>{const f=fetch;let n=0;window.fetch=(...a)=>/phone/.test(String(a[0]))&&!n++?(window.failed=1,Promise.reject(new TypeError('Failed to fetch'))):f(...a)})();1"); ok("(control: one request fails)", await until("window.failed===1"));
  const code = await b.run("$('.code').textContent"); const r = await fetch(U + "pair", { method: "POST", headers: { "Content-Type": "application/json", Origin: U.slice(0, -1) }, body: JSON.stringify({ code }) }).then(r => r.json()); ok("the phone uses it", r.ok, JSON.stringify(r));
  ok("the page notices by itself, even after a request that failed, and asks for a PIN", await until("/Galaxy/.test($('.phones').textContent) && !!$('.pinform')")); await b.run("scrollTo(0,document.body.scrollHeight);1"); await wait(300); await b.shot(H + "/see/k3.png");
  const pin = (x, y) => b.run(`(()=>{const [a,b]=document.querySelectorAll('.pinform input');a.value='${x}';b.value='${y}';$('.pinform').requestSubmit();})()`);
  await pin("2580", "2581"); ok("two different PINs are refused", await until("/not the same/.test($('.toast')?.textContent||'')")); await pin("1234", "1234"); ok("an easy PIN is refused", await until("/too easy/.test($('.toast')?.textContent||'')")); await pin("2580", "2580"); ok("the PIN is saved", await until("/PIN saved/.test($('.toast')?.textContent||'') && !$('.pinform')"));
  await b.run("window.confirm=()=>true;1"); await btn("Disconnect"); ok("disconnecting", await until("!/Galaxy/.test($('.phones').textContent)")); ok("nothing stray, no errors", !/undefined|\[object|NaN/.test(await b.run("document.body.innerText")) && !b.errors.length, b.errors.join());
} catch (e) { console.log("STOPPED", e.message); } finally { clearTimeout(stop); srv.kill(); if (b) await Promise.race([b.close(), wait(3000)]); process.exit(0); }
