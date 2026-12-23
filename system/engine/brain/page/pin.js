/* The PIN, on this computer and on the phone (phone.py). Private text is not in the page: the helper hands it over after the
   PIN, one thing at a time, and it leaves the page again when you close the note or five minutes are over. On the phone
   the same PIN also opens the locked copy (lockbox.js), so that it works without the computer.
   h(), say(), send() and the rest come from page.js, so call them only inside functions. */
const Pin = (() => {
  const open = new Map(), shown = new Map();              // what the PIN opened → until when; private text on the page → { what, back() }
  let timer = 0;
  const raw = (where, what) => PHONE ? Phone.call(where, what) : toHelper(where, what);
  const tell = what => { if (PHONE) Box.shut(what); return raw("lock", { for: what }).catch(() => {}); };
  function note(what, seconds) {
    open.set(what, Date.now() + seconds * 1000 - 2000);
    clearTimeout(timer); timer = setTimeout(check, Math.max(500, Math.min(...open.values()) - Date.now()));
  }
  function check() {
    const now = Date.now();
    for (const [what, until] of [...open]) if (until <= now) close(what, false);
    if (open.size) { clearTimeout(timer); timer = setTimeout(check, Math.max(500, Math.min(...open.values()) - now)); }
  }
  const TEXT = { ask: "Private notes help to answer this.", change: "Then the places in private notes show too.", copy: "From then on your private notes open here without your computer too, each with this PIN." };
  function ask(what) {
    if ($("dialog[open]")) return Promise.resolve(false);
    return new Promise(done => {
      let typed = "", ok = false;
      const dots = h("p", { class: "dotsrow", role: "status", "aria-label": "No digits yet" }), warn = h("p", { class: "warn", role: "alert" });
      const show = () => { dots.replaceChildren(...Array.from({ length: Math.max(4, typed.length) }, (_, i) => h("i", { class: i < typed.length ? "on" : "" }))); dots.setAttribute("aria-label", plural(typed.length, "digit")); };
      const press = d => { if (typed.length < 12) typed += d; warn.textContent = ""; show(); }, less = () => { typed = typed.slice(0, -1); show(); };
      const enter = async () => {
        if (typed.length < 4) return;
        const given = typed; typed = ""; pad.inert = true;
        let r; try { r = PHONE ? await Phone.unlock(given, what) : await raw("unlock", { pin: given, for: what }); } catch { r = { why: "Your computer can't be reached right now" }; }
        pad.inert = false; show();
        if (r.ok) { ok = true; note(what, r.for); box.close(); return; }
        warn.textContent = r.why[0].toUpperCase() + r.why.slice(1) + "."; box.classList.remove("no"); void box.offsetWidth; box.classList.add("no"); box.focus();
      };
      const key = (label, f, aria) => h("button", { type: "button", tabindex: -1, "aria-label": aria, onclick: f }, label);
      const pad = h("div", { class: "keys" }, [..."123456789"].map(d => key(d, () => press(d))), key(icon("back"), less, "Take back a digit"), key("0", () => press("0")), key(icon("tick"), enter, "Open"));
      const cancel = h("button", { class: "btn", type: "button", onclick: () => box.close() }, "Cancel");
      const box = h("dialog", { class: "pinpad", tabindex: -1, "aria-label": "Your PIN", onkeydown: e => {
        if (/^\d$/.test(e.key)) press(e.key); else if (e.key === "Backspace") less(); else if (e.key === "Enter" && e.target !== cancel) { e.preventDefault(); enter(); } else return;
        e.stopPropagation();
      } }, icon("lock"), h("h2", null, "Your PIN"), h("p", { class: "empty" }, TEXT[what] || "It is covered again when you close it."), dots, warn, pad, cancel);
      box.addEventListener("close", () => { box.remove(); done(ok); });
      document.body.append(box); show(); box.showModal(); box.focus();
    });
  }
  /* a note's private text, or what a suggestion changes in one */
  function put(n, r) {
    const was = { body: n.body, hid: n.hid, why: n.why, ops: n.ops, pics: n.pics };
    if (r.ops) Object.assign(n, { why: r.why, ops: r.ops, hid: false }); else Object.assign(n, { body: r.body, hid: 0 }, n.held ? { pics: r.pics } : {});
    shown.set(n.id, { what: r.for, back: () => { if (!r.ops && n.held) Pics.forget(n.pics); Object.assign(n, r.ops ? { why: was.why, ops: was.ops, hid: true } : { body: was.body, hid: was.hid, ...(n.held ? { pics: was.pics } : {}) }); } });
    if (!open.has(r.for)) note(r.for, 300);
  }
  /* the page may have taken in new data while the PIN was typed: then this is another object */
  const fresh = n => node.get(n.id) || [...D.waiting.props, ...D.waiting.later].find(p => p.id === n.id) || n;
  async function reveal(n) {
    if (!LIVE) { say("Open your brain with its icon on your desktop to read private notes."); return false; }
    const r = await send("private/" + n.id);
    if (r.ok) { put(fresh(n), r); return true; }
    if (!/needs your PIN/.test(r.why)) say(r.why[0].toUpperCase() + r.why.slice(1).replace(/\.$/, "") + ".");
    return false;
  }
  /* covers one thing again; a note you are changing stays, and saving it asks for the PIN */
  function close(what, say = true) {
    open.delete(what); if (PHONE) Box.shut(what); if (say) tell(what);
    if (what === "ask" && reply && reply.private) { reply = null; q.value = ""; openResults(false); }
    if (what === "change") composer.cover();
    for (const [id, s] of [...shown]) if (s.what === what && !(editing && editing.id === id)) {
      s.back(); shown.delete(id);
      if (shownOnce === id) { shownOnce = null; if (reader.classList.contains("open") && reader.dataset.id === id) openNote(id, true, true); }
      else if (view === "sync") refresh();
    }
  }
  return {
    ask, reveal, close, note, check, has: what => open.has(what), shows: id => shown.has(id),
    /* something else that has to go when the time for `what` is up */
    cover(id, what, back) { shown.set(id, { what, back }); if (!open.has(what)) note(what, 300); },
    /* a private note you just changed, while it stands open: this is its text now, and nothing of it stays behind */
    now(id, body) { const s = shown.get(id), n = node.get(id); if (s) { Object.assign(n, { body, hid: 0 }); s.back = () => { if (n.held) { Pics.forget(n.pics); delete n.pics; } delete n.body; delete n.hid; }; } },
    /* the note was closed, or another one opened */
    closeNotes() {
      let some = false;
      for (const [id, s] of [...shown]) if (node.has(s.what)) { s.back(); shown.delete(id); some = true; }
      for (const what of [...open.keys()]) if (node.has(what)) { open.delete(what); tell(what); }
      shownOnce = null;
      if (some && view === "sync") main.replaceChildren(VIEWS.sync());         // a choice there may have shown it too
      const old = some && $(".sheet", reader);
      if (old) setTimeout(() => { if (!reader.classList.contains("open")) old.replaceChildren(); }, 500);        // once it has slid away, nothing of it stays in the page
    },
    /* the page took new data in: what stands open is fetched again, if its time is not up */
    async renew() {
      const id = shownOnce, n = id && node.get(id); shown.clear();
      if (!n || !(n.cov || n.hid)) return;
      let r = null; try { r = await raw("private/" + id); } catch { /* covered then */ }
      if (PHONE && !(r && r.ok)) r = await Phone.peek(id);
      if (r && r.ok) put(n, r); else shownOnce = null;
    },
    /* a page that was closed with something open must not find it open */
    start() { if (LIVE && D.nodes.some(n => n.cov)) tell(); },
  };
})();
