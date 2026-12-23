/* Clicks, additions and edits go to the page's helper (see "clicks"). Note text is data: every element below is built with
   textContent, never from a string of HTML, so nothing inside a note can run. */
const SVG = "http://www.w3.org/2000/svg";
const PHONE = typeof Phone === "object", PC = PHONE ? "your computer" : "this computer";      // the same page, as an app on the phone (phone.js)
let D, node, area, hidden, items, waits, index, kindOrder, kindName, canAsk, TODAY, marks, tasks;
/* the whole brain as the helper sees it now: once at the start, and again whenever something changed */
function take(data) {
  D = data; TODAY = localDay(new Date());
  node = new Map(D.nodes.map(n => [n.id, n])); area = new Map(D.areas.map(a => [a.id, a])); hidden = new Set(D.hidden);
  items = D.nodes.filter(n => !hidden.has(n.type) && !n.arch);
  canAsk = LIVE && D.ai;
  kindOrder = new Map(D.kinds.map(([t], i) => [t, i])); kindName = new Map(D.kinds);
  index = D.nodes.map(n => ({ n, t: n.title.toLowerCase(), b: (n.body || "").toLowerCase(), g: (n.tags || []).join(" ").toLowerCase() }));
  takeDay(); countWaits();
}
function countWaits() {
  waits = D.waiting.props.length + D.waiting.calls.length + D.waiting.more + (PHONE ? Phone.undecided() : 0);
  $("[data-count]").textContent = waits > 99 ? "99+" : waits || "";
}
function takeDay() {
  marks = new Map(D.day.habits.map(x => [x.id, new Map(x.dots.map((s, i) => [dayBefore(x.dots.length - 1 - i, D.today), s]))]));
  tasks = D.day.tasks.map(x => ({ ...x, day: x.id === D.day.page ? D.today : null }));                     // day: it sits on that day's page
}
const $ = (sel, el = document) => el.querySelector(sel);
const main = $("#main"), reader = $(".reader"), peek = $(".peek"), q = $("#q"), results = $("#results"), askbtn = $(".askbtn");

function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const k in attrs || {}) {
    const v = attrs[k];
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") for (const p in v) e.style.setProperty(p, v[p]);
    else e.setAttribute(k, v === true ? "" : v);
  }
  // lists may be nested, and `list.length && …` leaves a 0 behind when the list is empty
  e.append(...kids.flat(Infinity).filter(k => k != null && k !== false && k !== "" && k !== 0));
  return e;
}
function use(id, cls, label) {
  const s = document.createElementNS(SVG, "svg"), u = document.createElementNS(SVG, "use");
  s.setAttribute("class", cls);
  if (label) { s.setAttribute("role", "img"); s.setAttribute("aria-label", label); } else s.setAttribute("aria-hidden", "true");
  u.setAttribute("href", "#" + id); u.setAttribute("width", "100%"); u.setAttribute("height", "100%");
  s.append(u);
  return s;
}
const scene = name => use("s-" + name, "scene");
const icon = (name, label) => use("i-" + name, "icon", label);
const plural = (n, one, many) => n + " " + (n === 1 ? one : many || one + "s");
const sceneOf = n => area.has(n.area) ? area.get(n.area).scene : "box";
const byTitle = (a, b) => a.title.localeCompare(b.title, undefined, { numeric: true });
const accent = s => ({ "--a": `var(--a-${s})` });

/* ---------------------------------------------------------------- dates */
const pad = n => String(n).padStart(2, "0");
const localDay = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const asDate = s => { const [y, m, d] = s.slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d); };
const longDay = d => d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
function ago(s) {
  if (!s) return "";
  const d = asDate(s), n = Math.round((asDate(localDay(new Date())) - d) / 864e5);
  if (n <= 0) return "today";
  if (n === 1) return "yesterday";
  if (n < 14) return n + " days ago";
  return "on " + d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: n > 300 ? "numeric" : undefined });
}
/* ---------------------------------------------------------------- clicks
   `brain ui` opens this page through a small helper on this computer (helper.py).
   A click shows at once and is sent to it; if it cannot be saved, the page takes it
   back and says why. Opened as a plain file, the page is a copy to read. */
const LIVE = location.protocol.startsWith("http");
const dayBefore = (n, from = localDay(new Date())) => { const d = asDate(from); d.setDate(d.getDate() - n); return localDay(d); };
const bare = s => s.replace(/\s*\bdone:\d{4}-\d{2}-\d{2}/g, "").replace(/\s*↻\d+\s*$/, "").replace(/\s+/g, " ").trim().toLowerCase();
function withLine(body, text) {                          // one more task on a list, above what is done
  const [open, ...rest] = body.split(/\n(?=## Done)/);
  return open.trimEnd() + "\n- [ ] " + text + (rest.length ? "\n\n" + rest.join("\n") : "");
}
function withTick(body, text, done, day) {               // null when that task is not there. `day`: writes down when, as the computer does
  const L = body.split("\n"), i = L.findIndex(l => { const m = /^\s*[-*] \[([ xX-])\] (.*)$/.exec(l); return m && bare(m[2]) === bare(text) && (m[1] === " ") === done; });
  if (i < 0) return null;
  L[i] = L[i].replace(/\[[ xX-]\]/, done ? "[x]" : "[ ]");
  if (day) L[i] = L[i].replace(/\s*\bdone:\d{4}-\d{2}-\d{2}/, "") + (done ? " done:" + day : "");
  return L.join("\n");
}
function lay(ev) {                                        // one click, laid over the data; returns how to take it back
  if (ev.do === "week") return Week.lay(ev);
  if (ev.do === "habit") {
    const m = marks.get(ev.node), was = m && m.get(ev.date);
    if (!m) return () => {};
    m.set(ev.date, ev.state === "open" ? (ev.date === TODAY ? "pending" : "missed") : ev.state);
    return () => was === undefined ? m.delete(ev.date) : m.set(ev.date, was);
  }
  if (ev.do === "focus") {
    const x = D.day.habits.find(x => x.id === ev.node), was = x.star;
    x.star = ev.state === "on";
    return () => { x.star = was; };
  }
  const n = ev.node ? node.get(ev.node) : null, was = n && { body: n.body, total: n.total, done: n.done, updated: n.updated };
  const took = [];
  if (ev.do === "add" && !n) {
    const task = { text: ev.text, raw: ev.text, day: ev.date, tick: true };
    tasks.push(task);
    return () => { const i = tasks.indexOf(task); if (i >= 0) tasks.splice(i, 1); };
  }
  if (ev.do === "add") {
    n.body = withLine(n.body || "", ev.text);
    n.total = (n.total || 0) + 1; n.updated = ev.date;
  }
  if (ev.do === "tick") {
    const done = ev.state === "done";
    for (const x of tasks) if (bare(x.raw) === bare(ev.text) && (ev.node ? x.id === ev.node : x.day === ev.date)) { took.push([x, x.done]); x.done = done; }
    if (n && n.type === "worklist") {
      const now = withTick(n.body || "", ev.text, done);
      if (now) { n.body = now; n.done = Math.max(0, (n.done || 0) + (done ? 1 : -1)); n.updated = ev.date; }
    }
  }
  if (ev.do === "open" && n) {
    was.sens = n.sens;
    if (!ev.text) n.sens = false;
    else n.body = n.body.split("\n").map(l => isPrivate(l) && bare(l).includes(ev.text.toLowerCase()) ? l.replace(PRIVATE, "") : l).join("\n");
  }
  return () => { took.forEach(([x, d]) => x.done = d); if (n) Object.assign(n, was); };
}
let line = Promise.resolve(), busy = 0;                   // one at a time, in order
const GONE = "The page's helper is not running. Open your brain again with its icon on your desktop.";
async function send(where, what) {
  if (PHONE) return Phone.send(where, what);
  const r = await toHelper(where, what);
  return !r.locked ? r : await Pin.ask(r.locked) ? toHelper(where, what) : { ok: false, why: "it needs your PIN" };
}
async function toHelper(where, what) {
  try { return await (await fetch(where, what === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) })).json(); }
  catch { lost(true); return { ok: false, why: GONE }; }
}
const copyOnly = () => { if (!LIVE) say("This is a copy to read. To change things, open your brain with its icon on your desktop."); return !LIVE; };
function click(ev) {
  if (copyOnly()) return Promise.resolve(false);
  const at = new Date(), off = -at.getTimezoneOffset();
  ev = { id: at.getTime().toString(36) + Math.random().toString(36).slice(2, 6), at: `${localDay(at)}T${pad(at.getHours())}:${pad(at.getMinutes())}:${pad(at.getSeconds())}${off < 0 ? "-" : "+"}${pad(Math.abs(off) / 60 | 0)}:${pad(Math.abs(off) % 60)}`, date: localDay(at), ...ev };
  const undo = lay(ev);
  refresh(); busy++;
  if (ev.state === "done" && view === "daily") Island.cheer(ev.do === "habit" ? "habit" : "task", ev.node);
  const job = line.then(async () => {
    const r = await send("click", ev);
    busy--;
    if (!r.ok) { undo(); refresh(); say("Not saved. " + r.why); return false; }
    if (r.waiting && ev.node) refresh();                    // the list says that something waits
    if (r.v && r.was === version && ev.do !== "week") version = r.v;            // this page already shows it
    const later = ev.do === "add" && !ev.node && /, due (\d{4}-\d{2}-\d{2})$/.exec(r.did && r.did.say || "");
    if (later) {                                          // "pay rent on 25 December" belongs on a list, not on today
      undo(); const list = node.get(r.did.node);
      if (list) lay({ do: "add", node: list.id, text: ev.text + " due:" + later[1], date: ev.date });
      refresh(); say(`Added to ${list ? list.title : "To do"}, due ${longDay(asDate(later[1]))}.`);
    }
    return true;
  });
  line = job;
  return job;
}
function say(what, least = 0) {
  const old = $(".toast:not(.offline)"); if (old) old.remove();
  const t = h("p", { class: "toast", role: "alert" }, what); document.body.append(t); setTimeout(() => t.remove(), Math.max(least, 4000 + 60 * t.textContent.length));
}
/* the files changed: take the new data in and draw again, in place. Only when the helper's own code
   changed, or it does not answer, is the page loaded again. */
let version = document.documentElement.dataset.v, leaving = false;
async function again(extra = {}) {
  if (PHONE) return Phone.again(extra);
  const r = LIVE ? await send("data") : {};
  if (r.data && r.code === document.documentElement.dataset.code) {
    take(r.data); version = r.v; await Pin.renew(); refresh();
    if (extra.told) tell(extra.told);
    return;
  }
  leaving = true;
  try { sessionStorage.setItem("place", JSON.stringify({ hash: location.hash, y: scrollY, top: reader.scrollTop, ...extra })); } catch { /* starts at the top */ }
  location.reload();
}
/* draws the current view again, keeping the place and the focus */
function refresh() {
  const key = document.activeElement && document.activeElement.dataset.key, typing = key && document.activeElement.value, y = scrollY;
  const tops = [...main.querySelectorAll("[data-scroll]")].map(e => [e.dataset.scroll, e.scrollTop]);
  const aside = $("[data-across]", main)?.scrollLeft;
  main.replaceChildren(VIEWS[view]());
  if (aside) $("[data-across]", main).scrollLeft = aside;
  for (const [k, top] of tops) { const e = $(`[data-scroll="${CSS.escape(k)}"]`, main); if (e) e.scrollTop = top; }
  scrollTo(0, y); stage();
  // never over an open editor: news can arrive while you type, and what you typed is only there
  if (reader.classList.contains("open") && reader.dataset.id && !editing) { const top = reader.scrollTop; openNote(reader.dataset.id, true, true); reader.scrollTop = top; }
  const again = key && document.querySelector(`[data-key="${CSS.escape(key)}"]`);
  if (again) { again.focus({ preventScroll: true }); if (typing) again.value = typing; }
}
const opened = new Set();                                 // add boxes left open
function adder(key, what, send) {
  if (!opened.has(key)) return null;
  const input = h("input", { type: "text", "data-key": key, maxlength: 500, placeholder: what, "aria-label": what, autocomplete: "off",
    onkeydown: e => { if (e.key === "Escape") { e.stopPropagation(); opened.delete(key); refresh(); } } });
  return h("form", { class: "adder", onsubmit: e => { e.preventDefault(); const text = input.value.trim(); if (text) { input.value = ""; send(text).then(ok => { if (!ok) { const i = document.querySelector(`[data-key="${CSS.escape(key)}"]`); if (i && !i.value) i.value = text; } }); } } },
    input, h("button", { class: "btn main", type: "submit" }, "Add"));
}
const plus = (key, label) => h("button", { class: "plus", type: "button", "aria-label": label, title: label, "aria-expanded": String(opened.has(key)), onclick: () => {
  opened.has(key) ? opened.delete(key) : opened.add(key); refresh();
  const i = document.querySelector(`input[data-key="${CSS.escape(key)}"]`); if (i) i.focus({ preventScroll: true });
} }, icon(opened.has(key) ? "close" : "plus"));

