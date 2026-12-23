// Checks every tab, the reader, search, ticks, streaks, movement and links.
import { open, PY } from "./chrome.mjs"; import { spawn } from "node:child_process"; import { readFileSync, writeFileSync, existsSync, readdirSync } from "node:fs";
const D = import.meta.dirname, H = process.env.BRAIN_CHECKS, [name, port, stub = ""] = process.argv.slice(2), B = H + "/" + name;
const srv = spawn(PY, [D + "/pc.py", B, port, stub], { env: { ...process.env, PYTHONIOENCODING: "utf-8" } }); let err = ""; srv.stderr.on("data", d => err += d);
const url = await new Promise((r, no) => { let s = ""; srv.stdout.on("data", d => { s += d; const m = /http\S+/.exec(s); if (m) r(m[0]); }); srv.on("exit", () => no(new Error("helper stopped: " + err.slice(-600)))); });
const wait0 = 0; const till = async (f, ms = 9000) => { for (let i = 0; i < ms / 100; i++) { if (await f()) return true; await new Promise(r => setTimeout(r, 100)); } return false; }; const wait = ms => new Promise(r => setTimeout(r, ms)), file = f => readFileSync(`${B}/${f}`, "utf8");
const ok = (n, c, x = "") => { console.log((c ? "ok   " : "FAIL ") + n, c ? "" : String(x).slice(0, 500)); if (!c) process.exitCode = 1; };
let b;
try {
  await wait(1000); b = await open(url + "#daily");
  const until = async (e, ms = 12000) => { for (let i = 0; i < ms / 100; i++) { try { if (await b.run(e)) return true; } catch {} await wait(100); } return false; };
  const type = s => b.send("Input.insertText", { text: s });
  const key = async k => { const c = { Enter: 13, Escape: 27 }[k] || k.toUpperCase().charCodeAt(0), t = k === "Enter" ? "\r" : k.length === 1 ? k : undefined; await b.send("Input.dispatchKeyEvent", { type: t ? "keyDown" : "rawKeyDown", key: k, code: k, windowsVirtualKeyCode: c, ...(t ? { text: t } : {}) }); await b.send("Input.dispatchKeyEvent", { type: "keyUp", key: k, windowsVirtualKeyCode: c }); await wait(80); };
  ok("page is live", await until("typeof LIVE!=='undefined' && LIVE && view==='daily'"), b.errors.join(" | ")); await b.run("window.sameVisit=1;1");
  ok("day, habits, signs", await b.run("!!$('.side .hello h1') && document.querySelectorAll('.side .habit').length>=3 && document.querySelectorAll('#island a.sign').length>=5"), await b.run("document.querySelectorAll('#island a').length+' '+document.querySelectorAll('.side .habit').length"));
  // habits
  await b.run("$('.habit .star').focus();$('.habit .star').click();1"); ok("a star makes a tracker", await b.run("document.querySelectorAll('.tracker').length===1 && document.querySelectorAll('.tracker .cell').length===35 && /row|best|first/.test($('.tracker .run').textContent)"), await b.run("$('.tracker')?.textContent"));
  ok("focus stays on the star", await b.run("document.activeElement.classList.contains('star')"));
  const n0 = await b.run("$('.tracker .num').textContent"); await b.run("$('.tracker .mark').click();1");
  ok("ticking counts at once", await b.run("$('.tracker .mark').classList.contains('on') && !!$('.tracker .cell.done.fresh')") , await b.run("$('.tracker').innerHTML"));
  ok("the streak moves on", (await b.run("$('.tracker .num').textContent")) !== n0 || n0 === "0", n0 + " " + await b.run("$('.tracker .run').textContent")); await wait(900);
  ok("saved: star and tick", await till(() => readdirSync(B + "/habits").some(f => f[0] !== "_" && /\nfocus: true/.test(file("habits/" + f)))));
  await b.run("$('.tracker .star').click();1"); await wait(700); ok("the star goes away again", await b.run("document.querySelectorAll('.tracker').length===0") && await till(() => !readdirSync(B + "/habits").some(f => f[0] !== "_" && /\nfocus: true/.test(file("habits/" + f))))); await b.run("$('.habit .star').click();1"); await wait(500);
  // a shelf opens as a pane
  await b.run("$('#island a[href=\"#daily/shopping\"]').click();1"); await wait(200);
  ok("a shelf opens", await b.run("location.hash==='#daily/shopping' && !!$('.grown') && /Grocery list/.test($('.grown').textContent) && $('.side').inert && document.activeElement.closest('.grown')!==null"), await b.run("$('.grown')?.textContent"));
  await b.run("[...document.querySelectorAll('.grown .plus')][0].click();1"); await wait(100); await type("Belt"); await key("Enter"); await wait(600);
  ok("adding to a list in it", await till(() => /- \[ \] Belt/.test(readdirSync(B + "/worklists").map(f => file("worklists/" + f)).join())), ""); ok("the pane stays open", await b.run("!!$('.grown') && /Belt/.test($('.grown').textContent)"));
  await b.run("[...document.querySelectorAll('.grown a.row')].find(a=>/Grocery/.test(a.textContent)).click();1"); await wait(400); ok("a note opens over it", await b.run("reader.classList.contains('open') && !!$('.grown')")); await b.run("Look.set('calm',true);location.hash='#daily/shopping';1"); await until("!reader.classList.contains('open')"); await b.run("$('.grown .adder input').focus();location.hash='#note/buy';1"); await until("reader.classList.contains('open')"); ok("and takes the focus, with movement off too", await b.run("reader.contains(document.activeElement)"), await b.run("document.activeElement.outerHTML.slice(0,80)")); await b.run("Look.set('calm',false);1");
  await key("Escape"); ok("Escape closes the note first", await until("!reader.classList.contains('open') && location.hash==='#daily/shopping'", 3000), await b.run("location.hash")); await key("Escape"); ok("then the typing field", await until("!$('.grown .adder') && location.hash==='#daily/shopping'", 3000)); await b.run("document.activeElement.blur();1"); await key("Escape"); await wait(400);
  ok("then the shelf", await until("location.hash==='#daily' && !$('.grown') && !$('.side').inert", 3000)); ok("and gives the focus back", await b.run("document.activeElement.getAttribute('href')==='#daily/shopping'"), await b.run("document.activeElement.outerHTML.slice(0,80)"));
  // adding, in place
  await b.run("document.activeElement.blur();1"); await key("a"); await type("a lamp shaped like a moon"); await key("Enter");
  ok("adding says where it went", await until("/Saved as/.test($('.toast')?.textContent||'')", 30000), await b.run("$('.toast')?.textContent")); ok("without loading the page again", await b.run("window.sameVisit===1 && D.nodes.some(n=>/moon/i.test(n.title))"));
  // a change from another program
  writeFileSync(B + "/worklists/buy.md", file("worklists/buy.md").replace("Olive soap", "Lemon soap"), "utf8");
  ok("a change from outside shows, in place", await until("D.nodes.some(n=>/Lemon soap/.test(n.body||'')) && window.sameVisit===1", 14000));
  // map, brain
  await b.run("location.hash='map';1"); await wait(250); ok("map: the web is told everything", stub ? await b.run("Web.last.notes.length===items.length && Web.last.links.length>0 && !$('#web').hidden && $('#island').hidden") : await b.run("!$('#web').hidden && $('#island').hidden && document.querySelectorAll('#web a.leaf').length>0"), await b.run("document.querySelectorAll('#web a').length"));
  await b.run("document.querySelector('#web a.hub').click();1"); await wait(250); ok("an area opens its notes", await b.run("/^#map\\//.test(location.hash) && document.querySelectorAll('.grown a.row, .grown .empty').length>0")); await key("Escape"); ok("and closes", await until("location.hash==='#map'", 3000));
  await b.run("location.hash='brain';1"); await wait(250); ok("brain: the cards rise once", await b.run("!!$('.wall.come') && document.querySelectorAll('.wall .card').length>=3 && document.querySelectorAll('.chips .chip').length>=3")); await b.run("location.hash='daily';1"); await wait(100); await b.run("location.hash='brain';1"); await wait(150); ok("but not twice", await b.run("!!$('.wall') && !$('.wall.come')"));
  // light
  await b.run("$('.lookbtn').click();1"); await b.run("[...document.querySelectorAll('.lookbox button')].find(x=>x.textContent==='Night').click();1"); ok("night on demand", await b.run("document.documentElement.hasAttribute('data-dark') && Look.time==='night'")); await b.run("[...document.querySelectorAll('.lookbox button')].find(x=>x.textContent==='Calm').click();1"); ok("calm on demand", await b.run("Look.calm && localStorage.getItem('calm')==='yes'"));
  await b.run("[...document.querySelectorAll('.lookbox button')].find(x=>x.textContent==='Alive').click();[...document.querySelectorAll('.lookbox button')].find(x=>x.textContent==='By the clock').click();1");
  for (const v of ["daily", "brain", "map", "sync"]) { await b.run(`location.hash='${v}';1`); await wait(150); ok(v + ": nothing stray", !/undefined|\[object|NaN|\bfalse\b|\bnull\b/.test(await b.run("document.body.innerText")), (await b.run("document.body.innerText")).match(/.{0,40}(undefined|\[object|NaN|\bfalse\b|\bnull\b).{0,20}/)); }
  ok("every note opens clean", await b.run("(()=>{const bad=[];for(const n of D.nodes){openNote(n.id,true);if(/undefined|\\[object|NaN/.test(reader.textContent))bad.push(n.id)}shut(true);return bad.length===0||bad.join()})()") === true);
  ok("no errors in the page", !b.errors.length, b.errors.join("\n")); ok("no problems noted by the helper", !existsSync(B + "/system/state/helper.log"), existsSync(B + "/system/state/helper.log") && file("system/state/helper.log"));
} catch (e) { console.log("STOPPED", e.message); process.exitCode = 1; } finally { if (b) await b.close(); srv.kill(); }
if (err) console.log("helper said:", err.slice(0, 800));
