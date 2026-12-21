"use strict";
/* What moves behind the page. This file holds what the island (island.js) and the web (web.js) share:
   the owner's choices about light and movement, and one loop that draws whichever of the two is on screen.
   All page scripts are joined into one, in this order: stage, island, web, page. The helpers h(), icon(),
   scene() and $() come from page.js, so call them only inside functions. */

/* ---------------------------------------------------------------- light and movement, as the owner likes them */
const Look = (() => {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)"), heard = new Set(), root = document.documentElement;
  const kept = key => { try { return localStorage.getItem(key); } catch { return null; } };
  const me = {
    calm: kept("calm") ? kept("calm") === "yes" : reduced.matches,
    sky: ["clock", "day", "night"].includes(kept("sky")) ? kept("sky") : "clock",
    time: "", dark: false,
    now: () => new Date(),                                // what the sky and the tower's clock follow; the guide (guide/) tells its own time
    on(f) { heard.add(f); },                              // f() after a change
    set(key, value) { me[key] = value; try { localStorage.setItem(key, key === "calm" ? (value ? "yes" : "no") : value); } catch { /* for this visit only */ } me.update(); },
    update() {
      const was = `${me.time} ${me.calm}`, hour = me.now().getHours(), clock = hour >= 5 && hour < 11 ? "morning" : hour >= 11 && hour < 16 ? "afternoon" : hour >= 16 && hour < 20 ? "evening" : "night";
      me.time = me.sky === "day" ? (hour < 11 ? "morning" : "afternoon") : me.sky === "night" ? "night" : clock;
      me.dark = me.time === "evening" || me.time === "night";
      root.dataset.time = me.time; root.toggleAttribute("data-dark", me.dark); root.toggleAttribute("data-calm", me.calm);
      if (was !== `${me.time} ${me.calm}`) heard.forEach(f => f());
    },
  };
  reduced.addEventListener("change", () => { if (!kept("calm")) { me.calm = reduced.matches; me.update(); } });
  me.update();
  setInterval(me.update, 6e4);                           // the sky follows the clock
  return me;
})();

/* ---------------------------------------------------------------- one loop for what is on screen
   An actor is { frame(dt, t) }: dt in seconds since its last frame, t in seconds of movement (it stands
   still while the page is calm). The loop rests when nobody is looking: in a hidden tab, and twenty
   seconds after the window lost the keyboard, so it never takes the graphics card from a game. */
const Motion = (() => {
  const PHONE = document.documentElement.hasAttribute("data-phone"), now = () => performance.now();
  let actor = null, raf = 0, last = 0, t = 0, quick = 0, must = 0, left = PHONE ? now() : 0;     // a phone rests after every touch, to save its battery
  const resting = n => n > must && (Look.calm || (left && n - left > 2e4));
  function tick(n) {
    raf = 0;
    if (!actor || resting(n)) return;
    raf = requestAnimationFrame(tick);
    if (n - last < (n < quick ? 7 : 15)) return;          // up to 120 pictures a second while something happens, 60 otherwise
    const dt = Math.min(.05, (n - last) / 1000); last = n;
    if (!Look.calm) t += dt;
    actor.frame(dt, t);
  }
  const me = {
    play(a) { actor = a; me.wake(); },
    stop(a) { if (actor === a) actor = null; },
    wake(ms = 1600) { const n = now(); must = Math.max(must, n + ms); quick = Math.max(quick, n + ms); if (!raf && actor) { last = n - 16; raf = requestAnimationFrame(tick); } },
  };
  addEventListener("pointermove", () => { left = document.hasFocus() && !PHONE ? 0 : now(); me.wake(700); }, { passive: true });
  if (PHONE) for (const e of ["pointerdown", "scroll", "hashchange"]) addEventListener(e, () => { left = now(); me.wake(700); }, { passive: true });
  addEventListener("focus", () => { left = PHONE ? now() : 0; me.wake(); });
  addEventListener("blur", () => { left = now(); });
  Look.on(() => me.wake(2600));
  return me;
})();
