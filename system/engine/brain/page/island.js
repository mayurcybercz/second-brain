/* ---------------------------------------------------------------- the island behind Daily life
   A small floating world, drawn with three.js: a place for each shelf (the camera glides to the one you open)
   and a tree for each habit (in blossom once it is done today). page.js tells it what is true through
   Island.set(); it never changes anything itself, it only follows links. Needs THREE (three.min.js). */
const Island = (() => {
  /* ------------------------------------------------------------ building blocks
     Everything is made from small shapes. What does not move is joined per group into one shape with a colour
     in each corner (`bake`), so the graphics card gets some fifty things to draw instead of four hundred. */
  let FLAT = null, WIN = null;
  const shade = (color, more) => { const m = new THREE.MeshStandardMaterial({ color, roughness: .86, flatShading: true, ...more }); return m; };
  const put = (geo, c, x = 0, y = 0, z = 0, p) => {
    const plain = typeof c === "string", o = new THREE.Mesh(geo, plain ? FLAT : c);
    if (plain) o.tone = new THREE.Color(c);
    o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; if (p) p.add(o); return o;
  };
  const box = (p, c, w, hh, d, x, y, z) => put(new THREE.BoxGeometry(w, hh, d), c, x, y, z, p);
  const cyl = (p, c, r1, r2, hh, x, y, z, n = 10) => put(new THREE.CylinderGeometry(r1, r2, hh, n), c, x, y, z, p);
  const cone = (p, c, r, hh, n, x, y, z) => put(new THREE.ConeGeometry(r, hh, n), c, x, y, z, p);
  const ball = (p, c, r, x, y, z, n = 1) => put(new THREE.IcosahedronGeometry(r, n), c, x, y, z, p);
  const group = (p, x = 0, y = 0, z = 0) => { const g = new THREE.Group(); g.position.set(x, y, z); if (p) p.add(g); return g; };
  const still = (p, x, y, z) => { const g = group(p, x, y, z); g.still = true; return g; };       // never moves inside its parent
  const bare = o => { o.castShadow = false; return o; };
  function bake(g) {
    const heaps = new Map();
    const gather = (from, at) => {
      for (const o of [...from.children]) {
        if (!o.isMesh && !o.still) { if (o.isGroup) bake(o); continue; }
        if (o.isMesh && !o.tone && !o.material.join) continue;
        o.updateMatrix(); const m = at.clone().multiply(o.matrix);
        if (!o.isMesh) { gather(o, m); if (!o.children.length) from.remove(o); continue; }
        const key = o.material.uuid + o.castShadow; if (!heaps.has(key)) heaps.set(key, { m: o.material, cast: o.castShadow, pos: [], col: [] });
        const heap = heaps.get(key), geo = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry, p = geo.attributes.position.clone().applyMatrix4(m);
        for (const v of p.array) heap.pos.push(v);
        if (o.tone) for (let i = 0; i < p.count; i++) heap.col.push(o.tone.r, o.tone.g, o.tone.b);
        from.remove(o);
      }
    };
    gather(g, new THREE.Matrix4());
    for (const { m, cast, pos, col } of heaps.values()) {
      const geo = new THREE.BufferGeometry(); geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      if (col.length) geo.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
      geo.computeVertexNormals(); const o = new THREE.Mesh(geo, m); o.castShadow = cast; o.receiveShadow = true; g.add(o);
    }
  }
  /* many small things that each move on their own, drawn as one */
  function swarm(p, geo, m, n) { const s = new THREE.InstancedMesh(geo, m, n); s.frustumCulled = false; p.add(s); return s; }
  let rnd = () => .5;                                     // the same island every time
  const seeded = s => () => (s = (s * 16807) % 2147483647) / 2147483647;

  /* light for each time of day: sun colour, strength, where it stands; glow of sky and ground; its strength; lamps; clouds */
  const LIGHT = {
    morning: ["#ffdcae", 3.1, [-9, 9, 10], "#d8ecff", "#86a968", 1.75, 0, "#fff4e6"], afternoon: ["#fff6e2", 3.3, [5, 15, 8], "#dff1ff", "#8fb774", 2, 0, "#ffffff"],
    evening: ["#ff9a5e", 3, [12, 5.5, 6], "#a283cf", "#5d4a78", 1.5, .75, "#ffc9bd"], night: ["#9db3ff", 1.15, [-7, 12, 5], "#4a5fb8", "#1c2450", 1.35, 1, "#8f9cd0"],
  };
  const SPOT = { board: [-5.5, 1.5, .2], stall: [-2.5, 4.75, .08], shelf: [5.45, .9, -.2], sofa: [-4.7, -3.3, .16], notebook: [3.3, 4.6, -.12] };
  const TOP = { board: 3.1, stall: 3.1, shelf: 2.6, sofa: 3.5, notebook: 2.75 };      // how high above a place its sign hangs

  /* where the trees stand: on an arc before the tower while there is room, then on free ground further out */
  const ARC = { 1: [40], 2: [140, 40], 3: [142, 62, 26], 4: [148, 107, 66, 25], 5: [160, 127, 94, 60, 25] };
  const FREE = [[-2.95, .85], [-2, 2.05], [-.7, 2.6], [.75, 2.6], [2, 1.95], [2.9, .65], [.1, 4], [1.15, 4.15], [-3.35, -.7], [3.25, -1], [-.25, 5.35], [.95, 5.5], [-2.2, -2.3], [2.5, -2.5]];
  const grove = n => ARC[n] ? ARC[n].map(d => [Math.cos(d * .01745) * 2.85, Math.sin(d * .01745) * 2.75 - .3]) : FREE.slice(0, n);

  function ground(p) {
    const N = 56, rim = Array.from({ length: N }, (_, i) => { const a = i / N * 6.283; return 8.7 + .55 * Math.sin(a * 3 + 1) + .35 * Math.sin(a * 7) + rnd() * .3; });
    const rings = (ys, ks, jag) => {
      const pos = [], at = ys.map((y, r) => rim.map((R, i) => { const a = i / N * 6.283, w = r && jag, k = R * ks[r] + (w ? (rnd() - .5) * jag : 0); return [Math.cos(a) * k, y + (w ? (rnd() - .5) * jag * .6 : 0), Math.sin(a) * k * .86]; }));
      for (let r = 0; r < ys.length - 1; r++) for (let i = 0; i < N; i++) { const a = at[r][i], b = at[r][(i + 1) % N], c = at[r + 1][i], d = at[r + 1][(i + 1) % N]; pos.push(...a, ...b, ...c, ...b, ...d, ...c); }
      const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); return g;
    };
    bare(put(rings([0, 0, 0], [.001, .55, 1]), "#7cc47a", 0, 0, 0, p)); bare(put(rings([0, -.45], [1, .985]), "#5da65f", 0, 0, 0, p));
    bare(put(rings([-.45, -1.3, -2.5, -3.9, -5], [.985, .84, .6, .33, .07], 1), "#a47a5d", 0, 0, 0, p));
    for (let i = 0; i < 46; i++) { const a = rnd() * 6.283, d = Math.sqrt(rnd()) * 7.6; bare(ball(p, ["#fff3c4", "#ffb3c7", "#ffffff", "#ffd25a"][i % 4], .07, Math.cos(a) * d, .07, Math.sin(a) * d * .86, 0)); }
  }
  function stones(p, from, to) {
    const dx = to[0] - from[0], dz = to[1] - from[1], d = Math.hypot(dx, dz), n = Math.round(d / .62);
    for (let i = 1; i < n; i++) { const k = i / n, w = Math.sin(k * 3.14) * .35; bare(cyl(p, "#efe2c6", .23 + rnd() * .06, .27, .07, from[0] + dx * k + w * dz / d, .03, from[1] + dz * k - w * dx / d, 7)); }
  }
  function pine(p, x, z, s) {
    const g = still(p, x, 0, z); g.scale.setScalar(s); cyl(g, "#8a5d3c", .1, .13, .5, 0, .25, 0, 6);
    for (const [r, hh, y] of [[.72, 1, .85], [.56, .9, 1.4], [.38, .8, 1.95]]) cone(g, "#3f8f62", r, hh, 7, 0, y, 0);
  }

  /* ------------------------------------------------------------ the five places, named after their pictures
     Each gets its group, a list for what moves (f(t, k): k is how excited it is, 0 to 1), and a list for lamps. */
  const MAKE = {
    board(g, live) {
      for (const x of [-1.15, 1.15]) box(g, "#8d6141", .17, 2.5, .17, x, 1.25, 0);
      box(g, "#a87148", 2.7, 1.75, .13, 0, 1.6, 0); box(g, "#e6bd86", 2.42, 1.48, .1, 0, 1.6, .06);
      for (const s of [-1, 1]) box(g, "#d9603f", 3.1, .1, .62, 0, 2.66, s * .24).rotation.x = s * .62;
      const notes = [["#fff0a0", -.8, 1.98], ["#ffc9b5", -.1, 2.04], ["#bfe3ff", .66, 1.93], ["#c9f0c8", -.62, 1.3], ["#fff0a0", .1, 1.4], ["#e3d0ff", .78, 1.27]].map(([c, x, y]) => {
        const pin = group(g, x, y + .24, .13); bare(box(pin, c, .52, .52, .02, 0, -.24, .01)); bare(ball(pin, "#e4573d", .045, 0, -.03, .04)); pin.rotation.z = (rnd() - .5) * .24; return pin;
      });
      live.push((t, k) => notes.forEach((n, i) => { n.rotation.x = -.05 - .05 * Math.sin(t * 2.1 + i) - k * .22 * (1 + Math.sin(t * 9 + i * 2)); }));
    },
    stall(g, live) {
      for (const x of [-1.35, 1.35]) for (const z of [-.6, .7]) box(g, "#b98a5c", .12, z > 0 ? 2.1 : 2.5, .12, x, z > 0 ? 1.05 : 1.25, z);
      box(g, "#c98f5a", 2.9, .85, .8, 0, .43, .55); box(g, "#e0ad74", 3.05, .12, .98, 0, .9, .55);
      for (const [c, x] of [["#e4573d", -.95], ["#f7a13b", 0], ["#79b84d", .95]]) {
        box(g, "#a8713f", .84, .22, .66, x, 1.05, .56);
        for (let i = 0; i < 9; i++) ball(g, c, .145, x - .25 + (i % 3) * .25, 1.2 + (i === 4 ? .12 : 0), .36 + Math.floor(i / 3) * .2);
      }
      const roof = still(g, 0, 2.5, -.62); roof.rotation.x = .27;
      for (let i = 0; i < 8; i++) { const c = i % 2 ? "#fff6ea" : "#e4573d"; box(roof, c, .4, .07, 1.75, -1.4 + i * .4, 0, .86); cyl(roof, c, .2, .2, .07, -1.4 + i * .4, -.02, 1.74); }
      const sign = group(g, 0, 1.85, 1.02); bare(box(sign, "#fff6ea", 1, .3, .05, 0, -.18, 0));
      live.push((t, k) => { sign.rotation.z = Math.sin(t * 1.6) * .04 + k * Math.sin(t * 7) * .1; });
    },
    shelf(g, live) {
      box(g, "#bfe7e2", 3, .12, 2.1, 0, .06, 0); for (let i = 0; i < 6; i++) box(g, i % 2 ? "#e9fbf8" : "#8fd3cb", .5, .02, 2.1, -1.25 + i * .5, .13, 0);
      box(g, "#7cc8c0", 3, 2.1, .14, 0, 1.1, -.98); cyl(g, "#dba24c", .6, .6, .08, -.6, 1.45, -.88, 24).rotation.x = 1.571; cyl(g, "#eafcff", .5, .5, .1, -.6, 1.45, -.86, 24).rotation.x = 1.571;
      box(g, "#fffaf0", .9, .07, .3, .75, 1.35, -.78); [["#f2694a", .5], ["#ffd25a", .75], ["#7a6be0", .98]].forEach(([c, x], i) => cyl(g, c, .07, .08, .3 + i * .05, x, 1.54, -.78, 8));
      const tub = still(g, .1, .16, .35); cyl(tub, "#ffffff", .98, .78, .66, 0, .36, 0, 20).scale.z = .62; bare(cyl(tub, "#7fd6ef", .9, .9, .03, 0, .69, 0, 20)).scale.z = .6;
      const foam = Array.from({ length: 11 }, () => [rnd() * 6, (rnd() - .5) * 1.4, (rnd() - .5) * .6, .1 + rnd() * .09]), m = new THREE.Matrix4();
      const bubbles = swarm(g, new THREE.IcosahedronGeometry(1, 1), shade("#ffffff", { transparent: true, opacity: .86, roughness: .3 }), foam.length); bubbles.position.set(.1, .16, .35);
      live.push((t, k) => {
        foam.forEach(([p, x, z, r], i) => { const c = (t * (.16 + k * .25) + p) % 1, s = r * (i % 3 ? 1 : Math.sin(Math.min(1, c * 1.02) * 3.14) + .01); bubbles.setMatrixAt(i, m.makeScale(s, s, s).setPosition(x + Math.sin(t + i) * .06, .72 + c * (i % 3 ? .18 : 1.5), z)); });
        bubbles.instanceMatrix.needsUpdate = true;
      });
    },
    sofa(g, live, lamps) {
      for (const x of [-1.5, 1.5]) box(g, "#594a66", .13, 2.9, .13, x, 1.45, -1);
      box(g, "#3a3048", 3.5, 2.05, .12, 0, 2, -1);
      const cv = document.createElement("canvas"); cv.width = 320; cv.height = 184;
      const x = cv.getContext("2d"), film = new THREE.CanvasTexture(cv); film.colorSpace = THREE.SRGBColorSpace;
      g.add(new THREE.Mesh(new THREE.PlaneGeometry(3.24, 1.82), new THREE.MeshBasicMaterial({ map: film }))); g.children.at(-1).position.set(0, 2, -.93);
      let drawn = -1;
      live.push(t => {
        if (drawn >= 0 && t - drawn < .08) return;
        drawn = t; const s = x.createLinearGradient(0, 0, 0, 184); s.addColorStop(0, "#ff8a6e"); s.addColorStop(1, "#ffd98f"); x.fillStyle = s; x.fillRect(0, 0, 320, 184);
        x.fillStyle = "#fff6d8"; x.beginPath(); x.arc(160 + Math.sin(t * .05) * 80, 72 + Math.sin(t * .2) * 10, 24, 0, 7); x.fill();
        for (const [c, y, v, a] of [["#d2668c", 112, 9, 18], ["#a03f78", 136, 16, 15], ["#5d2460", 160, 28, 10]]) { x.fillStyle = c; x.beginPath(); x.moveTo(0, 184); for (let i = 0; i <= 320; i += 16) x.lineTo(i, y + Math.sin((i + t * v) * .024) * a); x.lineTo(320, 184); x.fill(); }
        film.needsUpdate = true;
      });
      const so = still(g, 0, 0, 1.05); box(so, "#3d63c4", 2.3, .5, .95, 0, .37, 0); box(so, "#4a74dc", 2.3, .78, .28, 0, .84, .42); for (const s of [-1, 1]) box(so, "#3457ad", .3, .74, .95, s * 1.2, .49, 0);
      box(so, "#ffd25a", .46, .46, .16, -.6, .86, .12).rotation.set(.3, .1, .3); box(so, "#f2694a", .46, .46, .16, .62, .86, .12).rotation.set(.3, -.1, -.25);
      lamps.push([0, 2, .3, "#ffb08a", 9]);
    },
    notebook(g, live, lamps) {
      box(g, "#b98a5c", .16, .85, .16, -.85, .4, -.3); box(g, "#b98a5c", .16, .85, .16, .85, .4, -.3); box(g, "#b98a5c", 1.9, .12, .14, 0, .32, .42);
      const b = still(g, 0, .62, 0); b.rotation.x = .5;
      for (const s of [-1, 1]) {
        box(b, "#3f5fb5", 1.28, .07, 1.72, s * .65, 0, 0).rotation.z = s * .07; box(b, "#fffdf5", 1.16, .13, 1.56, s * .62, .07, 0).rotation.z = s * .07;
        for (let i = 0; i < 5; i++) bare(box(b, i ? "#a9b6d8" : "#f2694a", i === 4 ? .5 : .8, .02, .045, s * .62 - (i === 4 ? .15 : 0), .17, -.5 + i * .25)).rotation.z = s * .07;
      }
      const pen = group(g, 1.2, 1.35, .5); cyl(pen, "#ffc93c", .1, .1, 1.25, 0, .2, 0, 6); cone(pen, "#f2d3a0", .1, .25, 6, 0, -.55, 0).rotation.x = Math.PI; cyl(pen, "#f28ca0", .1, .1, .16, 0, .9, 0, 6);
      const bulb = group(g, -.1, 2.2, 0); bare(ball(bulb, shade("#ffe27a", { emissive: "#ffb92e", emissiveIntensity: .7 }), .34, 0, 0, 0, 2)); bare(cyl(bulb, "#8b93a8", .15, .12, .22, 0, -.38, 0, 8));
      live.push((t, k) => { const w = Math.sin(t * (1 + k * 5)); bulb.position.y = 2.25 + Math.sin(t * 1.3) * .1; bulb.rotation.y = t * .6; pen.position.x = 1.15 + w * (.04 + k * .1); pen.rotation.z = -.5 + w * (.04 + k * .06); });
      lamps.push([-.1, 2.3, .5, "#ffd073", 7]);
    },
  };

  /* ------------------------------------------------------------ the world, once */
  let el = null, signs = null, flat = false, shown = false, hover = null, first = true, quiet = false;
  let now = { shelves: [], habits: [], spot: null, room: { left: 0, right: 0, bottom: 0 } };
  const trees = new Map(), tags = new Map();              // by habit, by shelf
  let W = null;                                           // everything that was built in 3D

  function build(canvas, context) {
    rnd = seeded(77);
    const renderer = new THREE.WebGLRenderer({ canvas, context, antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.5)); renderer.toneMapping = THREE.NeutralToneMapping;
    renderer.shadowMap.enabled = true; renderer.shadowMap.autoUpdate = false;
    FLAT = shade("#fff", { vertexColors: true }); FLAT.join = true; WIN = shade("#ffd766", { emissive: "#ffb73d", emissiveIntensity: 0 }); WIN.join = true;
    const stage = new THREE.Scene(), cam = new THREE.PerspectiveCamera(27, 1, 1, 140), world = group(stage), lamps = [];
    const sun = new THREE.DirectionalLight("#fff", 3), sky = new THREE.HemisphereLight("#fff", "#888", 1.6); stage.add(sun, sun.target, sky);
    sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -.0006; sun.shadow.normalBias = .03; Object.assign(sun.shadow.camera, { left: -11, right: 11, top: 11, bottom: -11, near: 1, far: 45 });
    ground(world);

    /* the clock tower in the middle tells the real time */
    const tower = group(world, 0, 0, -.5); cyl(tower, "#efe2c6", 1.5, 1.6, .12, 0, .06, 0, 20); box(tower, "#fff3df", 1.05, 3.3, 1.05, 0, 1.7, 0); box(tower, "#e9d3ad", 1.25, .14, 1.25, 0, 3.4, 0);
    cone(tower, "#3f87a0", 1.02, 1.45, 4, 0, 4.18, 0).rotation.y = .785; cyl(tower, "#ffffff", .42, .42, .06, 0, 2.7, .54, 28).rotation.x = 1.571; bare(box(tower, "#9a5b3a", .4, .72, .06, 0, .48, .53)); cyl(tower, "#7b5b48", .025, .025, .7, 0, 5.15, 0, 5);
    const hand = (len, w) => { const p = group(tower, 0, 2.7, .6); bare(box(p, "#2b3354", w, len, .03, 0, len / 2, 0)); return p; }, hours = hand(.22, .06), minutes = hand(.32, .04);
    const cloth = group(tower, 0, 5.33, 0); box(cloth, "#f2694a", .5, .28, .03, .27, 0, 0);
    /* houses, the mill, pines */
    for (const [x, z, c, s] of [[1.4, -5.5, "#d95f3b", .95], [-.8, -6, "#3b86a3", 1.1], [3.2, -4.9, "#3b86a3", .85]]) {
      const g = still(world, x, 0, z); g.scale.setScalar(s); box(g, "#fff3df", 1.3, 1.25, 1.1, 0, .62, 0); const r = cone(g, c, 1.14, .95, 4, 0, 1.7, 0); r.rotation.y = .785; r.scale.z = .88;
      for (const k of [-.32, .32]) bare(box(g, WIN, .27, .34, .05, k, .72, .55));
    }
    const mill = still(world, 5.4, 0, -3.2); cyl(mill, "#fff3df", .55, .85, 2.7, 0, 1.35, 0, 8); cone(mill, "#d95f3b", .75, .8, 8, 0, 3.1, 0); bare(box(mill, WIN, .26, .34, .06, 0, 1.2, .74));
    const sails = group(world, 5.4, 2.55, -2.34); ball(sails, "#8d6141", .13, 0, 0, .05); for (let i = 0; i < 4; i++) { const a = still(sails); a.rotation.z = i * 1.571 + .4; box(a, "#8d6141", .07, 1.7, .05, 0, .85, 0); box(a, "#fff8ea", .4, 1.2, .03, .2, 1.05, 0); }
    for (const a of [[-7.1, -1.2, .95], [-6.6, -2.6, 1.15], [-2.6, -5.5, 1], [7.2, -1.3, .9], [6.7, 2.9, 1], [-7.2, 3.1, .8], [.1, 6.5, .62], [7, -2.6, .7], [-.4, -4.4, .8], [4.9, 4.1, .6]]) pine(world, ...a);

    /* the places, all of them; a shelf puts its sign above the one with its picture */
    const spots = Object.entries(SPOT).map(([name, [x, z, turn]]) => {
      const g = group(world, x, 0, z), live = [], l = []; g.rotation.y = turn; MAKE[name](g, live, l); stones(world, [x * .3, z * .3 - .1], [x * .8, z * .8]);
      for (const [lx, ly, lz, c, power] of l) { const lamp = new THREE.PointLight(c, 0, 8, 1.6); lamp.position.set(lx, ly, lz); lamp.power0 = power; g.add(lamp); lamps.push(lamp); }
      const hit = new THREE.Mesh(new THREE.BoxGeometry(3.5, 3.4, 3), new THREE.MeshBasicMaterial({ visible: false })); hit.position.y = 1.5; hit.place = name; g.add(hit);
      return { name, g, live, hit, k: 0, v: 0 };
    });
    /* in the air */
    const balloon = group(stage); ball(balloon, "#f2694a", .95, 0, 1.5, 0, 2).scale.y = 1.12; ball(balloon, "#ffd27a", .965, 0, 1.5, 0, 2).scale.set(.5, 1.125, 1.01); box(balloon, "#a86d43", .42, .3, .42, 0, -.1, 0);
    for (const a of [-.2, .2]) for (const c of [-.2, .2]) cyl(balloon, "#8a5a3a", .012, .012, .75, a * 1.3, .35, c * 1.3, 4).rotation.set(-c * .6, 0, a * .6);
    const puff = shade("#fff", { roughness: 1, transparent: true, opacity: .93 }); puff.join = true;
    const clouds = [[-12.5, -4.6, -2, 1.45], [11.5, -4.4, 3, 1.8], [-7, -6, 8, 1.5], [3, -6.4, 9, 1.35], [13.5, 2.4, -9, 1.25], [10.5, 6.2, -13, 1.15]].map(([x, y, z, s], i) => {
      const g = group(stage, x, y, z); for (const [a, b, c, r] of [[0, 0, 0, 1], [-1, -.15, .1, .72], [1.05, -.12, 0, .78], [.35, .42, -.1, .72]]) bare(ball(g, puff, r, a, b, c)); g.scale.set(s * 1.25, s * .72, s); g.x0 = x; g.p = i; return g;
    });
    const flock = new THREE.BufferGeometry(); flock.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array(5 * 18), 3)); const birds = new THREE.Mesh(flock, new THREE.MeshBasicMaterial({ color: "#2b3354", side: THREE.DoubleSide })); birds.frustumCulled = false; stage.add(birds);
    const dots = (list, color, size) => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(list, 3)); const p = new THREE.Points(g, new THREE.PointsMaterial({ color, size, sizeAttenuation: false, transparent: true, opacity: 0, depthWrite: false })); p.frustumCulled = false; stage.add(p); return p; };
    const stars = dots(Array.from({ length: 260 }, () => [(rnd() - .5) * 110, rnd() * 46 - 14, -46 - rnd() * 14]).flat(), "#fff", 1.7);
    const fly = Array.from({ length: 34 }, () => [(rnd() - .5) * 14, .4 + rnd() * 2.4, (rnd() - .5) * 11, rnd() * 6]), flies = dots(new Float32Array(fly.length * 3), "#ffe27a", 3.4);
    /* petals for a habit that was just ticked: one swarm, used again each time */
    const petals = swarm(stage, new THREE.IcosahedronGeometry(.085, 0), new THREE.MeshBasicMaterial({ color: "#fff" }), 30); petals.visible = false; petals.list = [];
    ["#ff9dbb", "#ffe3ea", "#ffd25a"].forEach((c, k) => { const t = new THREE.Color(c); for (let i = k; i < 30; i += 3) petals.setColorAt(i, t); });
    const blossom = new THREE.MeshStandardMaterial({ color: "#fff", roughness: .86, flatShading: true, emissive: "#ff7aa5", emissiveIntensity: .22 }), bud = new THREE.IcosahedronGeometry(.1, 0);
    bake(stage);

    const tone = Object.fromEntries(Object.entries(LIGHT).map(([k, [c, i, p, a, b, s, l, w]]) => [k, { c: new THREE.Color(c), i, p: new THREE.Vector3(...p), a: new THREE.Color(a), b: new THREE.Color(b), s, l, w: new THREE.Color(w) }]));
    const l0 = tone[Look.time], light = { c: l0.c.clone(), i: l0.i, p: l0.p.clone(), a: l0.a.clone(), b: l0.b.clone(), s: l0.s, l: l0.l, w: l0.w.clone() };
    stars.material.opacity = Look.time === "night" ? .9 : 0; flies.material.opacity = l0.l > .4 ? .9 : 0;
    return { renderer, stage, cam, world, sun, sky, tower, hours, minutes, cloth, sails, spots, lamps, balloon, puff, clouds, flock, stars, fly, flies, petals, blossom, bud, tone, light, w: 0, h: 0, n: 0, bell: 0,
      ray: new THREE.Raycaster(), P: new THREE.Vector2(), V: new THREE.Vector3(), M: new THREE.Matrix4(), O: new THREE.Object3D() };
  }

  /* ------------------------------------------------------------ a tree for each habit: taller the better it sticks */
  function plant(id) {
    const g = group(W.world), crown = group(g, 0, 1.15, 0); cyl(g, "#8a5d3c", .07, .12, 1.1, 0, .55, 0, 6); bare(cyl(g, "#b98a5c", .42, .46, .14, 0, .07, 0, 9));
    for (const [x, y, z, r] of [[0, .18, 0, .56], [-.36, 0, .08, .4], [.36, .02, -.04, .42], [.02, .02, .33, .4]]) ball(crown, "#58b26b", r, x, y, z);
    bake(g);
    const buds = Array.from({ length: 22 }, (_, k) => { const a = k * 2.4, y = 1 - k / 21 * 1.5, r = Math.sqrt(Math.max(0, 1 - y * y)); return [Math.cos(a) * r * .68, .1 + y * .56, Math.sin(a) * r * .62 + .04]; });
    const bloom = swarm(crown, W.bud, W.blossom, buds.length), pink = new THREE.Color("#ff9dbb"), pale = new THREE.Color("#fff1f4"); buds.forEach((_, k) => bloom.setColorAt(k, k % 3 ? pink : pale));
    const tag = h("span", { class: "sign small glass" }); signs.append(tag);
    const r = { id, g, crown, buds, bloom, tag, k: 0, to: 0, size: .01, big: .9, p: trees.size * 1.7, up: 0, was: -1 }; trees.set(id, r); return r;
  }
  /* a row that has ended is not shown as a zero: the best one stays */
  function headline(x) {
    const many = n => x.unit + (n === 1 ? "" : "s");
    return x.now ? [x.now, many(x.now) + " in a row"] : x.best ? [x.best, many(x.best) + " at best"] : ["New", `first ${x.unit || "day"}`];
  }
  function grow() {
    const list = now.habits.slice(0, FREE.length), at = grove(list.length), scale = list.length < 6 ? 1 : list.length < 9 ? .8 : .7;
    for (const [id, r] of trees) if (!list.some(x => x.id === id)) { W.world.remove(r.g); r.bloom.dispose(); r.tag.remove(); trees.delete(id); }
    list.forEach((x, i) => {
      const r = trees.get(x.id) || plant(x.id), [c, t] = headline(x); r.g.position.set(at[i][0], 0, at[i][1]);
      r.big = ((x.star ? 1.22 : .8) + (x.share || 0) * .25) * scale; r.to = x.done ? 1 : x.star ? Math.min(1, (x.now || 0) / (x.unit === "week" ? 4 : 14)) * .8 : 0;
      if (first) { r.size = r.big; r.k = r.to; }
      r.tag.hidden = !x.star; const text = `${c}|${x.title}|${t}`;
      if (r.text !== text) { r.text = text; r.tag.replaceChildren(h("b", { class: "num" }, String(c)), h("span", null, x.title, h("small", null, t))); r.tag.box = 0; }
    });
  }

  /* ------------------------------------------------------------ signs: links, so a shelf opens by keyboard too */
  function hang() {
    const keys = now.shelves.map(s => s.key);
    for (const [k, a] of tags) if (!keys.includes(k)) { a.remove(); tags.delete(k); }
    for (const s of now.shelves) {
      let a = tags.get(s.key);
      if (!a) {
        const pic = scene(s.scene); pic.classList.add("pic"); a = h("a", { class: "sign glass" }, pic, h("b"));
        const on = yes => { hover = yes ? s.key : hover === s.key ? null : hover; Motion.wake(); };
        a.addEventListener("pointerenter", () => on(true)); a.addEventListener("pointerleave", () => on(false)); a.addEventListener("focus", () => on(true)); a.addEventListener("blur", () => on(false));
        tags.set(s.key, a); signs.append(a);
      }
      a.href = s.href; if (a.lastChild.textContent !== s.title) { a.lastChild.textContent = s.title; a.box = 0; }
    }
    const open = now.spot != null;
    for (const a of signs.children) a.classList.toggle("off", open);
    for (const a of tags.values()) a.tabIndex = open ? -1 : 0;
  }

  /* ------------------------------------------------------------ the camera: the island fits in what the panes leave free */
  const bar = () => ((now.room || {}).top || 68) + 8, TAN = Math.tan(27 / 2 * Math.PI / 180);
  const view = { x: 0, y: 0, z: 0, r: 32, a: 0, e: .52, ox: 0, oy: 0 }, aim = { ...view };
  function point() {
    if (!W || !W.w) return;
    const { left = 0, right = 0, bottom = 0 } = now.room || {}, free = Math.max(160, W.w - left - right), high = Math.max(160, W.h - bottom - bar()), s = now.shelves.find(x => x.key === now.spot), at = s && SPOT[s.scene];
    const far = (wide, tall) => Math.max(wide / free, tall / high) * W.h / (2 * TAN);      // how far back so that this many metres fit
    const ox = W.w / 2 - left - free / 2, oy = W.h / 2 - bar() - high / 2, narrow = W.w < 860;
    if (at) Object.assign(aim, { x: at[0], y: 1.35, z: at[1], r: Math.max(12, far(narrow ? 5.4 : 8.6, 6)), a: at[2] * 1.2 + (at[0] < 0 ? .12 : -.12), e: .3, ox, oy });
    else Object.assign(aim, { x: 0, y: -.1, z: 0, r: far(narrow ? 15.2 : 20.2, 13), a: 0, e: narrow ? .56 : .52, ox, oy });
  }
  function size() {
    const w = el.clientWidth, hh = el.clientHeight; if (!W || !w || !hh || (w === W.w && hh === W.h)) return;
    const fresh = !W.w; W.w = w; W.h = hh; W.renderer.setSize(w, hh, false); W.cam.aspect = w / hh; W.cam.updateProjectionMatrix(); point();
    if (fresh) begin(); Motion.wake();
  }
  /* the first look: a short glide in, unless the page only came back */
  function begin() { Object.assign(view, aim); if (!quiet && !Look.calm) { view.r *= 1.35; view.a += .75; view.e += .2; } }

  const place = (o, up) => { o.getWorldPosition(W.V); W.V.y += up; W.V.project(W.cam); return [(W.V.x + 1) / 2 * W.w, (1 - W.V.y) / 2 * W.h]; };
  /* signs never cover each other: from the front to the back, each moves up until it is free */
  function arrange(dt) {
    const list = [], { left = 0, right = 0 } = now.room || {}, snap = first ? 1 : 1 - Math.exp(-dt * 7);
    for (const s of now.shelves) { const g = W.spots.find(p => p.name === s.scene), a = tags.get(s.key); if (g) list.push([a, ...place(g.g, TOP[s.scene])]); }
    for (const r of trees.values()) if (!r.tag.hidden) list.push([r.tag, ...place(r.g, 2.1 * r.size + .15)]);
    const taken = []; list.sort((a, b) => b[2] - a[2]);
    for (const [a, x0, y0] of list) {
      if (!a.box) { a.box = [a.offsetWidth, a.offsetHeight]; if (!a.box[0]) { a.box = 0; continue; } }
      const [w, hh] = a.box, x = Math.max(left + w / 2 + 8, Math.min(W.w - right - w / 2 - 8, x0)); let y = y0;
      for (let i = 0; i < 8; i++) { const hit = taken.find(t => Math.abs(t[0] - x) < (t[2] + w) / 2 + 6 && y - hh < t[1] + 5 && y > t[1] - t[3] - 5); if (!hit) break; y = hit[1] - hit[3] - 6; }
      y = Math.max(bar() + hh + 6, y); taken.push([x, y, w, hh]);
      a.lift = a.lift == null ? y - y0 : a.lift + (y - y0 - a.lift) * snap;
      a.style.transform = `translate(${x.toFixed(1)}px,${(y0 + a.lift).toFixed(1)}px) translate(-50%,-100%)`;
    }
  }

  /* ------------------------------------------------------------ one picture */
  let mx = 0, my = 0;
  const grain = n => Math.abs(n) < 1e-4;
  function frame(dt, t) {
    if (!W || !W.w) return;
    const calm = Look.calm, ease = k => 1 - Math.exp(-dt * k * (calm ? 3 : 1)), e = ease(3.1), q = ease(2.4), L = W.tone[Look.time], l = W.light, open = now.spot != null;
    for (const k in view) view[k] += (aim[k] - view[k]) * e;
    const a = view.a + (calm ? 0 : Math.sin(t * .12) * .09 * (open ? .35 : 1) + mx * .16), up = view.e - (calm ? 0 : my * .07), cam = W.cam;
    cam.position.set(view.x + Math.sin(a) * Math.cos(up) * view.r, view.y + Math.sin(up) * view.r, view.z + Math.cos(a) * Math.cos(up) * view.r); cam.lookAt(view.x, view.y, view.z); cam.setViewOffset(W.w, W.h, view.ox, view.oy, W.w, W.h); cam.updateMatrixWorld();

    l.c.lerp(L.c, q); l.a.lerp(L.a, q); l.b.lerp(L.b, q); l.p.lerp(L.p, q); l.w.lerp(L.w, q); for (const k of ["i", "s", "l"]) l[k] += (L[k] - l[k]) * q;
    W.sun.color.copy(l.c); W.sun.intensity = l.i; W.sun.position.copy(l.p).multiplyScalar(1.4); W.sky.color.copy(l.a); W.sky.groundColor.copy(l.b); W.sky.intensity = l.s; WIN.emissiveIntensity = l.l * 1.6; W.puff.color.copy(l.w); W.puff.emissive.copy(l.w).multiplyScalar(l.l * .3);
    for (const lamp of W.lamps) lamp.intensity = l.l * lamp.power0 * 2.6;
    const fade = (m, to) => { m.opacity += (to - m.opacity) * q; }; fade(W.stars.material, Look.time === "night" ? .9 : 0); fade(W.flies.material, L.l > .4 ? .9 : 0); W.stars.visible = W.stars.material.opacity > .01; W.flies.visible = W.flies.material.opacity > .01;

    const d = new Date(); W.hours.rotation.z = -(d.getHours() % 12 + d.getMinutes() / 60) / 12 * 6.2832; W.minutes.rotation.z = -d.getMinutes() / 60 * 6.2832;
    W.world.position.y = Math.sin(t * .55) * .1; W.sails.rotation.z = -t * .5; W.cloth.rotation.y = Math.sin(t * 3) * .35;
    W.bell = calm ? 0 : W.bell * Math.exp(-dt * 2.2); const b = W.bell, ring = Math.sin(t * 22); W.tower.scale.set(1 - b * .05 * ring, 1 + b * .07 * ring, 1); W.tower.rotation.z = b * .05 * Math.sin(t * 17);
    for (const s of W.spots) {
      const shelf = now.shelves.find(x => x.scene === s.name), to = !open && shelf && shelf.key === hover ? 1 : 0, mine = open && shelf && shelf.key === now.spot;
      s.v += ((to - s.k) * 190 - s.v * 17) * dt; s.k += s.v * dt; s.g.scale.setScalar(1 + s.k * .07); s.g.position.y = s.k * .12; for (const f of s.live) f(t, Math.max(0, s.k) + (mine ? .5 : 0));
    }
    for (const r of trees.values()) {
      r.size += (r.big - r.size) * ease(6); r.k += (r.to - r.k) * ease(4); r.g.scale.setScalar(r.size); r.crown.rotation.z = Math.sin(t * 1.1 + r.p) * .035; r.crown.rotation.x = Math.cos(t * .9 + r.p) * .03;
      if (grain(r.k - r.was)) continue;
      r.was = r.k; r.bloom.visible = r.k > .005;
      r.buds.forEach(([x, y, z], k) => { const u = Math.max(0, Math.min(1, r.k * 2.1 - k / 22)), s = .001 + u * (1 + .5 * Math.sin(u * 3.14)) * (.85 + (k % 4) * .12); r.bloom.setMatrixAt(k, W.M.makeScale(s, s, s).setPosition(x, y, z)); }); r.bloom.instanceMatrix.needsUpdate = true;
    }
    const o = t * .07 + 2.3, narrow = W.w < 860; W.balloon.visible = !narrow; W.balloon.position.set(6.6 + Math.cos(o) * 3, 2.5 + Math.sin(t * .5) * .35, Math.sin(o) * 2 - 10); for (const c of W.clouds) c.position.x = c.x0 + Math.sin(t * .05 + c.p * 1.3) * 2;
    flap(t); petalsFall(dt);
    if (W.flies.visible) { const p = W.flies.geometry.attributes.position; W.fly.forEach(([x, y, z, s], i) => p.setXYZ(i, x + Math.sin(t * .5 + s) * .8, y + Math.sin(t * .9 + s * 2) * .4, z + Math.cos(t * .4 + s) * .8)); p.needsUpdate = true; }
    W.renderer.shadowMap.needsUpdate = W.n++ % 2 === 0 || first;       // shadows follow at half the pace: nobody sees it, and it halves the work
    W.renderer.render(W.stage, cam); if (!open) arrange(dt); first = false;
  }
  /* five birds, ten wings, one shape */
  function flap(t) {
    const p = W.flock.attributes.position; let n = 0;
    for (let i = 0; i < 5; i++) {
      const u = t * .22 - i * .085, x = Math.cos(u) * (9 + i % 2), y = 6.1 + Math.sin(u * 2) * .7 + i * .12, z = Math.sin(u) * 7 - 2, c = Math.cos(-u), s = Math.sin(-u), f = Math.sin(t * 9 + i) * .7;
      const at = (a, b, d) => p.setXYZ(n++, x + a * c + d * s, y + b, z - a * s + d * c);
      for (const side of [-1, 1]) { at(0, 0, -.12); at(0, 0, .14); at(side * .4 * Math.cos(f), .4 * Math.sin(f), -.03); }
    }
    p.needsUpdate = true;
  }
  function petalsFall(dt) {
    const P = W.petals; if (!P.visible) return;
    let left = 0;
    P.list.forEach((p, i) => { p.age += dt; const s = Math.max(0, 1 - Math.max(0, p.age - .7) / .9); if (s) left++; p.v.y -= 5.2 * dt; p.at.addScaledVector(p.v, dt); p.v.multiplyScalar(Math.exp(-dt * 1.5)); W.O.position.copy(p.at); W.O.rotation.set(p.age * p.r, p.age * 3, p.r); W.O.scale.setScalar(s || .0001); W.O.updateMatrix(); P.setMatrixAt(i, W.O.matrix); });
    P.instanceMatrix.needsUpdate = true; P.visible = left > 0;
  }

  /* ------------------------------------------------------------ what you point at */
  function under(e) {
    const r = W.renderer.domElement.getBoundingClientRect(); W.P.set((e.clientX - r.left) / r.width * 2 - 1, 1 - (e.clientY - r.top) / r.height * 2); W.ray.setFromCamera(W.P, W.cam);
    const hit = W.ray.intersectObjects(W.spots.map(s => s.hit), false)[0], s = hit && now.shelves.find(x => x.scene === hit.object.place); return s || null;
  }
  function listen(canvas) {
    let press = null;
    addEventListener("pointermove", e => {
      if (!shown || flat || e.pointerType === "touch") return;
      mx = e.clientX / innerWidth - .5; my = e.clientY / innerHeight - .5;
      if (e.target === canvas) { const s = now.spot == null && under(e); hover = s ? s.key : null; canvas.style.cursor = s ? "pointer" : ""; } else if (hover && !e.target.closest?.(".sign")) hover = null;
    }, { passive: true });
    canvas.addEventListener("pointerdown", e => { press = [e.clientX, e.clientY]; });
    canvas.addEventListener("click", e => {
      if (press && Math.hypot(e.clientX - press[0], e.clientY - press[1]) > 8) return;
      const s = under(e); if (s && s.key !== now.spot) location.hash = s.href.replace(/^#/, ""); else if (!s && now.spot != null) location.hash = "daily";
    });
    canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); lie(true); });          // the graphics card took it away: the signs stay
    canvas.addEventListener("webglcontextrestored", () => { lie(false); for (const r of trees.values()) r.was = -1; if (shown) Motion.play(actor); });
  }
  function lie(yes) {
    flat = yes; el.classList.toggle("flat", yes); if (W) W.renderer.domElement.hidden = yes;
    if (yes) { Motion.stop(actor); for (const a of signs.children) a.style.transform = ""; }
    for (const a of tags.values()) a.lift = null;
  }

  const actor = { frame };
  return {
    /* builds it, once; false when this browser cannot draw in 3D (then only the signs are there, in an element with class "flat") */
    open(box, how = {}) {
      if (el) return !flat;
      el = box; quiet = !!how.quiet; signs = h("nav", { class: "signs", "aria-label": "Shelves" });
      const canvas = h("canvas", { "aria-hidden": "true" }); let context = null;
      try { context = typeof THREE !== "undefined" && canvas.getContext("webgl2", { alpha: true, antialias: true, depth: true, stencil: false, premultipliedAlpha: true, powerPreference: "low-power" }); if (context) W = build(canvas, context); } catch (e) { console.warn("The island could not be drawn:", e); W = null; }
      if (W) { el.append(canvas); listen(canvas); new ResizeObserver(size).observe(el); size(); }
      el.append(signs);
      if (!W) { el.prepend(scene("today")); lie(true); }
      Look.on(() => Motion.wake(3200));
      return !flat;
    },
    show(yes) { shown = yes; el.hidden = !yes; if (!yes) Motion.stop(actor); else if (!flat) { size(); Motion.play(actor); } },
    /* what is true now; call it after every change */
    set(next) {
      const was = now.spot; now = { ...now, ...next, spot: next.spot ?? null }; hang();
      if (!W) return;
      grow(); hang(); point(); if (first && W.w) begin(); if (was !== now.spot) hover = null; Motion.wake(was === now.spot ? 1600 : 2600);
    },
    /* a small celebration: ("habit", id) or ("task") */
    cheer(kind, id) {
      if (!W || flat || Look.calm) return;
      if (kind === "task") W.bell = 1;
      const r = kind === "habit" && trees.get(id);
      if (r) {
        r.crown.getWorldPosition(W.V);
        W.petals.list = Array.from({ length: 30 }, () => { const a = Math.random() * 6.283, s = .7 + Math.random() * 1.6; return { at: W.V.clone(), v: new THREE.Vector3(Math.cos(a) * s, 2.2 + Math.random() * 2.2, Math.sin(a) * s), r: 2 + Math.random() * 6, age: Math.random() * .15 }; }); W.petals.visible = true;
      }
      Motion.wake(2600);
    },
    /* for checking: what one picture costs */
    get cost() { return W ? { calls: W.renderer.info.render.calls, triangles: W.renderer.info.render.triangles } : null; },
  };
})();
