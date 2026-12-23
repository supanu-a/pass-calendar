/* 횟수권 A vs B — service worker (app shell cache)
   - App shell: cache-first, refreshed when CACHE_NAME changes.
   - Page navigations: network-first so a fresh deploy is picked up immediately.
   - Only same-origin GET requests are handled. */
const CACHE_NAME = 'pass-calendar-v3-patch';
const SHELL = [
  './',
  './index.html',
  './styles.css',
  './app.js',
  './fonts/fonts.css',
  './fonts/PretendardVariable.woff2',
  './fonts/Inter-500-latin.woff2',
  './fonts/Inter-500-latin-ext.woff2',
  './fonts/Inter-600-latin.woff2',
  './fonts/Inter-600-latin-ext.woff2',
  './fonts/Inter-700-latin.woff2',
  './fonts/Inter-700-latin-ext.woff2',
  './fonts/Inter-800-latin.woff2',
  './fonts/Inter-800-latin-ext.woff2',
  './i18n/ko.json',
  './i18n/en.json',
  './i18n/ja.json',
  './manifest.json',
  './icons/favicon.svg',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-maskable-192.png',
  './icons/icon-maskable-512.png',
  './icons/apple-touch-icon.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then((res) => {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put('./index.html', copy)).catch(() => {});
          return res;
        })
        .catch(() => caches.match('./index.html').then((hit) => hit || caches.match('./')))
    );
    return;
  }

  event.respondWith(
    caches.match(req).then((hit) => {
      if (hit) return hit;
      return fetch(req).then((res) => {
        if (res && res.ok && res.type === 'basic') {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {});
        }
        return res;
      });
    })
  );
});