/* ---------------------------------------------------------------- note text */
const PRIVATE = /\s*(?<!\S)#private\b/gi;                 // marks one line that stays on this computer
const isPrivate = s => s.search(PRIVATE) >= 0;
const unlock = (id, text) => click({ do: "open", node: id, text });
const lineLock = (id, raw) => h("button", { class: "linelock", type: "button", title: `Private: only the AI on ${PC} reads it. Click if it isn't private`, "aria-label": "Private. Click if it isn't", onclick: () => unlock(id, bare(raw.replace(PRIVATE, ""))) }, icon("lock"));
const plain = s => s.replace(/!?\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]/g, (_, t, x) => x || t)
  .replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1").replace(/(\*\*|__|~~|==|`)/g, "").replace(/\s*\b(?:due|done):\d{4}-\d{2}-\d{2}/g, "").replace(PRIVATE, "").trim();
function lines(n) {
  return (n.body || "").split("\n").map(l => l.trim()).filter(l => /[\p{L}\p{N}]/u.test(l) && !/^(#|```|\|)/.test(l));
}
const openItems = n => (n.body || "").split("\n").map(l => /^\s*[-*] \[ \] (.*)$/.exec(l)).filter(Boolean).map(m => m[1]);
const preview = (n, max = 170) => {
  const s = lines(n).map(l => plain(l.replace(/^([-*•]|\d+[.)])\s+(\[.\]\s+)?/, ""))).join(" · ").slice(0, max + 1);
  return s.length > max ? s.slice(0, max).trimEnd() + "…" : s;
};
/* what a private note looks like behind the blur: same shape, none of its letters */
const scramble = s => s.replace(/[^\s]/gu, () => "abcdefghijklmnoprstuvwxyz"[Math.random() * 25 | 0]);

const INLINE = /(`[^`]+`)|!?\[\[([^\[\]|#]+)(?:#[^\[\]|]*)?(?:\|([^\[\]]*))?\]\]|\[([^\[\]]+)\]\((https?:[^\s)]+|mailto:[^\s)]+)\)|(https?:\/\/[^\s<>]+[^\s<>.,;:!?'")\]])|\*\*(.+?)\*\*|~~(.+?)~~|==(.+?)==|(?<![\w*])\*([^\s*](?:[^*]*[^\s*])?)\*(?![\w*])|(?<!\w)_([^\s_](?:[^_]*[^\s_])?)_(?!\w)/gu;
function inline(text, n, edit) {
  const out = []; let at = 0;
  for (const m of text.matchAll(INLINE)) {
    if (m.index > at) out.push(text.slice(at, m.index));
    at = m.index + m[0].length;
    const away = (href, t) => h("a", { href, target: "_blank", rel: "noopener noreferrer" }, t);
    if (m[1]) out.push(h("code", null, m[1].slice(1, -1)));
    else if (m[2]) {
      const id = (n.names || {})[m[2].trim()], shown = m[3] || m[2];
      out.push(edit ? h("a", { "data-md": m[0], "data-text": shown }, shown) : id ? h("a", { href: "#note/" + id }, shown) : shown);
    }
    else if (m[4]) out.push(away(m[5], m[4]));
    else if (m[6]) out.push(away(m[6], m[6]));
    else if (m[7]) out.push(h("strong", null, inline(m[7], n, edit)));
    else if (m[8]) out.push(h("s", null, inline(m[8], n, edit)));
    else if (m[9]) out.push(h("mark", null, inline(m[9], n, edit)));
    else out.push(h("em", null, inline(m[10] || m[11], n, edit)));
  }
  if (at < text.length) out.push(text.slice(at));
  return out;
}
function prose(text, n, edit) {
  const root = h("div", { class: "prose" }), L = text.split("\n");
  const ITEM = /^(\s*)([-*•]|\d+[.)])\s+(?:\[([ xX-])\]\s+)?(.*)$/;
  let i = 0;
  while (i < L.length) {
    const l = L[i], t = l.trim();
    if (!t) { i++; continue; }
    if (t.startsWith("```")) {
      const code = []; i++;
      while (i < L.length && !L[i].trim().startsWith("```")) code.push(L[i++]);
      i++; root.append(h("pre", null, code.join("\n"))); continue;
    }
    const head = /^(#{1,6})\s+(.*)$/.exec(t);
    if (head) { root.append(h(head[1].length <= 2 ? "h3" : "h4", null, inline(head[2], n, edit))); i++; continue; }
    if (/^([-*_=])\1{2,}$/.test(t)) { root.append(h("hr")); i++; continue; }
    if (t.startsWith("|")) {
      const rows = [];
      while (i < L.length && L[i].trim().startsWith("|")) rows.push(L[i++].trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim()));
      const ruled = rows[1] && rows[1].every(c => /^:?-+:?$/.test(c));
      const table = h("table");
      rows.forEach((r, k) => { if (!(ruled && k === 1)) table.append(h("tr", null, r.map(c => h(ruled && k === 0 ? "th" : "td", null, inline(c, n, edit))))); });
      root.append(table); continue;
    }
    if (t.startsWith(">")) {
      const quote = [];
      while (i < L.length && L[i].trim().startsWith(">")) quote.push(L[i++].trim().replace(/^>\s?/, ""));
      const bq = h("blockquote"); bq.append(...prose(quote.join("\n"), n, edit).childNodes); root.append(bq); continue;
    }
    if (ITEM.test(l)) {
      const stack = [];
      while (i < L.length) {
        const m = ITEM.exec(L[i]);
        if (!m) {                                         // a wrapped line still belongs to its item
          if (L[i].trim() && /^\s{2,}/.test(L[i]) && stack.length) { stack.at(-1).last.append(h("br"), ...inline(L[i].trim(), n, edit)); i++; continue; }
          if (!L[i].trim() && ITEM.test(L[i + 1] || "")) { i++; continue; }
          break;
        }
        const depth = m[1].replace(/\t/g, "    ").length, ordered = /\d/.test(m[2]);
        while (stack.length && depth < stack.at(-1).depth) stack.pop();
        if (stack.length && depth === stack.at(-1).depth && ordered !== stack.at(-1).ordered) stack.pop();      // bullets, then numbers: two lists
        if (!stack.length || depth > stack.at(-1).depth) {
          const list = h(ordered ? "ol" : "ul", ordered ? { start: parseInt(m[2], 10) } : null);
          (stack.length ? stack.at(-1).last : root).append(list);
          stack.push({ depth, ordered, list, last: null });
        }
        const done = m[3] && m[3] !== " ";
        const stamp = (/\s*\bdone:\d{4}-\d{2}-\d{2}/.exec(m[4]) || [""])[0];
        const li = edit ? h("li", m[3] ? { class: "task" + (done ? " done" : ""), "data-box": m[3], "data-stamp": stamp } : null, inline(m[3] ? m[4].replace(stamp, "") : m[4], n, true))
          : h("li", m[3] ? { class: "task" + (done ? " done" : "") } : null,
          m[3] && (n.type === "worklist" ? tickbox(n.id, m[4], done) : h("span", { class: "tickbox", role: "img", "aria-label": done ? "Done:" : "To do:" }, done && icon("tick"))),
          ...inline(m[4].replace(/\s*\bdone:\d{4}-\d{2}-\d{2}/, "").replace(PRIVATE, ""), n), isPrivate(m[4]) && lineLock(n.id, m[4]));
        stack.at(-1).list.append(li); stack.at(-1).last = li; i++;
      }
      continue;
    }
    const p = h("p");
    while (i < L.length && L[i].trim() && !/^(#{1,6}\s|```|\||>)/.test(L[i].trim()) && !ITEM.test(L[i]) && !/^([-*_=])\1{2,}$/.test(L[i].trim())) {
      if (p.childNodes.length) p.append(h("br"));
      p.append(...inline(L[i++].trim(), n, edit));
    }
    root.append(p);
  }
  return root;
}

/* ---------------------------------------------------------------- shared pieces */
const tickbox = (id, raw, done, day) => h("button", { class: "tickbox" + (done ? " on" : ""), type: "button", "data-key": "t:" + (day || id) + bare(raw), "aria-pressed": String(!!done), "aria-label": (done ? "Not done: " : "Done: ") + plain(raw),
  onclick: () => click({ do: "tick", ...(day ? { date: day } : { node: id }), text: raw, state: done ? "open" : "done" }) }, done && icon("tick"));
const byKind = list => {
  const groups = new Map();
  for (const n of [...list].sort((a, b) => (a.fin ? 1 : 0) - (b.fin ? 1 : 0) || kindOrder.get(a.type) - kindOrder.get(b.type) || byTitle(a, b))) {
    const name = kindName.get(n.type) || "Other";
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(n);
  }
  const rank = name => D.kinds.findIndex(k => k[1] === name);
  return [...groups].sort((a, b) => rank(a[0]) - rank(b[0]));
};
function row(n, withBar = true) {
  return h("a", { class: "row" + (n.fin ? " fin" : ""), href: "#note/" + n.id, "data-peek": n.id },
    n.title, n.sens && icon("lock", "Private"),
    n.fin && h("small", null, n.status),
    withBar && n.total && h("small", null, h("span", { class: "bar" }, h("i", { style: { width: 100 * (n.done || 0) / n.total + "%" } })),
      `${n.done || 0} of ${n.total} done`));
}
/* folds whatever is past the first `limit` rows of a place */
function fold(box, rows, limit = 8) {
  if (rows.length <= limit + 1) return;
  const extra = rows.slice(limit), set = off => {
    extra.forEach(r => r.hidden = off);
    for (const g of box.querySelectorAll("[data-group]")) g.hidden = off && [...g.querySelectorAll("li")].every(r => r.hidden);
  };
  set(true);
  box.append(h("button", { class: "more", type: "button", "aria-expanded": "false", onclick: e => {
    const open = e.currentTarget.getAttribute("aria-expanded") === "true";
    set(open); e.currentTarget.setAttribute("aria-expanded", String(!open));
    e.currentTarget.textContent = open ? `Show ${extra.length} more` : "Show fewer";
    if (!open) $("a", extra[0]).focus({ preventScroll: true });
  } }, `Show ${extra.length} more`));
}

