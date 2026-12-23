/* The weekly review: one card at a time, one press each. What it asks comes from
   review.py; an answer is a click like any other, so it also works on the phone while the computer is away. The cards are laid
   out once when you start, so that they do not change under your hand; what you said stays with each. */
const Week = (() => {
  let deck = null, turnedAt = 0;
  const same = (a, ev) => a.id === ev.node && (a.text || "") === (ev.text || "");
  const STATUS = { plan: { pause: "on_hold", drop: "abandoned" }, goal: { pause: "paused", drop: "dropped" }, interest: { pause: "dormant", drop: "retired" }, habit: { pause: "paused", drop: "dropped" } };
  const upTo = w => longDay(asDate(w.at)), much = w => w.asks.length || w.sum.tasks || w.sum.new || w.sum.habits.length;

  /* an answer, laid over the data until the computer's own version comes; returns how to take it back */
  function lay(ev) {
    const w = D.week; if (!w || w.at !== ev.week) return () => {};
    const n = node.get(ev.node), was = { over: w.over, asks: w.asks }, before = n && { status: n.status, body: n.body }, off = [];
    if (!ev.node) { w.over = ev.state === "over"; if (!w.over && !w.asks) { w.asks = []; w.sum = { tasks: 0, before: 0, habits: [], new: 0 }; } return () => Object.assign(w, was); }
    if (w.asks) w.asks = w.asks.filter(a => !same(a, ev));
    const x = D.day.habits.find(x => x.id === ev.node), star = x && x.star;
    if (ev.text && (ev.state === "drop" || ev.state === "monday")) {
      for (let i = tasks.length; i--;) if (bare(tasks[i].raw) === bare(ev.text) && tasks[i].id === ev.node) off.push([i, tasks.splice(i, 1)[0]]);
      if (n && n.body && n.type === "worklist") n.body = n.body.split("\n").map(l => { const m = /^(\s*[-*] )\[ \] (.*)$/.exec(l); return !m || bare(m[2]) !== bare(ev.text) ? l : ev.state === "drop" ? `${m[1]}[-] ${m[2]}` : `${m[1]}[ ] ${m[2].replace(/\s*\bdue:\d{4}-\d{2}-\d{2}/, "")} due:${monday(ev.date)}`; }).join("\n");
    } else if (n && !ev.text) { const s = (STATUS[n.type] || {})[ev.state]; if (s) n.status = s; if (ev.state === "star" && x) x.star = true; }
    return () => { Object.assign(w, was); if (n) Object.assign(n, before); if (x) x.star = star; off.reverse().forEach(([i, t]) => tasks.splice(i, 0, t)); };
  }
  const monday = day => dayBefore(-(7 - (asDate(day).getDay() + 6) % 7), day);

  /* on Daily life, from Saturday until it is done */
  function invite() {
    const w = D.week;
    if (!LIVE || !w || w.over || !much(w)) return null;
    const left = deck && deck.at === w.at && deck.step ? deck.asks.filter(a => !deck.said.has(a.key)).length : w.asks.length;
    return h("section", { class: "slab weekcall" }, h("div", { class: "slabhead" }, h("h2", null, "Your week"), h("button", { class: "plus", type: "button", "data-key": "w:off", "aria-label": "Not this week", title: "Not this week", onclick: skip }, icon("close"))),
      h("p", null, `Up to ${upTo(w)}. `, left ? `${plural(left, "question")}, one press each.` : "Nothing to decide this time."), h("a", { class: "btn main", href: "#week" }, deck && deck.at === w.at && deck.step ? "Go on" : "Look back"));
  }
  const close = state => { if (state === "over") deck = null; return click({ do: "week", week: D.week.at, state }); };
  function skip() {
    if (copyOnly()) return;
    close("over"); if (view === "week") location.hash = "daily";
    tell([{ say: `Skipped. The next one opens on ${longDay(asDate(D.week.next))}`, back: () => { close("open"); again(); } }]);
  }

  function weekView() {
    const w = D.week, top = h("div", { class: "crumb" }, h("a", { class: "btn", href: "#daily" }, icon("left"), "Daily life"), h("h1", null, "Your week"));
    if (w && !w.over && w.sum && (!deck || deck.at !== w.at)) deck = { at: w.at, next: w.next, asks: w.asks, sum: w.sum, old: w.old, step: 0, said: new Map(), turned: true };
    if (!w || !deck || deck.at !== w.at) return h("div", { class: "weekview" }, top, h("div", { class: "one" }, h("div", { class: "deck" }, card(scene("hills"), "That’s it for this week.", w && [`The next one opens on ${longDay(asDate(w.next))}.`], [h("a", { class: "btn main", href: "#daily" }, "Back to Daily life")]))));
    const all = deck.asks.length + 2, s = Math.min(deck.step, all - 1), ask = deck.asks[s - 1];
    const now = s === 0 ? first(w) : ask ? question(ask) : last();
    if (deck.turned) { now.classList.add("turned"); deck.turned = false; }
    return h("div", { class: "weekview" }, top, h("div", { class: "one" },
      h("div", { class: "steps" }, h("div", { "aria-hidden": "true" }, Array.from({ length: all }, (_, i) => h("i", { class: i <= s ? "on" : null }))), h("span", { role: "status" }, s === 0 ? `Up to ${upTo(deck)}` : ask ? `Question ${s} of ${deck.asks.length}` : "Finished"),
        s > 0 && h("button", { class: "round", type: "button", "aria-label": "The card before", title: "The card before", "data-key": "w:back", onclick: () => go(s - 1) }, icon("left"))),
      h("div", { class: "deck" }, s < all - 1 && h("span", { class: "under", "aria-hidden": "true" }), now)));
  }
  const card = (head, title, body, answers) => h("section", { class: "wcard" }, h("div", { class: "head" }, head), h("div", { class: "body" }, h("h2", null, title), body, h("div", { class: "answers" }, answers)));
  const press = (i, label, fn, main) => h("button", { class: "btn" + (main ? " main" : ""), type: "button", "data-key": "w:" + i, onclick: () => { if (performance.now() - turnedAt > 350) fn(); } }, label);      // a double press must not answer the next one too
  function go(step) { deck.step = step; deck.turned = true; turnedAt = performance.now(); refresh(); const t = $(".weekview .answers .btn", main); if (t && innerWidth > 680) t.focus({ preventScroll: true }); if (innerWidth <= 680) scrollTo(0, 0); }

  function first() {
    const { tasks: n, before, habits, new: made } = deck.sum, more = n - before, k = deck.asks.length;
    const than = !before ? "" : more > 0 ? `, ${more} more than the week before` : more < 0 ? `, ${-more} fewer than the week before` : ", as many as the week before";
    const row = (b, small) => h("div", null, h("b", { class: "num" }, b), h("small", null, small));
    return card(scene("hills"), n ? `${plural(n, "task")} done${than}.` : "No tasks ticked this week.",
      h("div", { class: "sumrow" }, habits.map(([t, d, due]) => row(`${d}/${due}`, t)), made > 0 && row(made, made === 1 ? "new note" : "new notes")),
      [press(0, k ? `Start, ${plural(k, "question")}` : "Go on", () => go(1), true), press(1, "Not this week", skip)]);
  }
  function question(a) {
    const n = node.get(a.id), x = D.day.habits.find(x => x.id === a.id), said = deck.said.get(a.key), at = deck.asks.indexOf(a) + 1;
    const head = a.kind === "habit" && x ? h("div", { class: "yard" }, tree(inDays(now(x)), x.id)) : a.kind === "task" ? scene("desk") : Pics.face(n, sceneOf(n || {}));
    const why = h("p", null, a.why, " ", a.kind !== "task" && n && h("a", { href: "#note/" + a.id }, "Open the note"));
    if (said) return card(head, a.title, [why, h("p", { class: "said" }, `You said: ${said}`)], [press(0, "Next", () => go(at + 1), true), press(1, "Change it", async () => { deck.said.delete(a.key); refresh(); if (!await click({ do: "week", week: deck.at, node: a.id, text: a.text, state: "back" })) { deck.said.set(a.key, said); refresh(); } })]);
    if (deck.typing === a.key) return card(head, a.title, [why, stepForm(a)], [press(1, "Not now", () => { deck.typing = null; refresh(); })]);
    return card(head, a.title, why, a.answers.map(([state, label], i) => press(i, label, () => state === "step" ? step(a) : reply(a, state, label), i === 0)));
  }
  function reply(a, state, label) {
    if (copyOnly()) return;
    const at = deck.asks.indexOf(a) + 1; deck.said.set(a.key, label);
    click({ do: "week", week: deck.at, node: a.id, text: a.text, state }).then(ok => { if (!ok) { deck.said.delete(a.key); go(at); } });
    go(at + 1);
  }
  /* a goal that has no plan yet: its first step becomes a task for today */
  function step(a) { deck.typing = a.key; refresh(); $(".wcard input", main).focus(); }
  function stepForm(a) {
    const input = h("input", { type: "text", "data-key": "w:step", maxlength: 300, placeholder: "The first small step", "aria-label": "The first small step", autocomplete: "off" });
    return h("form", { class: "adder", onsubmit: e => { e.preventDefault(); const text = input.value.trim(); if (!text || copyOnly()) return; deck.typing = null; click({ do: "add", text }); reply(a, "keep", `Yes. First step: ${text}`); } }, input, h("button", { class: "btn main", type: "submit" }, "Add to today"));
  }
  function last() {
    const o = deck.old, n = o && node.get(o.id);
    const done = press(0, "Done", () => { if (copyOnly()) return; const next = deck.next; close("over"); location.hash = "daily"; tell([{ say: `Done. The next one opens on ${longDay(asDate(next))}` }]); }, true);
    return n ? card(Pics.face(n, sceneOf(n)), "That’s it for this week.", h("p", null, "One from a while ago: ", h("a", { href: "#note/" + n.id }, n.title), `. You last touched it ${ago(o.since)}. Does it fit anything you are doing now?`), [done, h("a", { class: "btn", href: "#note/" + n.id }, "Open it")])
      : card(scene("hills"), "That’s it for this week.", h("p", null, `The next one opens on ${longDay(asDate(deck.next))}.`), [done]);
  }
  return { view: weekView, invite, lay };
})();
