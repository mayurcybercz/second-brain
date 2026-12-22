// Checks adding and editing notes.
import { open, PY } from "./chrome.mjs";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, readdirSync } from "node:fs";
const D = import.meta.dirname, H = process.env.BRAIN_CHECKS, B = H + "/" + process.argv[2], E = D + "/../../../..";
const env = { ...process.env, PYTHONIOENCODING: "utf-8" };
const py = code => execFileSync(PY, ["-c", `import sys; sys.path.insert(0, r"${E}/system/engine")\nfrom brain import helper\nfrom brain.config import Brain\nb = Brain(r"${B}")\n${code}`], { encoding: "utf8", env }).trim();
const wait = ms => new Promise(r => setTimeout(r, ms));
const ok = (name, cond, extra = "") => { console.log((cond ? "ok   " : "FAIL ") + name, cond ? "" : String(extra).slice(0, 900)); if (!cond) process.exitCode = 1; };
const MAC = process.platform === "darwin", CMD = MAC ? 4 : 2, SAYS = { b: "toggleBold", End: "moveToEndOfLine" };        // Cmd on a Mac; its keys reach the text as named commands
const url = py("print(helper.start(b))");
const b = await open(url + "#brain");
const type = async s => { await b.send("Input.insertText", { text: s }); };
const key = async (k, mod = 0, code) => { const m = { Enter: 13, Escape: 27, Backspace: 8, Tab: 9, End: 35, Home: 36 }; const p = { key: k, code: code || k, windowsVirtualKeyCode: m[k] || k.toUpperCase().charCodeAt(0), modifiers: mod, ...(MAC && SAYS[k] ? { commands: [SAYS[k]] } : {}) };
  await b.send("Input.dispatchKeyEvent", { type: k === "Enter" ? "keyDown" : "rawKeyDown", ...p, ...(k === "Enter" ? { text: "\r" } : k.length === 1 && !mod ? { type: "keyDown", text: k } : {}) }); await b.send("Input.dispatchKeyEvent", { type: "keyUp", ...p }); await wait(30); };