/* ---------------------------------------------------------------- Daily life: the island, and your day beside it */
const shelf = key => items.filter(n => n.board === "daily" && n.shelf === key && n.type !== "habit");
function dailyView() {
  const day = D.day, today = new Date(), stale = D.today !== localDay(today);
  const habitsNow = day.habits.map(now).sort((a, b) => !!b.star - !!a.star), due = habitsNow.filter(x => x.due || x.state === "done"), done = due.filter(x => x.state === "done").length;
  const todo = tasks.filter(x => !x.done).length;
  const say = [todo ? plural(todo, "task") + " for today" : tasks.length ? "All tasks done" : "Nothing due today"];
  if (due.length) say.push(`${done} of ${plural(due.length, "habit")} done`);
  if (waits) say.push((waits > 99 ? "more than 99 things" : plural(waits, "thing")) + " waiting in Sync");
  const list = h("section", { class: "slab" }, h("div", { class: "slabhead" }, h("h2", null, "Today"), plus("add:today", "Add a task for today")),
    adder("add:today", "What needs doing today?", text => click({ do: "add", text })));
  for (const x of tasks) list.append(h("div", { class: "line" + (x.done ? " done" : "") }, x.tick ? tickbox(x.id, x.raw, x.done, x.day) : h("span"),
    h("span", null, x.id && (x.hid || !(PHONE && x.id === day.page)) ? h("a", { href: "#note/" + x.id }, plain(x.text)) : plain(x.text), x.hid && icon("lock", "Private"), x.late && !x.done && h("span", { class: "late" }, plural(x.late, "day") + " late"))));
  for (const s of day.schedule) list.append(h("div", { class: "line" }, h("time", null, s.at || "All day"), h("a", { href: "#note/" + s.id }, s.title)));
  if (!tasks.length && !day.schedule.length && !opened.has("add:today")) list.append(h("p", { class: "empty" }, "No tasks or plans for today. Press + to add one."));
  const habits = h("section", { class: "slab" }, h("div", { class: "slabhead" }, h("h2", null, "Habits"), day.habits.length > 0 && h("a", { class: "btn grow", href: "#habits", title: "Each habit in detail: streaks, months and weekdays" }, icon("tree"), "In detail"), plus("add:habit", "Add a habit")), habitAdder(), habitsNow.map(x => x.star ? tracker(x) : habit(x)));
  if (!day.habits.length && !opened.has("add:habit")) habits.append(h("p", { class: "empty" }, "No habits yet. Press + to add one."));
  const open = D.shelves.find(([key]) => key === spot);
  return h("div", { class: "daily" + (open ? " in" : "") },
    h("div", { class: "side", "data-scroll": "side", inert: !!open },
      stale && h("p", { class: "note" }, PHONE ? `These are the tasks of ${longDay(asDate(D.today))}. New ones come when your computer is back.` : `This page was made on ${longDay(asDate(D.today))}. Open your brain again to bring it up to date.`),
      D.backup.late && backupLine("note"), h("div", { class: "hello" }, h("h1", null, longDay(today)), h("p", null, say.join(", ") + ".")), PHONE && Phone.slab(), Week.invite(), list, habits, !D.backup.late && backupLine("keep")),
    open && grown(open[1], "#daily", shelfList(shelf(open[0]))));
}
/* a new habit: what, how often and, if you like, when. It is filed like anything else you add, and lands in its life area */
function habitAdder() {
  const key = "add:habit";
  if (!opened.has(key)) return null;
  const input = h("input", { type: "text", "data-key": key, maxlength: 120, placeholder: "What do you want to keep doing?", "aria-label": "The habit", autocomplete: "off", onkeydown: e => { if (e.key === "Escape") { e.stopPropagation(); opened.delete(key); refresh(); } } });
  const often = h("select", { "aria-label": "How often", onchange: () => { at.hidden = often.value !== "every day"; } }, ["every day", "once a week", ...[2, 3, 4, 5, 6].map(k => k + " times a week")].map(t => h("option", { value: t }, t[0].toUpperCase() + t.slice(1))));
  const at = h("input", { type: "time", "aria-label": "At what time, if it has one", title: "At what time, if it has one" }), go = h("button", { class: "btn main", type: "submit" }, "Add");
  return h("form", { class: "adder habitadd", onsubmit: async e => {
    e.preventDefault();
    const name = input.value.trim().replace(/\s+/g, " "); if (!name || copyOnly()) return;
    if (D.day.habits.some(x => x.title.toLowerCase() === name.toLowerCase())) { say(`You already have the habit “${name}”.`); return; }
    go.disabled = true; busy++;
    const r = await send("add", { text: `habit: ${name} ${often.value}${at.value && !at.hidden ? " at " + at.value : ""}` });
    if (!r.ok) { busy--; go.disabled = false; say("Not added: " + r.why + "."); return; }
    opened.delete(key); refresh();
    if (r.waiting) { busy--; say("Kept on this phone. It goes to your computer when it can be reached."); return; }
    say(`Adding “${name}”. It shows up here in a moment.`, 9000);
    const f = await send("filed/" + r.id); busy--;
    const told = f.told || [{ say: "Saved" }]; midway() ? tell(told) : again({ told });
  } }, input, often, at, go);
}
/* a pane for one shelf or one life area; it slides in only when it has just been opened */
let coming = false;
function grown(title, home, body, about, sc) {
  return h("section", { class: "grown glass" + (coming ? " come" : ""), "aria-label": title, style: sc && accent(sc) },
    h("header", null, h("h2", null, about ? h("a", { href: "#note/" + about, title: "Open the note about this area" }, title) : title),
      h("button", { class: "round", type: "button", "data-key": "close", "aria-label": "Close", title: "Close (Esc)", onclick: () => leaveTo(home) }, icon("close"))),
    h("div", { class: "grownbody", "data-scroll": home + title }, body));
}
/* what a habit offers: a star to focus on it, its name, how it goes, and the round button for today */
const WORD = { done: "done", skipped: "skipped", missed: "missed", pending: "not ticked yet", none: "not due", ahead: "still to come" };
let pressed = null;                                       // the habit that was ticked just now: only that one moves
const star = x => h("button", { class: "star" + (x.star ? " on" : ""), type: "button", "data-key": "f:" + x.id, "aria-pressed": String(!!x.star), "aria-label": (x.star ? "Stop focusing on " : "Focus on ") + x.title,
  title: x.star ? "Stop focusing on this" : "Focus on this: shows its streak and five weeks", onclick: () => click({ do: "focus", node: x.id, state: x.star ? "off" : "on" }) }, icon("star"));
const doneButton = x => { const on = x.state === "done"; return h("button", { class: "mark" + (on ? " on" : "") + (on && pressed === x.id ? " fresh" : ""), type: "button", "data-key": "h:" + x.id, "aria-pressed": String(on),
  "aria-label": on ? `Undo ${x.title} for today` : `Mark ${x.title} done today`, title: on ? "Done today. Click to undo" : "Mark done today",
  onclick: () => { pressed = x.id; click({ do: "habit", node: x.id, state: on ? "open" : "done" }); pressed = null; } }, icon(on ? "tick" : "plus")); };
const nameOf = x => h("a", { href: "#note/" + x.id }, x.title, x.at && h("span", { class: "meta" }, " at " + x.at));
function habit(x) {
  return h("div", { class: "habit" }, star(x), h("div", null, nameOf(x), h("small", null, x.sum + (x.state === "done" ? ", done today" : ""))),
    h("a", { href: "#habits/" + x.id, class: "dots", title: "See this habit in detail", "aria-label": "Last 7 days: " + x.dots.slice(-7).map(s => WORD[s]).join(", ") }, x.dots.slice(-7).map((s, i) => h("i", { class: "dot " + s + (i === 6 && pressed === x.id ? " fresh" : ""), title: WORD[s] }))),
    doneButton(x), x.tip && h("small", { class: "tip" }, x.tip));
}
/* a row that just ended is not shown as a zero: the best one stays, with a way back in */
function headline(x) {
  const r = x.run[x.state === "done" ? 1 : 0], many = n => r.unit + (n === 1 ? "" : "s");
  return r.now ? [r.now, many(r.now) + " in a row", "Best: " + r.best] : r.best ? [r.best, many(r.best) + " at best", "Start again today"] : ["New", "your first " + r.unit, "Starts today"];
}
/* a habit in focus: its streak, and five weeks from Monday to Sunday */
function tracker(x) {
  const [n, what, more] = headline(x), month = h("div", { class: "month", role: "img", "aria-label": `Last five weeks: ${x.month.filter(s => s === "done").length} days done` });
  for (const d of "MTWTFSS") month.append(h("small", null, d));
  x.month.forEach((s, i) => month.append(h("i", { class: "cell " + s + (i === x.at28 && pressed === x.id ? " fresh" : ""), title: WORD[s] })));
  return h("section", { class: "tracker" }, h("header", null, star(x), nameOf(x), doneButton(x)),
    h("a", { class: "body", href: "#habits/" + x.id, title: "See this habit in detail" }, h("div", { class: "run" }, h("b", { class: "num" }, n), h("span", null, what), h("small", null, more), h("small", null, x.sum)), month),
    x.tip && h("small", { class: "tip" }, x.tip));
}
const when = at => ago(at) + (/^(today|yesterday)$/.test(ago(at)) ? " at " + at.slice(11, 16) : "");
/* what runs by itself (live.py), and whether it did */
function liveLine() {
  const l = D.live;
  return l && l.on ? h("p", { class: l.problem ? "note" : "keep" }, `Your brain looks after itself every evening${l.at ? " at " + l.at : ""}.`, l.last && ` Last time: ${when(l.last)}.`,
    l.problem && " Part of it didn't finish, so it tries again every half hour.") : null;
}
/* when the last locked copy was made; on top of the page when it is too long ago */
let copying = false;
function backupLine(cls) {
  const b = D.backup;
  if (b.off) return h("p", { class: cls }, `Your brain exists only on ${PC}. For locked copies somewhere safe, see “Backups” in its README.`);
  const say = !b.at ? `Your brain has no backup yet: it exists only on ${PC}.` : `Last backup: ${when(b.at)}.`;
  return h("p", { class: cls }, say, b.problem && " " + b.problem, " ",
    PHONE && Phone.copy ? null : b.ready ? LIVE && h("button", { class: "btn", type: "button", "data-key": "backup", disabled: copying, onclick: backUp }, copying ? "Backing up" : "Back up now")
      : PHONE ? "Choose a password for it on your computer first." : ["Choose a password for it first: run ", h("code", null, `${D.cmd} backup --set-password`)]);
}
async function backUp() {
  copying = true; busy++; refresh();
  const r = await send("backup", {});
  copying = false; busy--;
  if (r.ok) D.backup = r.backup; else D.backup.problem = r.why;
  refresh(); say(r.ok ? r.made ? "Backed up, and checked that the copy opens." : "Nothing changed since the last backup." : "Not backed up. " + r.why);
}
/* a habit as it stands today, with your clicks counted */
function now(x) {
  const seen = marks.get(x.id), dots = [];
  for (let i = 14; i >= 0; i--) { const d = dayBefore(i), s = seen.get(d); dots.push(i && s === "pending" ? "missed" : s || (i ? "none" : "pending")); }
  const week = (new Date().getDay() + 6) % 7, done = list => list.filter(s => s === "done").length;
  const past = dots.slice(0, 14).filter(s => s === "done" || s === "missed" || s === "skipped");
  const month = [];                                        // Monday four weeks ago to this Sunday
  for (let i = 28 + week; i >= week - 6; i--) { const s = i < 0 ? "ahead" : seen.get(dayBefore(i)); month.push(i > 0 && s === "pending" ? "missed" : s || (i ? "none" : "pending")); }
  return { ...x, dots: dots.slice(1), month, at28: 28 + week, state: dots[14], sum: x.week ? `${done(dots.slice(14 - week))} of ${x.week} this week` : past.length ? `${done(past)} of last ${past.length}` : dots[14] === "done" ? "First day" : "No record yet" };
}
function shelfList(list) {
  const box = h("div"), ul = h("ul"), rows = [];
  for (const n of list.sort((a, b) => (b.total || 0) - (a.total || 0) || byTitle(a, b))) {
    const open = openItems(n), own = n.type === "worklist", key = "add:" + n.id;
    const li = h("li", null, own ? h("div", { class: "rowline" }, row(n), plus(key, "Add to " + n.title)) : row(n), own && adder(key, "Add to this list", text => click({ do: "add", node: n.id, text })));
    if (!n.sens) {
      const shown = open.length ? open.slice(0, 6) : [preview(n, 190)].filter(Boolean);
      if (shown.length) li.append(h("ul", { class: "peeklist" + (open.length ? "" : " plain") }, shown.map(t => h("li", null, own && open.length ? [tickbox(n.id, t, false), h("span", null, plain(t), isPrivate(t) && lineLock(n.id, t))] : plain(t)))));
      if (open.length > 6) li.append(h("a", { class: "more", href: "#note/" + n.id }, plural(open.length - 6, "more line")));
    }
    rows.push(li); ul.append(li);
  }
  box.append(ul);
  if (!list.length) box.append(h("p", { class: "empty" }, "Empty for now."));
  fold(box, rows);
  return box;
}

