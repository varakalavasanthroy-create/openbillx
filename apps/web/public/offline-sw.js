/* Network-first anonymous shell and static files. API and receipt paths bypass the cache. */
const CACHE_NAME = "openbillx-checkout-shell-v1";
const ROOT = new URL("/", self.location.origin).href;
function staticAsset(raw) {
  const url = new URL(raw, self.location.origin);
  return (
    url.origin === self.location.origin &&
    url.pathname.startsWith("/_next/static/")
  );
}
self.addEventListener("install", (event) =>
  event.waitUntil(self.skipWaiting()),
);
self.addEventListener("activate", (event) =>
  event.waitUntil(self.clients.claim()),
);
self.addEventListener("message", (event) => {
  if (event.data?.type !== "prime-checkout" || !event.ports[0]) return;
  event.waitUntil(
    (async () => {
      try {
        const assets = event.data.assets;
        if (
          !Array.isArray(assets) ||
          !assets.length ||
          assets.length > 256 ||
          assets.some(
            (asset) => typeof asset !== "string" || !staticAsset(asset),
          )
        ) {
          throw new Error("Invalid shell assets");
        }
        const shell = await fetch(ROOT, {
          cache: "reload",
          credentials: "omit",
        });
        if (
          !shell.ok ||
          !shell.headers.get("Content-Type")?.includes("text/html")
        )
          throw new Error("Shell unavailable");
        const cache = await caches.open(CACHE_NAME);
        await cache.addAll(assets);
        await cache.put(ROOT, shell);
        event.ports[0].postMessage({ ok: true });
      } catch {
        event.ports[0].postMessage({ ok: false });
      }
    })(),
  );
});
self.addEventListener("fetch", (event) => {
  const request = event.request;
  const isShell = request.mode === "navigate" && request.url === ROOT;
  if (request.method !== "GET" || (!isShell && !staticAsset(request.url)))
    return;
  event.respondWith(
    (async () => {
      try {
        return await fetch(request);
      } catch (error) {
        const cached = await caches.match(request, { cacheName: CACHE_NAME });
        if (cached) return cached;
        throw error;
      }
    })(),
  );
});
