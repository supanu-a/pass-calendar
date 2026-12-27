/* 횟수권 A vs B — service worker (app shell cache)
   - App shell: cache-first, refreshed when CACHE_NAME changes.
   - Page navigations: network-first so a fresh deploy is picked up immediately.
   - Only same-origin GET requests are handled. */
const CACHE_PREFIX = 'pass-calendar-';
const CACHE_NAME = 'pass-calendar-v4-8';
// 이 캐시를 쓰던 배포의 app.js에는 controllerchange 새로고침이 없으므로 SW가 창을 한 번 다시 연다.
const LANG_PAGES = ['ko', 'en', 'ja'];
const NO_RELOAD_CACHES = ['pass-calendar-v1', 'pass-calendar-v2-wise', 'pass-calendar-v3-patch'];
const SHELL = [
  './',
  './index.html',
  './ko/',
  './en/',
  './ja/',
  './styles.css',
  './app.js',
  './layout.js',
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
      // cache: 'reload' — 브라우저 HTTP 캐시에 남은 옛 파일을 셸에 담지 않는다.
      .then((cache) => cache.addAll(SHELL.map((url) => new Request(url, { cache: 'reload' }))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      // 같은 도메인의 다른 앱 캐시는 건드리지 않는다.
      const old = keys.filter((k) => k.startsWith(CACHE_PREFIX) && k !== CACHE_NAME);
      const reopen = old.some((k) => NO_RELOAD_CACHES.includes(k));
      return Promise.all(old.map((k) => caches.delete(k)))
        .then(() => self.clients.claim())
        .then(() => (reopen ? self.clients.matchAll({ type: 'window' }) : []))
        .then((clients) => {
          // navigate는 activate가 끝나야 처리되므로 await/return 하면 서로 멈춘다.
          clients.forEach((client) => { client.navigate(client.url).catch(() => {}); });
        });
    })
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req, { cache: 'no-cache' })
        .then((res) => {
          // 앱 문서의 정상 응답만 저장한다 (README 등 다른 문서나 404가 덮어쓰지 않게).
          const scope = new URL(self.registration.scope).pathname;
          const langPage = LANG_PAGES.find((l) => url.pathname === scope + l + '/' || url.pathname === scope + l + '/index.html');
          if (res.ok && (url.pathname === scope || url.pathname === scope + 'index.html')) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put('./index.html', copy)).catch(() => {});
          } else if (res.ok && langPage) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put('./' + langPage + '/', copy)).catch(() => {});
          }
          return res;
        })
        .catch(() => {
          // /ko/ /en/ /ja/ 는 자기 언어 페이지로, 나머지는 루트 앱 문서로 폴백한다.
          const scope = new URL(self.registration.scope).pathname;
          const langPage = LANG_PAGES.find((l) => url.pathname === scope + l + '/' || url.pathname === scope + l + '/index.html');
          const first = langPage ? caches.match('./' + langPage + '/') : Promise.resolve(undefined);
          return first.then((hit) => hit || caches.match('./index.html'))
          .then((hit) => hit || caches.match('./'))
          // Cloudflare Pages는 /index.html → / 리다이렉트를 하며, 리다이렉트된 응답은 화면 이동에 쓸 수 없다.
          .then((hit) => (hit && hit.redirected
            ? new Response(hit.body, { status: hit.status, headers: hit.headers })
            : hit));
        })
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
