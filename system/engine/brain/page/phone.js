/* The page as an app on the owner's phone. It comes over the private link from the computer (phone.py), shows the last copy
   while the computer is out of reach, and lets things you do wait until it is back. Private text is only stored here locked,
   and so are changes to it (lockbox.js): the PIN opens one note at a time, and it leaves the screen when the time is up.
   h(), icon(), say() and the rest come from page.js, so call them only inside functions. */
const Phone = (() => {
  const LONG = { ask: 100, change: 75, filed: 170, backup: 170, data: 20, keep: 20, picture: 120 };           // seconds to wait for each
  let queue = [], copyOf = null, away = false, keeping = 0, worker = null, install = null, started = false, misses = 0;
  let boxed = false, wanted = false, loaded = null;       // are private notes in the copy; was the PIN just given so that they come; what the note in the editor was like
  const opened = new Map();                               // changes to private notes that the PIN opened, in Sync
  const newId = () => crypto.randomUUID();
  const waitingNow = () => queue.filter(x => !x.sent), undecided = () => waitingNow().filter(x => x.where === "edit" && x.failed);
  const standalone = () => matchMedia("(display-mode: standalone)").matches;

  /* ---- talking to the computer */
  async function call(where, what) {
    const f = await fetch("/" + where, { ...(what === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(what) }), signal: AbortSignal.timeout(1000 * (LONG[where.split("/")[0]] || 12)) });
    if (f.status === 401) { unpaired(); return { ok: false, pair: true, why: "this phone is not connected any more" }; }
    if (f.status >= 500) throw new Error("away");         // Tailscale answers, but the brain on the computer does not, or stumbled: try again
    const r = await f.json();
    reached(true);
    for (const k of ["why", "say"]) if (typeof r[k] === "string") r[k] = r[k].replace(/this computer/g, "your computer");
    return r;
  }
  /* what touches a private note goes straight to the computer. Without the computer it waits here too, but locked */
  const hot = x => x.do === "open" || x.do === "own" || (/^(tick|add)$/.test(x.do) && x.node && node.has(x.node) && node.get(x.node).sens);
  async function send(where, what) {
    if (where === "add" || (where === "click" && !hot(what)) || (where === "picture" && what.do === "add" && !(what.node && node.has(what.node) && node.get(what.node).held))) {
      const id = what.id || newId(), at = new Date().toISOString(), x = { id, where, what: { ...what, id, at: what.at || at }, at };
      for (let tries = 0; ; tries++) {
        await Waiting.put(x);
        const r = (await flush(id)).get(id);
        if (!r) { if (where === "picture") Pics.lay(x); try { await worker?.sync?.register("send"); } catch { /* the page sends it later */ } return { ok: true, waiting: true, id }; }
        if (!r.locked || tries) return r;
        if (!await Pin.ask(r.locked)) return { ok: false, why: "It needs your PIN." };
      }
    }
    const [, kind, nid] = /^(note|private)\/(.+)$/.exec(where) || [], here = () => kind === "note" ? local(nid) : unboxed(nid);
    if (nid && waitingNow().some(x => x.where === "edit" && !x.failed && x.what.node === nid)) await flush();      // the computer gets your last version first
    // the page may only think that the computer is away: for what is not on this phone, ask it first
    if (nid && away && node.has(nid) && (boxed || !secret(node.get(nid)))) return here();
    if (where === "edit") what = { ...what, id: newId() };                      // the same change, however often it is sent
    for (let tries = 0; ; tries++) {
      let r;
      try { if (away && /^(edit|click)$/.test(where)) throw new Error("away"); r = await call(where, what); }
      catch { reached(false); if (nid && node.has(nid)) return here(); if (where === "edit") return hold(what); if (where === "click" && /^(tick|add)$/.test(what.do)) return holdClick(what); return { ok: false, away: true, why: "your computer can't be reached right now" }; }
      if (kind === "note" && r.ok) loaded = { ...r.note, body: null };
      if (!r.locked || tries) return r;
      if (!await Pin.ask(r.locked)) return { ok: false, why: NEEDS };
    }
  }
  /* ---- changing a note without the computer: it is edited here, and waits like everything else */
  const NEEDS = "it needs your PIN", AWAY = "your computer can't be reached right now";
  const secret = n => n.sens || n.cov || n.hid || Pin.shows(n.id);        // also while its text is shown
  async function local(id) {
    const n = node.get(id), x = secret(n) ? await inside(id) : { title: n.title, body: n.body || "", was: n.was, private: false };
    if (x.why) return { ok: false, away: true, why: x.why };
    if (!x.was) return { ok: false, away: true, why: "this one can only be changed while your computer can be reached" };
    const note = { id, type: n.type, status: n.status, area: n.area || "", board: n.board, tags: n.tags || [], often: n.often || null, ...x, statuses: (D.statuses || {})[n.type] || [] };
    loaded = { ...note, body: null };
    return { ok: true, note };
  }

  /* ---- private notes without the computer: they are in the copy, locked, and the PIN is the key */
  async function unlock(pin, what) {
    if (away && boxed) return Box.unlock(pin, what);
    const mine = node.has(what) ? Box.take(pin, what).catch(() => null) : null;      // the same PIN opens the copy too, should the computer go away now
    let r; try { r = await call("unlock", { pin, for: what }); } catch { reached(false); return Box.unlock(pin, what); }
    await mine;
    if (!r.ok) Box.shut(what); else if (!boxed) { wanted = true; keepSoon(); }
    return r;
  }
  async function key(id) {                                  // says why not, or nothing when it is open
    if (Box.has(id)) return;
    if (!await Box.there()) return "your computer can't be reached, and your private notes are not on this phone yet. Switch on Tailscale and open one with your PIN: from then on they are";
    if (!await Pin.ask(id)) return NEEDS;
    if (!Box.has(id)) return "the copy on this phone still has your older PIN. Try again in a moment, with your computer in reach";
  }
  const lastEdit = id => queue.filter(x => x.where === "edit" && x.what.node === id && !x.failed).at(-1);
  /* a private note's text and what changing it takes, with your last change on top of it */
  async function inside(id) {
    const why = await key(id); if (why) return { why };
    const n = node.get(id), x = lastEdit(id), base = await Box.note(id, id), mine = x && (x.what.sealed ? await Box.change(x.what, id) : x.what);
    if (!base && !mine) return { why: "this one can only be opened while your computer can be reached" };
    const all = { title: n.title, was: n.was, private: !!n.sens, ...base, ...(mine ? { ...mine.set, title: mine.title, body: mine.text, was: mine.was, prev: x.id } : {}) };
    // what you ticked or added since, outside the note
    const mineToo = y => y.where === "click" && !y.failed && (!x || y.at > x.at) && (y.what.node === id ? /^(tick|add)$/.test(y.what.do) : id === D.day.page && !y.what.node && y.what.do === "tick" && y.what.date === D.today);
    for (const { what: w } of queue.filter(mineToo)) all.body = w.do === "add" ? withLine(all.body, w.text) : withTick(all.body, w.text, w.state === "done", stamp(n, w)) ?? all.body;
    return all;
  }
  const stamp = (n, w) => n.type === "day" ? null : w.date;               // a list says when something was done, a day page needs no date
  async function unboxed(id) { const x = await inside(id); return x.why ? { ok: false, away: true, why: x.why } : { ok: true, body: x.body, for: id, pics: await Pics.unlocked(id, x.pics) }; }
  /* a change to a private note waits locked. It takes in what already waited for the same note */
  async function holdLocked(what) {
    const id = what.node, why = await key(id); if (why) return { ok: false, away: true, why };
    const old = lastEdit(id), on = old && (!old.sent || (loaded && loaded.id === id && loaded.prev === old.id));
    const was = on && (old.what.sealed ? await Box.change(old.what, id) : old.what);
    const edit = { id: what.id, node: id, title: what.title, text: what.text, set: was && !old.sent ? { ...was.set, ...what.set } : what.set, was: was ? was.was : what.was, base: was ? old.sent ? was.text : was.base : what.base, ...(was ? { prev: old.id } : {}) };
    const x = { id: edit.id, where: "edit", what: await Box.lock(edit, id), at: new Date().toISOString() };
    await Waiting.hold(x); queue = await Waiting.all(); layEdit(x.what); Pin.now(id, edit.text); draw();
    try { await worker?.sync?.register("send"); } catch { /* the page sends it later */ }
    return { ok: true, waiting: true };
  }
  /* a task ticked or added on a private list */
  async function holdClick(what) {
    const n = node.get(what.node), x = await inside(what.node); if (x.why) return { ok: false, away: true, why: x.why };
    const text = what.do === "add" ? withLine(x.body, what.text) : withTick(x.body, what.text, what.state === "done", stamp(n, what));
    if (text === null || !x.was) return { ok: false, away: true, why: "this one can only be changed while your computer can be reached" };
    loaded = { ...x, id: what.node, body: null };
    return holdLocked({ id: what.id, node: what.node, was: x.was, title: x.title, text, set: {}, ...(n.type === "day" ? { base: x.body } : {}) });
  }
  async function hold(what) {
    const n = node.get(what.node);
    if (!n) return { ok: false, away: true, why: AWAY };
    // only what you changed: it may arrive much later, and must not undo what was changed on the computer meanwhile
    const from = loaded && loaded.id === what.node ? loaded : { ...n, private: !!n.sens }, set = {};
    const now = { area: from.area || "", board: from.board, status: from.status, tags: from.tags || [], often: from.often, private: !!from.private };
    for (const k in now) if (what.set && k in what.set && JSON.stringify(what.set[k]) !== JSON.stringify(now[k])) set[k] = what.set[k];
    what = { ...what, set };
    if (secret(n) || set.private || isPrivate(what.text)) return holdLocked(what);
    await Waiting.hold({ id: what.id, where: "edit", what, at: new Date().toISOString() });
    queue = await Waiting.all(); layEdit(what); draw();
    try { await worker?.sync?.register("send"); } catch { /* the page sends it later */ }
    return { ok: true, waiting: true };
  }
  /* your version, laid over the copy on this phone */
  function layEdit({ node: id, title, text, set = {}, sealed }) {
    const n = node.get(id); if (!n) return;
    if (sealed) {                                         // only the PIN shows what it says
      Object.assign(n, { title: title.trim().replace(/\s+/g, " "), updated: localDay(new Date()), over: true, sens: true, cov: true });
      const e = index.find(e => e.n === n); if (e) { e.t = n.title.toLowerCase(); e.b = ""; }
      for (const k of ["body", "hid", "total", "done"]) delete n[k];
      return;
    }
    const boxes = text.match(/^\s*[-*] \[[ xX]\]/gm) || [];
    n.over = true;                                        // not what the computer has
    Object.assign(n, { title: title.trim().replace(/\s+/g, " "), body: text.replace(/^\n+|\n+$/g, ""), updated: localDay(new Date()), total: boxes.length || undefined, done: boxes.filter(b => /[xX]\]$/.test(b)).length || undefined },
      set.area ? { area: set.area } : {}, set.board ? { board: set.board } : {}, set.status ? { status: set.status } : {}, set.tags ? { tags: set.tags } : {}, set.often ? { often: set.often } : {});
    const e = index.find(e => e.n === n), x = D.day.habits.find(x => x.id === id);
    if (e) Object.assign(e, { t: n.title.toLowerCase(), b: n.body.toLowerCase(), g: (n.tags || []).join(" ").toLowerCase() });
    if (x) x.title = n.title;
  }
  async function flush(mine) {
    const was = queue, { said, stop } = await Waiting.send();
    queue = await Waiting.all();
    for (const [id, r] of said) {
      const x = queue.find(x => x.id === id) || was.find(x => x.id === id), n = x && x.what.node && node && node.get(x.what.node);
      if (r.hash && n) n.was = r.hash;
      if (r.ok || id === mine || !x) continue;
      if (x.where === "edit") say(x.clash ? `“${x.what.title}” was also changed on your computer. Choose in Sync which one to keep.` : `Your change to “${x.what.title}” was not taken. Look in Sync.`);
      else if (x.where === "click") say("One tick could not be saved: " + r.why + ".");
    }
    if (D && [...said.values()].some(r => !r.ok)) {       // what is on the page is still your version: the computer's has to be fetched
      countWaits(); version = null;
      if (view && !midway()) await again();
    }
    if (stop === "pair") unpaired(); else if (stop) reached(false); else if (said.size) reached(true);
    if (said.size) keepSoon();
    draw();
    return said;
  }

  /* ---- in reach or not */
  function reached(yes) {
    misses = yes ? 0 : misses + 1;
    const now = !yes;
    if (now === away) return;
    away = now; draw();
    if (!away && started) { flush(); again(); }
  }
  /* the line on top: which copy this is, and what still waits */
  function draw() {
    const bar = $(".reach"); if (!bar) return;
    const u = undecided().length, n = waitingNow().length - u, at = copyOf && new Date(copyOf), day = at && localDay(at) === localDay(new Date()) ? "" : at && ` on ${at.toLocaleDateString("en-GB", { day: "numeric", month: "short" })}`;
    const wait = n ? plural(n, "thing") + (n === 1 ? " waits" : " wait") + " for your computer." : "";
    bar.textContent = [away ? `Your computer is out of reach.${at ? ` This is the copy from ${pad(at.getHours())}:${pad(at.getMinutes())}${day}${D && D.box ? "" : ", without private notes"}.` : ""}` : "", wait, u ? `${plural(u, "note")} changed in two places: choose in Sync.` : ""].filter(Boolean).join(" ");
    bar.hidden = !bar.textContent;
  }

  /* ---- the data: live from the computer, or the last copy */
  function use(data, kept) {
    take(data); copyOf = kept || null; opened.clear();
    for (const x of queue) if (!x.failed && (kept || !x.sent)) x.where === "click" ? lay(x.what) : x.where === "edit" ? layEdit(x.what) : x.where === "picture" && Pics.lay(x);      // what you did stays done
  }
  async function again(extra = {}) {
    let r = null;
    try { r = await call("data"); } catch { reached(false); }
    if (r && r.data) {
      if (r.code !== document.documentElement.dataset.code) renew();
      use(r.data); version = r.v; keepSoon(); await Pin.renew();
      view ? refresh() : route();
    }
    draw();
    if (extra.told) tell(extra.told);
    return !!(r && r.data);
  }
  function keepSoon() {
    clearTimeout(keeping);
    keeping = setTimeout(async () => {
      try {
        const from = Date.now(), r = await call("keep");
        if (!r.data) return;
        await Waiting.keep({ data: r.data, at: from }); boxed = !!r.data.box;
        Pics.keep(r.data).catch(() => {});                 // the rest the next time
        if (boxed) $(".slab.once")?.remove();
        if (boxed && wanted) { wanted = false; say("Your private notes are on this phone now, locked with your PIN."); if (!midway()) refresh(); }
        for (const x of await Waiting.all()) if (x.sent && x.sent < from) await Waiting.drop(x.id);
        queue = await Waiting.all();
      } catch { /* the older copy stays */ }
    }, 1500);
  }
  /* the computer has a newer version of the app: the worker fetches it, and the page opens again when you are not busy */
  let renewing = false;
  async function renew() {
    if (renewing || !worker) return;
    renewing = true;
    let gone = false;
    const go = () => { if (gone) return; if (midway()) { setTimeout(go, 3000); return; } gone = leaving = true; location.reload(); };
    navigator.serviceWorker.addEventListener("controllerchange", go, { once: true });
    try {
      await worker.update();
      const old = document.documentElement.dataset.code;                       // the worker was renewed before this page looked: open again, once
      if (!worker.installing && !worker.waiting && sessionStorage.getItem("renewed") !== old) { sessionStorage.setItem("renewed", old); go(); }
    } catch { renewing = false; }
  }
  async function look() {
    if (document.hidden || !started) return;
    try {
      const r = await call("v");
      if (r.pair) return;
      if (r.code !== document.documentElement.dataset.code) renew();
      if (waitingNow().length) await flush();
      if (wanted) keepSoon();                             // it did not come through the last time
      if (r.v !== version && !midway()) again();
    } catch { reached(false); }
  }

  /* ---- connecting this phone, once */
  let gate = null;
  function unpaired() {
    if (gate) return;
    Waiting.wipe(); Pics.wipe(); Box.shut(); boxed = started = false;
    gate = h("section", { class: "gate" }, scene("lake"), h("div", { class: "gatebody" }));
    document.body.append(gate); askCode();
  }
  function askCode(why, code) {
    const input = h("input", { type: "text", inputmode: "numeric", autocomplete: "one-time-code", maxlength: 7, "aria-label": "The code", placeholder: "000 000" }), warn = h("p", { class: "warn", role: "alert" }, why);
    const go = h("button", { class: "btn main", type: "submit" }, "Connect");
    const form = h("form", { onsubmit: async e => {
      e.preventDefault(); go.disabled = true; go.textContent = "Connecting…"; warn.textContent = "";
      let r; try { r = await (await fetch("/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code: input.value }), signal: AbortSignal.timeout(30000) })).json(); } catch { r = { why: "your computer can't be reached. Is Tailscale on?" }; }
      if (r.ok) { gate.remove(); gate = null; begin(true); return; }
      go.disabled = false; go.textContent = "Connect"; warn.textContent = r.why[0].toUpperCase() + r.why.slice(1) + "."; input.select();
    } }, input, go);
    $(".gatebody", gate).replaceChildren(h("h1", null, "Connect this phone"), h("p", null, "On your computer, open your brain, go to Sync and press Connect a phone. Then type the code it shows, or scan its picture with your camera."), form, warn);
    if (code) { input.value = code; form.requestSubmit(); }
  }

  /* ---- what the phone adds to the page */
  const words = x => x.where === "add" ? x.what.text.split("\n")[0].slice(0, 120) : x.where === "edit" && !x.failed ? `“${x.what.title}”, changed` : x.where === "picture" ? `${x.what.pics.length > 1 ? plural(x.what.pics.length, "picture") : "A picture"}${x.what.node && node.has(x.what.node) ? ` for “${node.get(x.what.node).title}”` : ""}` : null;
  /* takes something off the waiting list; one press brings it back */
  async function drop(x, said) {
    await Waiting.drop(x.id); await reload();
    say(h("span", { class: "told" }, said, h("button", { type: "button", onclick: async e => { e.currentTarget.closest(".toast").remove(); await Waiting.put(x); await reload(); if (!away && !x.failed) flush(); } }, "Undo")), 14000);
  }
  async function reload() {                               // shows everything as it is without, or again with, what was just taken off
    queue = await Waiting.all();
    if (!away && await again()) return;
    const c = await Waiting.copy(); if (c) use(c.data, c.at);
    refresh(); draw();
  }
  /* private notes come to the phone with the PIN: the computer can only lock them when it is given (it never keeps it) */
  function first() {
    const box = h("section", { class: "slab once" }, h("h2", null, "Private notes on this phone"));
    if (away) box.append(h("p", { class: "empty" }, "They are not here yet. Switch on Tailscale, with your computer on, and type your PIN here once."));
    else if (wanted) box.append(h("p", { class: "empty" }, "They are on their way. Keep this open for a moment."));
    else box.append(h("p", { class: "empty" }, "Type your PIN once, and they open here without your computer too."), h("button", { class: "btn main", type: "button", onclick: async () => { if (!await Pin.ask("copy")) return; Pin.close("copy"); if (view) refresh(); } }, "Type your PIN"));
    return box;
  }
  /* on Daily life: what still waits, private notes that are not here yet, and the offer to install */
  function slab() {
    const list = waitingNow().filter(x => words(x)), out = [];
    if (list.length) out.push(h("section", { class: "slab waits" }, h("h2", null, "Waiting for your computer"), list.map(x => h("div", { class: "line" }, icon("sync"), h("span", null, words(x), x.failed && h("small", { class: "late" }, "Not taken: " + x.failed)),
      h("button", { class: "round", type: "button", "aria-label": "Don't send this", title: "Don't send this", onclick: () => drop(x, "Not sent.") }, icon("close"))))));
    if (!boxed) out.push(first());
    if (install && !standalone()) out.push(h("section", { class: "slab" }, h("h2", null, "Put it on your home screen"), h("p", { class: "empty" }, "Then it opens like any app, and you can share to it from other apps."),
      h("button", { class: "btn main", type: "button", onclick: async () => { const e = install; install = null; e.prompt(); await e.userChoice; refresh(); } }, "Install")));
    return out;
  }
  /* on Sync: a note that changed here and on the computer. Nothing is overwritten until you choose */
  function clashes() {
    return undecided().map(x => {
      const locked = !!x.what.sealed, edit = locked ? opened.get(x.id) : x.what;
      const n = node.get(x.what.node), gone = !n || n.arch, mine = edit ? edit.text : null, loading = n && n.over, theirs = n && !loading && (!(n.cov || locked) || (edit && (Pin.shows(n.id) || !n.cov && !n.hid))) ? n.body || "" : null;
      const why = gone ? "You changed this note on your phone, but on your computer it is not there any more." + (locked ? " Look at it here, and copy what you still need." : "") : n.cov && !locked ? "You changed this note on your phone. On your computer it is private now." : x.clash ? "You changed this note on your phone, and it also changed on your computer. Which one do you want to keep?" : `Your change was not taken: ${x.failed}.`;
      const act = (label, f, main) => h("button", { class: "btn" + (main ? " main" : ""), type: "button", onclick: async e => { const all = e.currentTarget.parentNode.querySelectorAll("button"); all.forEach(b => b.disabled = true); await f(); all.forEach(b => b.disabled = false); } }, label);
      return h("section", { class: "prop clash" }, h("h2", null, `“${x.what.title}”`), h("p", { class: "empty" }, why),
        !edit && h("div", { class: "decide" }, h("button", { class: "btn", type: "button", onclick: () => show(x) }, icon("lock"), gone ? "Show what you wrote" : "Show both")),
        h("div", { class: "decide" }, !(gone && locked) && act(gone ? "Add it as a new note" : "Keep this phone's", () => keepMine(x, gone), true), act(gone ? "Let it go" : "Keep the computer's", () => drop(x, gone ? "Let go." : "The computer's version stays."))),
        edit && h("div", { class: "sides" }, h("div", null, h("h3", null, "On this phone"), h("div", null, theirs === null || gone ? mine : diff(mine, theirs))), theirs !== null && !gone && h("div", null, h("h3", null, "On your computer"), h("div", null, n.title !== edit.title && h("b", null, n.title, h("br")), diff(theirs, mine)))),
        loading && h("p", { class: "empty" }, away ? "The computer's version shows here when your computer can be reached." : "Fetching the computer's version…"));
    });
  }
  /* a private note that changed in two places: both versions, after the PIN */
  async function show(x) {
    const id = x.what.node, why = await key(id), n = node.get(id);
    if (why) { if (why !== NEEDS) say(why[0].toUpperCase() + why.slice(1) + "."); return null; }
    const edit = await Box.change(x.what, id);
    if (!edit) { say("This was locked with an older PIN and can't be opened any more."); return null; }
    if (n && (n.cov || n.hid) && !n.arch) await Pin.reveal(n);
    opened.set(x.id, edit); Pin.cover("edit:" + x.id, id, () => opened.delete(x.id));
    if (view === "sync") refresh();
    return edit;
  }
  async function keepMine(x, gone) {
    if (away) { say("Your computer has to be in reach for this."); return; }
    const edit = x.what.sealed ? opened.get(x.id) || await show(x) : x.what;
    if (!edit) return;
    let r;
    if (gone) r = await send("add", { text: edit.title + "\n" + edit.text });
    else {
      const now = await send("note/" + x.what.node);
      r = now.ok && now.note ? await send("edit", { ...edit, was: now.note.was, over: true, prev: undefined }) : now;
    }
    if (!r.ok) { if (!/needs your PIN/.test(r.why)) say("Not saved: " + r.why.replace(/\.$/, "") + "."); return; }
    await Waiting.drop(x.id); queue = await Waiting.all();
    again({ told: [{ say: gone ? "Added again." : "This phone's version is saved. The other one stays in your brain's history." }] });
  }
  /* on Sync */
  function about() {
    const at = copyOf ? new Date(copyOf) : null;
    return h("section", { class: "prop off" }, h("h2", null, "This phone"),
      h("p", { class: "empty" }, "It keeps a copy of your notes, today's tasks and your habits for when your computer is out of reach. " + (boxed ? "Private notes and day pages are locked in it, and your PIN opens them. One that holds a password or the like stays on your computer." : "Private notes and day pages are not in it yet: type your PIN on Daily life while your computer can be reached, and from then on they are, locked.")),
      h("div", { class: "decide" }, h("button", { class: "btn", type: "button", onclick: async () => {
          if (!confirm("Disconnect this phone? Its copy of your brain is removed. You need a new code from your computer to come back.")) return;
          const r = await send("forget", {}); if (r.ok) unpaired(); else say("Not disconnected: " + r.why + ".");
        } }, "Disconnect this phone")));
  }
  /* the bar at the bottom, in reach of a thumb */
  function dock() {
    const bar = h("nav", { class: "dock", "aria-label": "Views" }), tab = (name, pic, label) => { const a = $(`[data-tab="${name}"]`), count = $(".count", a); a.replaceChildren(...[icon(pic), h("span", null, label), count].filter(Boolean)); return a; };
    bar.append(tab("daily", "day", "Daily life"), tab("brain", "head", "Brain"), $(".adding"), tab("map", "web", "Mind map"), tab("sync", "sync", "Sync"));
    $(".top .tabs").remove(); document.body.append(bar);
    $(".top").after(h("p", { class: "reach", role: "status", hidden: true }));
  }

  /* ---- starting */
  async function begin(fresh) {
    const kept = await Waiting.copy().catch(() => null); boxed = !!(kept && kept.data.box); queue = await Waiting.all().catch(() => []);
    const live = again(), first = kept && !fresh ? await Promise.race([live, new Promise(r => setTimeout(r, 900, "slow"))]) : await live;
    if (gate) return;
    if (first !== true && !view) {
      if (kept) { use(kept.data, kept.at); route(); draw(); }
      else { main.replaceChildren(h("div", { class: "allclear" }, scene("lake"), h("h1", null, "Your computer is out of reach"), h("p", null, "The first time, it has to be on. Check that Tailscale is switched on here, and that your brain is open on your computer."), h("button", { class: "btn main", type: "button", onclick: () => begin() }, "Try again"))); setTimeout(() => { if (!view && !gate) begin(); }, 4000); return; }
    }
    if (started) return;
    started = true; Pin.start();
    if (location.hash === "#shared") { history.replaceState(null, "", "#daily"); route(); say(waitingNow().length && away ? "Kept on this phone. It goes to your computer when it is back." : "Added. It is finding its place."); }
    if (location.hash === "#pick") { history.replaceState(null, "", "#daily"); route(); }
    if (location.hash === "#missed") { history.replaceState(null, "", "#daily"); say("That share didn't come through. Please share it once more."); }
    flush(); pick();
  }
  /* pictures that another app shared: which note do they belong to? They stay until you choose, or close this */
  let picking = false;
  async function pick() {
    const s = picking ? null : await Waiting.shared().catch(() => null); if (!s) return;
    picking = true;
    const urls = s.files.map(f => URL.createObjectURL(f)), many = urls.length > 1;
    const words = h("input", { type: "text", maxlength: 300, placeholder: "A name, if you like", "aria-label": "A name for it, if you like", autocomplete: "off", value: s.text.replace(/\s+/g, " ") });
    const find = h("input", { type: "search", placeholder: "Find a note", "aria-label": "Find a note", autocomplete: "off", oninput: () => list() }), rows = h("div", { class: "rows" }), own = h("button", { class: "btn main", type: "submit" }, many ? "One new card" : "A new card");
    const may = D.nodes.filter(n => !n.raw && !n.arch && !D.hidden.includes(n.type)).sort((a, b) => (b.updated || "").localeCompare(a.updated || ""));
    const list = () => { const q = find.value.trim().toLowerCase().split(/\s+/), hit = may.filter(n => q.every(w => n.title.toLowerCase().includes(w))); rows.replaceChildren(...hit.slice(0, 25).map(n => h("button", { type: "button", onclick: () => go({ node: n.id }) }, h("span", { class: "pic" }, n.held ? icon("lock") : Pics.face(n, sceneOf(n), true)), h("span", null, n.title, n.sens && icon("lock", "Private")))), hit.length ? "" : h("p", { class: "empty" }, "No note is called that.")); };
    const go = async to => {
      box.inert = true; say(many ? "Adding your pictures…" : "Adding your picture…");
      const p = await Pics.ready(s.files), ok = p.length && await Pics.put(p, to);
      box.inert = false;
      if (ok || !p.length) { await Waiting.share(null); box.close(); }
    };
    const box = h("dialog", { class: "pick", "aria-label": "Where should it go?", oncancel: () => Waiting.share(null), onclose: () => { picking = false; urls.forEach(u => URL.revokeObjectURL(u)); box.remove(); } },
      h("div", { class: "slabhead" }, h("h2", null, many ? `Where should these ${urls.length} pictures go?` : "Where should this picture go?"), h("button", { class: "round", type: "button", "aria-label": "Don't add it", title: "Don't add it", onclick: async () => { await Waiting.share(null); box.close(); } }, icon("close"))),
      h("div", { class: "pickpics" }, urls.map(u => h("img", { src: u, alt: "" }))),
      h("form", { class: "adder", onsubmit: e => { e.preventDefault(); go({ text: words.value.trim() }); } }, words, own), h("h3", null, "Or on a note"), find, rows);
    list(); document.body.append(box); box.showModal(); own.focus();
  }
  function start() {
    dock();
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").then(r => { worker = r; }).catch(() => {});
    navigator.storage?.persist?.().catch(() => {});       // so Android doesn't clear what waits
    addEventListener("beforeinstallprompt", e => { e.preventDefault(); install = e; if (view === "daily" && !midway()) refresh(); });
    addEventListener("appinstalled", () => { install = null; if (view) refresh(); });
    addEventListener("online", look); addEventListener("offline", () => reached(false));
    document.addEventListener("visibilitychange", () => { if (!document.hidden) look(); });
    setInterval(look, 8000);
    const code = /^#pair=(\d{6})$/.exec(location.hash);
    if (code) { history.replaceState(null, "", "/"); gate = h("section", { class: "gate" }, scene("lake"), h("div", { class: "gatebody" })); document.body.append(gate); askCode("", code[1]); }
    else begin();
  }
  addEventListener("hashchange", () => { if (location.hash === "#pick" && started) { history.replaceState(null, "", "#" + (view || "daily")); pick(); } });
  addEventListener("hashchange", () => { if (location.hash === "#shared" && started) { history.replaceState(null, "", "#daily"); flush().then(() => { route(); refresh(); say(away ? "Kept on this phone. It goes to your computer when it is back." : "Added. It is finding its place."); }); } });
  return { send, call, again, unlock, peek: id => Box.has(id) ? unboxed(id) : null, slab, clashes, about, start, undecided: () => undecided().length, waitsFor: id => waitingNow().some(x => x.where === "edit" && x.what.node === id && !x.failed), missed: () => reached(false), get copy() { return !!copyOf; } };
})();
