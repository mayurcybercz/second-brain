/* The engine's built-in rules for finding a place, carried over from classify.py, textparse.py, homes.py, evolve.py and days.py so that
   they run in a browser. The rules, words and lists themselves are not repeated here: build.py takes them from the engine, and
   `python guide/build.py --check` compares what the two say about the same sentences. */
const Sorter = (kit, notes) => {                           // notes(): the notes there are now, [{ id, title, type, status, tags, body, cat }]
  const W = kit.words, STOP = new Set(W.stop), NOLABEL = new Set(W.nolabel), NOUPDATE = new Set(W.noupdate), TIME = new Set(W.time);
  const rx = s => new RegExp(s, "i"), rules = kit.rules.map(([kind, weight, p]) => [kind, weight, rx(p)]), P = Object.fromEntries(Object.entries(kit.patterns).map(([k, s]) => [k, rx(s)]));
  const about = Object.entries(kit.categories).map(([id, c]) => [id, new Set(c.words), c]), catOf = id => kit.categories[id];
  const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"], WD = "(monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tues|tue|wed|thurs|thur|thu|fri|sat|sun)", FULL = "(monday|tuesday|wednesday|thursday|friday|saturday|sunday)";
  const MON = "(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)", month = w => ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].indexOf(w.slice(0, 3));
  const two = n => String(n).padStart(2, "0"), iso = d => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`, count = list => { const c = new Map(); for (const w of list) c.set(w, (c.get(w) || 0) + 1); return c; };
  const found = (m, value) => ({ value, from: m.index, to: m.index + m[0].length });

  /* ---- words */
  function stem(word) {
    const w = word.toLowerCase();
    if (w === "series" || w === "species") return w;
    if (w.length > 5 && w.endsWith("ies")) return w.slice(0, -3) + "y";
    return w.length > 3 && w.endsWith("s") && !/(ss|us|is|ics|news)$/.test(w) ? w.slice(0, -1) : w;
  }
  const tokens = text => (text.toLowerCase().match(/[a-z][a-z0-9'-]+/g) || []).filter(w => !STOP.has(w) && w.length > 2).map(stem);

  /* ---- times and dates */
  function time(t) {
    let m = /\b(?:at\s+)?(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)/.exec(t);
    if (m && +m[1] >= 1 && +m[1] <= 12 && +(m[2] || 0) < 60) return found(m, two(+m[1] % 12 + (m[3][0] === "p" ? 12 : 0)) + ":" + (m[2] || "00"));
    m = /\bat\s+([01]?\d|2[0-3])[:.]([0-5]\d)\b/.exec(t) || /\b([01]?\d|2[0-3]):([0-5]\d)\b/.exec(t);
    if (m) return found(m, two(m[1]) + ":" + m[2]);
    m = /\bat\s+noon\b|\bnoon\b/.exec(t);
    return m && found(m, "12:00");
  }
  function repeats(t) {
    const tm = time(t), at = tm ? " at " + tm.value : "", days = s => [...new Set([...s.matchAll(new RegExp(WD + "s?\\b", "g"))].map(m => m[1].slice(0, 3)))].join(",");
    const on = s => { const d = days(s); return d ? " on " + d : ""; }; let m;
    if ((m = /\bevery\s+(day|morning|evening|night)\b|\bdaily\b|\beach day\b/.exec(t))) return found(m, "every day" + at);
    if ((m = /\bevery\s+(\d+)\s+days\b/.exec(t))) return found(m, `every ${+m[1]} days` + at);
    if ((m = /\bevery\s+weekday\b|\bweekdays\b|\bmonday to friday\b|\bmon-fri\b/.exec(t))) return found(m, "every weekday" + at);
    if ((m = /\b(every\s+(other|second|2nd)\s+week|fortnightly|biweekly|every\s+2\s+weeks)\b/.exec(t))) return found(m, "every 2 weeks" + on(t.slice(m.index, m.index + m[0].length + 40)) + at);
    if ((m = /\bevery\s+(\d+)\s+weeks?\b/.exec(t))) return found(m, `every ${+m[1]} weeks` + on(t.slice(m.index + m[0].length).slice(0, 40)) + at);
    if ((m = new RegExp(`\\bevery\\s+${WD}\\b(?:\\s*(?:,|and|&)\\s*${WD}\\b)*`).exec(t) || new RegExp(`\\b(?:on\\s+)?${FULL}s\\b(?:\\s*(?:,|and|&)\\s*${FULL}s\\b)*`).exec(t))) return found(m, "every week on " + days(m[0]) + at);
    if ((m = /\b(every\s+week|weekly)\b/.exec(t))) return found(m, "every week" + on(t.slice(m.index + m[0].length).slice(0, 30)) + at);
    if ((m = /\b(?:every\s+(\d+)\s+months?|every\s+month|monthly)\b/.exec(t))) {
      const d = /\b(?:on\s+)?(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)?\b(?!\s*(?:am|pm|:|km|kg|%|weeks?|months?|days?))/.exec(t.slice(m.index + m[0].length).slice(0, 25)) || /\bon\s+(?:the\s+)?(\d{1,2})(?:st|nd|rd|th)\b/.exec(t);
      return found(m, (m[1] ? `every ${m[1]} months` : "every month") + (d && +d[1] >= 1 && +d[1] <= 31 ? " on " + +d[1] : "") + at);
    }
    if ((m = /\b(every\s+year|yearly|annually|every\s+birthday)\b/.exec(t))) return found(m, "every year" + at);
    return null;
  }
  const SPOKEN = { once: 1, one: 1, twice: 2, two: 2, three: 3, thrice: 3, four: 4, five: 5, six: 6 };
  function perWeek(t) {
    const m = /\b([1-7]|once|one|twice|two|thrice|three|four|five|six)\s*(?:x|times?)?\s*(?:a|per|each|every)\s+week\b/.exec(t);
    return m && found(m, SPOKEN[m[1]] || +m[1]);
  }
  function cue(t) {
    const m = /\b(?:right after|straight after|after|before|as soon as|first thing when|when)\s+(?:i\s+)?([a-z][a-z' ]{2,40}?)(?=[,.;!?]|$|\s+(?:every|daily|each|for|and)\b)/.exec(t);
    return !m || time(m[0]) || /\b(\d+\s*(am|pm)|noon|midnight)\b/.test(m[0]) ? null : found(m, m[0].trim());
  }
  function date(t, today) {
    const plus = n => new Date(today.getFullYear(), today.getMonth(), today.getDate() + n), wd = (today.getDay() + 6) % 7, to = k => ((k - wd) % 7 + 7) % 7;
    const real = (y, m, d) => { const x = new Date(y, m, d); return x.getMonth() === m && x.getDate() === d ? x : null; };
    const ahead = (m, d, y) => { if (y) return real(+y, m, d); const x = real(today.getFullYear(), m, d); return x && x < plus(-1) ? real(today.getFullYear() + 1, m, d) : x; };
    const num = m => { const d = +m[1], mo = +m[2]; return mo < 1 || mo > 12 || d < 1 || d > 31 ? null : m[3] ? real(+m[3] < 100 ? +m[3] + 2000 : +m[3], mo - 1, d) : ahead(mo - 1, d); };
    const day = (name, how) => plus(to(DAYS.indexOf(name.slice(0, 3))) || (how === "this" ? 0 : 7)), SMALL = { a: 1, one: 1, two: 2, three: 3 };
    const list = [["\\bday after tomorrow\\b", () => plus(2)], ["\\b(today|tonight|this evening|this afternoon|eod)\\b", () => plus(0)], ["\\b(tomorrow|tmrw|tmr)\\b", () => plus(1)],
      ["\\bin\\s+(\\d+|a|one|two|three)\\s+(day|days|week|weeks)\\b", m => plus((SMALL[m[1]] || +m[1]) * (m[2].startsWith("week") ? 7 : 1))],
      ["\\bnext\\s+week\\b", () => plus(7 - wd)], ["\\b(this|by the|on the|over the)\\s+weekend\\b", () => plus(to(5))], ["\\bnext\\s+weekend\\b", () => plus(to(5) + 7)], ["\\bend of (the )?week\\b", () => plus(to(4))],
      ["\\bnext\\s+month\\b", () => new Date(today.getFullYear(), today.getMonth() + 1, 1)], ["\\bend of (the )?month\\b", () => new Date(today.getFullYear(), today.getMonth() + 1, 0)],
      ["\\b(\\d{4})-(\\d{2})-(\\d{2})\\b", m => real(+m[1], m[2] - 1, +m[3])], ["\\b(\\d{1,2})/(\\d{1,2})(?:/(\\d{2,4}))?\\b(?!\\s*(?:cups?|tbsp|tsp|teaspoons?|tablespoons?|kg|g\\b|ml|l\\b))", num], ["\\b(\\d{1,2})\\.(\\d{1,2})\\.(\\d{2,4})\\b", num],
      [`\\b(\\d{1,2})(?:st|nd|rd|th)?\\s+(?:of\\s+)?${MON}\\b(?:,?\\s+(\\d{4}))?`, m => ahead(month(m[2]), +m[1], m[3])], [`\\b${MON}\\s+(\\d{1,2})(?:st|nd|rd|th)?\\b(?:,?\\s+(\\d{4}))?`, m => ahead(month(m[1]), +m[2], m[3])],
      [`\\b(?:(next|this|on|by|before|coming|until)\\s+)?${FULL}\\b`, m => day(m[2], m[1])], [`\\b(next|this|on|by|before|coming|until)\\s+${WD}\\b`, m => day(m[2], m[1])]];
    let best = null;
    for (const [p, f] of list) { const m = new RegExp(p).exec(t), d = m && f(m); if (d && (!best || m.index < best.from)) best = found(m, iso(d)); }
    return best;
  }

  /* ---- a short title from the first line, without what has a field of its own */
  function name(text, cuts, kind) {
    let s = text.trim().split("\n")[0], again = true; const left = cuts.filter(Boolean).sort((a, b) => a.from - b.from);
    while (left.length && again) {
      again = false; const tail = s.replace(/[ .!,]+$/, "").length, i = left.findIndex(c => c.to >= tail - 1 && c.from < tail);
      if (i >= 0) { s = s.slice(0, left[i].from).trimEnd().replace(P.tail, ""); left.splice(i, 1); again = true; }
    }
    s = s.replace(/https?:\/\/[^\s)>\]]+/g, "").replace(P.label, ""); if (P["is_" + kind]) s = s.replace(P["is_" + kind], "");
    if (kind === "interest") s = s.replace(/\s+(lately|recently|these days|nowadays)\s*[.!]?$/i, "");
    s = s.replace(/\s+/g, " ").replace(/^[ \-–—:;,.]+|[ \-–—:;,.]+$/g, "");
    if (s.length > 80) s = s.slice(0, 80).replace(/ [^ ]*$/, "").replace(/[,;:]+$/, "") + "…";
    return s && s[0].toUpperCase() + s.slice(1);
  }

  function site(url) {
    const m = /https?:\/\/(?:www\.)?([^/]+)(\/[^?#]*)?/.exec(url), path = (m[2] || "").replace(/\/+$/, "").replace(/\.(html?|php|aspx?)$/, "").replace(/[-_/]+/g, " ").trim();
    return path ? m[1] + ": " + path : m[1];
  }

  /* ---- the notes that are most like it: they vote for their own kind and category, so a corrected note teaches it */
  let kept = null;
  function corpus() {
    const all = notes(), key = all.length + all.reduce((n, x) => n + x.body.length + x.title.length, 0); if (kept && kept.key === key) return kept;
    const docs = all.filter(n => !/^(day|source|capture)$/.test(n.type)).map(n => {
      const c = count(tokens(n.title + "\n" + n.body.slice(0, 4000))); for (const w of tokens(n.title)) c.set(w, (c.get(w) || 0) + 3); for (const t of n.tags || []) c.set(stem(t), (c.get(stem(t)) || 0) + 2); return [n, c]; });
    const df = count(docs.flatMap(([, c]) => [...c.keys()])), idf = w => Math.log((1 + docs.length) / (1 + (df.get(w) || 0))) + 1;
    const vec = c => { const v = new Map([...c].map(([w, n]) => [w, n * idf(w)])), len = Math.hypot(...v.values()) || 1; for (const [w, x] of v) v.set(w, x / len); return v; };
    return kept = { key, idf, vec, docs: docs.map(([n, c]) => [n, vec(c)]) };
  }
  function similar(text) {
    const c = corpus(), q = c.vec(count(tokens(text)));
    return c.docs.map(([n, v]) => [n, [...q].reduce((s, [w, x]) => s + x * (v.get(w) || 0), 0)]).filter(([, s]) => s >= .12).sort((a, b) => b[1] - a[1]).slice(0, 5);
  }
  function category(text, like) {
    const tf = count(tokens(text)), n = [...tf.values()].reduce((a, b) => a + b, 0) || 1, scores = new Map(), more = (id, x) => scores.set(id, (scores.get(id) || 0) + x);
    for (const [id, words] of about) { let hits = 0; for (const [w, c] of tf) if (words.has(w)) hits += Math.min(c, 2); if (hits) scores.set(id, hits / Math.sqrt(n)); }
    for (const [x, sim] of like) if (x.cat && x.cat !== "unsorted") { more(x.cat, 1.2 * sim); for (let p = catOf(x.cat)?.parent; p; p = catOf(p)?.parent) more(p, .6 * sim); }
    if (!scores.size) return null;
    const deep = id => id.split("/").length, top = ids => ids.reduce((a, b) => scores.get(b) > scores.get(a) || scores.get(b) === scores.get(a) && deep(b) < deep(a) ? b : a);
    let best = top([...scores.keys()]); if (scores.get(best) < kit.match) return null;
    for (;;) { const kids = about.filter(([id, , c]) => c.parent === best && (scores.get(id) || 0) >= .75 * scores.get(best)).map(([id]) => id); if (!kids.length) return best; best = top(kids); }
  }
  function collection(low) {
    if (/^["“].{10,}["”]/.test(low)) return "quotes";
    const words = count(low.match(/[a-z]+/g) || []), m = /^(\w+)s?\s*[:\-–]/.exec(low); let best = null, score = 0;
    for (const [key, spec] of Object.entries(kit.collections)) { const s = spec.words.reduce((n, w) => n + (words.get(w) || 0), 0) + (m && spec.words.includes(m[1]) ? 3 : 0); if (s > score) { best = key; score = s; } }
    return best;
  }

  /* ---- what is it, what is it about, when */
  function read(text, today = new Date()) {
    const low = text.toLowerCase().trim(), scores = Object.fromEntries(kit.kinds.map(k => [k, 0])); scores.note = .6; scores.idea = .4;
    for (const [kind, w, r] of rules) if (r.test(low)) scores[kind] += w;
    const label = P.label.exec(low), says = label && kit.labels[label[0].replace(/[\s:\-–]+$/, "").trim()]; if (says) scores[says] += 4;
    const t = text.toLowerCase(), rec = repeats(t), tm = time(t), dt = date(t, today), pw = perWeek(t), url = /https?:\/\/[^\s)>\]]+/.exec(text);
    if (pw) scores.habit += 2;
    const practice = scores.habit >= 4;
    if (rec) { scores.schedule += 2.5; if (practice) scores.habit += 2.5; }
    if (tm && (dt || rec)) { scores.schedule += 1.5; if (practice) scores.habit += 1.5; } else if (tm) scores.schedule += .5;
    if (dt && !rec) scores.task += 1;
    if (low.endsWith("?")) scores.research += 1;
    if (url) scores.source += text.replace(/https?:\/\/\S+/, "").trim().length < 40 ? 3 : 1;
    if (text.length > 500) scores.note += 1.5;
    const coll = collection(low), like = similar(text); if (coll) scores.collection_item += 1;
    for (const [n, sim] of like) if (kit.typekind[n.type]) scores[kit.typekind[n.type]] += 1.5 * sim;
    const kind = kit.kinds.reduce((a, b) => scores[b] > scores[a] ? b : a), sure = 1 / kit.kinds.reduce((s, k) => s + Math.exp(scores[k] - scores[kind]), 0), c = kind === "habit" ? cue(t) : null;
    const cuts = kind === "task" || kind === "schedule" ? [dt, tm, rec] : kind === "habit" ? [low.startsWith("no ") ? null : tm, rec, pw, c] : [];
    let topic = text.replace(P.label, ""); if (c) topic = topic.replace(new RegExp(c.value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), " ");
    const out = { text, kind, sure, title: name(text, cuts, kind) || (url ? site(url[0]) : "Untitled"), cat: category(topic, like), like, url: url && url[0], private: kit.private.find(([, r]) => rx(r).test(text))?.[0] };
    if (kind === "schedule") { if (rec) out.repeats = rec.value; else if (dt) out.when = dt.value + (tm ? "T" + tm.value : ""); }
    else if (kind === "habit") { if (pw && !rec) out.perWeek = pw.value; if (rec) out.repeats = rec.value; else if (tm && !pw) out.repeats = "every day at " + tm.value; if (c) out.cue = c.value; }
    else if (dt) out.due = dt.value;
    if (kind === "collection_item") out.list = coll || "notes";
    return out;
  }

  /* ---- news about something that is already there: "finished …", "started building …" */
  function mstem(word) {
    let w = stem(word); const s = ["ing", "ed"].find(x => w.length > x.length + 3 && w.endsWith(x));
    if (s) { w = w.slice(0, -s.length); if (w.length > 3 && w.at(-1) === w.at(-2) && !"aeiouls".includes(w.at(-1))) w = w.slice(0, -1); }
    return w.length > 4 && w.endsWith("e") ? w.slice(0, -1) : w;
  }
  function subject(text, title) {
    const out = new Set(), words = text.match(/[a-zA-Z][a-zA-Z0-9+#.-]*[a-zA-Z0-9+#]|[a-zA-Z]/g) || [], up = w => !!w && /[A-Z]/.test(w[0]);
    words.forEach((w, i) => {
      const low = w.toLowerCase(), s = mstem(low), named = up(w) && (i > 0 || title && up(words[i + 1])) && !TIME.has(low) && !["i", "i'm", "i've"].includes(low) && !(NOUPDATE.has(low) && !NOLABEL.has(low));
      if (s.length >= 2 && (named || !NOUPDATE.has(s) && !NOUPDATE.has(low) && !NOUPDATE.has(stem(low)) && !TIME.has(low) && !/^\d+$/.test(s))) out.add(s);
    });
    return out;
  }
  function news(text) {
    const cue = kit.progress.find(([, r]) => rx(r).test(text))?.[0], mine = subject(text); if (!cue || !mine.size) return null;
    const { idf } = corpus(), sum = ws => ws.reduce((s, w) => s + idf(w), 0), said = new Set(text.toLowerCase().match(/[a-z]+/g)), hits = [];
    const look = (node, line, words, bonus) => {
      const theirs = subject(words, true), both = [...mine].filter(w => theirs.has(w)); if (!both.length) return;
      const score = Math.min(1, .35 * sum(both) / sum([...theirs]) + .65 * sum(both) / sum([...mine]) + (bonus.some(w => said.has(w)) ? .1 : 0)); if (score >= kit.evolve.ask) hits.push({ node, line, words, score });
    };
    for (const n of notes()) {
      if (n.type === "worklist" || n.type === "collection") n.body.split("\n").forEach((l, i) => { const m = /^[-*] (?:\[( |x|X|-)\] )?(.+)$/.exec(l); if (m && (m[1] === " " || m[1] === undefined && n.type === "collection")) look(n, i, bareLine(m[2]), n.type === "collection" ? n.listwords || [] : []); });
      else if (kit.moves[n.type] && !kit.ended[n.type].includes(n.status)) look(n, null, n.title, W.kinds[n.type] || []);
    }
    hits.sort((a, b) => b.score - a.score); const [best, next] = hits; if (!best) return null;
    return { cue, ...best, clear: best.score >= kit.evolve.auto && (!next || best.score - next.score >= kit.evolve.margin), status: best.line === null ? kit.moves[best.node.type][cue] : null };
  }
  const bareLine = s => s.replace(/\s(?:due|done):\d{4}-\d{2}-\d{2}/g, "").replace(/\s#[\w/-]+/g, "").replace(/\[\[[^\]|]*\|([^\]]*)\]\]/g, "$1").replace(/\[\[([^\]]*)\]\]/g, "$1").trim();

  /* ---- "did my stretch", "skipped the walk, rain": only the habit and nothing else */
  function ticked(text, habits) {
    const D = kit.checkin, stop = new Set(D.stop), done = new Set(D.done), filler = new Set(D.filler), t = text.trim().replace(/\s+/g, " "); if (!t || t.split(" ").length > 15 || text.trim().includes("\n") || rx(D.not).test(t)) return null;
    const cut = rx(D.end).exec(t), clause = cut && cut.index > 0 ? t.slice(0, cut.index) : t, raw = clause.toLowerCase().match(/[a-z][a-z'-]+/g) || [], words = raw.filter(w => !stop.has(w)), skipped = rx(D.skip).test(clause), same = (a, b) => { const n = Math.min(5, a.length, b.length); return n >= 3 && a.slice(0, n) === b.slice(0, n); };
    const all = habits.map(x => {
      const theirs = (x.title.toLowerCase().match(/[a-z][a-z'-]+/g) || []).filter(w => !stop.has(w) && w.length >= 3), mine = w => theirs.some(y => same(y, D.irregular[w] || w)), hits = theirs.filter(y => words.some(w => same(y, D.irregular[w] || w))).length;
      if (!hits || hits / theirs.length < .5 || words.some(w => !mine(w) && !done.has(w) && !filler.has(w))) return null;
      return skipped || raw.some(w => done.has(w)) || raw.some(w => mine(w) && (D.irregular[w] || w.endsWith("ed"))) ? [hits / theirs.length, x] : null;
    }).filter(Boolean).sort((a, b) => b[0] - a[0]);
    return !all.length || all[1] && all[1][0] === all[0][0] ? null : { habit: all[0][1], state: skipped ? "skipped" : "done" };
  }

  /* ---- what is there already comes first: "add milk to my groceries", a thing to buy, a film */
  const H = kit.homes, IDLE = new Set(H.idle), bare = s => s.trimEnd().replace(/^\s*(?:[-*•]\s+)?(?:\[[ xX]\]\s*)?(?:(?:to[ -]?do|task|reminder|note|fyi|info)\s*:\s*)?/i, "");
  const says = s => new Set((s.toLowerCase().replace(/\bto[\s-]*dos?\b/g, "todo").replace(/\bwatch[\s-]+list\b/g, "watchlist").match(/[\p{L}\p{N}]+/gu) || []).filter(w => !IDLE.has(w)).map(stem));
  function named(text) {                                    // → { what, node }, if exactly one note goes by that name
    const m = text.trim().includes("\n") ? null : rx(H.named).exec(bare(text)), want = m ? says(m[2]) : new Set(); if (!want.size) return null;
    const shop = s => rx(H.shopping).test(s) && !rx(H.later).test(s), list = n => n.type === "worklist" || n.type === "collection";
    const every = notes().filter(n => H.types.includes(n.type) && !n.arch && !(kit.ended[n.type] || []).includes(n.status)).map(n => [n, says(n.title)]), all = own => [...want].every(w => own.has(w));
    let fit = every.filter(([, own]) => own.size === want.size && all(own));
    if (!fit.length && shop(m[2])) fit = every.filter(([n]) => n.type === "worklist" && shop(n.title));
    if (!fit.length) fit = every.filter(([, own]) => all(own));
    if ((m[3] || "").trim().toLowerCase() === "list" && fit.length !== 1) { fit = fit.filter(([n]) => list(n)); if (!fit.length) fit = every.filter(([n, own]) => list(n) && [...want].some(w => own.has(w))); }
    return fit.length === 1 ? { what: m[1].trim(), title: name(m[1].trim(), []) || m[1].trim(), node: fit[0][0] } : null;
  }
  const list = c => H.shop && rx(H.buying).test(bare(c.text)) ? H.shop : kit.lists[c.cat] || kit.todo;      // the list for a task
  const there = (n, text) => { const plain = s => s.toLowerCase().replace(/\s+/g, " ").replace(/^[ .!]+|[ .!]+$/g, ""); return n.body.split("\n").some(l => { const m = /^\s*(?:[-*•]|\d+[.)])\s+(\[[ xX>-]\]\s+)?(.*)$/.exec(l); return m && !/[xX>-]/.test(m[1] || "") && plain(bareLine(m[2])) === plain(text); }); };
  return { read, news, ticked, named, list, there, bareLine, iso };
};
if (typeof module === "object") module.exports = { Sorter };
