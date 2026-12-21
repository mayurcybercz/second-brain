/* The Mind map: the whole brain as a living web you can fly into. A brain strung from threads in the middle, a hub
   for every life area around it, and each area's notes hanging outside their hub with the title beside the dot, so everything can
   be read at once. Titles stand still; the life is in the threads, the light that runs along them, the dots and the
   dust. Hubs and titles are real links (the page opens them), threads and dots are drawn on a canvas. */
const Web = (() => {
  const HUE = { hills: "#4cc38a", lake: "#a08bff", money: "#f0b93a", desk: "#5f9dff", house: "#ff8a5c", peaks: "#3fc1d2", cinema: "#ff74ad", field: "#8fa0c4", box: "#8fa0c4" };
  const FS = 13.5, COL = 214, HUB = 116, GAP = 18, DROP = 14;     // title size, column width, height of a hub with its name, gap between areas, how far the ball sits above the middle
  const DRIFT = { hub: 2.4, note: 1.5 }, MANY = 120, TAU = 6.2832;
  const clamp = (a, b, x) => Math.max(a, Math.min(b, x)), R = Math.random;

  let el, cv, g, list, coreEl, countEl, w = 0, H = 0, small = false, up = false, row = 21;
  const core = { x: 0, y: 0, tx: 0, ty: 0, dx: 0, dy: 0, k: 1, glow: 0, p: 0, q: 1, kind: "core" };
  const hubs = new Map(), notes = new Map(), sides = new Map();
  let order = [], ghosts = [], ribs = [], ties = [], seen = null, near = null, room = { left: 0, right: 0, top: 64, bottom: 0 }, open = { ...room };
  const cam = { x: 0, y: 0, z: 1, cx: 0, cy: 0 }, to = { x: 0, y: 0, z: 1, cx: 0, cy: 0 };
  let free = false, pace = 5.2, first = true, mx = -999, my = -999, clock = 0, sized = { fs: 0, cap: 0 };
  const sparks = [], dust = Array.from({ length: 60 }, () => [R(), R(), .3 + R() * .9, R() * 6]);

  /* ------------------------------------------------------------ where everything hangs */
  const size = z => clamp(.86, 1.25, z);                  // titles follow the zoom, but never get too small to read
  const cols = n => n <= 12 ? 1 : n <= 44 ? 2 : n <= 90 ? 3 : 4;
  const wide = (n, z) => Math.min(n.nat * size(z), cap(z));
  function cap(z) {
    if (small) return Math.max(120, w - 168);
    if (seen && cols(seen.kids.length) === 1) return 320;
    return Math.min(14.4 * FS * size(z), COL * z - 14);
  }
  function arrange() {
    if (!w) return;
    if (small) { phone(); tie(); return; }
    for (const h of order) if (!sides.has(h.id)) { share(); break; }
    for (const r of [28, 26, 25, 24]) { row = r; hang(0); const z = best(order, open, 1.25); if (z >= 1 || r === 24) { const b = box(order, z), slack = w - open.left - open.right - 48 - (b.r - b.l); if (slack > 20) hang(Math.min(150, slack / 2 / z)); break; } }
    tie();
  }
  function share() {                                      // biggest first, always to the lighter side; after that an area stays where it is
    let left = 0, right = 0; sides.clear();
    for (const h of [...order].sort((a, b) => tall(b, 21) - tall(a, 21))) { const s = right <= left ? 1 : -1; sides.set(h.id, s); if (s > 0) right += tall(h, 21); else left += tall(h, 21); }
  }
  const tall = (h, r) => Math.max(HUB, Math.ceil(h.kids.length / cols(h.kids.length)) * r + (cols(h.kids.length) > 1 ? r / 2 : 0)) + GAP;
  function hang(spread) {
    for (const s of [-1, 1]) {
      const mine = order.filter(h => sides.get(h.id) === s), sum = mine.reduce((a, h) => a + tall(h, row), 0), top = Math.max(1, sum / 2 + 40);
      let y = -sum / 2;
      for (const h of mine) {
        const t = tall(h, row), mid = y + t / 2; y += t; h.side = s;
        h.tx = s * (172 + spread + 74 * (1 - (mid / top) ** 2)); h.ty = mid - DROP; h.mid = mid; fan(h, 1);
      }
    }
  }
  function fan(h, k) {                                    // rows on a soft arc; every second column sits half a row lower, so threads pass between the titles
    const n = h.kids.length, c = cols(n), rows = Math.ceil(n / c), half = Math.max(2.5, (rows - 1) / 2);
    h.kids.forEach((m, i) => {
      const q = Math.floor(i / rows), r = i % rows, here = q === c - 1 ? n - rows * (c - 1) : rows, u = (r - (here - 1) / 2) / half;
      m.side = h.side; m.quiet = false;
      m.tx = h.tx + h.side * (66 + 36 * Math.sqrt(Math.max(0, 1 - .81 * u * u)) + q * COL) * (q ? 1 : k);
      m.ty = h.mid + ((r - (here - 1) / 2) + (q % 2 ? .5 : 0)) * row * k;
    });
  }
  function phone() {                                      // hubs in two columns, notes as dots over them; titles only once you are inside
    const n = order.length, lines = Math.ceil(n / 2), step = clamp(112, 176, (H - open.top - open.bottom - 190) / Math.max(1, lines)); row = 24;
    order.forEach((h, i) => {
      h.side = 1; h.tx = (n === 1 || (i === n - 1 && n % 2) ? 0 : i % 2 ? 1 : -1) * w * .235; h.ty = 142 + Math.floor(i / 2) * step; h.mid = h.ty + DROP;
      if (h === seen) return;
      h.kids.forEach((m, k) => ring(h, m, k, h.kids.length));
    });
    if (seen) {
      const space = Math.max(120, H - room.top - room.bottom), fit = Math.max(3, Math.floor((space - 24) / row)), k = seen.kids.length, show = Math.min(k, fit);
      seen.kids.forEach((m, i) => { if (i >= show) { ring(seen, m, i, k); return; } const u = show > 1 ? i / (show - 1) * 2 - 1 : 0; m.side = 1; m.quiet = false; m.tx = seen.tx + 62 + 20 * Math.sqrt(1 - .8 * u * u); m.ty = seen.mid + (i - (show - 1) / 2) * row; });
    }
  }
  function ring(h, m, i, n) { const a = Math.PI * (1.08 + .84 * (n > 1 ? (i % 24) / Math.min(23, n - 1) : .5)), d = 43 + (i % 3) * 8 + Math.floor(i / 24) * 6; m.side = 1; m.quiet = true; m.tx = h.tx + Math.cos(a) * d; m.ty = h.ty + Math.sin(a) * d; }

  /* ------------------------------------------------------------ the brain in the middle
     Drawn by hand from the side, front to the left: its rim and its folds, given depth so that it can turn a little,
     and strung from the same threads as the web. Each life area owns the part its thread is tied to. */
  const RIM = [[-78, 22], [-91, 4], [-91, -20], [-78, -45], [-54, -64], [-24, -75], [8, -77], [38, -71], [65, -55], [84, -32], [92, -6], [86, 16], [72, 28], [50, 31], [30, 36], [8, 45], [-18, 49], [-42, 45], [-57, 34], [-66, 27]];
  const FOLDS = [
    [[-62, 25], [-40, 14], [-15, 6], [14, 0], [38, -9], [47, -18]],                                   // the long cleft along the side
    [[3, -76], [-2, -58], [-11, -42], [-8, -25], [-17, -7]], [[-24, -74], [-27, -57], [-36, -41], [-32, -22], [-39, -4]], [[29, -73], [22, -55], [16, -39], [19, -22], [11, -9]],
    [[-80, -40], [-63, -37], [-47, -49], [-33, -50]], [[-90, -9], [-70, -15], [-53, -11], [-39, -18]], [[-84, 8], [-66, 4], [-50, 8]], [[-58, -62], [-50, -50], [-58, -38]],
    [[22, -47], [42, -45], [57, -37], [76, -39]], [[48, -66], [44, -56], [52, -47]], [[86, -22], [67, -19], [53, -24], [44, -33]], [[90, 3], [70, 1], [55, -4], [42, 3], [30, 4]],
    [[-52, 33], [-29, 26], [0, 20], [28, 14], [50, 12], [66, 16]], [[-38, 43], [-11, 36], [18, 30], [44, 24]],
  ];
  const BACK = [[40, 33], [62, 31], [81, 34], [88, 45], [80, 59], [61, 65], [43, 59], [35, 46]], LEAVES = [[[38, 42], [60, 39], [85, 43]], [[37, 49], [61, 48], [86, 51]], [[43, 57], [61, 56], [80, 58]]];
  const STEM = [[[20, 40], [26, 54], [27, 70], [31, 86]], [[36, 52], [41, 66], [43, 84]]];
  const mind = { pts: [], lines: [], segs: {}, at: new Map(), s: 1, lift: 0, lean: 0, fire: [] };
  function spline(p, closed, push) {                      // a smooth line through the points, with a little life in it
    const at = i => closed ? p[(i + p.length) % p.length] : p[clamp(0, p.length - 1, i)], out = [];
    for (let i = 0; i < p.length - (closed ? 0 : 1); i++) {
      const [a, b, c, d] = [at(i - 1), at(i), at(i + 1), at(i + 2)], n = Math.max(2, Math.round(Math.hypot(c[0] - b[0], c[1] - b[1]) / 4.2));
      for (let k = 0; k < n; k++) { const t = k / n, q = j => .5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t * t * t); out.push([q(0), q(1)]); }
    }
    if (!closed) out.push(p.at(-1));
    let run = 0;
    return out.map((q, i) => { const b = out[Math.max(0, i - 1)], c = out[Math.min(out.length - 1, i + 1)], dx = c[0] - b[0], dy = c[1] - b[1], l = Math.hypot(dx, dy) || 1; run += i ? Math.hypot(q[0] - b[0], q[1] - b[1]) : 0; const o = push(run, q, -dy / l, dx / l); return [q[0] - dy / l * o, q[1] + dx / l * o]; });
  }
  function shape() {
    const { pts, lines } = mind, dots = [];
    const deep = (x, y) => 44 * Math.max(0, 1 - (x / 95) ** 2 - ((y + 14) / 66) ** 2) ** .8, low = (x, y) => 16 * Math.max(0, 1 - ((x - 61) / 29) ** 2 - ((y - 47) / 19) ** 2);      // flat towards the rim, so no fold sticks out when it turns
    const add = (kind, list, z, loop) => { const i = list.map(([x, y]) => pts.push({ x, y, z: z(x, y), X: 0, Y: 0, hub: null }) - 1); if (loop) i.push(i[0]); lines.push({ kind, i }); if (kind !== "far") i.forEach((k, n) => n % 3 === 1 && dots.push([k, lines.length])); };
    const bump = (run, [x, y], nx, ny) => 2.5 * Math.abs(Math.sin(run * .135)) * (nx * x + ny * (y + 12) > 0 ? 1 : -1), wave = k => run => 1.7 * Math.sin(run * .27 + k);
    add("rim", spline(RIM, true, bump), () => 0, true); add("rim", spline(BACK, true, () => 0), () => 0, true);
    FOLDS.forEach((f, k) => { const l = spline(f, false, wave(k)); add("fold", l, deep); add("far", l, (x, y) => -deep(x, y)); });
    LEAVES.forEach(f => add("fold", spline(f, false, () => 0), low)); STEM.forEach(f => add("fold", spline(f, false, () => 0), () => 5));
    mind.dots = dots.map(d => d[0]); const pairs = new Set(); mind.links = [];
    for (const [a, la] of dots) {                         // and the web between the folds
      const p = pts[a], near = dots.filter(([b, lb]) => lb !== la).map(([b]) => [Math.hypot(pts[b].x - p.x, pts[b].y - p.y, (pts[b].z - p.z) * .5), b]).filter(([d]) => d < 27).sort((x, y) => x[0] - y[0]).slice(0, 3);
      for (const [, b] of near) { const key = Math.min(a, b) + " " + Math.max(a, b); if (!pairs.has(key)) { pairs.add(key); mind.links.push([a, b]); } }
    }
  }
  function tie() {                                        // how big it may be, where each thread is tied, and whose part is whose
    if (!mind.pts.length) shape();
    if (small) { mind.s = clamp(.6, .95, w * .34 / 97); mind.lift = -26; }
    else { mind.lift = 0; mind.s = 2.1; while (mind.s > .8 && order.some(h => (Math.max(0, Math.abs(h.tx) - 62) / (100 * mind.s)) ** 2 + (Math.max(0, Math.abs(h.ty) - 44) / (92 * mind.s)) ** 2 < 1)) mind.s -= .05; }
    const used = []; mind.at.clear();
    for (const h of [...order].sort((a, b) => a.ty - b.ty)) {
      const l = Math.hypot(h.tx / 88, (h.ty - mind.lift) / 66) || 1, x = h.tx / l, y = (h.ty - mind.lift) / l - 8; let best = null, d = 1e9;
      for (const k of mind.dots) { const p = mind.pts[k], e = Math.hypot(p.x - x, p.y - y) + (used.some(u => Math.hypot(u.x - p.x, u.y - p.y) < 20) ? 60 : 0); if (e < d) { d = e; best = p; } }
      if (best) { used.push(best); mind.at.set(h.id, best); }
    }
    for (const p of mind.pts) { let d = 1e9; p.hub = null; for (const h of order) { const q = mind.at.get(h.id), e = q ? Math.hypot(q.x - p.x, q.y - p.y) : 1e9; if (e < d) { d = e; p.hub = h; } } }
    const segs = mind.segs = { far: new Map(), link: new Map(), fold: new Map(), rim: new Map() }, put = (kind, a, b) => { const m = segs[kind], h = mind.pts[a].hub; if (!m.has(h)) m.set(h, []); m.get(h).push(a, b); };
    for (const { kind, i } of mind.lines) for (let k = 1; k < i.length; k++) put(kind, i[k - 1], i[k]);
    for (const [a, b] of mind.links) put("link", a, b);
  }
  function turn(dt, t) {                                  // it sways from side to side, and looks a little towards the pointer
    const quiet = Look.calm, x0 = sx(0) + core.dx, y0 = sy(mind.lift) + core.dy, want = quiet || mx < 0 ? 0 : clamp(-.22, .22, (mx - x0) / w * .5); mind.lean += (want - mind.lean) * (1 - Math.exp(-dt * 2.5));
    const a = .1 + (quiet ? 0 : .34 * Math.sin(t * .21)) + mind.lean, b = quiet ? .04 : .07 * Math.sin(t * .16 + 1), ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b), k = mind.s * cam.z * (1 + core.glow * .02);
    for (const p of mind.pts) { const x = p.x * ca + p.z * sa, z = p.z * ca - p.x * sa, y = p.y * cb - z * sb, f = k / (1 - z / 560); p.X = x0 + x * f; p.Y = y0 + y * f; }
    if (!quiet && R() < dt * 4 && mind.fire.length < 14) { const l = mind.lines[R() * mind.lines.length | 0]; if (l.kind !== "far") spark(l, R() * l.i.length); }
    mind.fire = mind.fire.filter(f => { f.at += f.v * dt; f.age += dt; return f.age < f.life && f.at >= 0 && f.at < f.l.i.length - 1; });
  }
  const spark = (l, at) => mind.fire.push({ l, at, v: (R() < .5 ? -1 : 1) * (13 + R() * 13), age: 0, life: .7 + R() * .9 });
  const inked = new Map(), tint = hue => { if (Look.dark) return hue; if (!inked.has(hue)) inked.set(hue, "#" + [1, 3, 5].map(i => Math.round(parseInt(hue.slice(i, i + 2), 16) * .74).toString(16).padStart(2, "0")).join("")); return inked.get(hue); };
  function think() {
    const all = seen ? .14 : 1, lit = near && (near.kind === "hub" ? near : near.hub), pts = mind.pts, z = clamp(.6, 1.5, mind.s * cam.z * .62), of = h => h ? h.hue : HUE.field;
    const power = h => all * (lit ? h === lit ? 1.35 : .42 : 1) * (1 + (h ? h.glow : 0) * .5 + core.glow * .35);
    for (const [kind, alpha, width] of [["far", .15, .8], ["link", .22, .7], ["fold", .66, 1.25], ["rim", .95, 1.8]]) for (const [h, i] of mind.segs[kind]) {
      g.strokeStyle = tint(of(h)); g.globalAlpha = Math.min(1, alpha * power(h)); g.lineWidth = width * z; g.beginPath();
      for (let k = 0; k < i.length; k += 2) { g.moveTo(pts[i[k]].X, pts[i[k]].Y); g.lineTo(pts[i[k + 1]].X, pts[i[k + 1]].Y); } g.stroke();
    }
    for (const k of mind.dots) { const p = pts[k]; g.fillStyle = tint(of(p.hub)); g.globalAlpha = Math.min(1, .9 * power(p.hub)); g.beginPath(); g.arc(p.X, p.Y, 1.5 * z, 0, TAU); g.fill(); }
    for (const f of mind.fire) {                          // a thought on its way
      const i = Math.floor(f.at), p = pts[f.l.i[i]], q = pts[f.l.i[i + 1]], u = f.at - i, x = p.X + (q.X - p.X) * u, y = p.Y + (q.Y - p.Y) * u, a = all * Math.sin(Math.min(1, f.age / f.life) * Math.PI);
      g.fillStyle = Look.dark ? "#fff" : tint(of(p.hub)); g.globalAlpha = a; g.beginPath(); g.arc(x, y, 2 * z, 0, TAU); g.fill(); g.globalAlpha = a * .25; g.beginPath(); g.arc(x, y, 6.5 * z, 0, TAU); g.fill();
    }
    for (const h of order) { const q = mind.at.get(h.id); if (!q) continue; g.fillStyle = tint(h.hue); g.globalAlpha = Math.min(1, power(h)); g.beginPath(); g.arc(q.X, q.Y, 3.4 * z * h.k, 0, TAU); g.fill(); }
  }
  const onBrain = (x, y) => ((x - sx(0)) / (94 * mind.s * cam.z)) ** 2 + ((y - sy(mind.lift) + 10) / (72 * mind.s * cam.z)) ** 2 < 1;

  /* what a set of hubs covers on screen at zoom z, measured from the middle of the web */
  function box(which, z, alone) {
    const b = alone ? { l: 1e9, r: -1e9, t: 1e9, b: -1e9 } : { l: -96 * mind.s * z, r: 96 * mind.s * z, t: (mind.lift - 82 * mind.s) * z, b: (mind.lift + 90 * mind.s) * z + 46 }, s = clamp(.8, 1.3, z);
    const take = (l, r, t, bo) => { b.l = Math.min(b.l, l); b.r = Math.max(b.r, r); b.t = Math.min(b.t, t); b.b = Math.max(b.b, bo); };
    for (const h of which) {
      take(h.tx * z - 58 * s, h.tx * z + 58 * s, h.ty * z - 40 * s, h.ty * z + 76 * s);
      for (const m of h.kids) { const x = m.tx * z, t = small && m.quiet ? 4 : wide(m, z) + 4; take(m.side < 0 ? x - t : x - 5, m.side < 0 ? x + 5 : x + t, m.ty * z - 9, m.ty * z + 9); }
    }
    return b;
  }
  function best(which, area, most, alone) {
    const W = w - area.left - area.right - 36, T = H - area.top - area.bottom - 22; let lo = .25, hi = most;
    const ok = z => { const b = box(which, z, alone); return b.r - b.l <= W && b.b - b.t <= T; };
    if (ok(hi)) return hi;
    for (let i = 0; i < 14; i++) { const z = (lo + hi) / 2; if (ok(z)) lo = z; else hi = z; }
    return lo;
  }
  function aim(which, area, z, alone) {
    const b = box(which, z, alone); to.z = z; to.x = (b.l + b.r) / 2 / z; to.y = (b.t + b.b) / 2 / z;
    to.cx = (area.left + w - area.right) / 2; to.cy = (area.top + H - area.bottom) / 2 + 3;
  }
  function frameUp() {                                    // the whole web, or the hub you flew to
    if (!w) return;
    free = false; pace = 5.2;
    if (seen) aim([seen], room, Math.max(small ? 1 : .8, best([seen], room, small ? 1 : 1.75, true)), true);
    else aim(order, room, small ? Math.min(1, best(order, room, 1)) : best(order, room, 1.25));
    wake();
  }

  /* ------------------------------------------------------------ what hangs there */
  const wake = ms => up && Motion.wake(ms);
  const node = (kind, more) => ({ kind, x: 0, y: 0, tx: 0, ty: 0, dx: 0, dy: 0, k: 0, want: 1, wait: 0, p: R() * TAU, q: .7 + R() * .6, glow: 0, ...more });
  const thread = (kind, a, b) => ({ kind, a, b, p: R() * TAU, bend: (R() - .5) * .2, heat: 0, on: false });
  function makeHub(a) {
    const n = node("hub", { id: a.id, kids: [], arms: [], side: 1 });
    n.ball = h("span", { class: "ball" }); n.name = h("b"); n.el = h("a", { class: "hub", href: "#map/" + a.id, draggable: "false" }, n.ball, n.name); n.el._n = n;
    return n;
  }
  function makeNote(a) {
    const n = node("note", { id: a.id, nat: 60 });
    n.name = h("span"); n.el = h("a", { class: "leaf", href: "#note/" + a.id, "data-peek": a.id, draggable: "false" }, n.name); n.el._n = n;
    return n;
  }
  function set(data) {
    const fresh = [], old = seen, was = document.activeElement; let anew = false, count = 0;
    const areas = data.areas.map(a => ({ ...a })), known = new Set(areas.map(a => a.id));
    if (data.notes.some(n => !known.has(n.area))) areas.push({ id: "loose", title: "Not placed yet", scene: "box" });
    room = { left: 0, right: 0, top: 64, bottom: 0, ...data.room }; if (!data.spot) open = { ...room };

    order = areas.map(a => {
      let n = hubs.get(a.id); if (!n) { hubs.set(a.id, n = makeHub(a)); anew = true; if (!first) sides.clear(); }
      if (n.scene !== a.scene) { n.scene = a.scene; n.hue = HUE[a.scene] || HUE.field; n.ball.replaceChildren(scene(a.scene)); n.el.style.setProperty("--hue", n.hue); }
      if (n.title !== a.title) { n.title = a.title; n.name.textContent = a.title; }
      n.kids = []; return n;
    });
    const live = new Set(order.map(n => n.id));
    for (const [id, n] of hubs) if (!live.has(id)) { hubs.delete(id); leave(n); anew = true; }
    const there = new Set();
    for (const a of data.notes) {
      there.add(a.id); count++;
      let n = notes.get(a.id); const at = hubs.get(a.area) || hubs.get("loose");
      if (!n) { notes.set(a.id, n = makeNote(a)); n.x = at.x; n.y = at.y; fresh.push(n); anew = true; }
      else if (n.hub !== at) anew = true;
      n.hub = at; at.kids.push(n);
      if (n.title !== a.title || n.sens !== !!a.sens) { n.title = a.title; n.sens = !!a.sens; n.name.textContent = a.title; n.el.replaceChildren(...[n.name, n.sens && icon("lock", "Private")].filter(Boolean)); n.nat = 0; }
      n.daily = !!a.daily; n.fin = !!a.fin; n.el.classList.toggle("daily", n.daily); n.el.classList.toggle("fin", n.fin);
    }
    for (const [id, n] of notes) if (!there.has(id)) { notes.delete(id); leave(n); anew = true; }

    const kept = new Map([...ribs.map(l => [l.b.id, l]), ...ties.map(l => [l.a.id + " " + l.b.id, l])]);
    ribs = order.map(n => kept.get(n.id) || thread("rib", core, n));
    order.forEach(n => { const arms = new Map(n.arms.map(l => [l.b, l])); n.arms = n.kids.map(m => m.arm = arms.get(m) || thread("arm", n, m)); });
    const pairs = new Set(); ties = [];
    for (const [a, b] of data.links || []) { const x = notes.get(a), y = notes.get(b); if (!x || !y || x === y || pairs.has(b + " " + a) || pairs.has(a + " " + b)) continue; pairs.add(a + " " + b); ties.push(kept.get(a + " " + b) || thread("tie", x, y)); }

    if (anew) {                                           // reading order: each area, then its notes
      const want = order.flatMap(n => [n.el, ...n.kids.map(m => m.el)]), have = [...list.children].filter(e => want.includes(e));
      if (want.length !== have.length || want.some((e, i) => e !== have[i])) { list.append(...want); if (was && was !== document.activeElement && list.contains(was)) was.focus({ preventScroll: true }); }
    }
    countEl.textContent = count + (count === 1 ? " note" : " notes");
    measure();

    seen = hubs.get(data.spot) || null;
    el.classList.toggle("in", !!seen);
    for (const n of order) { const me = n === seen; n.el.classList.toggle("seen", me); n.el.setAttribute("href", me ? "#map" : "#map/" + n.id); me ? n.el.setAttribute("aria-current", "true") : n.el.removeAttribute("aria-current"); n.kids.forEach(m => m.el.classList.toggle("seen", me)); }
    arrange(); if (seen && !small) fan(seen, 1.12);
    if (first) begin(fresh); else arrive(fresh);
    if (seen !== old || !free || first) frameUp();
    if (first && w) { Object.assign(cam, to, { z: to.z * .9 }); first = false; }
    if (seen && seen !== old) wave(seen, 1);
    if (near && !near.el.isConnected) near = null;
    glow(); wake();
  }
  function measure() {
    const todo = [...notes.values()].filter(n => !n.nat); if (!todo.length || !w) return;
    list.classList.add("measure"); todo.forEach(n => n.nat = n.el.offsetWidth); list.classList.remove("measure");
    if (!todo[0].nat) todo.forEach(n => n.nat = 0);
  }
  function begin(fresh) {                                 // the first time it grows out of the middle
    if (Look.calm) { order.forEach(n => { n.k = 1; }); fresh.forEach(n => { n.k = 1; }); settle(); return; }
    order.forEach((n, i) => { n.wait = i * .05; fade(n.el, 120 + i * 50); });
    fresh.forEach((n, i) => { n.wait = .28 + i * .5 / Math.max(1, fresh.length); fade(n.el, 420 + i * 420 / Math.max(1, fresh.length)); });
    ribs.forEach(l => send(l, core, 1.2, 1));
  }
  function arrive(fresh) {
    for (const n of order) if (!n.k) fade(n.el, 80);
    for (const n of fresh) { fade(n.el, 520); if (Look.calm) n.k = 1; else { n.wait = .45; const l = ribs.find(r => r.b === n.hub); if (l) send(l, core, 1.7, 0, n.arm); } }
  }
  const fade = (e, delay) => { if (!Look.calm) e.animate([{ opacity: 0 }, { opacity: 1, offset: 1 }], { duration: 420, delay, easing: "cubic-bezier(.23,1,.32,1)", fill: "backwards" }); };
  function leave(n) {
    n.want = 0; ghosts.push(n); if (n.hub) { n.tx = n.hub.tx; n.ty = n.hub.ty; } if (near === n) near = null;
    n.el.removeAttribute("href"); n.el.style.pointerEvents = "none";
    if (Look.calm) n.el.remove(); else n.el.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, fill: "forwards" }).onfinish = () => n.el.remove();
  }
  function settle() { for (const n of [...order, ...notes.values()]) { n.x = n.tx; n.y = n.ty; } }

  /* ------------------------------------------------------------ light */
  const other = (l, n) => l.a === n ? l.b : l.b === n ? l.a : null;
  const threads = () => [...ribs, ...order.flatMap(n => n.arms), ...ties];
  function send(l, from, v = 1, deep = 0, then = null) { if (!Look.calm && sparks.length < 90) sparks.push({ l, back: l.b === from, k: 0, v, deep, then }); }
  function wave(from, deep = 1) { from.glow = 1; for (const l of threads()) if (other(l, from)) send(l, from, 1.5, deep); wake(); }
  function glow() {                                       // what belongs to the thing under the pointer, or to the hub you are in
    const lit = near || seen, all = threads(), on = new Set(lit ? [lit] : []);
    for (const l of all) l.on = false;
    if (lit && lit.kind === "hub") { lit.kids.forEach(m => on.add(m)); for (const l of all) if (l.b === lit || l.a === lit || (l.kind === "tie" && (l.a.hub === lit || l.b.hub === lit))) { l.on = true; on.add(l.a); on.add(l.b); } }
    if (lit && lit.kind === "note") { on.add(lit.hub); for (const l of all) if (other(l, lit) || (l.kind === "rib" && l.b === lit.hub)) { l.on = true; on.add(l.a); on.add(l.b); } }
    el.classList.toggle("lit", !!near);
    for (const n of [...order, ...notes.values()]) { n.on = on.has(n); n.el.classList.toggle("on", n.on); n.el.classList.toggle("near", n === near); }
  }
  function light(n) { if (near === n) return; near = n; glow(); if (n && n.kind !== "core" && !Look.calm) { const l = threads().filter(l => l.on && other(l, n)); l.slice(0, 14).forEach(l => send(l, n, 1.3)); } wake(900); }

  /* ------------------------------------------------------------ drawing */
  const sx = x => (x - cam.x) * cam.z + cam.cx, sy = y => (y - cam.y) * cam.z + cam.cy;
  function curve(l) {
    const a = l.a, b = l.b, ax = sx(a.x) + a.dx, ay = sy(a.y) + a.dy, bx = sx(b.x) + b.dx, by = sy(b.y) + b.dy, s = Math.sin(clock * .45 + l.p), z = cam.z;
    if (l.kind === "rib") { const k = l.bend * .6 + s * .04, q = mind.at.get(b.id), ax = q ? q.X : sx(0), ay = q ? q.Y : sy(0); return [ax, ay, (ax + bx) / 2 - (by - ay) * k, (ay + by) / 2 + (bx - ax) * k, bx, by]; }
    if (l.kind === "arm") return b.quiet ? [ax, ay, (ax + bx) / 2, (ay + by) / 2, bx, by] : [ax, ay, ax + (b.side || 1) * (50 + s * 5) * z, by + s * 2, bx, by];
    if (a.hub === b.hub) return [ax, ay, Math.min(ax, bx) === Math.max(ax, bx) ? ax - a.side * 46 * z : (ax + bx) / 2 - a.side * 46 * z, (ay + by) / 2 + s * 4, bx, by];
    return [ax, ay, sx((a.x + b.x) * .16) + s * 12, sy((a.y + b.y) * .3) + s * 8, bx, by];
  }
  function draw() {
    const ink = Look.dark ? "190,205,255" : "38,58,120", lit = near || seen, z = cam.z;
    g.clearRect(0, 0, w, H);
    for (const [x, y, s, p] of dust) { const W = w * 1.1, X = ((x * W - cam.x * .12 * s + clock * 4 * s) % W + W) % W, Y = y * H + Math.sin(clock * .4 + p) * 6; g.fillStyle = `rgba(${ink},${.17 * s})`; g.beginPath(); g.arc(X, Y, s * 1.5, 0, TAU); g.fill(); }
    const away = n => seen && n.kind !== "core" && n !== seen && n.hub !== seen ? .16 : 1, pathOf = c => { g.moveTo(c[0], c[1]); g.quadraticCurveTo(c[2], c[3], c[4], c[5]); };
    const strong = [], line = (l, alpha, width) => { if (l.on || l.heat > .06) { strong.push([l, alpha, width]); return; } const a = alpha * Math.min(l.a.k, l.b.k) * Math.min(away(l.a), away(l.b)) * (lit ? .42 : 1); if (a < .012) return; g.globalAlpha = a; g.lineWidth = width; g.beginPath(); pathOf(curve(l)); g.stroke(); };
    g.strokeStyle = `rgb(${ink})`;
    for (const l of ties) line(l, Look.dark ? .2 : .17, .9);
    for (const n of order) for (const l of n.arms) line(l, .3, .9);
    think();
    g.strokeStyle = `rgb(${ink})`; for (const l of ribs) line(l, .42, 1.6);
    for (const [l, alpha, width] of strong) {
      const a = Math.min(.95, alpha * (l.on ? 2.1 : lit ? .42 : 1) + l.heat * .5) * Math.min(l.a.k, l.b.k) * (l.on ? 1 : Math.min(away(l.a), away(l.b)));
      const hue = l.b.hue || (l.b.hub || l.a.hub || {}).hue || HUE.field; g.strokeStyle = hue; g.globalAlpha = a; g.lineWidth = width * (l.on ? 1.5 : 1.15); g.beginPath(); pathOf(curve(l)); g.stroke();
    }
    const r = clamp(2.9, 5.4, 3.9 * z);
    for (const m of notes.values()) dot(m, r * (m === near ? 1.45 : 1), (lit && !m.on ? .5 : 1) * away(m));
    for (const m of ghosts) if (m.kind === "note") dot(m, r, 1);
    for (let i = sparks.length - 1; i >= 0; i--) {
      const s = sparks[i], c = curve(s.l), k = s.back ? 1 - s.k : s.k, u = 1 - k, x = u * u * c[0] + 2 * u * k * c[2] + k * k * c[4], y = u * u * c[1] + 2 * u * k * c[3] + k * k * c[5], big = s.deep || s.then ? 1.5 : 1;
      const f = Math.min(away(s.l.a), away(s.l.b)) * Math.min(s.l.a.k, 1); g.fillStyle = Look.dark ? "#fff" : s.l.b.hue || (s.l.b.hub || {}).hue || "#2459b5";
      g.globalAlpha = f; g.beginPath(); g.arc(x, y, 2 * big, 0, TAU); g.fill(); g.globalAlpha = .25 * f; g.beginPath(); g.arc(x, y, 6 * big, 0, TAU); g.fill();
    }
    g.globalAlpha = 1;
  }
  function dot(m, r, alpha) {
    if (m.k < .02) return;
    const x = sx(m.x) + m.dx, y = sy(m.y) + m.dy, q = r * m.k * (1 + m.glow * .6); g.globalAlpha = alpha * (m.fin ? .55 : 1);
    if (m.daily) { g.strokeStyle = m.hub.hue; g.lineWidth = Math.max(1.5, r * .5); g.beginPath(); g.arc(x, y, Math.max(.5, q - .6), 0, TAU); g.stroke(); }
    else { g.fillStyle = m.hub.hue; g.beginPath(); g.arc(x, y, q, 0, TAU); g.fill(); }
  }

  /* ------------------------------------------------------------ one picture */
  function frame(dt, t) {
    clock = t;
    const e = 1 - Math.exp(-dt * pace), soft = 1 - Math.exp(-dt * 7), quiet = Look.calm;
    for (const k in cam) { const d = to[k] - cam[k]; cam[k] = Math.abs(d) < (k === "z" ? .0004 : .04) ? to[k] : cam[k] + d * e; }
    for (const n of [core, ...order, ...notes.values(), ...ghosts]) {
      if (n.wait > 0) { n.wait -= dt; if (n.hub) { n.x = n.hub.x; n.y = n.hub.y; } continue; }
      n.x += (n.tx - n.x) * soft; n.y += (n.ty - n.y) * soft; if (Math.abs(n.tx - n.x) < .05) n.x = n.tx; if (Math.abs(n.ty - n.y) < .05) n.y = n.ty;
      if (n !== core) n.k = quiet && n.want ? 1 : n.k + (n.want - n.k) * (1 - Math.exp(-dt * (n.want ? 6 : 11)));
      n.glow *= Math.exp(-dt * 1.7); let dx = 0, dy = 0;
      if (!quiet) {                                       // a little breath, and a lean towards the pointer
        const a = DRIFT[n.kind] || 1.4; dx = Math.sin(t * .6 * n.q + n.p) * a; dy = Math.cos(t * .5 * n.q + n.p * 2) * a;
        const X = mx - sx(n.x), Y = my - sy(n.y), d = Math.hypot(X, Y); if (d < 130 && d > 1) { const f = (1 - d / 130) ** 2 * Math.min(d * .5, n.kind === "note" ? 6 : 9); dx += X / d * f; dy += Y / d * f; }
      }
      n.dx += (dx - n.dx) * soft; n.dy += (dy - n.dy) * soft;
    }
    if (ghosts.length) ghosts = ghosts.filter(n => n.k > .02);
    if (!quiet && R() < dt * 2.2) { const pool = R() < .45 ? ribs : ties.length && R() < .5 ? ties : (order[R() * order.length | 0] || { arms: [] }).arms, l = pool[R() * pool.length | 0]; if (l) send(l, l.kind === "tie" && R() < .5 ? l.b : l.a, .6); }
    for (let i = sparks.length - 1; i >= 0; i--) {
      const s = sparks[i]; s.k += dt * s.v * 1.1; s.l.heat = Math.max(s.l.heat, s.deep || s.then ? .9 : .4); if (s.k < 1) continue;
      sparks.splice(i, 1); const end = s.back ? s.l.a : s.l.b; end.glow = Math.max(end.glow, s.deep || s.then ? .8 : .3);
      if (s.then) send(s.then, s.then.a, 1.8, 0); else if (s.deep > 0 && end.arms) end.arms.slice(0, 16).forEach(l => send(l, end, 1.6, s.deep - 1));
    }
    for (const l of ribs) l.heat *= 1 - dt * 1.4; for (const n of order) for (const l of n.arms) l.heat *= 1 - dt * 1.4; for (const l of ties) l.heat *= 1 - dt * 1.4;
    turn(dt, t); draw(); lay();
  }
  function put(n, e, s) { if (n.at !== s) { n.at = s; e.style.transform = s; } }
  function lay() {                                        // the real elements; written only when they really move
    const z = cam.z, fs = Math.round(FS * size(z) * 10) / 10, c = Math.round(cap(z)), far = small ? !seen : row * z < 13.2, hs = clamp(.8, 1.3, z);
    if (fs !== sized.fs) { sized.fs = fs; list.style.setProperty("--fs", fs + "px"); }
    if (c !== sized.cap) { sized.cap = c; list.style.setProperty("--cap", c + "px"); }
    if (el._far !== far) { el._far = far; el.classList.toggle("far", far); }
    put(core, coreEl, `translate(${Math.round(sx(0))}px,${Math.round(sy(mind.lift + 90 * mind.s))}px) translate(-50%,0) scale(${clamp(.8, 1.25, z).toFixed(3)})`);
    for (const n of order) {
      put(n, n.el, `translate(${Math.round(sx(n.x))}px,${Math.round(sy(n.y))}px) scale(${(hs * (.6 + .4 * n.k)).toFixed(3)})`);
      const b = `translate(${n.dx.toFixed(1)}px,${n.dy.toFixed(1)}px) scale(${(1 + n.glow * .08).toFixed(3)})`; if (n.bat !== b) { n.bat = b; n.ball.style.transform = b; }
    }
    const many = notes.size > MANY;
    for (const m of notes.values()) {
      const show = !m.quiet && (!seen || m.hub === seen) && (!far || m === near || m.on && near && near.kind === "note" || m.el === document.activeElement);
      if (!show) { if (many !== m.el.hidden && !m.el.matches(":focus")) m.el.hidden = many; continue; }
      const x = Math.round(sx(m.x)), y = Math.round(sy(m.y));
      if (many) { const off = (x < -260 || x > w + 260 || y < -30 || y > H + 30) && m.el !== document.activeElement; if (m.el.hidden !== off) m.el.hidden = off; if (off) continue; } else if (m.el.hidden) m.el.hidden = false;
      put(m, m.el, m.side < 0 ? `translate(${x + 8}px,${y}px) translate(-100%,-50%)` : `translate(${x - 8}px,${y}px) translate(0,-50%)`);
      if (m.lean !== m.side) { m.lean = m.side; m.el.classList.toggle("left", m.side < 0); }
    }
  }

  /* ------------------------------------------------------------ getting around */
  function zoom(f, px = to.cx, py = to.cy) {
    const z = clamp(.25, 2.5, to.z * f), x = (px - to.cx) / to.z + to.x, y = (py - to.cy) / to.z + to.y;
    to.z = z; to.x = x - (px - to.cx) / z; to.y = y - (py - to.cy) / z; free = true; pace = 14; wake();
  }
  function bring(n) {                                     // a focused title or hub has to be on screen and readable
    const z = to.z, far = n.kind === "note" && !n.quiet && row * z < 13.2, x = (n.tx - to.x) * z + to.cx, y = (n.ty - to.y) * z + to.cy, pad = 60;
    const wide = n.kind === "note" ? 200 : 70, l = x - (n.side < 0 ? wide : 20), r = x + (n.side < 0 ? 20 : wide);
    if (far) { to.z = 1; to.x = n.tx; to.y = n.ty; }
    else if (l < room.left + 8 || r > w - room.right - 8 || y < room.top + pad / 2 || y > H - room.bottom - pad) { to.x = n.tx; to.y = n.ty; }
    else return;
    free = true; pace = 6; wake();
  }
  function dotAt(x, y, reach) { let hit = null, d = reach; for (const m of notes.values()) { if (seen && m.hub !== seen) continue; const q = Math.hypot(sx(m.x) + m.dx - x, sy(m.y) + m.dy - y); if (q < d) { d = q; hit = m; } } return hit; }
  function hubAt(x, y, reach) { let hit = null, d = reach; for (const n of order) { const q = Math.hypot(sx(n.x) - x, sy(n.y) - y); if (q < d) { d = q; hit = n; } } return hit; }
  function listen() {
    const at = e => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }, fingers = new Map(); let grab = null, moved = false;
    el.addEventListener("wheel", e => { e.preventDefault(); zoom(Math.exp(-e.deltaY * (e.deltaMode ? .05 : .0016)), ...at(e)); }, { passive: false });
    el.addEventListener("pointerdown", e => { if (e.button || e.target.closest(".tools")) return; fingers.set(e.pointerId, at(e)); moved = fingers.size > 1; grab = fingers.size > 1 ? null : { x: e.clientX, y: e.clientY, ox: to.x, oy: to.y }; });
    el.addEventListener("pointermove", e => {
      const [x, y] = at(e); mx = x; my = y;
      if (fingers.size === 2 && fingers.has(e.pointerId)) {            // two fingers: closer is smaller
        const [a, b] = [...fingers.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); fingers.set(e.pointerId, [x, y]); const [c, f] = [...fingers.values()];
        zoom(Math.hypot(c[0] - f[0], c[1] - f[1]) / Math.max(1, d), (c[0] + f[0]) / 2, (c[1] + f[1]) / 2); return;
      }
      if (grab && fingers.has(e.pointerId)) {
        const dx = e.clientX - grab.x, dy = e.clientY - grab.y; if (!moved && Math.hypot(dx, dy) < 5) return;
        if (!moved) { moved = true; el.setPointerCapture(e.pointerId); el.classList.add("drag"); light(null); }
        to.x = grab.ox - dx / to.z; to.y = grab.oy - dy / to.z; free = true; pace = 30; wake(); return;
      }
      if (e.target === cv && e.pointerType !== "touch") { const m = small && !seen ? null : dotAt(x, y, 11); light(m); cv.style.cursor = m || (!seen && onBrain(x, y)) ? "pointer" : ""; }
    });
    const drop = e => { fingers.delete(e.pointerId); if (!fingers.size) { grab = null; el.classList.remove("drag"); setTimeout(() => moved = false); } };
    el.addEventListener("pointerup", drop); el.addEventListener("pointercancel", drop);
    el.addEventListener("pointerleave", () => { mx = my = -999; if (!grab) light(null); });
    el.addEventListener("pointerover", e => { const n = e.target.closest(".hub,.leaf"); if (n && n._n && !grab && e.pointerType !== "touch") light(n._n); });
    el.addEventListener("pointerout", e => { if (e.target.closest(".hub,.leaf") && !(e.relatedTarget && e.relatedTarget.closest && e.relatedTarget.closest(".hub,.leaf") === e.target.closest(".hub,.leaf"))) light(null); });
    el.addEventListener("click", e => {
      if (moved) { e.preventDefault(); e.stopPropagation(); return; }
      if (e.target !== cv) return;
      const [x, y] = at(e), m = small && !seen ? null : dotAt(x, y, 13), n = small && !seen && hubAt(x, y, 66);
      if (m) location.hash = "note/" + m.id; else if (n) location.hash = "map/" + n.id; else if (seen) location.hash = "map"; else if (onBrain(x, y)) home();
    }, true);
    el.addEventListener("focusin", e => { const n = e.target._n; if (n && e.target.matches(":focus-visible")) { light(n); if (!(seen && n.hub === seen && small)) bring(n); } });
    el.addEventListener("focusout", e => { if (near && near.el === e.target) light(null); });
    addEventListener("resize", () => { if (up) { measured(); frameUp(); } });
  }
  function measured() {                                   // the window has a (new) size
    w = el.clientWidth; H = el.clientHeight; small = w < 860; el.classList.toggle("small", small); if (!w) return;
    const d = Math.min(2, devicePixelRatio || 1); cv.width = w * d; cv.height = H * d; g.setTransform(d, 0, 0, d, 0, 0);
    measure(); arrange(); if (seen && !small) fan(seen, 1.12);
  }

  /* the brain: everything back in view, and a thought sent out to every area */
  function home() { if (seen) location.hash = "map"; else frameUp(); wave(core); for (let i = 0; i < 10 && !Look.calm; i++) { const l = mind.lines[R() * mind.lines.length | 0]; if (l.kind !== "far") spark(l, R() * l.i.length); } }
  const actor = { frame };
  return {
    open(into) {
      if (el) return; el = into; el.classList.add("web");
      cv = h("canvas", { "aria-hidden": "true" }); g = cv.getContext("2d"); list = h("div", { class: "hung" });
      coreEl = h("button", { class: "core", type: "button", title: "Show everything", onclick: home }, h("b", null, "Second brain"), countEl = h("small"));
      const tool = (name, label, f) => h("button", { class: "btn square glass", type: "button", "aria-label": label, title: label, onclick: f }, icon(name));
      el.append(cv, coreEl, list, h("p", { class: "legend" }, h("span", null, h("i", { class: "full" }), "On the Brain"), h("span", null, h("i"), "On Daily life")),
        h("div", { class: "tools" }, tool("minus", "Zoom out", () => { zoom(1 / 1.3); pace = 8; }), tool("plus", "Zoom in", () => { zoom(1.3); pace = 8; }), tool("fit", "Fit to screen", frameUp)));
      listen();
    },
    show(yes) {
      if (!el || up === yes) return; up = yes; el.hidden = !yes;
      if (!yes) { Motion.stop(actor); near = null; mx = my = -999; sparks.length = 0; return; }
      measured(); frameUp(); if (w) { if (first && order.length) { Object.assign(cam, to, { z: to.z * .9 }); if (Look.calm) settle(); first = false; } else Object.assign(cam, to); }
      glow(); Motion.play(actor);
    },
    set(data) { if (el) set(data); },
    fit() { if (el && up) frameUp(); },
  };
})();