/* ---------------------------------------------------------------- Sync: what waits for your OK, and the backup */
function waitingView() {
  const { props, calls, later } = D.waiting, two = PHONE ? Phone.clashes() : [];
  const off = later.length && h("section", { class: "prop off" }, h("h2", null, "Put off"), later.map(p => h("p", { class: "say" }, p.why || "Suggested change", h("small", null, " Back on " + longDay(asDate(p.until)) + "."),
    h("button", { class: "btn", type: "button", "data-key": "now" + p.id, onclick: e => settle(e.currentTarget, p.id, "now") }, "Decide now"))));
  if (!props.length && !calls.length && !off && !two.length)
    return h("div", { class: "allclear" }, scene("lake"), h("h1", null, "Everything is in sync"),
      h("p", null, "Suggested changes to your notes show up here first. Nothing changes until you approve it."), backupLine(D.backup.late ? "note" : "keep"), liveLine(), PHONE ? Phone.about() : phones());
  const view = h("div", { class: "waiting" }, h("h1", null, "Sync"),
    h("p", null, "Suggested changes. Your notes stay as they are until you approve one, and your original words are always kept."), backupLine(D.backup.late ? "note" : "keep"), liveLine());
  view.append(...two);
  for (const p of props) {
    const box = h("section", { class: "prop" }, h("h2", null, p.why || "Suggested change"), decide(p));
    if (p.hid) box.append(h("p", { class: "say" }, h("button", { class: "btn", type: "button", onclick: async () => { if (await Pin.reveal(p)) refresh(); } }, icon("lock"), "Show what it changes")));
    for (const op of p.ops) box.append(op.do === "replace_body" ? tidy(op) : h("p", { class: "say" }, op.say));
    view.append(box);
  }
  if (!props.length && !calls.length && !two.length) view.append(h("p", null, "Nothing needs you right now."));
  if (calls.length) view.append(h("section", { class: "prop" }, h("h2", null, "Worth a look"),
    calls.map(c => h("p", { class: "say" }, c.id && node.has(c.id) ? h("a", { href: "#note/" + c.id }, h("b", null, c.title)) : h("b", null, c.title), ": " + c.say)),
    D.waiting.more && h("p", { class: "say" }, `And ${D.waiting.more} more, listed in derived/review.md.`)));
  if (off) view.append(off);
  view.append(...[PHONE ? Phone.about() : phones()].filter(Boolean));
  return view;
}
/* the phones that may come in, the code that connects one, and the PIN (phone.py). Only on this computer */
let known = null, invite = null, asking = false, pinning = false;
async function askPhones(what) {
  const r = await send("phone", what || { do: "status" });
  if (!r.ok) { say(r.why + "."); return null; }
  if (r.devices) known = r;
  return r;
}
function phones() {
  if (!LIVE) return null;
  if (!known) { if (!asking) { asking = true; askPhones().then(r => { if (r && view === "sync") refresh(); asking = false; }); } return null; }
  const act = (label, f, main) => h("button", { class: "btn" + (main ? " main" : ""), type: "button", onclick: f }, label);
  const box = h("section", { class: "prop off phones" }, h("h2", null, icon("phone"), "Phone"));
  if (invite) {
    const n = invite.qr.length + 8, svg = document.createElementNS(SVG, "svg"), path = document.createElementNS(SVG, "path");
    svg.setAttribute("viewBox", `-4 -4 ${n} ${n}`); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", "A code to scan with your phone's camera"); svg.setAttribute("class", "qr"); svg.setAttribute("shape-rendering", "crispEdges");
    path.setAttribute("d", invite.qr.flatMap((row, y) => [...row].map((v, x) => v === "1" ? `M${x} ${y}h1v1h-1z` : "")).join("")); svg.append(path);
    box.append(h("div", { class: "invite" }, svg, h("div", null, h("p", null, "Switch on Tailscale on your phone, then scan this with its camera and open the link in Chrome."),
      h("p", { class: "code", "aria-label": "The code: " + [...invite.code].join(" ") }, invite.code.slice(0, 3), " ", invite.code.slice(3)),
      h("p", { class: "empty" }, `Works once, for ${invite.minutes} minutes. Or type this address into Chrome and then the code: `, h("b", null, invite.address)), act("Close", () => { invite = null; refresh(); }))));
  } else {
    if (!known.devices.length) box.append(h("p", { class: "say" }, "See your brain on your phone and add to it from anywhere, over your own private link. Your notes, today's tasks and your habits also work there while this computer is off. Private notes and day pages are locked in that copy, and your PIN opens them."));
    for (const d of known.devices) box.append(h("p", { class: "say" }, d.name, h("small", null, ` Last here ${when(d.seen)}.`),
      h("button", { class: "btn", type: "button", onclick: async () => { if (confirm(`Disconnect ${d.name}? It can no longer open your brain.`) && await askPhones({ do: "drop", id: d.id })) refresh(); } }, "Disconnect")));
    box.append(h("div", { class: "decide" }, act(known.devices.length ? "Connect another phone" : "Connect a phone", async e => {
      const b = e.currentTarget; b.disabled = true; b.textContent = "Asking Tailscale…";
      const r = await askPhones({ do: "connect" }); invite = r; refresh(); if (r) watch(known.devices.map(d => d.id + d.since).join());
    }, !known.devices.length), !pinning && act(known.pin ? "Change the PIN" : "Choose a PIN", () => { pinning = true; refresh(); const i = $(".pinform input"); if (i) i.focus(); })));
  }
  if (pinning) {
    const field = label => h("input", { type: "password", inputmode: "numeric", autocomplete: "off", maxlength: 12, placeholder: label, "aria-label": label }), old = known.pin && field("Your PIN now"), a = field("New PIN, 4 to 12 digits"), b = field("The same again");
    box.append(h("form", { class: "pinform", onsubmit: async e => {
      e.preventDefault();
      if (a.value !== b.value) { say("The two are not the same."); b.select(); return; }
      if (await askPhones({ do: "pin", pin: a.value, ...(old ? { old: old.value } : {}) })) { pinning = false; refresh(); say("PIN saved. Every private note asks for it, here and on your phone."); }
    } }, old, a, b, h("button", { class: "btn main", type: "submit" }, "Save"), h("button", { class: "btn", type: "button", onclick: () => { pinning = false; refresh(); } }, "Cancel")), h("p", { class: "empty" }, "It also locks your private notes on your phone. A longer one is harder to guess."), known.pin && h("p", { class: "empty" }, "Forgot it? In a terminal: ", h("code", null, `${D.cmd} phone --new-pin`)));
  }
  return box;
}
/* until the phone has used the code, or it has run out */
async function watch(before) {
  const mine = invite; let missed = 0;
  while (invite === mine && mine) {
    await new Promise(f => setTimeout(f, 2000));
    if (invite !== mine) return;
    const r = await send("phone", { do: "status" });
    if (!r.ok) { if (++missed > 5) { say(r.why + "."); return; } continue; }      // a busy computer misses one now and then
    known = r; missed = 0;
    const news = r.devices.map(d => d.id + d.since).join() !== before;
    if (news || !r.waiting) { invite = null; if (news && !known.pin) pinning = true; if (view === "sync") refresh(); say(news ? "Your phone is connected." : "That code has run out. Ask for a new one."); }
  }
}
/* your decision about one suggestion; every one of them can be taken back */
function decide(p) {
  const act = (label, what, title, main) => h("button", { class: "btn" + (main ? " main" : ""), type: "button", "data-key": what + p.id, title, onclick: e => settle(e.currentTarget, p.id, what) }, label);
  return h("div", { class: "decide" }, act("Approve", "approve", "Make this change", true), act("Not now", "later", "Ask me again in a week"), act("No thanks", "reject", "Turn it down. Nothing changes"));
}
async function settle(btn, id, what) {
  if (copyOnly()) return;
  const card = btn.closest(".prop"), all = card.querySelectorAll("button");
  all.forEach(b => b.disabled = true); busy++;
  const r = await send("decide", { id, do: what });
  busy--;
  if (!r.ok) { all.forEach(b => b.disabled = false); say("Nothing changed: " + r.why + "."); return; }
  if (!Look.calm && what !== "now") { card.classList.add("gone"); await new Promise(f => setTimeout(f, 220)); }
  again({ told: [{ say: r.did + ".", undo: r.undo }] });
}
function tidy(op) {
  const n = node.get(op.node) || { title: op.node }, d = h("details", null, h("summary", null, n.title, n.sens && icon("lock", "Private"), op.title && h("small", null, "New title: " + op.title)));
  d.addEventListener("toggle", () => {
    if (!d.open || d.children.length > 1) return;
    const fill = () => {
      const a = diff(op.before, op.after), b = prose(op.after, n);
      return h("div", { class: "sides" }, h("div", null, h("h3", null, "Now (changes marked)"), h("div", { tabindex: 0 }, a)), h("div", null, h("h3", null, "After the tidy"), b));
    };
    d.append(n.sens ? veil(op.after.slice(0, 900), fill) : fill());
  });
  return d;
}
/* the note as it is, with the words that will change marked */
function diff(before, after) {
  const cut = s => s.match(/\s+|[\p{L}\p{M}\p{N}]+|[^\s]/gu) || [];
  const word = s => cut(s).filter(t => t.trim());
  const a = word(before), b = word(after), W = b.length + 1;
  if (a.length * b.length > 2.4e7) return [before];
  const T = new Uint16Array((a.length + 1) * W);
  for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--)
    T[i * W + j] = a[i] === b[j] ? T[(i + 1) * W + j + 1] + 1 : Math.max(T[(i + 1) * W + j], T[i * W + j + 1]);
  const same = new Uint8Array(a.length);
  for (let i = 0, j = 0; i < a.length && j < b.length;) {
    if (a[i] === b[j]) { same[i++] = 1; j++; } else if (T[(i + 1) * W + j] >= T[i * W + j + 1]) i++; else j++;
  }
  const out = []; let k = 0, buf = "", on = false;
  const flush = () => { if (buf) out.push(on ? h("del", null, buf) : buf); buf = ""; };
  for (const t of cut(before)) {
    const mark = t.trim() ? !same[k++] : on && !t.includes("\n");
    if (mark !== on) { flush(); on = mark; }
    buf += t;
  }
  flush(); return out;
}
const PLACEHOLDER = "What is written here stays on your computer\nuntil you give your PIN for this note\nand it is covered when you close it\nso nobody else can read along";
/* private text: blurred until asked for, and the real words are not on the page before that */
function veil(text, reveal) {
  const box = h("div", { class: "veil" });
  box.append(h("div", { class: "prose", "aria-hidden": "true" }, scramble(text).split("\n").filter(Boolean).slice(0, 14).map(l => h("p", null, l))),
    h("div", { class: "ask" }, h("p", null, "This note is private."), h("button", { class: "btn main", type: "button", onclick: async () => {
      const shown = await reveal(box); if (!shown) return;
      box.replaceWith(shown); shown.tabIndex = -1; shown.focus({ preventScroll: true });
    } }, "Show it")));
  return box;
}

/* ---------------------------------------------------------------- Mind map: the living web (web.js), and a pane for one life area */
const inArea = id => items.filter(n => id === "loose" ? !area.has(n.area) : n.area === id);
function mapView() {
  const a = area.get(spot) || (spot === "loose" && { id: "loose", title: "Not placed yet" }), list = a ? inArea(a.id) : [];
  return h("div", { class: "mapview" }, h("h1", { class: "hide" }, "Mind map"),
    a && grown(a.title, "#map", [byKind(list).map(([name, group]) => [h("h3", null, name), h("ul", null, group.map(n => h("li", null, row(n))))]), !list.length && h("p", { class: "empty" }, "Nothing here yet.")], area.has(a.id) && a.id, a.scene || "box"));
}
function threads() {                                      // links between two notes you can see, each once
  const seen = new Set(items.map(n => n.id)), out = new Map();
  for (const n of items) for (const id of [...(n.out || []).map(([i]) => i), ...Object.values(n.names || {})])
    if (id !== n.id && seen.has(id)) out.set([n.id, id].sort().join(" "), [n.id, id]);
  return [...out.values()];
}

