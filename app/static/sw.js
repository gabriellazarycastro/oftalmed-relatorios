// Service worker do app Oftalmed.
// Guarda só a "casca" do app (telas, estilo, ícones) para abrir rápido.
// NUNCA guarda respostas da /api/: dados financeiros e de produção não ficam no aparelho (LGPD).
const CACHE = "oftalmed-casca-v1";
const CASCA = ["./", "app.js", "estilo.css", "manifest.webmanifest",
  "icones/icone-192.png", "icones/icone-512.png", "icones/apple-touch-icon.png", "icones/favicon-32.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CASCA.map((u) => new URL(u, self.registration.scope)))).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin) return;  // outros sites: direto
  if (url.pathname.includes("/api/")) return;                                     // dados: sempre da rede
  // Casca: rede primeiro (sempre a versão nova); sem conexão, usa a cópia guardada.
  e.respondWith(fetch(e.request).then((r) => {
    if (r.ok) { const copia = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copia)); }
    return r;
  }).catch(() => caches.match(e.request).then((r) => r || (e.request.mode === "navigate" ? caches.match(new URL("./", self.registration.scope)) : undefined))));
});
