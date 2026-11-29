// Guarda todo el juego en el teléfono para que funcione sin conexión.
const CACHE = "keko-9d5c9425b8";
const FICHEROS = ["./", "index.html", "kekoblast.py", "web.js", "manifest.webmanifest", "icon-180.png", "icon-192.png", "icon-512.png", "pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"];

self.addEventListener("install", e => e.waitUntil(
  caches.open(CACHE)
    .then(c => c.addAll(FICHEROS.map(f => new Request(f, {cache: "reload"}))))
    .then(() => self.skipWaiting())));

// solo se borran cachés propias: el dominio lo comparten otras webs
self.addEventListener("activate", e => e.waitUntil(
  caches.keys()
    .then(n => Promise.all(n.filter(x => x.startsWith("keko-") && x !== CACHE).map(x => caches.delete(x))))
    .then(() => self.clients.claim())));

self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  e.respondWith(caches.open(CACHE)
    .then(c => c.match(e.request, {ignoreSearch: true}))
    .then(r => r || fetch(e.request)));
});
