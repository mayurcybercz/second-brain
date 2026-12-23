/* ==== the guide: one day, told on the island. Everything it shows is the sample brain itself: what you tick or add here is
   there too when you open it. */
const SVG = "http://www.w3.org/2000/svg", $ = (sel, el = document) => el.querySelector(sel), $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const k in attrs || {}) { const v = attrs[k]; if (v == null || v === false) continue; if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "style") for (const p in v) e.style.setProperty(p, v[p]); else e.setAttribute(k, v === true ? "" : v); }
  e.append(...kids.flat(Infinity).filter(k => k != null && k !== false && k !== "" && k !== 0)); return e;
}
function use(id, cls) { const s = document.createElementNS(SVG, "svg"), u = document.createElementNS(SVG, "use"); s.setAttribute("class", cls); s.setAttribute("aria-hidden", "true"); u.setAttribute("href", "#" + id); u.setAttribute("width", "100%"); u.setAttribute("height", "100%"); s.append(u); return s; }
const scene = name => use("s-" + name, "scene"), icon = name => use("i-" + name, "icon");

const Guide = (() => {
  const root = document.documentElement, NAME = document.title, H = Helper(JSON.parse($("#kit").textContent)); $("#kit").remove();
  const parts = $$("#guide section"), SAMPLE = /^#(daily|habits|week|brain|map|sync|waiting|note)(\/|$)/, wide = () => innerWidth > 860;
  const now = () => { const d = new Date(), p = n => String(n).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`; };
  const plain = s => s.replace(/!?\[\[([^\]|]+)(?:\|([^\]]*))?\]\]/g, (_, t, x) => x || t).replace(/\s*\b(?:due|done):\d{4}-\d{2}-\d{2}/g, "").trim();
  let mode = "guide", at = -1, seat = 0, webUp = false, islandUp = false, sample = null, sky = Look.sky, timer = 0;

  /* ---- what stands behind the words */
  function room(el) {
    const W = innerWidth, H = innerHeight, card = $(".glass,div", el), web = el.dataset.web;
    if (el.classList.contains("read")) return { left: 0, right: 0, top: 0, bottom: 0 };
    if (web && !wide()) return { left: 0, right: 0, top: 54, bottom: 90 };
    if (web && W < 1250) return { left: 0, right: 0, top: 50, bottom: Math.min(card.offsetHeight + 70, H * .56) };
    if (!wide()) return { left: 0, right: 0, top: 44, bottom: H * .5 };
    return { left: Math.min(96, W * .06) + card.offsetWidth, right: 130, top: 10, bottom: 50 };
  }
  function draw(el) {
    const D = H.data(), web = el.dataset.web, box = room(el);
    if (web) {
      if (!webUp) { Web.open($("#web")); webUp = true; }
      const hidden = new Set(D.hidden), seen = D.nodes.filter(n => !hidden.has(n.type) && !n.arch), ids = new Set(seen.map(n => n.id)), ties = new Map();
      for (const n of seen) for (const id of [...(n.out || []).map(([i]) => i), ...Object.values(n.names || {})]) if (id !== n.id && ids.has(id)) ties.set([n.id, id].sort().join(" "), [n.id, id]);
      Web.set({ areas: D.areas, notes: seen.map(n => ({ id: n.id, title: n.title, area: n.area, sens: !!n.sens, fin: !!n.fin, daily: n.board === "daily" })), links: [...ties.values()], spot: web === "all" ? null : web, room: box });
    } else {
      if (!islandUp) { Island.open($("#island")); islandUp = true; }
      Island.set({ shelves: D.shelves.map(([key, title, sc]) => ({ key, title, scene: sc, href: "#daily/" + key })), spot: el.dataset.spot || null, room: box,
        habits: D.day.habits.map(x => { const r = x.run[x.state === "done" ? 1 : 0], past = x.dots.filter(s => /done|missed|skipped/.test(s)); return { id: x.id, title: x.title, done: x.state === "done", star: !!x.star, ...r, share: past.length ? past.filter(s => s === "done").length / past.length : 0 }; }) });
    }
    if (islandUp) Island.show(!web && el.dataset.bare === undefined); if (webUp) Web.show(!!web);
  }
  /* the sky and the clock on the tower tell the time of the story */
  function light(el) { const [hour, min] = el.dataset.at.split(":"); Look.sky = "clock"; Look.now = () => new Date(2026, 5, 20, +hour, +min); Look.update(); }
  function scrolled(force) {
    if (mode !== "guide") return;
    const i = Math.max(0, parts.findLastIndex(s => s.getBoundingClientRect().top < innerHeight * .55)); if (i === at && force !== true) return;
    const el = parts[i], fresh = i !== at; at = i; light(el); draw(el); clearTimeout(timer);
    $$(".rail a").forEach((a, k) => k === i ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
    if (fresh && el.id === "trees" && !walked) timer = setTimeout(() => walk(true), 1100);
    if (fresh && el.id === "trees" && kept.value === "1") grow();
  }
  const redraw = () => draw(parts[at]);

  /* ---- 07:10: a sentence finds its place */
  const KIND = { task: "a task", schedule: "a fixed time", habit: "a habit", goal: "a goal", plan: "a plan", idea: "an idea", philosophy: "a principle", research: "a question", collection_item: "something for a list", interest: "an interest", source: "a page to keep", note: "a note", log: "a remark about today" };
  const TRY = ["Film: Paterson, says Leo", "why does bread crack on one side?", "started the glaze diary with photos", "skipped the walk, rain", "add milk to my groceries"];
  const day = s => new Date(+s.slice(0, 4), s.slice(5, 7) - 1, +s.slice(8, 10)).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" }), DAY = { mon: "Monday", tue: "Tuesday", wed: "Wednesday", thu: "Thursday", fri: "Friday", sat: "Saturday", sun: "Sunday" };
  const when = c => c.repeats ? c.repeats.replace(/every week on ((?:\w{3},?)+)/, (_, d) => "every " + d.split(",").map(x => DAY[x]).join(" and ")).replace(" at ", ", ") : c.perWeek ? `${c.perWeek} times a week` : c.when ? day(c.when) + (c.when[10] ? ", " + c.when.slice(11) : "") : c.due ? "by " + day(c.due) : "";
  const input = $("#sentence"), reads = $(".reads"), told = $(".told");
  function understood() {
    const c = input.value.trim() ? H.sorter.read(input.value) : null, home = c && H.sorter.named(input.value);
    reads.replaceChildren(...(home ? [["What it is", KIND[{ worklist: "task", collection: "collection_item" }[home.node.type] || "note"]], ["Goes to", home.node.title]] : c ? [["What it is", KIND[c.kind]], ["About", c.cat ? H.about(c.cat) : "not sure yet"], ["When", when(c)]] : []).filter(([, v]) => v).map(([k, v]) => h("div", null, h("dt", null, k), h("dd", null, v))));
  }
  function add(e) {
    e.preventDefault(); const text = input.value.trim(); if (!text) return input.focus();
    const list = H.ask("filed/" + H.ask("add", { text }).id).told, last = list.at(-1), n = last.node && H.node(last.node);
    told.replaceChildren(list.map(t => t.say).join(". ") + ". ", n ? h("a", { href: "#note/" + n.id }, "See it there") : "");
    parts[1].dataset.spot = n && n.board === "daily" && n.type !== "day" ? n.shelf : ""; habit(); tasks(); redraw();
  }
  input.addEventListener("input", () => { told.replaceChildren(); understood(); }); $(".try").addEventListener("submit", add);
  $(".tries").append(...TRY.map(t => h("button", { type: "button", onclick: () => { input.value = t; told.replaceChildren(); understood(); input.focus({ preventScroll: true }); } }, "“" + t + "”")));

  /* ---- 11:30 and 13:20: the ticks are real ones */
  function tasks() {
    $(".tasks").replaceChildren(...H.data().day.tasks.slice(0, 5).map(t => h("li", null, h("button", { type: "button", "aria-pressed": String(!!t.done), onclick: () => {
      const done = !t.done; H.ask("click", { do: "tick", text: t.raw, state: done ? "done" : "open", date: now() }); tasks(); redraw(); if (done) Island.cheer("task"); const b = $$(".tasks button").find(b => b.textContent === plain(t.text)); if (b) b.focus({ preventScroll: true });
    } }, h("i", null, icon("tick")), h("span", null, plain(t.text))))));
  }
  const WALK = "x-h-walk"; let walked = false;
  function habit() {
    const x = H.data().day.habits.find(x => x.id === WALK), last = x.dots.slice(-14), past = last.slice(0, 13).concat(last[13] === "pending" ? [] : last[13]).filter(s => /done|missed|skipped/.test(s)), done = x.state === "done"; walked = walked || done;
    $(".onehabit").replaceChildren(h("b", null, x.title), h("button", { class: "ring", type: "button", "aria-pressed": String(done), "aria-label": x.title + ", done today", onclick: () => { walk(!done); $(".ring").focus({ preventScroll: true }); } }, icon("tick")),
      h("span", { class: "row14", role: "img", "aria-label": "The last 14 days" }, last.map(s => h("i", { class: s }))), h("small", null, `${past.filter(s => s === "done").length} of last ${past.length}${done ? ", done today" : ""}`));
  }
  function walk(yes) { clearTimeout(timer); walked = true; H.ask("click", { do: "habit", node: WALK, date: now(), state: yes ? "done" : "open" }); habit(); if (parts[at].id === "trees") { redraw(); if (yes) Island.cheer("habit", WALK); } }

  /* a tree for a streak: drawn by the page's own hand (grove.js) */
  const kept = $("#kept"), grown = () => { const n = +kept.value; $(".grow output").textContent = n === 1 ? "one day" : n + " days"; $(".grow .plot").replaceChildren(tree(n, WALK)); };
  let growing = 0; const grow = () => { cancelAnimationFrame(growing); if (Look.calm) { kept.value = 60; return grown(); } const from = performance.now(), step = t => { const k = Math.min(1, (t - from) / 2600); kept.value = 1 + 59 * k * k * (3 - 2 * k); grown(); if (k < 1) growing = requestAnimationFrame(step); }; growing = requestAnimationFrame(step); };
  kept.addEventListener("input", grown); kept.addEventListener("pointerdown", () => cancelAnimationFrame(growing)); kept.addEventListener("keydown", () => cancelAnimationFrame(growing));

  /* ---- 12:20: a piece of the wall. The cards are the sample's own; a private one shows its picture and its name */
  const WALL = [["x-photo", "x-thumb", "x-bread"], ["x-letter", "x-tom", "x-i-train"], ["x-i-birds", "x-pic", "x-films"]];
  function pins() {
    const D = H.data(), look = new Map(D.areas.map(a => [a.id, a.scene]));
    const card = id => {
      const n = D.nodes.find(n => n.id === id), p = (n.pics || [])[0], open = p ? [] : (n.body || "").split("\n").filter(l => /^- \[ \] /.test(l)).slice(0, 4).map(l => plain(l.slice(6)));
      return h("a", { class: "card" + (n.sens ? " shut" : n.bare ? " bare" : ""), href: "#note/" + id, style: { "--a": `var(--a-${look.get(n.area) || "field"})` }, "aria-label": n.bare ? n.title : null }, p && h("img", { src: H.picture(p[0]), width: p[1], height: p[2], alt: "" }),
        !n.bare && h("div", { class: "cardtext" }, n.sens ? [icon("lock"), h("div", null, h("h3", null, n.title), h("p", { class: "more" }, "Private. Opens with your PIN"))] : [h("h3", null, n.title), open.length > 0 && h("ul", { class: "boxes" }, open.map(t => h("li", null, t)))]));
    };
    $(".pins").replaceChildren(...WALL.map(c => h("div", { class: "col" }, c.map(card))));
  }

  /* ---- 20:10: the questions of the week, with real answers */
  let typing = false; const answered = [];
  function lookback(turned) {
    const W = H.data().week, a = W.asks[0], s = W.sum, box = $(".lookback"), press = (label, fn, main) => h("button", { class: "btn" + (main ? " main" : ""), type: "button", onclick: () => { fn(); const b = $(".one input,.one .btn", box); if (b) b.focus({ preventScroll: true }); } }, label);
    const say = (state, more) => { if (more) H.ask("click", { do: "add", text: more }); const ev = { do: "week", week: W.at, node: a.id, text: a.text, date: now(), state }; H.ask("click", ev); answered.push(ev); typing = false; lookback(true); tasks(); }, back = () => { while (answered.length) H.ask("click", { ...answered.pop(), state: "back" }); lookback(true); tasks(); };
    box.replaceChildren(h("div", { class: "week" }, h("span", null, h("b", null, s.tasks), " tasks done"), s.habits.slice(0, 2).map(([t, d, due]) => h("span", null, h("b", null, d + "/" + due), " " + t))),
      h("div", { class: "one" + (turned ? " turned" : "") }, a ? [h("b", null, a.title), h("p", null, a.why), typing ? h("form", { onsubmit: e => { e.preventDefault(); const t = $("input", e.target).value.trim(); if (t) say("keep", t); } }, h("input", { type: "text", maxlength: 200, placeholder: "The first small step", "aria-label": "The first small step", autocomplete: "off" }), h("button", { class: "btn main", type: "submit" }, "Add to today"))
        : h("div", { class: "do" }, a.answers.map(([state, label], i) => press(label, () => { if (state === "step") { typing = true; lookback(); } else say(state); }, i === 0)))]
        : [h("b", null, "That’s it for this week."), h("p", null, "The next one opens on Saturday."), answered.length > 0 && h("div", { class: "do" }, press("Ask me again", back))]));
  }

  /* ---- 19:10: questions. 21:00: a real suggestion from the sample, with its real answer */
  $(".questions").append(...ANSWERS.map(a => h("button", { type: "button", "aria-pressed": "false", onclick: e => {
    $$(".questions button").forEach(b => b.setAttribute("aria-pressed", String(b === e.currentTarget))); const r = H.ask("ask", { q: a.q });
    $(".answer").replaceChildren(h("p", { class: "said" }, r.answer.split(/(\s*\[\d+\])/).map(p => { const m = /\[(\d+)\]/.exec(p), x = m && r.notes[m[1] - 1]; return x ? h("a", { class: "cite", href: "#note/" + x.id, title: x.title, "aria-label": "From " + x.title }, m[1]) : p; })), h("p", { class: "more" }, "From ", r.notes.map((x, i) => [i ? " and " : "", h("a", { href: "#note/" + x.id }, x.title)]))); redraw();
  } }, a.q)));
  function offer(done) {
    const p = H.data().waiting.props.find(p => p.id === "p-tidy"), box = $(".offer"), act = what => () => offer(H.ask("decide", { id: "p-tidy", do: what }));
    if (done) box.replaceChildren(h("b", null, done.ok ? done.did + "." : "This one is decided already."), h("div", { class: "do" }, done.undo && h("button", { class: "btn", type: "button", onclick: () => { H.ask("change", { undo: done.undo }); offer(); } }, "Undo"), h("a", { class: "btn", href: "#note/x-quiet" }, "Read the note")));
    else if (!p) offer({ ok: false });
    else {
      const [was, will] = [p.ops[0].before, p.ops[0].after], words = s => s.split(/(\s+)/), bare = w => w.toLowerCase().replace(/[^\p{L}]/gu, ""), a = new Set(words(was).map(bare)), b = new Set(words(will).map(bare)), lines = was.split("\n"), twice = lines.findIndex((l, i) => l && lines.slice(0, i).some(x => x.replace(/^\d+\. /, "") === l.replace(/^\d+\. /, "")));
      box.replaceChildren(h("b", null, p.why), h("div", { class: "two" }, h("div", null, h("small", null, "Now"), lines.map((l, i) => [i ? "\n" : "", i === twice ? h("del", null, l) : words(l).map(w => !b.has(bare(w)) ? h("del", null, w) : w)])), h("div", null, h("small", null, "Then"), words(will).map(w => !a.has(bare(w)) ? h("ins", null, w) : w))),
        h("div", { class: "do" }, h("button", { class: "btn main", type: "button", onclick: act("approve") }, "Approve"), h("button", { class: "btn", type: "button", onclick: act("reject") }, "No thanks")));
    }
  }

  /* ---- 23:40: the panel by the clock, acted out. It says what the real one says (panel/bridge.py), and switches nothing */
  const P = { brain: "active", phone: true, last: "today at 21:30", copies: 6, late: false, choosing: false, busy: "" }, mark = $(".taskbar .mark"), flyout = $(".flyout"), late = $(".late");
  const lines = () => [
    P.brain === "active" ? ["pc", "ok", "Second brain active", "Next upkeep tomorrow at 21:30", "Pause"] : P.brain === "paused" ? ["pc", "off", "Second brain paused", "Until " + P.until, "Start"]
      : P.brain === "open" ? ["pc", "off", "Second brain open", "Switched off: no upkeep, no backup", "Start"] : ["pc", "off", "Second brain switched off", "No upkeep, no backup", "Start"],
    !P.phone ? ["phone", "off", "Phone disconnected", "Its changes wait until you connect", "Connect"] : /paused|off/.test(P.brain) ? ["phone", "off", "Phone waits", "Its changes come when your brain is back"] : ["phone", "ok", "Phone connected", "Last seen today at 23:10", "Disconnect"],
    P.late ? ["cloud", "warn", "Your backup is late", "Last good copy 14 June at 21:30", "Back up"] : ["cloud", "ok", "Backed up " + P.last, P.copies + " copies", "Back up"],
    ["key", "ok", "Tailscale signed in", "Until 14 November"]];
  const PRESS = { Start: ["Starting", { brain: "active" }], Connect: ["Connecting", { phone: true }], Disconnect: ["One moment", { phone: false }], "Back up": ["Backing up", { last: "today at 23:40", copies: 7, late: false }] };
  const PAUSE = [["1 hour", { brain: "paused", until: "tomorrow at 00:40" }], ["2 hours", { brain: "paused", until: "tomorrow at 01:40" }], ["Until morning", { brain: "paused", until: "tomorrow at 06:00" }], ["Switch off", { brain: "off" }]];
  function beside(focus) {
    const all = lines(), tone = all[0][1] === "off" ? "off" : all.some(l => l[1] === "warn") ? "warn" : "ok", bad = all.find(l => l[1] === "warn");
    const act = (id, word, then) => { P.busy = id; P.word = word; P.choosing = false; beside(); setTimeout(() => { Object.assign(P, then, { busy: "" }); beside(id); }, id === "cloud" ? 1500 : 800); };
    $("ul", flyout).replaceChildren(...all.map(([id, look, text, sub, label]) => h("li", { class: look, "data-id": id }, icon(look === "warn" ? "warn" : id), h("div", { role: "status" }, text, h("small", null, sub)),
      label && h("button", { type: "button", disabled: !!P.busy, "aria-label": P.busy === id ? null : label + ": " + text, "aria-expanded": label === "Pause" ? String(P.choosing) : null, onclick: () => { if (label === "Pause") { P.choosing = !P.choosing; beside(id); } else act(id, ...PRESS[label]); } }, P.busy === id ? P.word : label),
      id === "pc" && P.choosing && h("div", { class: "how" }, PAUSE.map(([t, then]) => h("button", { type: "button", onclick: () => act(id, "Stopping", then) }, t)), h("small", null, "After a pause it starts by itself. Switched off, it stays off until you start it: no upkeep and no backup.")))));
    mark.className = "mark " + tone; mark.setAttribute("aria-label", all[0][2] + (bad ? ". " + bad[2] : "")); mark.title = mark.getAttribute("aria-label"); late.disabled = P.late || !!P.busy;
    const b = focus && $(`[data-id=${focus}] button`, flyout); if (b) b.focus({ preventScroll: true });
  }
  const unfold = yes => { flyout.classList.toggle("shut", !yes); mark.setAttribute("aria-expanded", String(yes)); };
  mark.addEventListener("click", () => unfold(flyout.classList.contains("shut"))); late.addEventListener("click", () => { Object.assign(P, { late: true, brain: "active", choosing: false }); unfold(true); beside(); });
  $(".wake").addEventListener("click", () => { if (P.brain === "paused") P.brain = "active"; if (P.brain === "off") P.brain = "open"; P.choosing = false; beside(); });

  /* ---- the sample brain: the engine's own page, on the same data */
  const go = (hash, smooth) => { const el = parts.find(p => "#" + p.id === hash) || parts[0]; const card = $(".glass", el), fits = card && wide() && card.offsetHeight < innerHeight - 40; (fits ? card : el).scrollIntoView({ block: fits ? "center" : "start", behavior: smooth && !Look.calm ? "smooth" : "auto" }); };
  function enter() {
    seat = scrollY; clearTimeout(timer); cancelAnimationFrame(growing); mode = root.dataset.mode = "sample"; Look.now = () => new Date(); Look.sky = sky; Look.update(); scrollTo(0, 0);
    if (webUp) Web.show(false); if (islandUp) Island.show(false);
    if (sample) { root.dataset.view = sample.view; setTimeout(() => { sample.refresh(); sample.look(); }, 0); return; }
    $("#data").textContent = JSON.stringify(H.data()); $("#sky").replaceChildren();
    const here = f => e => { if (mode === "sample") f(e); };
    sample = openSample(H.fetch, { sendBeacon() {} }, () => true, (type, f, how) => window.addEventListener(type, here(f), how), (f, ms) => window.setInterval(() => { if (mode === "sample") f(); }, ms), () => mode !== "sample", H.picture);
  }
  function leave() {
    sample.view = root.dataset.view; sky = Look.sky; mode = root.dataset.mode = "guide"; delete root.dataset.view; document.title = NAME; $$("dialog[open]").forEach(d => d.close());
    at = -1; habit(); tasks(); offer(); pins(); typing = false; lookback(); if (location.hash.length > 1) go(location.hash); else scrollTo(0, seat); scrolled(true); held();
  }
  function turned() {
    const to = SAMPLE.test(location.hash) ? "sample" : "guide"; if (to === mode) { if (mode === "guide") go(location.hash); return; }
    to === "sample" ? enter() : leave();
  }

  /* ---- set up */
  $("#sky").append(...Array.from({ length: 60 }, () => h("i", { class: "star", style: { left: (Math.random() * 100).toFixed(1) + "%", top: (Math.random() * 62).toFixed(1) + "%", "--s": (1 + Math.random() * 1.8).toFixed(1) + "px", "--d": (Math.random() * 5).toFixed(1) + "s" } })), h("i", { class: "sun" }),
    ...[["9%", 1.5, 150, 30], ["20%", 1, 200, 120], ["4%", 1.8, 175, 95]].map(([y, k, t, d]) => h("i", { class: "cloud", style: { "--y": y, "--k": k, "--t": t + "s", "--d": -d + "s" } })));
  for (const el of parts) {
    const time = el.dataset.at.padStart(5, "0"); if (el.dataset.name) $("h2", el).before(h("p", { class: "clock" }, time));
    $(".rail").append(h("a", { href: "#" + el.id }, h("span", null, el.dataset.name ? time + " " + el.dataset.name : "Start")));
  }
  $(".shutnote").prepend(h("img", { src: H.picture(H.node("x-letter").pics[0][0]), alt: "A sealed letter on a table, beside a cup of coffee. The picture shows, although the note is private." }));
  $("#guide .veil .prose").append(...["abmo Fub, I rnt otref bvsud lno spcu", "adn I lnse ukilnt osfbu tje mcoft", "I pcult dkaf to rnme abd sef to"].map(t => h("p", null, t)));
  /* a link inside the guide scrolls there; the page behind it answers to its signs and notes only */
  $("#guide").addEventListener("click", e => { const a = e.target.closest('a[href^="#"]'); if (!a || SAMPLE.test(a.getAttribute("href"))) return; e.preventDefault(); history.replaceState(null, "", a.getAttribute("href")); go(a.getAttribute("href"), true); });
  window.addEventListener("click", e => { if (mode === "guide" && e.target.closest("#stage") && !e.target.closest("a")) e.stopPropagation(); }, true);
  window.addEventListener("wheel", e => { if (mode === "guide") e.stopPropagation(); }, true);
  const calm = $(".calmbtn"), held = () => { calm.setAttribute("aria-pressed", String(Look.calm)); calm.textContent = Look.calm ? "Let it move" : "Hold still"; };
  calm.addEventListener("click", () => { Look.set("calm", !Look.calm); Look.sky = "clock"; held(); }); matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", held);
  window.addEventListener("hashchange", turned);
  window.addEventListener("scroll", () => scrolled(), { passive: true });
  window.addEventListener("resize", () => scrolled(true));
  history.scrollRestoration = "manual"; held(); understood(); tasks(); habit(); offer(); pins(); lookback(); grown(); beside();
  if (SAMPLE.test(location.hash)) { at = 0; enter(); } else { if (location.hash.length > 1) go(location.hash); scrolled(true); }
  return { get mode() { return mode; }, H };
})();