/* ---------------------------------------------------------------- what lives behind the page */
let island = null, web = null;                            // null: not built yet
function stage() {
  const pane = $(".grown:not(.go)", main), side = $(".side", main), wide = innerWidth > 860, W = innerWidth, H = innerHeight;
  const right = pane && wide ? W - pane.getBoundingClientRect().left : 0, low = pane && !wide ? H - pane.getBoundingClientRect().top : 0;
  if (view === "daily") {
    if (island === null) island = Island.open($("#island"), { quiet: !!spot });
    Island.set({ shelves: D.shelves.map(([key, title, sc]) => ({ key, title, scene: sc, href: "#daily/" + key })), spot,
      habits: D.day.habits.map(now).map(x => { const r = x.run[x.state === "done" ? 1 : 0], past = x.month.filter(s => /done|missed|skipped/.test(s)); return { id: x.id, title: x.title, done: x.state === "done", star: !!x.star, ...r, share: past.length ? past.filter(s => s === "done").length / past.length : 0 }; }),
      room: { left: wide && !pane ? side.getBoundingClientRect().right : 0, right, top: $(".top").offsetHeight, bottom: wide ? 0 : low || H * (PHONE ? .56 : .5) } });
  }
  if (view === "map") {
    if (web === null) { Web.open($("#web")); web = true; }
    Web.set({ areas: D.areas, notes: items.map(n => ({ id: n.id, title: n.title, area: n.area, sens: !!n.sens, fin: !!n.fin, daily: n.board === "daily" })), links: threads(), spot,
      room: { left: 0, right, top: $(".top").offsetHeight, bottom: low || (PHONE ? $(".dock").offsetHeight + 10 : 44) } });
  }
  if (island !== null) Island.show(view === "daily");
  if (web) Web.show(view === "map");
}
addEventListener("resize", () => stage());
$("#sky").append(...Array.from({ length: 70 }, () => h("i", { class: "star", style: { left: (Math.random() * 100).toFixed(1) + "%", top: (Math.random() * 62).toFixed(1) + "%", "--s": (1 + Math.random() * 1.8).toFixed(1) + "px", "--d": (Math.random() * 5).toFixed(1) + "s" } })),
  h("i", { class: "sun" }), ...[["9%", 1.5, 150, 30], ["20%", 1, 200, 120], ["4%", 1.8, 175, 95]].map(([y, k, t, d]) => h("i", { class: "cloud", style: { "--y": y, "--k": k, "--t": t + "s", "--d": -d + "s" } })));
const scrolled = () => document.documentElement.classList.toggle("scrolled", scrollY > 8);
addEventListener("scroll", scrolled, { passive: true });

/* the small menu for light and movement */
(() => {
  const btn = $(".lookbtn"), box = $(".lookbox");
  const pick = (label, key, opts) => h("div", { class: "lookrow" }, h("span", null, label), h("div", { class: "seg", role: "group", "aria-label": label }, opts.map(([v, t]) =>
    h("button", { type: "button", "data-key": key + v, "aria-pressed": String(Look[key] === v), onclick: () => { Look.set(key, v); draw(); $(`[data-key="${key + v}"]`, box).focus(); } }, t))));
  const draw = () => box.replaceChildren(pick("Sky", "sky", [["clock", "By the clock"], ["day", "Day"], ["night", "Night"]]), pick("Movement", "calm", [[false, "Alive"], [true, "Calm"]]));
  const open = yes => { box.hidden = !yes; btn.setAttribute("aria-expanded", String(yes)); if (yes) draw(); };
  btn.addEventListener("click", () => open(box.hidden));
  box.addEventListener("keydown", e => { if (e.key === "Escape") { e.stopPropagation(); open(false); btn.focus(); } });
  document.addEventListener("pointerdown", e => { if (!e.target.closest(".looks")) open(false); });
})();

/* ---------------------------------------------------------------- reader */
let back = null, shownOnce = null;
function openNote(id, instant, again) {
  const n = node.get(id);
  if (!n) { location.hash = here(); return; }
  if (!again) Pin.closeNotes();
  editing = null;
  const a = area.get(n.area), sc = n.type === "area" ? (area.get(n.id) || {}).scene || "field" : n.type === "day" ? "today" : sceneOf(n);
  const cap = n.kind[0].toUpperCase() + n.kind.slice(1);
  const meta = n.type === "area" ? "Life area" : `${cap}${a ? " in " + a.title : ""}, ${String(n.status).replace(/_/g, " ")}. Updated ${ago(n.updated)}.${PHONE && Phone.waitsFor(id) ? " Your change waits for your computer." : ""}`;
  const real = () => {
    const p = prose(n.body || "", n);
    if (!p.childNodes.length && !Pics.of(n).length) p.append(h("p", { class: "empty" }, "This note has no text yet."));
    return p;
  };
  const list = (title, pairs) => pairs && pairs.length && [h("h2", null, title), h("ul", null, pairs.filter(([i]) => node.has(i)).map(([i, r]) =>
    h("li", null, h("a", { class: "row", href: "#note/" + i }, node.get(i).title, h("small", null, r.replace(/_/g, " "))))))];
  const links = [list("Links to", n.out), list("What links here", n.back)].filter(Boolean);
  const inside = n.type === "area" && items.filter(x => x.area === n.id);
  const sheet = h("div", { class: "sheet", tabindex: -1 }, h("h1", null, n.title),
    h("p", { class: "meta" }, meta, n.tags && h("br"), n.tags && "Tags: " + n.tags.join(", ")),
    !n.raw && !n.arch && h("div", { class: "acts" }, h("button", { class: "btn main", type: "button", onclick: () => editNote(id) }, "Edit")),
    n.sens && !(again && shownOnce === id) ? veil(n.body || PLACEHOLDER, async box => {
      if (n.cov && !await Pin.reveal(n)) return null;
      if (!reader.classList.contains("open") || reader.dataset.id !== id) { Pin.close(id); return null; }
      shownOnce = id;
      if (box.isConnected && node.get(id) === n) { Pics.top(n, sc); return real(); }
      openNote(id, true, true); return null;              // new data came in while you typed the PIN, and this note was drawn again
    }) : real(),
    n.hid > 0 && h("button", { class: "btn", type: "button", onclick: async () => { if (await Pin.reveal(n)) { shownOnce = id; openNote(id, true, true); } } }, icon("lock"), `Show ${plural(n.hid, "private line")}`),
    n.type === "worklist" && h("div", { class: "listadd" }, opened.has("read:" + id) ? adder("read:" + id, "Add to this list", text => click({ do: "add", node: id, text }))
      : h("button", { class: "btn", type: "button", onclick: () => { opened.add("read:" + id); refresh(); const i = $(`input[data-key="${CSS.escape("read:" + id)}"]`); if (i) i.focus(); } }, icon("plus"), "Add to this list")),
    inside && inside.length && h("section", { class: "links" }, byKind(inside).flatMap(([k, g]) => [h("h2", null, k), h("ul", null, g.map(x => h("li", null, row(x, false))))])),
    links.length && !inside && h("section", { class: "links" }, links),
    n.src && h("p", { class: "from" }, "Source: " + n.src));
  reader.replaceChildren(h("button", { class: "btn x", type: "button", "aria-label": "Close", onclick: closeNote }, icon("close")), Pics.top(n, sc, true), sheet);
  reader.style.setProperty("--a", `var(--a-${a ? a.scene : "field"})`);
  if (!reader.classList.contains("open")) back = document.activeElement;
  reader.classList.toggle("instant", !!instant);
  reader.inert = false; reader.dataset.id = id; reader.classList.add("open");
  if (again) return;
  shownOnce = null; reader.scrollTop = 0; document.title = n.title + " | Second brain";
  sheet.focus({ preventScroll: true });
}
const closeNote = () => { if (mayLeave()) { editing = null; PHONE && trail.length > 1 && !trail.at(-2).startsWith("#note/") ? history.back() : location.hash = here(); } };
function shut(instant) {
  if (!reader.classList.contains("open")) return;
  reader.classList.toggle("instant", !!instant); reader.classList.remove("open"); reader.inert = true;
  Pin.closeNotes();
  if (view === "map" && web) Web.fit();                 // the map as you found it, whatever you moved
  if (back && back.isConnected) back.focus({ preventScroll: true });
  back = null;
}

/* ---------------------------------------------------------------- editing a note
   You type into the note as it looks. `toText` turns it back into the plain text the
   file holds. Before a note opens this way, the page checks that the trip there and
   back gives the same note; one that does not is edited as plain text instead. */
const BLOCK = /^(P|DIV|H[1-6]|UL|OL|LI|TABLE|BLOCKQUOTE|HR|PRE)$/;
const MARKS = { STRONG: "**", B: "**", EM: "*", I: "*", S: "~~", DEL: "~~", STRIKE: "~~", MARK: "==", CODE: "`" };
function words(el) {                                      // the inline part of one block, with its marks
  let s = "";
  for (const c of el.childNodes) {
    if (c.nodeType === 3) { s += c.data.replace(/[\u00a0\n]/g, " "); continue; }
    if (c.nodeType !== 1) continue;
    if (c.tagName === "BR") { s += "\n"; continue; }
    const inner = c.tagName === "CODE" ? c.textContent : words(c), mark = MARKS[c.tagName];
    if (mark) s += inner.split("\n").map(l => l.replace(/^(\s*)(.*?)(\s*)$/, (_, a, b, z) => b ? a + mark + b + mark + z : a + z)).join("\n");
    else if (c.tagName === "A" && c.dataset.md && c.dataset.text === c.textContent) s += c.dataset.md;
    else if (c.tagName === "A" && c.dataset.md) s += c.dataset.md.replace(/^(!?\[\[[^\]|]+)(\|[^\]]*)?\]\]$/, (_, to) => `${to}|${inner}]]`);
    else if (c.tagName === "A" && /^(https?|mailto):/.test(c.getAttribute("href") || "")) s += inner === c.getAttribute("href") ? inner : `[${inner}](${c.getAttribute("href")})`;
    else s += inner;
  }
  return s;
}
const trimmed = s => s.split("\n").map(l => l.trim()).join("\n").replace(/^\n+|\n+$/g, "");
function toText(root) {
  const out = []; let run = null;
  const flush = () => { if (run) { const s = trimmed(words(run)); if (s) out.push(s); run = null; } };
  for (const c of [...root.childNodes]) {
    if (c.nodeType === 1 && BLOCK.test(c.tagName)) { flush(); const s = block(c); if (s) out.push(s); }
    else { run = run || document.createElement("p"); run.append(c.cloneNode(true)); }
  }
  flush();
  return out.join("\n\n");
}
function block(c) {
  const g = c.tagName;
  if (/^H[1-6]$/.test(g)) { const s = trimmed(words(c)).replace(/\n+/g, " "); return s && (g <= "H3" ? "## " : "### ") + s; }
  if (g === "UL" || g === "OL") return listText(c, 0).join("\n");
  if (g === "HR") return "---";
  if (g === "PRE") return "```\n" + c.textContent + "\n```";
  if (g === "BLOCKQUOTE") return toText(c).split("\n").map(l => l ? "> " + l : ">").join("\n");
  if (g === "TABLE") {
    const rows = [...c.querySelectorAll("tr")].map(r => "| " + [...r.children].map(x => trimmed(words(x)).replace(/\n+/g, " ").replace(/\|/g, "/")).join(" | ") + " |");
    if (c.querySelector("th") && rows.length) rows.splice(1, 0, "|" + " --- |".repeat(c.querySelector("tr").children.length));
    return rows.join("\n");
  }
  return [...c.children].some(x => BLOCK.test(x.tagName)) ? toText(c) : trimmed(words(c));
}
function listText(ul, depth) {
  const out = [], padding = "    ".repeat(depth); let k = parseInt(ul.getAttribute("start"), 10) || 1;
  for (const li of ul.children) {
    if (/^(UL|OL)$/.test(li.tagName)) { out.push(...listText(li, depth + 1)); continue; }       // some browsers nest lists this way
    const own = li.cloneNode(true); own.querySelectorAll("ul,ol").forEach(x => x.remove());
    const [first, ...rest] = ([...own.children].some(x => BLOCK.test(x.tagName)) ? toText(own).replace(/\n\n/g, "\n") : trimmed(words(own))).split("\n").filter((l, i) => l || !i);
    const inside = [...li.querySelectorAll("ul,ol")].filter(x => x.parentElement.closest("li") === li);
    if (!first && !rest.length && !inside.length) continue;
    const done = li.classList.contains("done"), kept = li.dataset.box && li.dataset.box !== " " ? li.dataset.box : "x";
    const box = li.classList.contains("task") ? `[${done ? kept : " "}] ` : "";
    out.push(padding + (ul.tagName === "OL" ? k++ + ". " : "- ") + box + first + (box && done ? li.dataset.stamp || "" : ""), ...rest.map(l => padding + "  " + l));
    for (const x of inside) out.push(...listText(x, depth + 1));
  }
  return out;
}
const sameNote = (a, b, n) => prose(a, n, true).outerHTML === prose(b, n, true).outerHTML;

