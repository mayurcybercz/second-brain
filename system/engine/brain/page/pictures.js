/* Pictures on notes (pictures.py keeps them). They come in by pasting, dropping, choosing or sharing, are made smaller
   here before they are sent, and show as the top of a note and on the wall (wall.js). On the phone its worker (sw.js)
   keeps them. A private note shows its pictures too, and only its words need the PIN. `held` marks the few notes whose
   pictures wait for it as well (phone.py): those are only kept locked (lockbox.js).
   h(), send(), say() and the rest come from page.js, so call them only inside functions. */
const Pics = (() => {
  const local = new Map(), standing = new Map();          // name → a picture that is only in this page; the wall's own <img>s, so drawing again doesn't blink
  const CACHE = "pics", smallOf = name => name.replace(/(-s)?\.(\w+)$/, "-s.$2");
  const of = n => (LIVE && n && n.pics) || [];
  const url = (name, small) => local.get(name) || (PHONE ? "/picture/" : "picture/") + (small ? smallOf(name) : name);
  function img([name, w, high], small, cls) {
    const e = h("img", { src: url(name, small), width: w, height: high, alt: "", class: cls, decoding: small ? "sync" : "async", draggable: "false" });
    e.addEventListener("error", () => e.classList.add("lost"));          // not on this phone yet: its place stays, tinted
    return e;
  }
  /* for the wall: the same element every time */
  function still(n, p) {
    const key = n.id + p[0]; let e = standing.get(key);
    if (!e || e.classList.contains("lost") || (e.getAttribute("src") !== url(p[0], true))) standing.set(key, e = img(p, true));
    return e;
  }
  /* one picture in its own shape, several as a small collage */
  function shown(n) {
    const all = of(n); if (!all.length) return null;
    if (all.length === 1) return still(n, all[0]);
    const six = all.slice(0, 6), more = all.length - 6;
    return h("div", { class: "six n" + six.length }, six.map((p, i) => i === 5 && more > 0 ? h("span", { "data-more": "+" + more }, still(n, p)) : still(n, p)));
  }
  /* what stands on top of a note or a life area: its own picture, that of its area, or the drawn scene */
  const face = (n, sc, small) => { const p = of(n)[0] || (n && n.type !== "area" && area.has(n.area) && of(node.get(n.area))[0]); return p ? img(p, small, "face") : scene(sc); };

  /* ---- making them smaller. This also leaves out what a camera writes into a photo, such as the place */
  const draw = (bmp, w, high, q) => new Promise((ok, no) => { const c = h("canvas", { width: w, height: high }); c.getContext("2d").drawImage(bmp, 0, 0, w, high); c.toBlob(b => b ? ok(b) : no(new Error("no picture")), "image/webp", q); });
  const text64 = blob => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1]); r.onerror = () => no(r.error); r.readAsDataURL(blob); });
  async function shrink(file) {
    const bmp = await createImageBitmap(file), { width: w, height: high } = bmp, fit = (mw, mh) => Math.min(1, mw / w, mh / high), size = k => [Math.max(1, Math.round(w * k)), Math.max(1, Math.round(high * k))];
    const big = size(fit(1600, 2200)), less = size(fit(480, 1100)), blobs = [await draw(bmp, ...big, .85), await draw(bmp, ...less, .8)];
    bmp.close();
    return { full: await text64(blobs[0]), small: await text64(blobs[1]), w: big[0], h: big[1], blob: blobs[1] };
  }
  const images = list => [...list || []].filter(f => f.type.startsWith("image/"));
  async function ready(files) {
    const out = []; let bad = 0;
    for (const f of files.slice(0, 12)) try { out.push(await shrink(f)); } catch { bad++; }
    if (bad) say(bad === files.length ? "That is not a picture this page can read." : `${plural(bad, "picture")} could not be read.`);
    else if (files.length > 12) say("Twelve at a time: the first twelve are taken.");
    return out;
  }

  /* ---- putting them somewhere */
  const undo = (id, names) => async () => { for (const name of names) await send("picture", { do: "off", node: id, name }); again({ told: [{ say: "Taken off again." }] }); };
  /* `to`: { node }, or { text, area } for something new. Says what happened; true when it is safe */
  async function put(pics, to) {
    if (copyOnly() || !pics.length) return false;
    busy++;
    const r = await send("picture", { do: "add", ...to, pics: pics.map(({ full, small }) => ({ full, small })), ...(PHONE ? { sizes: pics.map(p => [p.w, p.h]) } : {}) });
    busy--;
    if (!r.ok) { say(r.away && to.node && node.get(to.node)?.held ? NEAR : "Not added: " + r.why.replace(/\.$/, "") + "."); return false; }
    if (r.waiting) { refresh(); say("Kept on this phone. It goes to your computer when it can be reached."); return true; }
    const n = node.get(to.node || r.node), many = pics.length > 1 ? plural(pics.length, "picture") : "Picture";
    if (to.node) {
      if (n && r.pics && !(n.held && shownOnce !== n.id)) n.pics = r.pics;
      const told = [{ say: n ? `${many} added to “${n.title}”.` : `${many} added.`, ...(r.names && n ? { back: undo(n.id, r.names) } : {}), node: reader.dataset.id === to.node && reader.classList.contains("open") ? null : to.node }];
      if (editing) { top(n); tell(told); } else if (midway()) { refresh(); tell(told); } else await again({ told });
      return true;
    }
    if (!r.id) { const told = [{ say: pics.length > 1 ? "Saved as a card with " + many + "." : "Saved as a card of its own.", node: r.node }]; midway() ? tell(told) : await again({ told }); return true; }
    busy++; say("Saved. Finding its place…");
    const f = await send("filed/" + r.id); busy--;
    const told = f.told || [{ say: "Saved" }]; midway() ? tell(told) : again({ told });
    return true;
  }
  const NEAR = "The pictures of this note need your PIN, so they go straight to your computer, and that is out of reach now.";
  async function files(list, id) {                        // onto the note that stands open
    say(list.length > 1 ? "Adding your pictures…" : "Adding your picture…");
    const p = await ready(list); return p.length ? put(p, { node: id }) : false;
  }
  function choose(then) {
    if (copyOnly()) return;
    const f = h("input", { type: "file", accept: "image/*", multiple: true, onchange: () => { const l = images(f.files); if (l.length) then(l); } });
    f.click();
  }

  /* ---- the top of an opened note: the picture, the others beside it, and what you can do with them */
  let seen = null;                                        // which one is shown large: { id, name }
  function top(n, sc, anew) {
    const old = !anew && $(".pictop", reader), shut = n.held && shownOnce !== n.id, fixed = !LIVE || n.raw || n.arch, all = shut ? [] : of(n);
    const at = Math.max(0, seen && seen.id === n.id ? all.findIndex(p => p[0] === seen.name) : 0), p = all[at];
    sc = sc || (old && old.dataset.scene) || "field";
    const act = async (what, told) => { const r = await send("picture", { node: n.id, name: p[0], ...what }); if (!r.ok) { say("Not changed: " + r.why.replace(/\.$/, "") + "."); return; }
      const m = node.get(n.id); if (m && r.pics) { m.pics = r.pics; if (!r.pics.length) delete m.pics; } seen = null; top(m || n, sc); if (told) tell([told(r)]); };
    const add = () => choose(l => files(l, n.id));
    const box = h("div", { class: "pictop" + (p ? " own" : ""), "data-scene": sc },
      p ? h("button", { class: "large", type: "button", "aria-label": "Show the whole picture", style: { "aspect-ratio": p[1] + "/" + p[2] }, onclick: () => whole(all, at) }, img(p)) : h("div", { class: "banner" }, face(shut ? { ...n, pics: null } : n, sc)),
      !fixed && !p && h("button", { class: "btn change", type: "button", onclick: add }, icon("picture"), n.type === "area" ? "Change picture" : "Add a picture"),
      !fixed && p && h("div", { class: "thumbs" }, all.length > 1 && all.map((x, i) => h("button", { type: "button", "aria-pressed": String(i === at), "aria-label": `Picture ${i + 1} of ${all.length}`, onclick: () => { seen = { id: n.id, name: x[0] }; top(node.get(n.id) || n, sc); $(`.thumbs button:nth-child(${i + 1})`, reader)?.focus(); } }, img(x, true))),
        h("button", { class: "more", type: "button", "aria-label": "Add a picture", title: "Add a picture", onclick: add }, icon("plus")),
        h("span", { class: "picacts" }, at > 0 && h("button", { class: "link", type: "button", onclick: () => act({ do: "top" }) }, "Put on top"),
          h("button", { class: "link", type: "button", onclick: () => act({ do: "off" }, r => ({ say: "Taken off this note.", back: async () => { const b = await send("picture", { do: "back", node: n.id, name: p[0], at: r.at }); if (b.ok) { node.get(n.id).pics = b.pics; refresh(); } else say("Not put back: " + b.why + "."); } })) }, "Take off"))));
    if (old) old.replaceWith(box);
    return box;
  }
  /* the whole picture, as large as the screen allows */
  function whole(all, at) {
    const show = i => { at = (i + all.length) % all.length; box.replaceChildren(img(all[at]), h("button", { class: "btn x", type: "button", "aria-label": "Close" }, icon("close"))); };
    const box = h("dialog", { class: "whole", "aria-label": "Picture", onclick: () => box.close(), onclose: () => box.remove(), onkeydown: e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d && all.length > 1) { e.preventDefault(); show(at + d); } } });
    show(at); document.body.append(box); box.showModal();
  }

  /* ---- from the clipboard, or dropped anywhere on the page */
  const openId = () => reader.classList.contains("open") && !composer.shown() ? reader.dataset.id : null;
  function came(list) {
    if (copyOnly()) return;
    const id = openId(), n = id && node.get(id);
    if (n && !n.raw && !n.arch) files(list, id); else ready(list).then(p => { if (p.length) composer.attach(p); });
  }
  function listen() {
    document.addEventListener("paste", e => {
      const l = images(e.clipboardData.files), into = e.target.closest && e.target.closest("input,textarea,[contenteditable]");
      if (!l.length || $("dialog[open]") || into && e.clipboardData.getData("text/plain").trim()) return;           // words from a document can bring a picture of themselves along
      e.preventDefault(); e.stopPropagation(); came(l);
    }, true);
    let over = 0;
    const has = e => e.dataTransfer && [...e.dataTransfer.types].some(t => t === "Files" || t === "text/uri-list") && !(e.dataTransfer.types.includes("text/uri-list") && !e.dataTransfer.types.includes("Files") && e.target.closest && e.target.closest("input,textarea")), set = on => document.documentElement.classList.toggle("dropping", on);
    addEventListener("dragenter", e => { if (has(e)) { over++; set(true); } });
    addEventListener("dragleave", e => { if (has(e) && --over <= 0) { over = 0; set(false); } });
    addEventListener("dragover", e => { if (has(e)) e.preventDefault(); });
    addEventListener("drop", e => {
      over = 0; set(false);
      if (!has(e)) return;
      e.preventDefault(); e.stopPropagation();
      const l = images(e.dataTransfer.files);
      if (l.length) came(l); else say("That was only a link, not the picture. Right-click the picture, choose Copy image, then press Ctrl+V here.");
    }, true);
  }

  /* ---- on the phone: pictures that still wait, and what it keeps for when the computer is away */
  const waiting = new Map();                              // what waits → its pictures as this page shows them
  const blob = (t, kind) => new Blob([Uint8Array.from(atob(t), c => c.charCodeAt(0))], { type: kind });
  function lay(x) {                                       // a picture you added shows at once, on this phone too
    const n = x.what.node && node.get(x.what.node); if (!n || n.held) return;
    if (!waiting.has(x.id)) waiting.set(x.id, x.what.pics.map((p, i) => { const name = `wait:${x.id}:${i}`; local.set(name, URL.createObjectURL(blob(p.full, "image/webp"))); return [name, ...(x.what.sizes || [])[i] || [4, 3]]; }));
    n.pics = [...(n.pics || []).filter(p => !p[0].startsWith(`wait:${x.id}:`)), ...waiting.get(x.id)];
  }
  /* the pictures a note holds back, after the PIN and without the computer */
  async function unlocked(id, pics) {
    const c = await caches.open(CACHE), out = [];
    for (const [name, w, high, mark] of pics || []) {
      if (local.has("open:" + mark)) { out.push(["open:" + mark, w, high]); continue; }
      const r = await c.match("/sealed/" + mark); if (!r) continue;
      const s = await r.json(), data = await Box.picture(mark, s.sealed, id); if (!data) continue;
      local.set("open:" + mark, URL.createObjectURL(new Blob([data], { type: s.kind }))); out.push(["open:" + mark, w, high]);
    }
    return out;
  }
  const forget = pics => { for (const [name] of pics || []) if (name.startsWith("open:") && local.has(name)) { URL.revokeObjectURL(local.get(name)); local.delete(name); } };
  /* small ones of every note, and the sealed ones of notes that hold theirs back. What is not in the copy any more goes from here too */
  async function keep(data) {
    const c = await caches.open(CACHE), names = data.nodes.flatMap(n => (n.pics || []).map(p => p[0]));
    const want = [...names.map(x => "/picture/" + smallOf(x)), ...(data.sealed || []).map(m => "/sealed/" + m)], may = new Set([...want, ...names.map(x => "/picture/" + x)]);
    const have = new Set((await c.keys()).map(k => new URL(k.url).pathname));
    for (const k of have) if (!may.has(k)) await c.delete(k);
    const todo = want.filter(k => !have.has(k));
    await Promise.all([0, 1, 2].map(async () => { for (let k; (k = todo.shift());) { const r = await fetch(k); if (r.ok && (r.headers.get("X-Keep") || k.startsWith("/sealed/"))) await c.put(k, r); } }));
  }
  return { of, img, shown, face, top, put, ready, choose, came, listen, lay, unlocked, forget, keep, wipe: () => caches.delete(CACHE) };
})();