const click = async sel => { const r = JSON.parse(await b.run(`(()=>{const e=${sel};e.scrollIntoView({block:"center"});const r=e.getBoundingClientRect();return JSON.stringify([r.x+Math.min(r.width/2,60),r.y+r.height/2])})()`)); for (const t of ["mousePressed", "mouseReleased"]) await b.send("Input.dispatchMouseEvent", { type: t, x: r[0], y: r[1], button: "left", clickCount: 1 }); await wait(80); };
const until = async (expr, ms = 9000) => { for (let i = 0; i < ms / 100; i++) { try { if (await b.run(expr)) return true; } catch {} await wait(100); } return false; };
const loaded = async () => { await wait(700); return until(`typeof LIVE!=="undefined" && document.readyState==="complete"`); };
const file = (dir, has) => readdirSync(`${B}/${dir}`).filter(f => !f.startsWith("_")).map(f => readFileSync(`${B}/${dir}/${f}`, "utf8")).find(t => t.includes(has));
try {
  // ---- add
  await key("a"); ok("A opens the add box, typed letter not left in it", await b.run(`!$('.composer').hidden && document.activeElement===$('.composer textarea') && $('.composer textarea').value===""`));
  await key("Enter"); ok("empty: says so", (await b.run(`$('.composer .warn').textContent`)).includes("Type something"));
  await type("idea: a reading corner by the window"); await key("Enter", 8); await type("with a <b>low</b> shelf");
  await b.shot(H + "/e1.png");
  await key("Enter"); await loaded();
  ok("added, filed and told where", await until(`/Saved as an idea/.test($('.toast')?.textContent||"")`), await b.run(`$('.toast')?.textContent`));
  ok("both lines in the file, as typed", !!file("ideas", "a reading corner by the window\nwith a <b>low</b> shelf") || !!file("ideas", "reading corner by the window\nwith a <b>low</b> shelf"));
  await b.shot(H + "/e2.png");
  await click(`$('.toast a')`); await wait(300);
  ok("Open it opens the new note", await b.run(`reader.classList.contains('open') && reader.textContent.includes('low</b> shelf')`));
  ok("no Obsidian or original buttons", !/Obsidian|original/i.test(await b.run(`reader.textContent`)));
  // ---- edit
  await click(`[...document.querySelectorAll('.acts .btn')].find(x=>x.textContent==='Edit')`); await until("!!editing");
  ok("opens as it looks, not as markdown", await b.run(`$('.edit-text')?.isContentEditable===true && document.activeElement===$('.edit-text')`));
  await b.run(`const e1=$('.edit-text'),s1=getSelection(); s1.selectAllChildren(e1); s1.collapseToEnd(); 1`);
  await key("Enter"); await type("What it needs"); await b.run(`[...document.querySelectorAll('.tools-row .btn')].find(x=>x.textContent==='Heading').click()`);
  await key("End"); await key("Enter"); await b.run(`[...document.querySelectorAll('.tools-row .btn')].find(x=>x.textContent==='Checklist').click()`);
  await type("A lamp"); await key("Enter"); await type("Two cushions"); await key("Enter"); await key("Enter"); await type("Ask ");
  await key("b", CMD, "KeyB"); await type("Ana"); await key("b", CMD, "KeyB"); await type(" about the shelf.");
  const mid = await b.run(`toText($('.edit-text'))`);
  await b.run(`{const li=$('.edit-text li.task'),r=li.getBoundingClientRect(); li.dispatchEvent(new MouseEvent('mousedown',{bubbles:true,cancelable:true,clientX:r.left-12,clientY:r.top+8}))}; 1`);
  await b.run(`$('.edit-title').value="A reading corner"; $('.fields select').value=D.areas[0].id; 1`);
  await b.shot(H + "/e3.png");
  await key("s", CMD, "KeyS"); await loaded();
  ok("saved", await until(`$('.toast')?.textContent.includes('Saved')`), await b.run(`$('.sheet .warn')?.textContent`));
  const t = file("ideas", "reading corner") || "";
  ok("title in the file", /title: A reading corner/.test(t) && t.includes("# A reading corner\n"), t);
  ok("heading, ticked checklist, bold, paragraph", t.includes("## What it needs\n\n- [x] A lamp\n- [ ] Two cushions\n\nAsk **Ana** about the shelf."), t + "\n--- in the editor: " + mid);
  ok("the rest of the note is untouched", t.includes("with a <b>low</b> shelf"), t);
  ok("note is open again, in its new place", await b.run(`reader.classList.contains('open') && reader.textContent.includes('in '+D.areas[0].title) && reader.textContent.includes('Two cushions')`), await b.run("reader.textContent"));
  await b.shot(H + "/e4.png");
  // ---- cancel, conflict
  await click(`[...document.querySelectorAll('.acts .btn')].find(x=>x.textContent==='Edit')`); await until("!!editing");
  await key("Escape"); ok("Esc with no changes just closes the editor", await b.run(`!editing && !$('.edit-text') && reader.classList.contains('open')`));
  await b.run(`$('.acts .btn').click()`); await until("!!editing"); await type("Mine. ");
  const f = readdirSync(B + "/ideas").map(x => `${B}/ideas/${x}`).find(x => readFileSync(x, "utf8").includes("# A reading corner")); writeFileSync(f, readFileSync(f, "utf8").replace("Ask **Ana**", "Ask **Tom**"));
  await wait(5000); ok("an outside change does not throw away what you are typing", await b.run(`!!editing && $('.edit-text').textContent.includes('Mine.')`));
  await b.run("await again();1"); ok("nor does news that was already on its way", await b.run(`!!editing && $('.edit-text')?.textContent.includes('Mine.')`));
  await b.run(`window.confirm=()=>false; location.hash='brain'; 1`); await wait(300); ok("leaving asks first", await b.run(`!!editing && location.hash.startsWith('#note/')`));
  await b.run(`editing.save()`); await until(`!!$(".sheet .warn .btn")`);
  ok("says it changed elsewhere, keeps your text", (await b.run(`$('.sheet .warn').textContent`)).includes("another program") && readFileSync(f, "utf8").includes("Tom"));
  await b.run(`$('.sheet .warn .btn').click()`); await until("!editing", 20000);
  ok("save mine instead", readFileSync(f, "utf8").includes("Mine.") && readFileSync(f, "utf8").includes("Ana"), readFileSync(f, "utf8"));
  // ---- habit, private, search still fine
  const gym = await b.run(`D.nodes.find(n=>n.title==='Gym').id`); await b.run(`location.hash='note/${gym}'; 1`); await wait(300);
  await b.run(`$('.acts .btn').click()`); await until("!!editing");
  await b.run(`{const s=[...document.querySelectorAll('.fields label')].find(l=>l.textContent.startsWith('How often')).querySelector('select'); s.value='5'; $('.fields input[type=checkbox]').checked=true; editing.save()}; 1`); await until("!editing", 20000);
  ok("how often, and private", /per_week: 5/.test(readFileSync(B + "/habits/gym.md", "utf8")) && /sensitive: true/.test(readFileSync(B + "/habits/gym.md", "utf8")) && await until(`!!$('.veil')`));
  const bad = await b.run(`(()=>{const bad=[];const look=(r,w)=>{if(/\\[object|undefined|NaN/.test(r.textContent))bad.push(w);const k=document.createTreeWalker(r,4);let t;while(t=k.nextNode())if(/^(0|null|true|false)$/.test(t.textContent.trim()))bad.push(w+' '+t.textContent)};for(const v of ['daily','brain','map','sync']){show(v);look(main,v)}for(const n of D.nodes){openNote(n.id,true);look(reader,n.title)}return JSON.stringify(bad)})()`);
  ok("no stray text anywhere", bad === "[]", bad);
  ok("no page errors", b.errors.length === 0, b.errors.join("\n"));
} catch (e) { ok("ran to the end", false, e.stack); } finally { await b.close(); py("print(helper.stop(b))"); }