let editing = null;
const mayLeave = () => !editing || !editing.dirty() || confirm("Leave without saving your changes?");
addEventListener("beforeunload", e => { if (!leaving && editing && editing.dirty()) e.preventDefault(); });
const option = (value, text, now) => h("option", { value, selected: value === now }, text);
const nice = s => (s[0].toUpperCase() + s.slice(1)).replace(/_/g, " ");

async function editNote(id) {
  if (copyOnly()) return;
  const r = await send("note/" + id);
  if (!r.ok) { say(r.why); return; }
  const f = r.note, n = node.get(id), rich = sameNote(f.body, toText(prose(f.body, n, true)), n);
  const title = h("textarea", { class: "edit-title", rows: 1, "aria-label": "Title", maxlength: 300 }); title.value = f.title;
  title.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); area.focus(); } });
  const area = rich ? prose(f.body, n, true) : h("textarea", { class: "edit-plain", spellcheck: "true" });
  if (rich) {
    area.contentEditable = "true"; area.classList.add("edit-text"); area.setAttribute("role", "textbox"); area.setAttribute("aria-multiline", "true");
    if (!area.childNodes.length) area.append(h("p", null, h("br")));
  } else area.value = f.body;
  area.setAttribute("aria-label", "Text");
  const read = () => rich ? toText(area) : area.value, start = read();
  const pick = (label, el) => h("label", null, h("span", null, label), el);
  const where = h("select", null, !f.area && option("", "Not placed yet", ""), D.areas.map(a => option(a.id, a.title, f.area)));
  const board = h("select", null, option("brain", "Brain", f.board), option("daily", "Daily life", f.board));
  const status = f.statuses.length ? h("select", null, f.statuses.map(s => option(s, nice(s), f.status))) : null;
  const often = f.often ? h("select", null, f.often === "own" && option("own", "As it is set now", "own"), option("day", "Every day", f.often),
    [1, 2, 3, 4, 5, 6].map(k => option(String(k), k === 1 ? "Once a week" : k + " times a week", f.often))) : null;
  const tags = h("input", { type: "text", autocomplete: "off" }); tags.value = f.tags.join(", ");
  const secret = h("input", { type: "checkbox" }); secret.checked = f.private;
  const fields = () => ({ ...(f.type === "area" || f.type === "day" ? {} : { area: where.value, board: board.value }), ...(status ? { status: status.value } : {}), ...(often ? { often: often.value } : {}), tags: tags.value.split(",").map(s => s.trim()).filter(Boolean), private: secret.checked });
  const first = JSON.stringify(fields()), warn = h("p", { class: "warn", role: "alert" });
  const me = {
    id, dirty: () => title.value.trim() !== f.title || read() !== start || JSON.stringify(fields()) !== first,
    async save(over) {
      if (me.saving) return;
      if (!me.dirty()) { openNote(id, true); return; }
      me.saving = true; warn.replaceChildren();
      const text = read(), r = await send("edit", { node: id, was: f.was, title: title.value, text: text === start ? f.body : text, set: fields(), ...(PHONE && f.type === "day" ? { base: f.body } : {}) });
      me.saving = false;
      if (r.waiting) { editing = null; refresh(); openNote(id, true, shownOnce === id); reader.scrollTop = 0; say("Kept on this phone. It goes to your computer when it can be reached."); return; }
      if (r.ok) { editing = null; again({ told: [{ say: "Saved" }] }); return; }
      warn.append("Not saved: " + r.why + ". ");
      if (/another program/.test(r.why)) warn.append(h("button", { class: "btn", type: "button", onclick: async () => { const x = await send("note/" + id); if (x.ok) { f.was = x.note.was; me.save(); } } }, "Save mine instead"));
      warn.scrollIntoView({ block: "nearest" });
    },
  };
  const tool = (label, f) => h("button", { class: "btn", type: "button", onmousedown: e => e.preventDefault(), onclick: () => { area.focus(); f(); } }, label);
  const here = () => { const s = getSelection(); return s.rangeCount ? [...area.querySelectorAll("li")].filter(li => s.getRangeAt(0).intersectsNode(li) && ![...li.querySelectorAll("li")].some(x => s.getRangeAt(0).intersectsNode(x))) : []; };
  const tools = rich && h("div", { class: "tools-row", role: "toolbar", "aria-label": "Style" },
    tool("Heading", () => { const at = getSelection().anchorNode, e = at && (at.nodeType === 1 ? at : at.parentElement); document.execCommand("formatBlock", false, e && e.closest("h3,h4") ? "p" : "h3"); }),
    tool("Bold", () => document.execCommand("bold")),
    tool("List", () => { const on = here(); if (on.some(li => li.classList.contains("task"))) on.forEach(plainItem); else document.execCommand("insertUnorderedList"); }),
    tool("Checklist", () => { if (!here().length) document.execCommand("insertUnorderedList"); const on = here(), all = on.every(li => li.classList.contains("task")); on.forEach(li => all ? plainItem(li) : li.classList.add("task")); }));
  const plainItem = li => { li.classList.remove("task", "done"); delete li.dataset.box; delete li.dataset.stamp; };
  if (rich) {
    area.addEventListener("mousedown", e => { const li = e.target.closest("li.task"); if (li && e.clientX < li.getBoundingClientRect().left) { e.preventDefault(); li.classList.toggle("done"); delete li.dataset.stamp; delete li.dataset.box; } });
    area.addEventListener("input", e => { if (e.inputType === "insertParagraph") for (const li of here()) if (!li.textContent.trim()) { li.classList.remove("done"); delete li.dataset.stamp; delete li.dataset.box; } });
    area.addEventListener("paste", e => { e.preventDefault(); document.execCommand("insertText", false, e.clipboardData.getData("text/plain")); });
    area.addEventListener("drop", e => e.preventDefault());
    area.addEventListener("click", e => { if (e.target.closest("a")) e.preventDefault(); });
  }
  const sheet = h("div", { class: "sheet editor", tabindex: -1 },
    h("div", { class: "editbar" }, h("button", { class: "btn main", type: "button", onclick: () => me.save() }, "Save"), h("button", { class: "btn", type: "button", onclick: () => { if (mayLeave()) openNote(id, true); } }, "Cancel"), tools),
    warn, title, !rich && h("p", { class: "empty" }, "This note uses some special formatting, so it opens as plain text."), area,
    h("div", { class: "fields" }, f.type !== "area" && f.type !== "day" && [pick("Life area", where), pick("Shown on", board)], status && pick("State", status), often && pick("How often", often),
      h("label", { class: "wide" }, h("span", null, "Tags"), tags), h("label", { class: "check wide" }, secret, h("span", null, "Private: cover its words until I click. Its pictures still show"))));
  if (!reader.classList.contains("open") || reader.dataset.id !== id) return;                  // closed meanwhile
  $(".sheet", reader).replaceWith(sheet); editing = me; reader.scrollTop = 0;
  area.focus({ preventScroll: true });
}

