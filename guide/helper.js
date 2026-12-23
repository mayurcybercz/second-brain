/* Stands in for the helper that runs on a real computer (helper.py). The page asks it the same things and gets the same kind of
   answers, but everything happens in memory: close the guide and it is gone. What the sample cannot do, it says. */
const PIN = "1234";                                       // of the sample; the page shows it
const ANSWERS = [
  { q: "Can I have a kiln at home?", is: /kiln|oven/i, from: ["x-kiln"], says: "Perhaps. Most small kilns run on an ordinary socket, but the landlord has to agree, and so does the fuse box [1]. The shared studio costs less for the first two years [1]. Noise at night is still an open question [1]." },
  { q: "What would my friends like as a present?", is: /present|gift|friends?\b|\b(mia|tom|ana|leo)\b.*like/i, from: ["x-gifts"], says: "Mia a big mug with no handle, Tom his own drill back, Ana goggles that do not leak, and Leo an apology, and cake [1]." },
  { q: "What is left to do for the shop?", is: /shop|site/i, from: ["x-site", "x-shop"], says: "Two steps are open: write a line about each pot, and ask Leo to break the site before strangers do [1]. It is done when twenty pots are for sale and the first parcel is on its way [2]." },
  { q: "What do I pack for the bike trip?", is: /pack|bike|trip|coast/i, from: ["x-pack", "x-coast"], says: "Two sets of everything, a rain jacket, tubes, a pump, the small multitool and two books, one of them thin [1]. The night train down is not booked yet [2]." },
];
const Helper = kit => {
  const two = n => String(n).padStart(2, "0"), local = d => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`, asDay = s => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
  const copy = x => JSON.parse(JSON.stringify(x)), today = () => local(new Date()), apart = (a, b) => Math.round((asDay(a) - asDay(b)) / 864e5);

  /* the example ends on the day it was built: move its days, so that it ends today */
  const by = apart(today(), kit.built), move = (y, m, d) => local(new Date(+y, m - 1, +d + by));
  const moved = x => JSON.parse(JSON.stringify(x).replace(/(?<!\d)(20\d\d)-(\d\d)-(\d\d)(?!\d|-[0-9a-f]{12}\.)/g, (_, y, m, d) => move(y, m, d)).replace(/(?<=x-day-)(20\d\d)(\d\d)(\d\d)/g, (_, y, m, d) => move(y, m, d).replaceAll("-", "")));
  let M = moved(kit.model), v = 1, made = 0; const approved = moved(kit.approved), cats = { ...kit.cat }, open = new Map(), waiting = new Map(), undos = new Map();
  for (const n of M.nodes) n.body ??= "";                  // a card that is only a picture has none
  for (const n of M.nodes) if (n.type === "day") n.title = asDay(n.updated).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" }).replace(",", "");
  const pics = new Map(Object.entries(kit.pictures)), saturday = asDay(today()); saturday.setDate(saturday.getDate() - (saturday.getDay() + 1) % 7); M.week.at = local(saturday); saturday.setDate(saturday.getDate() + 7); M.week.next = local(saturday);
  const node = id => M.nodes.find(n => n.id === id), kindOf = type => (M.nodes.find(n => n.type === type) || { kind: type }).kind, typeOf = Object.fromEntries(Object.entries(kit.typekind).map(([t, k]) => [k, t]));
  const sorter = Sorter(kit, () => M.nodes.map(n => ({ ...n, body: n.body || "", cat: cats[n.id], listwords: kit.listwords[n.id] })));
  const may = id => (open.get(id) || 0) > Date.now(), no = why => ({ ok: false, why });
  const changed = id => { const n = node(id); if (n) n.updated = today(); };

  /* ---- the record of a habit, counted like habits.py: once with today open, once with today done */
  const near = v => { const r = Math.round(v); return v % 1 === .5 && r % 2 ? r - 1 : r; }, WEEKDAYS = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"];
  function record(x) {
    const L = x.past.length - 1, at = i => { const d = asDay(today()); d.setDate(d.getDate() - L + i); return d; }, wd = i => (at(i).getDay() + 6) % 7, unit = x.week ? "week" : "day";
    const count = last => {
      const st = [...x.past.slice(0, L), last], every = [], weeks = new Map(); let now = 0, from = 0, to = 0; const over = () => { if (now) every.push([now, from, to]); now = 0; }, one = (a, b) => { from = now ? from : a; to = b; now++; };
      st.forEach((s, i) => { if (s === "." || s === "s" && i < L) return; const m = i - wd(i); weeks.set(m, (weeks.get(m) || 0) + (s === "d" ? 1 : 0)); });
      if (x.week) { const all = [...weeks.keys()], open = [all[0], L - wd(L)]; for (const m of all) if (weeks.get(m) >= x.week) one(m, Math.min(m + 6, L)); else if (!open.includes(m)) over(); }
      else st.forEach((s, i) => { if (s === "d") one(i, i); else if (s === "m") over(); });
      if (now) every.push([now, from, to]);
      const best = Math.max(0, ...every.map(r => r[0])), seen = st.flatMap((s, i) => s === "d" || i < L && (s === "m" || s === "s") ? [[i, s === "d"]] : []), rate = l => 100 * l.filter(([, y]) => y).length / l.length;
      const week = WEEKDAYS.map((_, k) => { const l = seen.filter(([i]) => wd(i) === k); return l.length > 1 ? near(rate(l)) : null; }), late = seen.filter(([i]) => L - i < 30); let share = late.length ? near(rate(late)) : null, low = null;
      if (x.week) { let had = 0, due = 0; for (let m = L - wd(L) - 7; m >= 0 && L - m <= 36; m -= 7) { due += x.week; had += Math.min(x.week, st.slice(m, m + 7).filter(s => s === "d").length); } share = due ? near(100 * had / due) : null; }
      const rated = week.flatMap((r, k) => r === null ? [] : [[r, k]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]); if (seen.length > 13 && rated.length > 1 && !x.week && rated[0][0] <= rate(seen) - 15) low = rated[0][1];
      const many = n => `${n} ${unit}${n === 1 ? "" : "s"}`, left = best - now + 1, say = low === null ? [] : [`${WEEKDAYS[low]} are the weak spot.`];
      say.push(!best ? `Your first ${unit} starts now.` : !now ? `You had ${many(best)} in a row before, so you can do it again. Start today.` : now < best ? `${left} more ${unit}${left === 1 ? "" : "s"} and this is your longest streak ever.` : every.length > 1 ? "This is your longest streak so far." : `Every ${unit} makes the tree a little taller.`);
      const top = [...every].sort((a, b) => b[0] - a[0] || b[2] - a[2]).slice(0, 3).map(r => [r[0], local(at(r[1])), local(at(r[2])), now > 0 && r === every.at(-1)]);
      return [{ now, best, unit }, { top, week: seen.length > 13 ? week : [], low, share, say: say.join(" ") }];
    };
    const [a, b] = ["p", "d"].map(count); return { run: [a[0], b[0]], more: [a[1], b[1]] };
  }

  /* ---- what the page gets to see: the text of private notes stays here until the PIN is given. Their pictures show */
  const data = () => { const d = copy(M); for (const x of d.day.habits) Object.assign(x, record(x)); d.nodes = d.nodes.map(n => { if (!n.sens) return n; const { body, names, ...rest } = n; return { ...rest, cov: true }; }); return d; };

  /* ---- lists and days */
  const bare = s => s.replace(/\s*\bdone:\d{4}-\d{2}-\d{2}/g, "").replace(/\s*↻\d+\s*$/, "").replace(/\s+/g, " ").trim().toLowerCase();
  function addLine(n, text) {
    const [first, ...rest] = (n.body || "").split(/\n(?=## Done)/); n.body = first.trimEnd() + (first.trim() ? "\n" : "") + "- [ ] " + text + (rest.length ? "\n\n" + rest.join("\n") : "");
    n.total = (n.total || 0) + 1; changed(n.id);
  }
  function mark(x, date, state) {                           // one day of a habit, and the row of days it belongs to
    const i = x.dots.length - 1 - apart(today(), date); if (i < 0 || i >= x.dots.length) return;
    x.dots[i] = state === "open" ? (date === today() ? "pending" : "missed") : state; x.state = x.dots.at(-1) === "pending" ? "open" : x.dots.at(-1);
    const p = [...x.past], k = p.length - 1 - apart(today(), date); if (k >= 0) { p[k] = x.dots[i][0]; x.past = p.join(""); }
  }
  function log(text) {
    const n = node(M.day.page), at = new Date(); if (n) n.body = n.body.replace(/(## Log\n)([^]*?)(?=\n+## |$)/, (_, a, b) => `${a}\n${b.trim() ? b.trim() + "\n" : ""}- ${two(at.getHours())}:${two(at.getMinutes())} ${text}\n`);
  }

  /* ---- a sentence finds its place */
  const areaName = id => (M.areas.find(a => a.id === id) || {}).title;
  function newNote(c, more = {}) {
    const type = typeOf[c.kind] || "note", id = "new-" + ++made, slug = c.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "note";
    const n = { id, title: c.title, type, kind: kindOf(type), status: (kit.first || {})[type] || "active", board: kit.boards[type] || "brain", shelf: type === "schedule" || type === "habit" ? "routines" : "scratch", area: c.cat ? (kit.categories[c.cat] || {}).area || null : null,
      body: c.text, tags: [], updated: today(), path: `${(M.nodes.find(x => x.type === type) || { path: "notes/x" }).path.split("/")[0]}/${slug}.md`, sens: !!c.private, ...more };
    if (c.cat) cats[id] = c.cat;
    const near = (c.like || []).find(([x, s]) => s >= .3 && x.type !== "worklist" && node(x.id)); if (near) { n.out = [...(n.out || []), [near[0].id, "related"]]; const m = node(near[0].id); m.back = [...(m.back || []), [id, "related"]]; }
    M.nodes.push(n);
    if (type === "habit") M.day.habits.push({ id, title: c.title, dots: [...Array(35).fill("none"), "pending"], at: (/(\d\d:\d\d)$/.exec(c.repeats || "") || ["", ""])[1], due: true, week: c.perWeek || 0, state: "open", sum: "No record yet", star: false, focus: false, tip: "Early days: tick it on today's page.", past: "p" });
    return n;
  }
  const already = (n, title) => ({ say: `“${title}” is in “${n.title}” already`, node: n.id });
  function into({ what, title, node: { id } }) {            // "add milk to my groceries"
    const n = node(id), list = n.type === "worklist" || n.type === "collection"; if (sorter.there(n, list ? title : what)) return already(n, title);
    if (list) { addLine(n, title); return { say: `Added to “${n.title}”`, node: n.id }; }
    const parts = /^#{2,6} /m.test(n.body), has = /^## Newly added$/m.test(n.body);
    n.body = n.body.trimEnd() + (parts && !has ? "\n\n## Newly added\n\n- " : /^[-*•] .*$/.test(n.body.trimEnd().split("\n").at(-1)) ? "\n- " : "\n\n- ") + what; changed(n.id);
    return { say: `Added to “${n.title}”${parts ? ", under “Newly added”" : ""}`, node: n.id };
  }
  function place(c) {                                       // → { say, node }, in the words of the real one (edits.told)
    if (c.kind === "log") { log(c.text); return { say: "Added to today's log", node: M.day.page }; }
    if (c.kind === "task" && c.due === today()) { M.day.tasks.push({ text: c.title, raw: c.title, id: M.day.page, tick: true }); return { say: "Added to today's tasks", node: M.day.page }; }
    let n;
    if (c.kind === "task") { n = node(sorter.list(c)) || node(kit.todo); if (!c.due && sorter.there(n, c.title)) return already(n, c.title); addLine(n, c.title + (c.due ? " due:" + c.due : "")); }
    else if (c.kind === "collection_item") {
      const spec = kit.collections[c.list] || { title: "Things to remember" }; n = node(spec.node) || M.nodes.find(x => x.type === "collection" && x.title === spec.title);
      if (!n) { n = newNote({ kind: "collection_item", title: spec.title, text: "", cat: c.cat }, { shelf: "shopping" }); n.body = ""; }
      if (sorter.there(n, c.title)) return already(n, c.title);
      addLine(n, c.title);
    }
    if (n) return { say: `Added to “${n.title}”`, node: n.id };
    n = newNote(c); const kind = kit.say[n.type] || n.type, where = areaName(n.area);
    return { say: `Saved as ${/^[aeiou]/.test(kind) ? "an" : "a"} ${kind}${where ? " in " + where : ", not placed in an area yet"}${c.sure < .5 ? ". I wasn't sure, so have a look" : ""}${c.private ? ". Marked private, because it looks like " + c.private : ""}`, node: n.id, ...(c.private ? { private: "" } : {}) };
  }
  function news(text) {                                     // "started building …", "finished …": what was there moves along
    const m = sorter.news(text); if (!m || !m.clear) return null;
    const n = node(m.node.id), line = m.line !== null, did = []; let plan = null;
    if (m.cue === "started" && (line || n.type === "idea" || n.type === "interest")) {
      const c = sorter.read(text), title = m.words[0].toUpperCase() + m.words.slice(1), at = n.path.replace(/\.md$/, "");
      plan = newNote({ ...c, kind: "plan", title, cat: c.cat || cats[n.id], like: [] }, { out: [[n.id, "derived_from"]], names: { [at]: n.id }, body: `${text}\n\nStarted ${asDay(today()).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}. Moved here from [[${at}|${n.title}]].` }); did.push(`started, so there is a new plan “${title}”`);
    }
    const to = plan ? ` → [[${plan.path.replace(/\.md$/, "")}|${plan.title}]]` : ""; if (plan) n.names = { ...n.names, [plan.path.replace(/\.md$/, "")]: plan.id };
    if (line) {
      const L = n.body.split("\n"), state = m.cue === "dropped" ? "-" : m.cue === "paused" ? null : "x"; if (!state) return null;
      L[m.line] = `- [${state}] ${L[m.line].replace(/^[-*] (?:\[.\] )?/, "")}${to} done:${today()}`; n.body = L.join("\n"); n.done = (n.done || 0) + 1; did.push(`“${m.words}” is ${plan ? "ticked there" : state === "-" ? "dropped" : "ticked"}`);
    } else {
      if (m.status && m.status !== n.status && (kit.statuses[n.type] || []).includes(m.status)) { did.push(`${n.status.replaceAll("_", " ")} → ${m.status.replaceAll("_", " ")}`); n.status = m.status; } else if (!plan) did.push("the news is written down there");
      n.body = n.body.trimEnd() + (/^## Log\s*$/m.test(n.body) ? "\n" : "\n\n## Log\n\n") + `- ${today()}: ${text}${to}`;
    }
    changed(n.id); return { say: `Updated “${n.title}”: ${did.join("; ")}`, node: (plan || n).id };
  }
  function file(text) {
    const L = text.trim().split("\n"), item = l => /^\s*(?:[-*•]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+|\[[ xX]\]\s+)(.+)$/.exec(l), list = L.map(item).filter(Boolean).map(m => m[1].trim());
    return (list.length < 2 ? [text.trim()] : list).map(t => {
      const x = sorter.ticked(t, M.day.habits); if (x) { const real = M.day.habits.find(a => a.id === x.habit.id); mark(real, today(), x.state); if (x.state === "done" && t.split(/\s+/).length > 3) log(t); return { say: `${real.title}: ${x.state} today`, node: null }; }
      const home = sorter.named(t); return home ? into(home) : news(t) || place(sorter.read(t));
    });
  }

  /* ---- "remove umbrella", "change the rent to 700": every place it is in, and nothing changes until you choose */
  const say = l => l.replace(/^\s*(?:[-*•]|\d+[.)])\s+(?:\[.\]\s+)?/, ""), stop = new Set(kit.words.stop), wordsOf = s => (s.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).filter(w => !stop.has(w)), like = (a, b) => a === b || a.length > 3 && b.startsWith(a.slice(0, -1)) && Math.abs(a.length - b.length) < 3;
  const strip = s => s.replace(/!?\[\[([^\]|]+)(?:\|([^\]]*))?\]\]/g, (_, t, x) => x || t).replace(/\s*\b(?:due|done):\d{4}-\d{2}-\d{2}/g, "").trim();
  function look(text) {
    const m = /^\s*(?:please\s+|can you\s+|could you\s+)*(remove|delete|erase|get rid of|cross off|take(?: off| out)?|drop|scrap|clear|change|update|correct|fix|edit|replace|rename)\s+(\S.*)$/i.exec(text); if (!m) return { ok: true, add: true };
    const cut = /^(remove|delete|erase|get|cross|take|drop|scrap|clear)/i.test(m[1]); let what = m[2].trim().replace(/[.!]$/, ""), to = null, inside = null;
    const from = /^(.+?)\s+(?:from|in|on|off)\s+(?:the |my )?(.+?)(?: list| note)?$/i.exec(what); if (from) { const n = M.nodes.filter(n => n.type !== "day").find(n => n.title.toLowerCase().includes(from[2].toLowerCase())); if (n) { inside = n.id; what = from[1]; } }
    if (!cut) { const s = /^(.+?)\s+(?:to|with|by|into|as)\s+(.+)$/i.exec(what); if (!s) return { ok: true, add: true }; [, what, to] = s; }
    what = what.replace(/^["“']|["”']$/g, ""); const want = wordsOf(what), rows = []; let hid = 0; if (!want.length) return { ok: true, add: true };
    const fits = s => { const w = wordsOf(s); return want.every(a => w.some(b => like(a, b))); }, rx = new RegExp(what.replace(/^(the|my|a)\s+/i, "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i");
    for (const n of M.nodes) {
      if (/^(day|source|area)$/.test(n.type) || inside && n.id !== inside) continue;
      const mine = [], base = { node: n.id, title: n.title, private: !!n.sens, on: true };
      if (/^rename/i.test(m[1]) && fits(n.title)) mine.push({ ...base, kind: "title", line: null, old: n.title, text: n.title, new: to });
      else (n.body || "").split("\n").forEach((l, i) => {
        if (!l.trim() || l.startsWith("#") || !fits(strip(say(l))) || /\[[xX-]\]/.test(l)) return; const s = say(l), shown = strip(s);
        if (cut) { const part = s.replace(rx, "").replace(/\s{2,}/g, " ").replace(/^[\s,;:]+|[\s,;:]+$/g, ""), more = rx.test(s) && wordsOf(strip(part)).length; mine.push({ ...base, kind: "line", line: i, old: l, text: s, under: 0, ways: [{ say: "The whole line", new: null }, ...(more ? [{ say: "Only these words", new: part }] : [])], way: 0 }); }
        else mine.push({ ...base, kind: "line", line: i, old: l, text: s, new: /^[^\p{L}]*\d/u.test(to) && /\d/.test(shown) ? s.replace(/\d[\d.,]*/, to) : rx.test(s) ? s.replace(rx, to) : to });
      });
      if (n.sens && !may("change")) hid += mine.length; else rows.push(...mine);
    }
    return { ok: true, do: cut ? "remove" : "correct", what, rows: rows.slice(0, 12), more: Math.max(0, rows.length - 12), hid, open: null, by: null };
  }
  function change(rows) {
    const where = new Set(); let cut = 0;
    for (const r of [...rows].sort((a, b) => (b.line ?? -1) - (a.line ?? -1))) {
      const n = node(r.node); if (!n) return no("it is not there any more"); where.add(n);
      if (r.kind === "title") { n.title = r.new; const x = M.day.habits.find(x => x.id === n.id); if (x) x.title = r.new; continue; }
      const L = n.body.split("\n"); if (L[r.line] !== r.old) return no("the note has changed meanwhile");
      if (r.new === null) { L.splice(r.line, 1); cut++; if (/^\s*[-*] \[/.test(r.old)) n.total = Math.max(0, (n.total || 1) - 1); } else L[r.line] = r.old.slice(0, r.old.length - say(r.old).length) + r.new;
      n.body = L.join("\n");
    }
    for (const n of where) changed(n.id); const names = [...where].map(n => n.title).join(", ");
    return { ok: true, did: [cut && `Removed ${cut === 1 ? "a line" : cut + " lines"} in ${names}`, rows.length > cut && `Changed ${names}`].filter(Boolean).join(". "), node: [...where][0].id };
  }
  /* ---- the weekly review: one press on a card, and the way back */
  const said = new Map(), ENDS = { plan: { pause: "on_hold", drop: "abandoned" }, goal: { pause: "paused", drop: "dropped" }, interest: { pause: "dormant", drop: "retired" }, habit: { pause: "paused", drop: "dropped" } };
  function week(ev) {
    const W = M.week, n = node(ev.node), key = ev.node + " " + (ev.text || ""); if (!ev.node) { W.over = ev.state === "over"; return; }
    if (ev.state === "back") { const back = said.get(key); said.delete(key); if (back) back(); return; }
    const i = W.asks.findIndex(a => a.id === ev.node && (a.text || "") === (ev.text || "")); if (i < 0 || !n) return;
    const ask = W.asks.splice(i, 1)[0], x = M.day.habits.find(x => x.id === n.id), todo = node(kit.todo), was = [n.status, x && x.star, M.day.tasks, todo.body, todo.total], s = (ENDS[n.type] || {})[ev.state];
    if (ev.text && ev.state !== "keep") M.day.tasks = M.day.tasks.filter(t => bare(t.raw) !== bare(ev.text));
    if (ev.text && ev.state === "monday") { const d = asDay(today()); d.setDate(d.getDate() + 7 - (d.getDay() + 6) % 7); addLine(todo, ev.text.replace(/\s*↻\d+\s*$/, "") + " due:" + local(d)); }
    if (!ev.text && s) n.status = s; if (ev.state === "star" && x) x.star = true;
    said.set(key, () => { [n.status, , M.day.tasks, todo.body, todo.total] = was; if (x) x.star = was[1]; W.asks.splice(i, 0, ask); });
  }

  /* ---- pictures you add here stay in this page */
  const put = (n, sent, sizes) => { const names = sent.map((p, i) => { const name = `new-${++made}.webp`; pics.set(name, "data:image/webp;base64," + p.full); n.pics = [...(n.pics || []), [name, ...sizes[i]]]; return name; }); changed(n.id); return { ok: true, node: n.id, names, pics: n.pics }; };
  function picture(ev) {
    let n = node(ev.node); v++;
    if (ev.do === "add") {
      if (n) return put(n, ev.pics, ev.sizes);
      if (ev.text) { const id = "c" + ++made; waiting.set(id, { text: ev.text, with: ev }); return { ok: true, id }; }
      const d = new Date(), a = node(ev.area); n = newNote({ kind: "note", title: `Picture, ${d.getDate()} ${d.toLocaleDateString("en-GB", { month: "long", year: "numeric" })}`, text: "" }, { bare: true, area: a ? a.id : null }); return put(n, ev.pics, ev.sizes);
    }
    const all = (n && n.pics) || [], at = all.findIndex(p => p[0] === ev.name);
    if (ev.do === "back" && off.has(ev.name)) n.pics = [...all.slice(0, ev.at), off.get(ev.name), ...all.slice(ev.at)];
    else if (at < 0) return no("that picture is not on this note");
    else { off.set(ev.name, all[at]); const rest = all.filter((_, i) => i !== at); n.pics = ev.do === "top" ? [all[at], ...rest] : rest; }
    changed(n.id); return { ok: true, node: n.id, at, pics: n.pics };
  }
  const off = new Map();
  const keep = (what = "u") => { const was = copy(M), key = what + ++made; undos.set(key, was); return key; };

  /* ---- the questions the sample can answer. On a real computer an AI reads the notes; these were written beforehand */
  const reply = q => { const a = ANSWERS.find(a => a.is.test(q)); return a ? { ok: true, found: true, answer: a.says, notes: a.from.map(id => ({ id, title: node(id).title })) } : no("the sample has no AI and knows only a few answers. Try “" + ANSWERS[0].q + "”"); };

  const DO = {
    v: () => ({ v }), data: () => ({ data: data(), v }),
    click(ev) {
      const was = v++, n = node(ev.node), did = { say: "", node: ev.node || null };
      if (ev.do === "habit") { const x = M.day.habits.find(x => x.id === ev.node); if (x) mark(x, ev.date, ev.state); }
      if (ev.do === "focus") { const x = M.day.habits.find(x => x.id === ev.node); if (x) x.star = ev.state === "on"; }
      if (ev.do === "add" && n) addLine(n, ev.text);
      if (ev.do === "add" && !n) { const c = sorter.read(ev.text), later = c.due && c.due !== today(); if (later) { const list = node(kit.todo); addLine(list, `${ev.text} due:${c.due}`); Object.assign(did, { node: list.id, say: `added to ${list.title}, due ${c.due}` }); } else M.day.tasks.push({ text: ev.text, raw: ev.text, id: M.day.page, tick: true }); }
      if (ev.do === "tick") {
        const done = ev.state === "done"; for (const x of M.day.tasks) if (bare(x.raw) === bare(ev.text)) x.done = done;
        if (n && n.type === "worklist") { const L = n.body.split("\n"), i = L.findIndex(l => { const m = /^\s*[-*] \[([ xX-])\] (.*)$/.exec(l); return m && bare(m[2]) === bare(ev.text) && (m[1] === " ") === done; }); if (i >= 0) { L[i] = L[i].replace(/\[[ xX-]\]/, done ? "[x]" : "[ ]"); n.body = L.join("\n"); n.done = Math.max(0, (n.done || 0) + (done ? 1 : -1)); changed(n.id); } }
      }
      if (ev.do === "open" && n && !ev.text) n.sens = false;
      if (ev.do === "week") week(ev);
      return { ok: true, v, was, did };
    },
    add({ text }) { const id = "c" + ++made; waiting.set(id, text); return { ok: true, id }; },
    filed(id) {
      const x = waiting.get(id), text = x && (x.text || x); waiting.delete(id); v++; const told = text ? file(text) : [{ say: "Saved", node: null }], n = x && x.with && node(told[0].node);
      if (n) put(n, x.with.pics, x.with.sizes); return { ok: true, told };
    },
    picture,
    change(ev) {
      if (ev.undo != null) { const was = undos.get(ev.undo); if (!was) return no("that can't be undone from here any more"); undos.delete(ev.undo); M = was; v++; return { ok: true, did: ev.undo[0] === "d" ? "Taken back. The suggestion is on the list again" : "Put back as it was" }; }
      if (!ev.rows) return look(ev.text);
      const undo = keep(), r = change(ev.rows); if (!r.ok) { M = undos.get(undo); undos.delete(undo); return r; }
      v++; return { ...r, undo };
    },
    decide({ id, do: what }) {
      const W = M.waiting, from = [W.props, W.later].find(l => l.some(p => p.id === id)); if (!from) return no("this suggestion is not there any more");
      const undo = keep("d"), p = from.splice(from.findIndex(p => p.id === id), 1)[0]; v++;
      if (what === "later") { const until = new Date(); until.setDate(until.getDate() + 7); W.later.push({ ...p, until: local(until) }); return { ok: true, did: "Put off until " + until.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" }).replace(",", ""), undo }; }
      if (what === "now") { W.props.push(p); return { ok: true, did: "Back on the list", undo }; }
      if (what === "reject") return { ok: true, did: "Turned down. Nothing in your notes changed", undo };
      for (const n of approved[id].nodes) { const i = M.nodes.findIndex(x => x.id === n.id); if (i >= 0) M.nodes[i] = copy(n); else M.nodes.push(copy(n)); }
      return { ok: true, did: approved[id].did, undo };
    },
    note(id) {
      const n = node(id); if (!n) return no("it is not there any more"); if (n.sens && !may(id)) return { locked: id };
      return { ok: true, note: { id, type: n.type, title: n.title, body: n.body, was: n.title + "\n" + n.body, status: n.status, statuses: kit.statuses[n.type] || [], area: n.area, board: n.board, private: !!n.sens, tags: n.tags || [], often: n.type === "habit" ? kit.often[id] || "day" : null } };
    },
    edit(ev) {
      const n = node(ev.node); if (!n) return no("it is not there any more"); if (n.sens && !may(n.id)) return { locked: n.id };
      if (ev.was !== n.title + "\n" + n.body) return no("the note has changed meanwhile"); const title = String(ev.title || "").trim(), set = ev.set || {}; if (!title) return no("a note needs a title");
      n.title = title; n.body = String(ev.text ?? "").trim(); const x = M.day.habits.find(x => x.id === n.id); if (x) x.title = title;
      if (set.area) n.area = set.area; if (set.board) n.board = set.board; if (typeof set.private === "boolean") n.sens = set.private; if (set.status) n.status = set.status; if (Array.isArray(set.tags)) n.tags = set.tags; if (set.often && set.often !== "own") { kit.often[n.id] = set.often; if (x) x.week = set.often === "day" ? 0 : +set.often; }
      const boxes = n.body.match(/^\s*[-*] \[[ xX]\] /gm) || []; n.total = boxes.length; n.done = boxes.filter(b => !b.includes("[ ]")).length; changed(n.id); v++; return { ok: true, did: "text" };
    },
    ask: ({ q }) => reply(q),
    private(id) { const n = node(id); return !n ? no("it is not there any more") : may(id) ? { ok: true, body: n.body, pics: n.pics || [], for: id } : { locked: id }; },
    unlock({ pin, for: what }) { if (pin !== PIN) return no(`that is not it. In this sample the PIN is ${PIN}`); open.set(what, Date.now() + 3e5); return { ok: true, for: 300 }; },
    lock({ for: what } = {}) { what ? open.delete(what) : open.clear(); return { ok: true }; },
    backup: () => no("This is a sample, so nothing was copied."),
    phone: ({ do: what } = {}) => what === "status" ? { ok: true, devices: [], pin: true } : no("This is a sample: there is no computer behind it for a phone to reach"),
  };
  const PAUSE = { filed: 450, ask: 700, backup: 500, change: 120 };
  const ask = (where, what) => { const [name, id] = where.split("/"); return DO[name] ? DO[name](id === undefined ? what : decodeURIComponent(id)) : no("the sample can't do that"); };
  return {
    data, sorter, ask, node, picture: name => pics.get(name.replace("-s.", ".")) || "", about: id => kit.categories[id].name,
    /* as the page calls it */
    async fetch(where, how = {}) {
      const name = where.split("/")[0]; if (PAUSE[name]) await new Promise(f => setTimeout(f, PAUSE[name]));
      const r = copy(ask(where, how.body ? JSON.parse(how.body) : undefined)); return { json: async () => r };
    },
  };
};
if (typeof module === "object") Object.assign(module.exports, { Helper });
