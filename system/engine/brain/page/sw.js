/* The page's worker on the phone: opens the app when the computer is out of reach, and catches what other apps share.
   The file it keeps is the empty page; your notes are never in this cache. CODE comes from the computer (ui.py). */
const SHELL = "shell-" + CODE, FILES = ["/", "/manifest.json", "/icon-192.png"];
self.addEventListener("install", e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(FILES)).then(() => self.skipWaiting())));
self.addEventListener("activate", e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k !== SHELL) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (u.origin !== location.origin) return;
  if (e.request.method === "POST" && u.pathname === "/share") e.respondWith(shared(e.request));
  else if (e.request.method === "GET" && FILES.includes(u.pathname)) e.respondWith(caches.match(u.pathname).then(r => r || fetch(e.request)));
});
async function shared(req) {
  const f = await req.formData(), [title, text, url] = ["title", "text", "url"].map(k => String(f.get(k) || "").trim());
  const parts = [title && !text.includes(title) ? title : "", text, url && !text.includes(url) ? url : ""].filter(Boolean).join("\n");
  if (!parts) return Response.redirect("/", 303);
  const id = crypto.randomUUID(), at = new Date().toISOString();
  await Waiting.put({ id, where: "add", what: { id, text: parts, at }, at });
  try { await self.registration.sync.register("send"); } catch { /* the page sends it */ }
  return Response.redirect("/#shared", 303);
}
self.addEventListener("sync", e => { if (e.tag === "send") e.waitUntil(Waiting.send().then(r => { if (r.stop === "away") throw new Error("the computer is out of reach"); })); });