/* ---------------------------------------------------------------- adding anything, or changing what is there */
const WISH = /^\s*(?:please\s+|can you\s+|could you\s+)*(?:(remove|delete|erase|get rid of|cross off|correct|replace|rename)|take|drop|scrap|clear|fix|repair|change|update|edit)\s+\S/i;
const composer = (() => {
  const box = $(".composer"), text = $("textarea", box), go = $(".main", box), asNew = $(".quiet", box), warn = $(".warn", box), hint = $(".empty", box), found = $(".found", box), field = $(".addfield"), tray = $(".tray", box);
  const HINT = hint.textContent;
  let rows = null, pics = [];                             // the places found; null while adding. Pictures to go along
  try { text.value = sessionStorage.getItem("draft") || ""; } catch { /* starts empty */ }
  const keep = () => { try { sessionStorage.setItem("draft", text.value); } catch { /* kept while the page is open */ } };
  let watcher = null;                                     // Android's back gesture closes the box, not the app
  const show = on => {
    if (!on && Pin.has("change")) Pin.close("change");
    if (PHONE && window.CloseWatcher && on !== !box.hidden) { if (on) { watcher = new CloseWatcher(); watcher.onclose = () => { watcher = null; show(false); }; } else if (watcher) { const w = watcher; watcher = null; w.onclose = null; w.destroy(); } }
    box.hidden = !on; field.setAttribute("aria-expanded", String(on)); if (on) { openResults(false); text.focus(); } };
  const wish = () => !pics.length && text.value.trim().length <= 300 && !text.value.trim().includes("\n") ? WISH.exec(text.value) : null;
  function plainly() {                                    // back to just adding
    rows = null; found.hidden = true; found.replaceChildren(); asNew.hidden = true; go.disabled = false; warn.textContent = "";
    const clear = LIVE && wish() && wish()[1];
    go.textContent = clear ? "Find it" : "Add";
    hint.textContent = clear ? "Shows every place it is in. Nothing changes until you choose." : pics.length ? (pics.length > 1 ? "Add some words if you like. Without, they become a card of their own" : "Add some words if you like. Without, it becomes a card of its own") + (view === "brain" && area.has(spot) ? ` in ${area.get(spot).title}.` : ".") : HINT;
  }
  const done = told => { text.value = ""; keep(); plainly(); show(false); midway() ? tell(told) : again({ told }); };
  function laid() {                                       // what goes along, each with a way to leave it out
    tray.hidden = !pics.length;
    tray.replaceChildren(...pics.map((p, i) => h("figure", null, h("img", { src: p.url, alt: `Picture ${i + 1}`, draggable: "false" }), h("button", { type: "button", "aria-label": `Leave picture ${i + 1} out`, onclick: () => { URL.revokeObjectURL(p.url); pics.splice(i, 1); laid(); text.focus(); } }, icon("close")))));
    plainly();
  }
  async function addPics() {
    const words = text.value.trim(), go_ = pics;
    go.disabled = true; warn.textContent = "";
    const ok = await Pics.put(go_, words ? { text: words } : { area: view === "brain" && area.has(spot) ? spot : undefined });
    go.disabled = false;
    if (!ok) return;
    go_.forEach(p => URL.revokeObjectURL(p.url)); pics = pics === go_ ? [] : pics; text.value = ""; keep(); laid(); show(false);
  }
  async function submit() {
    if (pics.length) return addPics();
    if (!text.value.trim()) { warn.textContent = "Type something first."; text.focus(); return; }
    if (copyOnly()) return;
    if (rows) return apply();
    if (!wish()) return add();
    const asked = text.value;
    go.disabled = true; warn.textContent = ""; busy++;
    const slow = setTimeout(() => { found.hidden = false; found.replaceChildren(h("p", { class: "thinking" }, h("i"), h("i"), h("i"), "Looking through your notes")); }, 250);
    const r = await send("change", { text: asked });
    clearTimeout(slow); go.disabled = false; busy--;
    if (text.value !== asked) { plainly(); return; }      // typed on meanwhile
    if (!r.ok) { plainly(); warn.textContent = "That didn't work: " + r.why; return; }
    if (r.add) { plainly(); return add(); }
    choose(r);
  }
  async function add() {
    go.disabled = asNew.disabled = true; warn.textContent = ""; busy++;
    const r = await send("add", { text: text.value });
    go.disabled = asNew.disabled = false; busy--;
    if (!r.ok) { warn.textContent = "Not added: " + r.why; return; }
    text.value = ""; keep(); plainly(); show(false);
    if (r.waiting) { refresh(); say("Kept on this phone. It goes to your computer when it can be reached."); return; }
    busy++;
    say("Saved. Finding its place…");
    const f = await send("filed/" + r.id);
    busy--;
    const told = f.told || [{ say: "Saved" }];
    if (midway()) tell(told); else again({ told });       // in the middle of something: the page loads again later
  }
  /* every place it was found, each with its own tick and its own wording */
  function choose(r) {
    rows = r.rows; asNew.hidden = false; found.hidden = false;
    const many = rows.length, cut = r.do !== "correct";
    const head = !many ? r.do === "twice" ? "Nothing is in there twice." : r.why ? `${r.why[0].toUpperCase() + r.why.slice(1)}.` : r.open ? `The AI on ${PC} found nothing to correct there.` : `“${r.what}” isn't in your notes.`
      : r.by === "local" ? `Suggested by the AI on ${PC}. Tick the ones that are right.`
      : !cut && r.why !== undefined ? `${r.why ? r.why[0].toUpperCase() + r.why.slice(1) + ". " : ""}Correct it here yourself.`
      : many === 1 ? cut ? "Found in one place." : "Found in one place. This is what it becomes."
      : `Found in ${many} places. Tick what should ${cut ? "go" : "change"}.`;
    const all = many > 2 && h("button", { class: "link", type: "button", onclick: () => { const on = rows.some(x => !x.on); rows.forEach(x => x.on = on); found.querySelectorAll("[type=checkbox]").forEach(c => c.checked = on); count(); } }, "All or none");
    found.replaceChildren(h("p", { class: "head" }, h("span", null, head), all));
    if (many) found.append(h("ul", null, rows.map(spot)));
    if (r.more) found.append(h("p", { class: "empty" }, `And ${r.more} more. Name the note to see fewer: “… from grocery list”.`));
    if (r.hid) found.append(h("p", null, h("button", { class: "link", type: "button", onclick: async () => { if (await Pin.ask("change")) submitAgain(); } }, `${plural(r.hid, "more place")} in private notes. Give your PIN to see ${r.hid === 1 ? "it" : "them"}`)));
    if (!many && r.open && node.has(r.open)) found.append(h("p", null, h("a", { class: "link", href: "#note/" + r.open, onclick: () => show(false) }, `Open “${node.get(r.open).title}”`)));
    hint.textContent = many ? "Only what you tick changes. You can undo it, and your first words stay in the brain's history." : "";
    go.hidden = !many; count();
    const first = $("[type=checkbox]", found); if (first && !typedOn) first.focus({ preventScroll: true });
  }
  let typedOn = false;
  const submitAgain = () => { plainly(); submit(); };
  function count() {
    const on = rows.filter(x => x.on), gone = on.filter(x => to(x) === null).length;
    go.disabled = !on.length;
    go.textContent = !on.length ? "Choose first" : on.every(x => x.kind === "note") ? "Move to archive" : on.every(x => x.ways) || gone === on.length ? "Remove " + on.length : "Change " + on.length;
  }
  const to = x => x.kind === "note" ? null : x.ways ? x.ways[x.way].new : x.new;
  const words = s => plain(s).replace(/\s*\|\s*$/, "").replace(/^\s*\|\s*/, "");
  function spot(x, i) {
    const id = "spot" + i, tick = h("input", { type: "checkbox", id, onchange: () => { x.on = tick.checked; count(); } });
    tick.checked = x.on;
    const body = h("div");
    const draw = () => {
      const was = x.text && words(x.text), next = to(x);
      const parts = x.kind === "note" ? [h("p", { class: "empty" }, "The whole note. It moves to the archive, and links to it keep working.")]
        : next === null ? [h("p", null, h("del", null, was)), x.under > 0 && h("p", { class: "empty" }, `and the ${plural(x.under, "line")} below it`)]
        : x.ways ? [h("p", null, diff(was, words(next)))]
        : [h("p", null, next === x.text ? was : diff(was, words(next))), field(x)];
      if (x.ways && x.ways.length > 1) parts.push(h("p", { class: "ways", role: "group", "aria-label": "How much to remove" }, x.ways.map((w, k) =>
        h("button", { type: "button", "aria-pressed": String(k === x.way), onclick: () => { x.way = k; x.on = tick.checked = true; draw(); count(); $(`button:nth-child(${k + 1})`, $(".ways", body)).focus(); } }, w.say))));
      body.replaceChildren(...parts.filter(Boolean));
    };
    if (x.private && x.kind !== "note") body.append(h("button", { class: "link", type: "button", onclick: draw }, "Show the private line")); else draw();
    return h("li", null, tick, h("div", null, h("label", { for: id }, x.title, x.private && icon("lock", "Private"), x.kind === "title" && h("small", null, "its name")), body));
    function field(x) {
      const input = h("input", { type: "text", value: x.new, "aria-label": "What it becomes", spellcheck: "true", autocomplete: "off", oninput: () => {
        x.new = input.value; x.on = tick.checked = input.value.trim() !== x.text.trim(); count(); } });
      return input;
    }
  }
  async function apply() {
    const on = rows.filter(x => x.on);
    if (!on.length) return;
    go.disabled = true; busy++;
    const r = await send("change", { rows: on.map(x => ({ node: x.node, kind: x.kind, line: x.line, old: x.old, new: to(x) })) });
    go.disabled = false; busy--;
    if (!r.ok) { warn.textContent = "Not changed: " + r.why + "."; return; }
    done([{ say: r.did + ".", node: r.node, undo: r.undo }]);
  }
  field.addEventListener("click", () => show(box.hidden));
  go.addEventListener("click", submit);
  asNew.addEventListener("click", add);
  text.addEventListener("input", () => { go.hidden = false; plainly(); keep(); });
  text.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing && !PHONE) { e.preventDefault(); if (!go.disabled) submit(); } });
  found.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.tagName === "INPUT" && !go.disabled) { e.preventDefault(); apply(); } });
  box.addEventListener("keydown", e => {
    if (e.key !== "Escape") return;
    e.stopPropagation();
    if (rows) { go.hidden = false; plainly(); text.focus(); } else { show(false); field.focus(); }
  });
  document.addEventListener("pointerdown", e => { if (!e.target.closest(".adding")) show(false); });
  plainly();
  return { open: () => show(true), shown: () => !box.hidden, draft: () => !box.hidden && (text.value.trim() || pics.length),
    attach: more => { pics = [...pics, ...more.map(p => ({ ...p, url: URL.createObjectURL(p.blob) }))].slice(0, 12); show(true); laid(); }, cover: () => { if (rows && rows.some(x => x.private)) { go.hidden = false; plainly(); } }, wish: s => { text.value = s; keep(); go.hidden = false; plainly(); show(true); submit(); } };
})();
function tell(list) {
  if (list.length > 4) list = [{ say: `${list.length} things added` }, ...list.slice(0, 2)];
  const shut = e => e.currentTarget.closest(".toast").remove();
  say(list.map(x => h("span", { class: "told" }, x.say, x.node && node.has(x.node) && !node.get(x.node).arch && h("a", { href: "#note/" + x.node, onclick: shut }, "Open it"),
    x.node && x.private != null && h("button", { type: "button", onclick: e => { shut(e); unlock(x.node, x.private && bare(x.private)); } }, "Not private"),
    x.own && h("button", { type: "button", onclick: async e => { shut(e); if (await click({ do: "own", node: x.node, ...x.own })) again({ told: [{ say: "It is a note of its own now." }] }); } }, "Make it its own note"),
    x.back && h("button", { type: "button", onclick: e => { shut(e); x.back(); } }, "Undo"),
    x.undo && h("button", { type: "button", onclick: async e => { shut(e); const r = await send("change", { undo: x.undo }); const told = [{ say: r.ok ? r.did + "." : "Not undone: " + r.why + "." }]; r.ok && !midway() ? again({ told }) : tell(told); } }, "Undo"))), list.some(x => x.undo || x.own || x.back) ? 14000 : 0);
}

