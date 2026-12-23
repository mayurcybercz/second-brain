// Checks asking questions and where something went.
import { open, PY } from "./chrome.mjs";
import { spawn } from "node:child_process";
import { writeFileSync, unlinkSync, existsSync, readdirSync } from "node:fs";
const D = import.meta.dirname, H = process.env.BRAIN_CHECKS, B = H + "/" + process.argv[2];
const srv = spawn(PY, [D + "/pc_ask.py", B, "pw"], { env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
let err = ""; srv.stderr.on("data", d => err += d);
const url = await new Promise(r => { let s = ""; srv.stdout.on("data", d => { s += d; const m = /http\S+/.exec(s); if (m) r(m[0]); }); });
const wait = ms => new Promise(r => setTimeout(r, ms));
const ok = (name, cond, extra = "") => { console.log((cond ? "ok   " : "FAIL ") + name, cond ? "" : String(extra).slice(0, 700)); if (!cond) process.exitCode = 1; };
let b;
try {
  await wait(1500); b = await open(url + "#daily");
  const until = async (expr, ms = 12000) => { for (let i = 0; i < ms / 100; i++) { try { if (await b.run(expr)) return true; } catch {} await wait(100); } return false; };
  const type = s => b.send("Input.insertText", { text: s });
  const key = async (k) => { const m = { Enter: 13, Escape: 27, ArrowDown: 40 }; const p = { key: k, code: k, windowsVirtualKeyCode: m[k] || k.toUpperCase().charCodeAt(0) }; await b.send("Input.dispatchKeyEvent", { type: k === "Enter" ? "keyDown" : k.length === 1 ? "keyDown" : "rawKeyDown", ...p, ...(k === "Enter" ? { text: "\r" } : k.length === 1 ? { text: k } : {}) }); await b.send("Input.dispatchKeyEvent", { type: "keyUp", ...p }); await wait(60); };
  ok("page is live", await until("typeof LIVE!=='undefined' && LIVE && canAsk"));
  // backup line
  ok("no backup yet: said on top, with a button", await b.run(`/no backup yet/.test($('.daily .side').firstChild.textContent) && !!$('.daily .note .btn')`), await b.run("$('.daily .side').firstChild.textContent"));
  await b.shot(H + "/q1.png");
  await b.run(`$('.daily .note .btn').click()`);
  // a slow computer may need long for the first backup: wait for the answer, whichever it is, and pass it on
  const asked = Date.now(), answered = await until(`/backed up|last backup/i.test($('.toast')?.textContent||'')`, 90000), said = answered ? await b.run(`$('.toast').textContent`) : "no answer";
  ok("backs up and says so", /^Backed up/.test(said), `after ${Math.round((Date.now() - asked) / 1000)} s: ${said}`);
  ok("the line moves to the foot", await b.run(`/Last backup: today at \\d\\d:\\d\\d/.test($('.keep')?.textContent||'') && !$('.daily .note')`), await b.run("$('.keep')?.textContent"));
  ok("the locked file is there", readdirSync(B + "-drive").some(f => /^brain-.*gpg$/.test(f)));
  // search, unchanged for words
  await key("/"); await type("read"); await wait(120);
  ok("words: results first, Enter opens the first", await b.run(`$('.hit').href.includes('#note/') && $('.hit').getAttribute('aria-selected')==='true'`));
  ok("words: summarise is offered last", await b.run(`[...document.querySelectorAll('.hit')].at(-1).textContent.includes('Summarise these')`), await b.run("results.textContent"));
  await b.shot(H + "/q2.png");
  // a question
  await b.run(`q.value=''; search(); 1`); await type("what does my garden idea say?"); await wait(120);
  ok("question: asking is the first choice", await b.run(`$('.hit').textContent.includes('Ask your brain')`), await b.run("results.textContent"));
  ok("question: matching notes are listed too", await b.run(`document.querySelectorAll('.hit').length>1`));
  await key("Enter"); await wait(150);
  ok("shows it is reading", await b.run(`!!$('.thinking')`)); await b.shot(H + "/q3.png");
  ok("the answer arrives", await until(`/garden metaphor matters/.test($('.answer')?.textContent||'')`), await b.run("$('.answer')?.textContent"));
  ok("every mark opens its note", await b.run(`[...document.querySelectorAll('.answer .cite')].length>=3 && [...document.querySelectorAll('.answer a')].every(a=>node.has(a.hash.slice(6)))`));
  ok("text in an answer cannot become a page element", await b.run(`!$('.answer img') && $('.answer').textContent.includes('<img')`));
  ok("says who answered", await b.run(`/Answered by Claude/.test($('.answer .by').textContent)`));
  ok("nothing stray", !/undefined|\[object|NaN/.test(await b.run("results.textContent")), await b.run("results.textContent"));
  await b.shot(H + "/q4.png");
  ok("the title stays on one line", await b.run(`$('.brand').offsetHeight<30`));
  for (const w of [1100, 820, 600, 390]) { await b.send("Emulation.setDeviceMetricsOverride", { width: w, height: 800, deviceScaleFactor: 1, mobile: false }); await wait(150);
    ok("fits at " + w, await b.run(`document.documentElement.scrollWidth<=innerWidth && (r=>r.left>=0&&r.right<=innerWidth+1)($('.answer').getBoundingClientRect())`), await b.run(`document.documentElement.scrollWidth+" "+JSON.stringify($('.answer').getBoundingClientRect())`)); if (w === 390) await b.shot(H + "/q7.png"); }
  await b.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
  await type(" more"); await wait(80); ok("typing on clears the old answer", await b.run(`!$('.answer')`));
  await b.run(`q.value='';1`); await type("why is there gravity in the garden?"); await key("Enter");
  ok("says when the notes don't", await until(`/Your notes don't say/.test($('.answer')?.textContent||'')`));
  writeFileSync(B + "/claude-away", "");
  await b.run(`q.value='';search();1`); await type("what about the garden?"); await b.run(`askbtn.click()`);
  ok("Claude away: this computer answers and says why", await until(`/AI on this computer.*allowance is used up/.test($('.answer .by')?.textContent||'')`), await b.run("$('.answer')?.textContent"));
  unlinkSync(B + "/claude-away");
  await key("Escape"); ok("Escape clears it", await b.run(`q.value==='' && results.hidden`));
  // adding
  await b.run(`q.blur();1`); await key("a"); await type("a lamp by the window"); await key("Enter");
  ok("saved at once", await until(`/Saved. Finding its place/.test($('.toast')?.textContent||'')`), await b.run(`$('.toast')?.textContent`)); 
  ok("then says where it went", await until(`/Saved as an idea/.test($('.toast')?.textContent||'')`), await b.run(`$('.toast')?.textContent`));
  // into a note that is there already, and out again
  await key("a"); await type("a light breeze dries paint"); await key("Enter");
  const own = `[...document.querySelectorAll('.toast button')].find(x=>x.textContent==='Make it its own note')`;
  ok("it goes into the note about it, and says which", await until(`/Added to “.+”/.test($('.toast')?.textContent||'') && !!${own}`), await b.run(`$('.toast')?.textContent`));
  ok("the words are in there", await b.run(`D.nodes.filter(n=>/a light breeze dries paint/.test(n.body)).length===1 && !D.nodes.some(n=>/light breeze/.test(n.title))`)); await b.shot(H + "/q8.png");
  await b.run(`${own}.click()`);
  ok("one click makes it a note of its own", await until(`D.nodes.some(n=>n.type==='idea' && n.title==='a light breeze dries paint') && /note of its own/.test($('.toast')?.textContent||'')`), await b.run(`$('.toast')?.textContent`));
  ok("and takes it out of the other one", await b.run(`D.nodes.filter(n=>/light breeze/.test(n.title+' '+n.body)).length===1`), await b.run(`JSON.stringify(D.nodes.filter(n=>/light breeze/.test(n.title+' '+n.body)).map(n=>[n.title,n.body]))`));
  await key("a"); await type("the marigold thing"); await key("Enter");
  ok("private: says so, with a way back", await until(`/Marked private/.test($('.toast')?.textContent||'') && [...document.querySelectorAll('.toast button')].some(x=>x.textContent==='Not private')`), await b.run(`$('.toast')?.textContent`));
  ok("it is blurred", await b.run(`D.nodes.find(n=>/marigold/.test(n.title)).sens===true`)); await b.shot(H + "/q5.png");
  await b.run(`[...document.querySelectorAll('.toast button')].find(x=>x.textContent==='Not private').click()`); await wait(900);
  ok("one click opens it up", await b.run(`D.nodes.find(n=>/marigold/.test(n.title)).sens===false && !$('.toast')`), await b.run(`$('.toast')?.textContent`));
  await key("a"); await type("pay the credit card bill of 40000"); await key("Enter");
  ok("a private task on a list", await until(`/Added to .*Marked private/.test($('.toast')?.textContent||'')`), await b.run(`$('.toast')?.textContent`));
  const id = await b.run(`D.nodes.find(n=>n.type==='worklist' && /#private/.test(n.body))?.id`);
  await b.run(`location.hash='note/${id}';1`); await wait(500);
  ok("the list shows a lock, not the tag", await b.run(`!!$('.reader .linelock') && !/#private/.test(reader.textContent)`)); await b.shot(H + "/q6.png");
  await b.run(`$('.reader .linelock').click()`); await wait(900);
  ok("one click on the lock opens the line up", await b.run(`!$('.reader .linelock')`), await b.run(`$('.toast')?.textContent`));
  ok("no errors in the page", !b.errors.length, b.errors.join("\n"));
  ok("no problems noted by the helper", !existsSync(B + "/system/state/helper.log"), err);
} catch (e) { console.log("STOPPED", e.message); process.exitCode = 1; } finally { if (b) await b.close(); srv.kill(); }
if (err) console.log("helper said:", err.slice(0, 800));
