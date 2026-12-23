/* What the phone keeps: things you did that still have to reach your computer, and the last copy of your brain
   (private notes and changes to them only locked: lockbox.js). Shared by the page (phone.js) and its worker (sw.js). */
const Waiting = (() => {
  const db = () => new Promise((ok, no) => {
    const r = indexedDB.open("second-brain", 1);
    r.onupgradeneeded = () => { r.result.createObjectStore("waiting", { keyPath: "id" }); r.result.createObjectStore("copy"); };
    r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
  });
  async function on(store, mode, work) {
    const d = await db();
    try {
      return await new Promise((ok, no) => { const t = d.transaction(store, mode), r = work(t.objectStore(store)); t.oncomplete = () => ok(r && r.result); t.onerror = t.onabort = () => no(t.error); });
    } finally { d.close(); }
  }
  const me = {
    /* one thing you did: { id, where: "add", "click", "edit" or "picture", what, at }. `sent` once the computer has it; it goes when the next copy has it too */
    put: x => on("waiting", "readwrite", s => s.put(x)),
    all: async () => (await on("waiting", "readonly", s => s.getAll())).sort((a, b) => a.at < b.at ? -1 : 1),
    drop: id => on("waiting", "readwrite", s => s.delete(id)),
    copy: () => on("copy", "readonly", s => s.get("last")),
    keep: x => on("copy", "readwrite", s => s.put(x, "last")),
    /* pictures another app shared, until you say where they go; `null` takes them away */
    share: x => on("copy", "readwrite", s => x ? s.put(x, "shared") : s.delete("shared")),
    shared: () => on("copy", "readonly", s => s.get("shared")),
    wipe: () => on("copy", "readwrite", s => s.clear()),
    /* a changed note waits. It takes in what already waited for the same note: an older change, and ticks or lines added to it */
    hold: x => navigator.locks.request("send", async () => {
      const same = (await me.all()).filter(y => !y.sent && y.what.node === x.what.node && !(x.what.sealed && y.failed)), old = same.find(y => y.where === "edit");
      for (const y of same) if (y.where === "edit" || (y.where === "click" && /^(tick|add)$/.test(y.what.do))) await me.drop(y.id);
      await me.put(old && !x.what.sealed ? { ...x, what: { ...x.what, set: { ...old.what.set, ...x.what.set }, was: old.what.was, prev: old.id } } : x);
    }),
    /* sends what waits, oldest first, one sender at a time. Returns { said: Map(id → answer), stop: why it stopped } */
    send: () => navigator.locks.request("send", async () => {
      const said = new Map();
      const all = (await me.all()).filter(x => !x.sent && !x.failed);
      for (const x of all) {
        let r;
        try {
          const f = await fetch("/" + x.where, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(x.what), signal: AbortSignal.timeout(x.where === "picture" ? 120000 : 12000) });
          if (f.status === 401) return { said, stop: "pair" };
          if (f.status >= 500) return { said, stop: "away" };
          r = await f.json();
        } catch { return { said, stop: "away" }; }
        said.set(x.id, r);
        if (r.ok && r.from && r.hash) for (const y of all) if (y.where === "edit" && y.what.was === r.from && y.what.node === x.what.node) { y.what.was = r.hash; await me.put(y); }       // your own answer or star came between: no clash
        if (r.ok) await me.put({ ...x, sent: Date.now() });
        else if (x.where === "edit") await me.put({ ...x, failed: r.locked ? "it is private on your computer now" : r.why || "it was not taken", clash: !!r.clash });     // you choose
        else if (x.where === "click" || r.locked) await me.drop(x.id);          // it can't be done any more, and trying again won't help
        else await me.put({ ...x, failed: r.why || "it was not taken" });        // your words are never dropped
      }
      return { said };
    }),
  };
  return me;
})();
