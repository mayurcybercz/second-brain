// The page and the phone, clicked through in a real Chrome, on practice brains in a temporary folder.
//   node run.mjs            all of them, one to six at a time
//   node run.mjs phone pin  only these
// Needs Node 22 or newer, Chrome (or CHROME=path) and Python. Never touches your own brain.
import { PY } from "./chrome.mjs"; import { execFileSync, spawn } from "node:child_process"; import { mkdirSync, mkdtempSync, rmSync } from "node:fs"; import { cpus, tmpdir } from "node:os"; import { join } from "node:path";
const D = import.meta.dirname, home = mkdtempSync(join(tmpdir(), "brain-checks-")).replaceAll("\\", "/"), env = { ...process.env, BRAIN_CHECKS: home, PYTHONIOENCODING: "utf-8" }; mkdirSync(home + "/see");
// name: [what it needs after the brain's name, how many checks it has]. "demo": the practice brain has to be there first
const ALL = { page: [1, 34], change: [0, 33], sync: [2, 21], connect: [2, 10], phone: [2, 38], offline: [2, 29], private: [2, 39], first: [2, 13], pin: [2, 25], habit: [2, 13], pics: [2, 46], week: [2, 32], "map PC": [2, 5], "map phone": [2, 5], ask: ["demo", 38], edit: ["demo", 21], helper: ["demo", 22] };
const only = process.argv.slice(2), list = Object.keys(ALL).filter(n => !only.length || only.includes(n.split(" ")[0])); let port = 8900, bad = 0, total = 0;
function one(name) {
  const [script, more] = name.split(" "), [needs, count] = ALL[name], brain = "b-" + name.replace(" ", "-"), t = Date.now();
  if (needs === "demo") execFileSync(PY, [D + "/../../../../brain", "demo", home + "/" + brain], { env, stdio: "ignore" });
  const args = [D + "/" + script + ".mjs", brain, ...Array.from({ length: needs === "demo" ? 0 : needs }, () => String(port++)), ...(more ? [more] : [])];
  return new Promise(done => {
    const p = spawn("node", args, { env, cwd: home }); let out = ""; p.stdout.on("data", d => out += d); p.stderr.on("data", d => out += d);
    const late = setTimeout(() => p.kill(), 200000);
    p.on("close", () => {
      clearTimeout(late); const lines = out.split("\n"), ok = lines.filter(l => l.startsWith("ok")).length, no = lines.filter(l => l && !l.startsWith("ok") && !l.startsWith("     ")); total += ok;
      const good = ok >= count && !lines.some(l => /^(FAIL|STOPPED)/.test(l)); if (!good) bad++;
      console.log(`${good ? "ok  " : "FAIL"} ${name.padEnd(10)} ${ok} of ${count} checks, ${Math.round((Date.now() - t) / 1000)} s${good ? "" : "\n       " + no.slice(0, 6).map(l => l.slice(0, 300)).join("\n       ")}`);
      if (!good && process.env.GITHUB_ACTIONS) console.log(`::error title=${name}%3A ${ok} of ${count}::${no.slice(0, 6).map(l => l.slice(0, 300)).join("\n").replaceAll("%", "%25").replaceAll("\n", "%0A") || "stopped without a word"}`);      // shown on the run's page, also to people who are not signed in
      done();
    });
  });
}
// Without a graphics card the island is drawn by the processor, and one browser takes about two threads for it: two of them starve a small
// computer, and clicks then arrive half a minute late. AT_ONCE=1 node run.mjs: one at a time, whatever the computer
const AT_ONCE = +process.env.AT_ONCE || (cpus().length < 6 ? 1 : Math.max(3, Math.min(6, cpus().length >> 2)));
const queue = [...list]; await Promise.all(Array.from({ length: AT_ONCE }).map(async () => { while (queue.length) await one(queue.shift()); }));
console.log(bad ? `${bad} of ${list.length} need a look. Their brains and pictures: ${home}` : `all ${total} checks are fine`);
if (!bad) try { rmSync(home, { recursive: true, force: true, maxRetries: 5, retryDelay: 400 }); } catch { /* something still holds a file; it is only a temporary folder */ }
process.exit(bad ? 1 : 0);