/* ---------------------------------------------------------------- search */
let opts = [], at = -1, reply = null;                     // what Enter does on each row; the answer being shown
const COMMON = new Set("a an and any are as at be been but by can could did do does for from had has have how i if in is it its me my of on or our should so than that the their them then there these they this to up was we were what when where which who whom whose why will with would you your about tell show give list much many note notes".split(" "));
const ASKS = /^(what|when|where|which|who|whose|why|how|do|does|did|is|are|am|was|were|can|could|should|will|would|have|has|list|show|tell|give|summari[sz]e)\b/i;
const isQuestion = s => /\?\s*$/.test(s) || (ASKS.test(s) && s.trim().split(/\s+/).length > 2);
function find(words, all) {
  return index.map(x => {
    let s = 0;
    for (const w of words) {
      const k = x.t.startsWith(w) ? 12 : x.t.includes(w) ? 8 : x.g.includes(w) ? 4 : x.b.includes(w) ? 2 : 0;
      if (!k && all) return null; s += k;
    }
    return s ? { n: x.n, s: s - (x.n.arch ? 3 : 0) - (hidden.has(x.n.type) ? 1 : 0) } : null;
  }).filter(Boolean).sort((a, b) => b.s - a.s || a.n.title.localeCompare(b.n.title));
}
function search() {
  const text = q.value.trim(); let words = text.toLowerCase().split(/[\s?!.,;:]+/).filter(Boolean);
  if (reply && reply.q !== text) reply = null;
  at = -1; opts = []; results.replaceChildren(); askbtn.hidden = !text || !canAsk;
  if (!words.length) { openResults(false); return; }
  let hits = find(words, true);
  if (!hits.length && words.length > 1) { words = words.filter(w => !COMMON.has(w)); hits = words.length ? find(words, false) : []; }
  const more = hits.length - 14, option = (go, ...kids) => { opts.push(go); return h("a", { class: "hit", role: "option", id: "hit" + (opts.length - 1), "aria-selected": "false", tabindex: -1 }, kids); };
  const wish = WISH.exec(text);
  if (reply) results.append(answerBox(reply));
  else if (LIVE && wish && wish[1]) results.append(asker("Change it in your notes", `“${text}”`, null));
  else if (canAsk && isQuestion(text)) results.append(asker("Ask your brain", `“${text}”`, {}));
  hits.slice(0, 14).forEach(({ n }) => {
    const a = area.get(n.area), where = [n.kind, a && a.title, n.arch && "archived"].filter(Boolean).join(", ");
    const el = option(() => { typed = true; leaveSearch(); location.hash = "note/" + n.id; },
      n.held ? scene(sceneOf(n)) : Pics.face(n, n.type === "day" ? "today" : n.type === "area" ? (area.get(n.id) || {}).scene || "field" : sceneOf(n), true),
      h("b", null, mark(n.title, words), n.sens && icon("lock", "Private")), h("span", null, snippet(n, words) || where));
    el.href = "#note/" + n.id; el.addEventListener("click", leaveSearch);
    results.append(el);
  });
  if (!hits.length && !reply) results.append(h("p", { class: "nohit" }, `Nothing matches “${text}”. Try one word, or part of one.`));
  if (more > 0) results.append(h("p", { class: "nohit" }, `And ${more} more. Add a word to narrow it down.`));
  if (!reply && canAsk && hits.length > 1 && !isQuestion(text)) results.append(asker("Summarise these", `What your notes say about “${text}”`, { sum: true }));
  openResults(true); if (opts.length && !reply) pick(0);
  function asker(title, sub, how) {
    const start = () => { if (how) return ask(how); q.value = ""; search(); composer.wish(text); };
    const el = option(start, h("span", { class: "asks" }, icon("ask")), h("b", null, title), h("span", null, sub));
    el.href = "#"; el.addEventListener("click", e => { e.preventDefault(); start(); });
    return el;
  }
}
/* a question goes to the helper; the answer comes from your notes and is gone when the box is cleared */
async function ask(how = {}) {
  const text = q.value.trim();
  if (!text || copyOnly()) return;
  const mine = reply = { q: text, how, wait: true };
  search(); q.focus({ preventScroll: true });
  const r = await send("ask", { q: text, ...how });
  if (reply === mine) { reply = { ...r, q: text, how, private: how.private === true }; search(); }
}
function answerBox(r) {
  const box = h("section", { class: "answer", "aria-live": "polite", "aria-busy": String(!!r.wait) });
  if (r.wait) { box.append(h("p", { class: "thinking" }, h("i"), h("i"), h("i"), "Reading your notes")); return box; }
  const cite = t => t.split(/(\s*\[\d+\])/).map(p => {
    const m = /\[(\d+)\]/.exec(p), x = m && r.notes[m[1] - 1];
    return x ? h("a", { class: "cite", href: "#note/" + x.id, title: x.title, "aria-label": "From " + x.title, onclick: leaveSearch }, m[1]) : p.replace(/\*\*|`/g, "");
  });
  if (!r.ok) box.append(h("p", null, "No answer this time: " + r.why + "."));
  else if (!r.found) box.append(h("p", null, "Your notes don't say."));
  else {
    let list = null;
    for (const l of r.answer.split("\n").map(l => l.trim()).filter(Boolean)) {
      const b = /^(?:[-*•]|\d+[.)])\s+(.*)$/.exec(l);
      if (b) { if (!list) box.append(list = h("ul")); list.append(h("li", null, cite(b[1]))); }
      else { list = null; box.append(h("p", null, cite(l))); }
    }
    box.append(h("ol", { class: "sources", "aria-label": "From these notes" }, r.notes.map((x, i) => h("li", null, h("a", { href: "#note/" + x.id, onclick: leaveSearch }, h("span", { class: "cite" }, i + 1), x.title, (node.get(x.id) || {}).sens && icon("lock", "Private"))))));
  }
  const foot = [r.by === "claude" ? "Answered by Claude." : r.by === "local" && `Answered by the AI on ${PC}. Nothing was sent out.`, r.ok && r.why && `Not asked: ${r.by === "local" ? "Claude" : "the AI on " + PC}, because ${r.why}.`,
    r.left_out && `${plural(r.left_out, "private note")} also matched.`].filter(Boolean).join(" ");
  if (foot) box.append(h("p", { class: "by" }, foot, r.left_out && h("button", { class: "btn", type: "button", onclick: () => ask({ ...r.how, private: true }) }, "Ask with private notes")));
  return box;
}
function mark(text, words) {
  const rx = new RegExp("(" + words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")", "gi");
  return text.split(rx).map((s, i) => i % 2 ? h("mark", null, s) : s);
}
function snippet(n, words) {
  const body = plain(n.body || ""), low = body.toLowerCase(), w = words.find(w => low.includes(w));
  if (!w) return null;
  if (n.sens) return n.title.toLowerCase().includes(w) ? null : "Found inside this private note";
  const i = low.indexOf(w), from = Math.max(0, i - 34);
  return mark((from ? "…" : "") + body.slice(from, i + w.length + 70).replace(/\s+/g, " ").trim() + "…", words);
}
function pick(i) {
  const all = results.querySelectorAll(".hit");
  if (!all.length) return;
  at = (i + all.length) % all.length;
  all.forEach((e, k) => e.setAttribute("aria-selected", String(k === at)));
  all[at].scrollIntoView({ block: "nearest" }); q.setAttribute("aria-activedescendant", all[at].id);
}
function openResults(on) { results.hidden = !on; q.setAttribute("aria-expanded", String(on)); if (!on) q.removeAttribute("aria-activedescendant"); }
function leaveSearch() { openResults(false); q.blur(); }
let typed = false;                                        // keyboard actions skip the animation
askbtn.addEventListener("click", () => ask({ sum: !isQuestion(q.value) }));
q.addEventListener("input", search);
q.addEventListener("focus", () => { if (q.value.trim()) search(); });
q.addEventListener("keydown", e => {
  if (e.key === "ArrowDown") { e.preventDefault(); pick(at + 1); }
  else if (e.key === "ArrowUp") { e.preventDefault(); pick(at - 1); }
  else if (e.key === "Enter" && opts[at]) { e.preventDefault(); opts[at](); }
  else if (e.key === "Escape") { e.stopPropagation(); if (q.value) { q.value = ""; search(); } else q.blur(); }
});
document.addEventListener("pointerdown", e => { if (!e.target.closest(".search")) openResults(false); });

/* ---------------------------------------------------------------- hover preview */
let timer = 0;
function showPeek(el) {
  const n = node.get(el.dataset.peek);
  if (!n) return;
  peek.replaceChildren(h("b", null, n.sens ? "Private. Open it to read it." : preview(n) || "No text yet."), h("span", null, "Updated " + ago(n.updated)));
  const r = el.getBoundingClientRect(), w = peek.offsetWidth, t = peek.offsetHeight;
  peek.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + "px";
  peek.style.top = (r.bottom + t + 12 > innerHeight ? r.top - t - 6 : r.bottom + 6) + "px";
  peek.classList.add("on");
}
function hidePeek() { clearTimeout(timer); peek.classList.remove("on"); }
document.addEventListener("pointerover", e => {
  const el = e.target.closest("[data-peek]");
  if (!el || el.closest(".reader") || e.pointerType === "touch") return;
  clearTimeout(timer); timer = setTimeout(() => showPeek(el), peek.classList.contains("on") ? 0 : 260);
});
document.addEventListener("pointerout", e => { if (e.target.closest("[data-peek]")) hidePeek(); });
document.addEventListener("focusin", e => { const el = e.target.closest("[data-peek]"); if (el && !el.closest(".reader") && el.matches(":focus-visible")) showPeek(el); });
document.addEventListener("focusout", hidePeek);
addEventListener("scroll", hidePeek, { passive: true });

/* ---------------------------------------------------------------- getting around */
const VIEWS = { daily: dailyView, habits: habitsView, week: Week.view, brain: brainView, map: mapView, sync: waitingView };
const NAMES = { daily: "Daily life", habits: "Habits", week: "Your week", brain: "Brain", map: "Mind map", sync: "Sync" }, UNDER = { habits: "daily", week: "daily" };      // UNDER: which tab it belongs to
let view = null, spot = null;                             // the tab, and the shelf or life area that is open on it
const scrolls = {}, here = () => view + (spot ? "/" + spot : "");
const spots = { daily: key => D.shelves.some(([k]) => k === key), habits: id => D.day.habits.some(x => x.id === id), brain: id => area.has(id) || id === "loose", map: id => area.has(id) || id === "loose" };
function show(name, at) {
  at = at && spots[name] && spots[name](at) ? at : null;
  if (view === name && spot === at) return;
  const moved = view !== name, was = spot, old = !moved && was && !at && $(".grown", main);
  if (moved && view) scrolls[view] = scrollY;
  view = name; spot = at; coming = !!at; hidePeek();
  document.documentElement.dataset.view = name;
  const aside = !moved && $("[data-across]", main)?.scrollLeft;
  main.replaceChildren(VIEWS[name]()); coming = false;
  if (name === "brain" && !moved) {
    const chip = $(`[data-key="c:${at || ""}"]`, main); $("[data-across]", main).scrollLeft = aside; chip.scrollIntoView({ block: "nearest", inline: "nearest" }); chip.focus({ preventScroll: true });
    scrollTo(0, Math.min(scrollY, $(".chips", main).offsetTop - $(".top").offsetHeight));
  }
  if (old && !Look.calm) { old.classList.remove("come"); old.classList.add("go"); old.inert = true; main.append(old); setTimeout(() => old.remove(), 220); }
  for (const t of document.querySelectorAll("[data-tab]")) t.dataset.tab === (UNDER[name] || name) ? (t.setAttribute("aria-current", "page"), t.scrollIntoView({ block: "nearest", inline: "nearest" })) : t.removeAttribute("aria-current");
  if (moved) scrollTo(0, scrolls[name] || 0);
  scrolled(); stage();
  if (name === "habits") { if (!moved) { const t = $(`[data-key="g:${at}"]`, main); if (t) t.focus({ preventScroll: true }); } if (at && innerWidth <= 1000) $("#habit").scrollIntoView({ block: "start", behavior: Look.calm ? "auto" : "smooth" }); }
  const to = at ? $(".grown .round", main) : was && !moved && $(`#stage a[href="#${name}/${CSS.escape(was)}"]`);
  if (to) to.focus({ preventScroll: true });
}
function route() {
  if (editing && location.hash !== "#note/" + editing.id) {
    if (!mayLeave()) { history.replaceState(null, "", "#note/" + editing.id); return; }
    editing = null;
  }
  const [tab, b] = decodeURIComponent(location.hash.slice(1)).split("/"), a = tab === "waiting" ? "sync" : tab, keyed = typed;      // its older name
  typed = false;
  if (a === "note") {
    if (!view) show(node.has(b) && node.get(b).board === "brain" ? "brain" : "daily");
    openNote(b, keyed); return;
  }
  shut(keyed); VIEWS[a] ? show(a, b) : show(view || "daily", spot);
  document.title = NAMES[view] + " | Second brain";
}
const leaveTo = home => PHONE && trail.length > 1 && (trail.at(-2) || "#daily") === home ? history.back() : location.hash = home;
const trail = [];                                         // where you were, so closing on the phone is the same as going back
$('[data-tab="map"]').addEventListener("click", () => { if (view === "map" && !spot && web) Web.fit(); });
addEventListener("hashchange", () => { trail.at(-2) === location.hash ? trail.pop() : trail.push(location.hash); if (D) route(); });

/* ---------------------------------------------------------------- staying fresh
   The helper says when a file changed outside this page (another program, a command, a
   new day); the page then shows it, unless you are in the middle of something. */
let misses = 0;
function lost(yes) {
  if (PHONE) return;
  misses = yes ? misses + 1 : 0;
  const old = $(".offline");
  if (!yes) { if (old) old.remove(); return; }
  if (misses >= 2 && !old) document.body.append(h("p", { class: "toast offline", role: "status" }, "The page's helper has stopped, so nothing is saved. Open your brain again with its icon on your desktop."));
}
const midway = () => busy || shownOnce || editing || composer.draft() || q.value || $("dialog[open]") || [...document.querySelectorAll(".adder input")].some(i => i.value.trim());
async function look() {
  if (busy) return;
  try {
    const { v } = await (await fetch("v")).json();
    lost(false);
    if (v !== version && !midway()) {
      again();
    }
  } catch { lost(true); }
}
document.addEventListener("visibilitychange", () => { if (!document.hidden) Pin.check(); });
if (LIVE && !PHONE) {
  look();
  let beat = 0;
  setInterval(() => { if (!document.hidden || ++beat % 8 === 0) look(); }, 4000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) look(); });
  addEventListener("pagehide", () => navigator.sendBeacon("bye", new Blob(["{}"], { type: "application/json" })));
}
addEventListener("keydown", e => {
  if (editing && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); editing.save(); return; }
  if (e.key === "Enter" && e.target.closest && e.target.closest("a")) typed = true;
  if (e.ctrlKey || e.metaKey || e.altKey || $("dialog[open]")) return;
  if (e.key === "Escape" && editing) { e.preventDefault(); if (mayLeave()) openNote(editing.id, true); }
  else if (e.key === "Escape" && reader.classList.contains("open")) { typed = true; closeNote(); }
  else if (e.key === "Escape" && (spot || UNDER[view]) && !e.target.closest(".adder")) location.hash = UNDER[view] || view;
  else if (!/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) && !document.activeElement.isContentEditable) {
    if (e.key === "/") { e.preventDefault(); q.focus(); q.select(); }
    if (e.key === "a") { e.preventDefault(); composer.open(); }
  }
});
$(".skip").addEventListener("click", e => { e.preventDefault(); main.focus(); });
if (LIVE) Pics.listen();
if (PHONE) Phone.start();
else { const first = $("#data"); take(JSON.parse(first.textContent)); first.textContent = ""; Pin.start(); route(); }      // no second copy stays behind in the page
trail.push(location.hash);
if (!PHONE) try {                                                     // back to the same place after loading again
  const was = JSON.parse(sessionStorage.getItem("place") || "{}");
  sessionStorage.removeItem("place");
  if (was.hash === location.hash) { scrollTo(0, was.y); reader.scrollTop = was.top; }
  if (was.told) tell(was.told);
} catch { /* a first visit */ }
