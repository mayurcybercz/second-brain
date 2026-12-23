/* The lock on private notes in the phone's copy (lockbox.py on the computer says how it works). The PIN makes a key, that key
   opens the real one, and the real one is only in memory, for one note at a time, until its time is up (pin.js). */
const Box = (() => {
  const enc = s => new TextEncoder().encode(s), S = () => crypto.subtle, open = new Map();        // what the PIN opened → { box, key }
  const hex = s => Uint8Array.from(s.match(/../g) || [], b => parseInt(b, 16)), from64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
  const to64 = b => { let s = ""; for (let i = 0; i < b.length; i += 8192) s += String.fromCharCode(...b.subarray(i, i + 8192)); return btoa(s); };
  const mac = k => S().importKey("raw", k, { name: "HMAC", hash: "SHA-256" }, false, ["sign", "verify"]), sign = async (k, d) => new Uint8Array(await S().sign("HMAC", k, d));
  async function keys(key, about) { const k = await mac(key); return Promise.all(["text|", "seal|"].map(async w => mac(await sign(k, enc(w + about))))); }
  async function mix(k, nonce, data) {
    const out = new Uint8Array(data), part = i => { const d = new Uint8Array(20); d.set(nonce); new DataView(d.buffer).setUint32(16, i); return sign(k, d); };
    const stream = await Promise.all(Array.from({ length: Math.ceil(data.length / 32) }, (_, i) => part(i)));
    for (let i = 0; i < out.length; i++) out[i] ^= stream[i >> 5][i & 31];
    return out;
  }
  async function seal(key, data, about) {
    const [text, mark] = await keys(key, about), nonce = crypto.getRandomValues(new Uint8Array(16)), c = await mix(text, nonce, data);
    const body = new Uint8Array(16 + c.length); body.set(nonce); body.set(c, 16);
    const all = new Uint8Array(body.length + 32); all.set(body); all.set(await sign(mark, body), body.length);
    return to64(all);
  }
  async function unseal(key, sealed, about) {               // null: another key, or it was changed
    const [text, mark] = await keys(key, about), all = from64(sealed), body = all.slice(0, -32);
    return await S().verify("HMAC", mark, all.slice(-32), body) ? mix(text, body.slice(0, 16), body.slice(16)) : null;
  }
  const read = b => b && JSON.parse(new TextDecoder().decode(b));

  /* five wrong tries mean fifteen minutes' wait, as on the computer. This only counts what is typed here */
  const TRIES = 5, WAIT = 15 * 6e4, count = () => { try { return JSON.parse(localStorage.getItem("wrong")) || { n: 0, until: 0 }; } catch { return { n: 0, until: 0 }; } };
  const setCount = x => { try { x ? localStorage.setItem("wrong", JSON.stringify(x)) : localStorage.removeItem("wrong"); } catch { /* then it is not counted */ } };
  const last = async () => ((await Waiting.copy().catch(() => null)) || { data: {} }).data.box || null;
  /* the key for `what`, from the PIN; false when it is the wrong one, null when there is no box */
  async function take(pin, what) {
    const box = await last(); if (!box) return null;
    const lid = new Uint8Array(await S().deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: hex(box.salt), iterations: box.rounds }, await S().importKey("raw", enc(pin), "PBKDF2", false, ["deriveBits"]), 256));
    const key = await unseal(lid, box.lid, "lid"); if (!key) return false;
    open.set(what, { box, key }); setCount(null); return true;
  }
  /* the box for `what`: a newer copy may have come since the PIN was given */
  async function now(what) { const o = open.get(what), box = await last(); if (box && box.id === o.box.id) o.box = box; return o; }
  return {
    take,
    /* the PIN without the computer */
    async unlock(pin, what) {
      const c = count(), left = c.until - Date.now();
      if (left > 0) return { ok: false, why: `too many wrong tries. Wait ${plural(Math.max(1, Math.round(left / 6e4)), "minute")}` };
      const r = await take(pin, what);
      if (r === null) return { ok: false, why: "your computer can't be reached, and your private notes are not on this phone yet. Switch on Tailscale and open one with your PIN: from then on they are" };
      if (r) return { ok: true, for: 300 };
      const n = c.n + 1, more = TRIES - n; setCount(more > 0 ? { n, until: 0 } : { n: 0, until: Date.now() + WAIT });
      return { ok: false, why: "wrong PIN. " + (more > 0 ? `${more} more ${more > 1 ? "tries" : "try"}` : "Wait 15 minutes") };
    },
    has: what => open.has(what), shut: what => { what ? open.delete(what) : open.clear(); }, there: async () => !!await last(),
    /* one note's text and what changing it takes; null when it is not in the box */
    async note(id, what) { const { box, key } = await now(what); return box.notes[id] ? read(await unseal(key, box.notes[id], "note:" + id)) : null; },
    /* one of its pictures, as bytes. `mark` is what the copy calls it */
    async picture(mark, sealed, what) { const { key } = await now(what); return unseal(key, sealed, "picture:" + mark); },
    /* a change to a private note, for the waiting list, and back again. An older one may need the key from before a new PIN */
    async lock(edit, what) { const { box, key } = open.get(what); return { id: edit.id, node: edit.node, title: edit.title, box: box.id, sealed: await seal(key, enc(JSON.stringify(edit)), "edit:" + edit.id) }; },
    async change(x, what) {
      const { box, key } = open.get(what), id = x.box, k = id === box.id ? key : box.old[id] ? await unseal(key, box.old[id], "old:" + id) : null;
      return k ? read(await unseal(k, x.sealed, "edit:" + x.id)) : null;
    },
  };
})();
