/* The Brain tab: one wall of cards. A card has the shape of its
   picture, or is a few lines of text in the colour of its life area. The buttons on top show one area at a time.
   h(), items, area and the rest come from page.js. */
const greeted = new Set(), unfolded = new Set();            // life areas whose Daily life notes are listed
function brainView() {
  const kept = items.filter(n => n.board === "brain"), loose = kept.some(n => !area.has(n.area)), a = area.get(spot), first = !greeted.has("brain"); greeted.add("brain");
  const here = n => !spot || (a ? n.area === a.id : !area.has(n.area)), old = n => n.fin ? 1 : 0;
  const list = kept.filter(here).sort((x, y) => old(x) - old(y) || (y.updated || "").localeCompare(x.updated || "") || byTitle(x, y));
  const chip = (id, title, sc) => h("a", { class: "chip" + (id ? "" : " all"), href: "#brain" + (id && "/" + id), "data-key": "c:" + id, "aria-current": (spot || "") === id ? "true" : null, style: sc && accent(sc) }, title);
  const there = a ? items.filter(n => n.board === "daily" && n.area === a.id) : [];
  return h("div", { class: "brain" }, h("h1", { class: "hide" }, "Brain"),
    h("div", { class: "chips" }, h("nav", { "aria-label": "Life areas", "data-across": true }, chip("", "Everything"), D.areas.map(x => chip(x.id, x.title, x.scene)), loose && chip("loose", "Not placed yet", "box")),
      LIVE && h("button", { class: "btn", type: "button", "aria-label": "Add a picture", title: "Add a picture", onclick: () => Pics.choose(l => Pics.ready(l).then(p => p.length && composer.attach(p))) }, icon("picture"), h("span", null, "Add a picture"))),
    a && band(a),
    list.length ? wall(list, first) : h("p", { class: "empty lone" }, `Nothing kept here yet. ${PHONE ? "Press + and add something" : "Type something into the box on top"}, and it finds its way here.`),
    there.length > 0 && elsewhere(a, there));
}
/* the next card goes into the shortest column, so the newest ones stand along the top. How high a card gets is a guess */
const GAP = () => innerWidth <= 680 ? 9 : 14, room = () => main.clientWidth - 2 * parseFloat(getComputedStyle(main).paddingLeft);
const across = () => innerWidth <= 680 ? 2 : Math.max(2, Math.min(7, Math.floor((room() + GAP()) / (228 + GAP()))));
function wall(list, first) {
  const cols = Array.from({ length: across() }, () => ({ high: 0, box: h("div", { class: "col" }) })), wide = room() / cols.length - GAP();
  for (const n of list) {
    const c = cols.reduce((a, b) => b.high < a.high - 1 ? b : a);
    c.box.append(card(n)); c.high += guess(n, wide) + GAP();
  }
  return h("div", { class: "wall" + (first ? " come" : ""), "data-cols": cols.length }, cols.map(c => c.box));
}
function guess(n, w) {
  const rows = (t, per) => Math.max(1, Math.ceil(t.length / per)), title = 22 * rows(n.title, w / 9.5);
  const p = n.held ? [] : Pics.of(n), pic = p.length > 1 ? 86 * Math.ceil(Math.min(6, p.length) / 3) : p.length ? w * p[0][2] / p[0][1] : 0;
  if (n.sens) return pic + 52 + title;
  if (n.bare && p.length) return pic;
  const t = told(n, p.length);
  return pic + 30 + title + (t.some.length ? 7 : 0) + t.some.reduce((sum, x) => sum + 3 + 21 * Math.min(4, rows(x, w / 7.6)), 0) + (t.more ? 26 : 0);
}
addEventListener("resize", () => { const e = view === "brain" && $(".wall", main); if (e && +e.dataset.cols !== across()) refresh(); });
/* one life area: its picture, which is yours to change */
function band(a) {
  const n = node.get(a.id), own = Pics.of(n).length;
  return h("section", { class: "band", style: accent(a.scene) }, Pics.face(n, a.scene),
    h("div", null, h("h2", null, h("a", { href: "#note/" + a.id, title: "Open the note about this area" }, a.title)),
      LIVE && n && h("button", { class: "btn", type: "button", onclick: () => own ? location.hash = "#note/" + a.id : Pics.choose(async l => { const p = await Pics.ready(l.slice(0, 1)); if (p.length) Pics.put(p, { node: a.id }); }) }, icon("picture"), "Change picture")));
}
const LINES = 8;
/* what a card says under its title: what is still open on a list, or the first lines */
function told(n, pics) {
  const open = n.total ? openItems(n) : null, every = open || lines(n).map(l => l.replace(/^([-*•]|\d+[.)])\s+(\[.\]\s+)?/, "")), own = every.filter(isPrivate).length + (n.hid || 0);
  const all = every.filter(t => !isPrivate(t)).map(plain).filter(t => t && t !== n.title);
  const some = all.slice(0, pics ? 5 : LINES), left = all.length - some.length;
  const more = [left > 0 && plural(left, "more line"), n.done > 0 && `${n.done} done`, own > 0 && plural(own, "private line"), n.fin && nice(n.status)].filter(Boolean).join(", ");
  return { open, some, more };
}
function card(n) {
  const sc = sceneOf(n), key = { "data-key": "n:" + n.id, href: "#note/" + n.id, style: accent(sc) };
  if (n.sens) return h("a", { class: "card shut", ...key }, !n.held && Pics.shown(n), h("div", { class: "cardtext" }, icon("lock"), h("div", null, h("h3", null, n.title), h("p", { class: "more" }, D.nodes.some(x => x.cov) ? "Private. Opens with your PIN" : "Private"))));
  const pics = Pics.shown(n), bare = n.bare && pics;
  const { open, some, more } = told(n, pics);
  return h("a", { class: "card" + (n.fin ? " fin" : "") + (bare ? " bare" : ""), ...key, "aria-label": bare ? n.title : null }, pics,
    !bare && h("div", { class: "cardtext" }, h("h3", null, n.title), some.length > 0 && h("ul", { class: open ? "boxes" : "" }, some.map(t => h("li", null, t))), more && h("p", { class: "more" }, more)));
}
/* they belong to this area too, but are shown on Daily life: only their names, when asked for */
function elsewhere(a, list) {
  const open = unfolded.has(a.id), names = h("ul", { hidden: !open }, byKind(list).flatMap(([, g]) => g).map(n => h("li", null, row(n))));
  return h("section", { class: "slab elsewhere" }, h("button", { class: "more unfold", type: "button", "data-key": "else:" + a.id, "aria-expanded": String(open), onclick: e => {
    const on = !unfolded.delete(a.id); if (on) unfolded.add(a.id);
    names.hidden = !on; e.currentTarget.setAttribute("aria-expanded", String(on));
  } }, plural(list.length, "more note") + " on Daily life"), names);
}
