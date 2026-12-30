/* 횟수권 A vs B — service worker (app shell cache)
   - App shell: cache-first, refreshed when CACHE_NAME changes.
   - Page navigations: network-first so a fresh deploy is picked up immediately.
   - Only same-origin GET requests are handled. */
const CACHE_PREFIX = 'pass-calendar-';
const CACHE_NAME = 'pass-calendar-v4-9-2';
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
  './fonts/Inter-latin.woff2',
  './fonts/Inter-latin-ext.woff2',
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

// 앱 셸이 아닌 문서(/privacy·/expiry/ 등)·캐시가 비었을 때만 보여 주는 최소 오프라인 안내.
// 계산기 화면을 다른 문서의 응답으로 돌려주지 않는다.
function offlineDocument(scope) {
  const root = String(scope || '/').replace(/"/g, '%22');
  const html = '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
    + '<meta name="viewport" content="width=device-width, initial-scale=1">'
    + '<meta name="robots" content="noindex">'
    + '<title>오프라인 · Offline · オフライン</title>'
    + '<style>html,body{margin:0;background:#F5F8F0;color:#163300;font-family:system-ui,"Apple SD Gothic Neo","Malgun Gothic",sans-serif}'
    + 'main{max-width:440px;margin:0 auto;padding:48px 22px;line-height:1.6}h1{font-size:20px;margin:0 0 12px}p{font-size:14px;margin:0 0 10px}a{color:#163300;font-weight:700}</style>'
    + '</head><body><main><h1>오프라인 상태예요</h1>'
    + '<p>이 페이지는 오프라인용으로 저장되어 있지 않아요. 인터넷에 연결한 뒤 다시 열어 주세요.</p>'
    + '<p lang="en">You are offline. This page is not saved for offline use. Reconnect and open it again.</p>'
    + '<p lang="ja">オフラインです。このページはオフライン用に保存されていません。接続してからもう一度開いてください。</p>'
    + '<p><a href="' + root + '">← 횟수권 A vs B</a></p></main></body></html>';
  return new Response(html, { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' } });
}

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      // cache: 'reload' — 브라우저 HTTP 캐시에 남은 옛 파일을 셸에 담지 않는다.
      // 글꼴 파일은 내용이 바뀌지 않으므로 화면이 방금 받은 것을 다시 쓴다(첫 방문 이중 다운로드 방지).
      .then((cache) => cache.addAll(SHELL.map((url) => new Request(url, { cache: url.endsWith('.woff2') ? 'default' : 'reload' }))))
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
          // 오프라인: 앱 셸 경로(/ · /index.html · /ko/ · /en/ · /ja/)만 캐시한 앱 문서로 폴백한다.
          // /privacy · /expiry/ 같은 다른 문서는 계산기 화면을 돌려주지 않고 문서용 오프라인 안내를 보여 준다.
          const scope = new URL(self.registration.scope).pathname;
          const langPage = LANG_PAGES.find((l) => url.pathname === scope + l + '/' || url.pathname === scope + l + '/index.html');
          const isRoot = url.pathname === scope || url.pathname === scope + 'index.html';
          const first = langPage ? caches.match('./' + langPage + '/') : (isRoot ? caches.match('./index.html') : null);
          if (!first) return offlineDocument(scope);
          return first
            .then((hit) => hit || caches.match('./index.html'))
            .then((hit) => hit || caches.match('./'))
            // Cloudflare Pages는 /index.html → / 리다이렉트를 하며, 리다이렉트된 응답은 화면 이동에 쓸 수 없다.
            .then((hit) => (hit && hit.redirected
              ? new Response(hit.body, { status: hit.status, headers: hit.headers })
              : hit))
            .then((hit) => hit || offlineDocument(scope));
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
