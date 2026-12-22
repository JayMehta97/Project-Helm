// Helm service worker: shows every push (iOS requires a visible notification), opens the right chat on tap,
// and keeps the app shell available when the Mac can't be reached (network first, cache as fallback).
const SHELL = "helm-shell-v37";
const FILES = ["/", "/static/app.css", "/static/app.js", "/static/icon-180.png", "/static/manifest.webmanifest"];

self.addEventListener("install", (e) => { self.skipWaiting(); e.waitUntil(caches.open(SHELL).then((c) => c.addAll(FILES)).catch(() => {})); });
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== SHELL).map((k) => caches.delete(k)))).then(() => self.clients.claim())
));

self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || !(u.pathname === "/" || u.pathname.startsWith("/static/"))) return;
  e.respondWith(fetch(e.request).then((r) => {
    const copy = r.clone(); caches.open(SHELL).then((c) => c.put(e.request, copy)); return r;
  }).catch(() => caches.match(e.request)));
});

self.addEventListener("push", (event) => {
  let d = {};
  try { d = event.data ? event.data.json() : {}; } catch (_) { d = { body: event.data && event.data.text() }; }
  event.waitUntil(self.registration.showNotification(d.title || "Helm", {
    body: d.body || "", tag: d.tag || undefined, data: { url: d.url || "/" }, icon: "/static/icon-180.png",
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
    for (const w of wins) { if ("focus" in w) { w.postMessage({ open: url }); return w.focus(); } }
    return self.clients.openWindow(url);
  }));
});
