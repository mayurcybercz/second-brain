/* Habits in detail: each one is a tree that grows with its streak; press it for its months, weekdays and longest
   streaks. What is counted comes from habits.py, once with today open and once with it
   done, so a tick shows here at once. h(), now(), marks and the rest come from page.js. */
const MONTHS = "January February March April May June July August September October November December".split(" "), DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const shortDay = s => { const d = asDate(s); return `${d.getDate()} ${MONTHS[d.getMonth()].slice(0, 3)}`; };
const runNow = x => x.run[x.state === "done" ? 1 : 0], more = x => (x.more || [])[x.state === "done" ? 1 : 0] || { top: [], week: [], say: "" };
let monthsBack = 0;
/* a little taller every day: fast in the first weeks, then slower */
function tree(days, seed) {
  const g = Math.min(1, Math.log(1 + days) / Math.log(1 + 90)), high = 52 + 206 * g, y = 300 - high, w = 6 + 13 * g, el = (t, a) => { const e = document.createElementNS(SVG, t); for (const k in a) e.setAttribute(k, a[k]); return e; };
  const s = el("svg", { viewBox: "0 0 200 312", "aria-hidden": "true" }), dot = (x, y, r, cls) => el("circle", { cx: x.toFixed(1), cy: y.toFixed(1), r: r.toFixed(1), class: cls });
  s.append(el("ellipse", { cx: 100, cy: 300, rx: 32 + 44 * g, ry: 9, class: "under" }), el("path", { d: `M${100 - w} 300Q${100 - w * .5} ${300 - high * .3} ${100 - w * .4} ${y + 20}L${100 + w * .4} ${y + 20}Q${100 + w * .5} ${300 - high * .3} ${100 + w} 300Z`, class: "trunk" }));
  if (days < 4) { s.append(el("path", { d: `M100 ${y + 26}Q72 ${y + 16} 66 ${y - 8}Q96 ${y - 6} 100 ${y + 26}ZM100 ${y + 18}Q130 ${y + 8} 136 ${y - 16}Q104 ${y - 14} 100 ${y + 18}Z`, class: "leaf1" })); return s; }
  const r = 16 + 43 * g;
  s.append(dot(100 - r * .85, y + r * .75, r * .82, "leaf3"), dot(100 + r * .85, y + r * .7, r * .8, "leaf3"), dot(100, y + r * .1, r, "leaf2"), dot(100 - r * .3, y - r * .25, r * .55, "leaf1"));
  let z = [...seed].reduce((a, c) => a * 31 + c.charCodeAt(0) >>> 0, 7); const rnd = () => (z = z * 1664525 + 1013904223 >>> 0) / 4294967296;
  for (let i = 0; i < Math.min(34, Math.max(0, days - 13)); i++) { const a = rnd() * 6.28, d = Math.sqrt(rnd()) * r * 1.25; s.append(dot(100 + Math.cos(a) * d, y + 16 + Math.sin(a) * d * .8, 4, "bloom")); }        // in blossom after two weeks
  return s;
}
const inDays = x => runNow(x).now * (x.week ? 7 : 1);
function habitsView() {
  const all = D.day.habits.map(now), x = all.find(k => k.id === spot) || all[0];
  const sign = k => { const [n, what, under] = headline(k); return h("span", { class: "plate" }, h("b", null, n), h("small", null, what), h("small", null, under), h("strong", null, k.title)); };
  return h("div", { class: "habitsview" }, h("div", { class: "crumb" }, h("a", { class: "btn", href: "#daily" }, icon("left"), "Daily life"), h("h1", null, "Habits")),
    all.length ? h("div", { class: "grove" },
      h("div", { class: "trees" }, all.map(k => h("a", { href: "#habits/" + k.id, class: k.state === "done" && pressed === k.id ? "fresh" : null, "data-key": "g:" + k.id, "aria-current": k === x ? "true" : null }, tree(inDays(k), k.id), sign(k)))), detail(x))
      : h("p", { class: "empty lone" }, "No habits yet. Add one under Habits on Daily life, and a tree starts here."));
}
function detail(x) {
  const r = runNow(x), m = more(x), many = n => r.unit + (n === 1 ? "" : "s"), best = m.top[0], [n, what, under] = headline(x);
  const till = ([, a, b, on]) => on ? `since ${shortDay(a)}` : a === b ? shortDay(a) : `${shortDay(a)} to ${shortDay(b)}`;
  const fig = (b, s, cls) => h("div", { class: cls }, h("b", { class: "num" }, b), h("small", null, s));
  return h("section", { class: "slab dcard", id: "habit", "aria-label": x.title },
    h("header", null, h("div", null, h("h2", null, h("a", { href: "#note/" + x.id, title: "Open the note about this habit" }, x.title)), h("p", { class: "empty" }, x.week ? plural(x.week, "time") + " a week" : "Every day it is due", x.at && ", at " + x.at)), star(x), doneButton(x)),
    h("div", { class: "figs" }, r.now ? fig(r.now, many(r.now) + " in a row now", "big") : fig(n, r.best ? `${what}, ${under[0].toLowerCase() + under.slice(1)}` : what, "big"), r.now && best && fig(best[0], `longest, ${till(best)}`), m.share != null && fig(m.share + "%", "of the last 30 days")),
    h("p", { class: "said" }, m.say), months(x),
    h("h3", null, "Which days work"), m.week.length ? h("div", { class: "bars" }, m.week.map((p, i) => h("span", { class: i === m.low ? "low" : null, title: p == null ? `${DAYS[i]}: too few yet` : `${DAYS[i]}: ${p}%` }, h("em", null, p == null ? "" : p + "%"), h("u", { style: { height: (p || 0) * .52 + 2 + "px" } }), DAYS[i]))) : h("p", { class: "empty" }, "After two weeks this shows which weekdays go well."),
    m.top.length > 0 && [h("h3", null, "Longest streaks"), h("ul", { class: "runs" }, m.top.map(t => h("li", null, h("b", null, t[0], " ", many(t[0])), h("span", null, h("u", { style: { width: 100 * t[0] / best[0] + "%" } }), till(t)))))],
    x.tip && !(m.low != null && /fail most/.test(x.tip)) && h("p", { class: "said" }, x.tip));
}
/* three months at a time, back to where the record begins */
function months(x) {
  const today = new Date(), past = x.past || "", from = dayBefore(past.length - 1, D.today), seen = marks.get(x.id) || new Map(), LET = { d: "done", s: "skipped", m: "missed", p: "pending", ".": "none" }, begin = asDate(from);
  const state = day => seen.get(day) || LET[past[Math.round((asDate(day) - begin) / 864e5)]] || "none", most = (today.getFullYear() - begin.getFullYear()) * 12 + today.getMonth() - begin.getMonth();
  const shown = innerWidth <= 680 ? 2 : 3, at = Math.max(0, Math.min(monthsBack, most - shown + 1));
  const month = back => {
    const first = new Date(today.getFullYear(), today.getMonth() - back, 1), size = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate(), off = (first.getDay() + 6) % 7; let done = 0;
    const cells = Array.from({ length: size }, (_, i) => { const day = localDay(new Date(first.getFullYear(), first.getMonth(), i + 1)), s = day > TODAY ? "ahead" : state(day) === "pending" && day < TODAY ? "missed" : state(day); if (s === "done") done++; return h("i", { class: "cell " + s, title: `${i + 1} ${MONTHS[first.getMonth()]}: ${WORD[s]}` }); });
    return h("div", null, h("h4", null, MONTHS[first.getMonth()] + (first.getFullYear() === today.getFullYear() ? "" : " " + first.getFullYear())), h("div", { class: "mon", role: "img", "aria-label": `${done} days done` }, Array.from({ length: off }, () => h("i")), cells));
  };
  const turn = (by, label, name) => h("button", { class: "round", type: "button", "data-key": "m:" + name, "aria-label": label, title: label, disabled: by > 0 ? at + shown > most : at === 0, onclick: () => { monthsBack = at + by; refresh(); } }, icon(name));
  return h("div", null, h("div", { class: "monthshead" }, h("h3", null, "Day by day"), most >= shown && [turn(1, "Earlier", "left"), turn(-1, "Later", "right")]), h("div", { class: "months" }, Array.from({ length: shown }, (_, i) => month(at + shown - 1 - i))));
}
