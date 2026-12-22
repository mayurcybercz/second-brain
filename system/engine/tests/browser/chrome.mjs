// Minimal driver: a separate headless Chrome with its own throwaway profile. usage: import { open } from "./cdp.mjs"
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const CHROME = [process.env.CHROME, "C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/chromium"].find(p => p && existsSync(p));

export const PY = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
const MORE = (process.env.CHROME_ARGS || "").split(" ").filter(Boolean);        // some Linux machines need --no-sandbox

export async function open(url, { width = 1366, height = 768, dark = false } = {}) {
  const dir = mkdtempSync(join(tmpdir(), "cdp-"));
  const chrome = spawn(CHROME, ["--headless=new", "--disable-gpu", "--remote-debugging-port=0",
    `--user-data-dir=${dir}`, "--no-first-run", "--use-mock-keychain", "--password-store=basic", ...MORE, `--window-size=${width},${height}`, "about:blank"], { stdio: "ignore" });
  let target;
  for (let i = 0; i < 200 && !target; i++) {
    await new Promise(r => setTimeout(r, 150));
    try { const port = readFileSync(join(dir, "DevToolsActivePort"), "utf8").split("\n")[0];      // Chrome takes a free one: two at once never share it
      target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === "page"); } catch {}
  }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  let id = 0; const wait = new Map(), errors = [];
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) { wait.get(m.id)(m); wait.delete(m.id); }
    if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") errors.push(m.params.args.map(a => a.value || a.description).join(" "));
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error") errors.push(m.params.entry.text);
  };
  const send = (method, params = {}) => new Promise(r => { wait.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
  await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable");
  await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: dark ? "dark" : "light" }, { name: "prefers-reduced-motion", value: process.env.CALM ? "reduce" : "no-preference" }] });
  if (process.env.SLOW) await send("Emulation.setCPUThrottlingRate", { rate: +process.env.SLOW });        // SLOW=6 node run.mjs: like a slow computer
  const go = async u => { await send("Page.navigate", { url: u }); await new Promise(r => setTimeout(r, 900)); };
  await go(url);
  return {
    errors, go, send,
    async run(expr, gesture = true) {
      const r = (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true, userGesture: gesture, replMode: true })).result;
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result.value;
    },
    async shot(file) {
      const { writeFileSync } = await import("node:fs");
      writeFileSync(file, Buffer.from((await send("Page.captureScreenshot")).result.data, "base64"));
    },
    async close() { await Promise.race([send("Browser.close"), new Promise(r => setTimeout(r, 1500))]); // it may be gone before it answers
      await new Promise(r => setTimeout(r, 400)); ws.close(); chrome.kill(); chrome.unref(); try { rmSync(dir, { recursive: true, force: true }); } catch {} },
  };
}
