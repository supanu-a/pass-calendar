#!/usr/bin/env node
/* 브라우저 없이 돌리는 계산·SEO 정적 점검 (의존성 없음).
   app.js 의 계산 함수 원문을 그대로 떼어 실행하므로 화면 코드와 같은 로직을 검사한다.
   실행: node tests/logic-test.js   (저장소 루트에서) */
'use strict';
const fs = require('fs');
const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const PUBLIC = 'https://pass-calendar.pages.dev/';
const src = fs.readFileSync(path.join(ROOT, 'app.js'), 'utf8');

function grab(name) {
  const i = src.indexOf('function ' + name + '(');
  if (i < 0) throw new Error('app.js 에 함수 없음: ' + name);
  let depth = 0, k = src.indexOf('{', i);
  for (; k < src.length; k++) {
    if (src[k] === '{') depth++;
    else if (src[k] === '}') { depth--; if (depth === 0) break; }
  }
  return src.slice(i, k + 1);
}
const NAMES = ['pad2', 'parseISO', 'isoOf', 'addDaysISO', 'weekdayMon', 'weekStart', 'parseAmount', 'parseCount',
  'computeAvailable', 'listAvailableDates', 'computePass', 'tieUnit', 'winnerOf', 'renderBreakeven'];
const L = new Function(
  'const DAY_MS = 86400000, MIN_YEAR = 2000, MAX_YEAR = 2100; let state;' +
  'const el = { breakevenSec: { hidden: true }, breakevenText: { textContent: "" } };' +
  'function t(k, v) { let s = k; if (v) for (const x of Object.keys(v)) s += "|" + x + "=" + String(v[x]); return s; }' +
  NAMES.map(grab).join('\n') +
  '; return { set: (s) => { state = s; }, parseISO, addDaysISO, computeAvailable, listAvailableDates, computePass, winnerOf, renderBreakeven, el };')();

const ALL = [true, true, true, true, true, true, true];
const S = (o) => Object.assign({ start: '2026-12-22', end: '2026-12-27', weekdays: ALL.slice(), cap: null,
  excluded: new Set(), currency: 'KRW' }, o || {});
const P = (price, count, expiry) => ({ price: String(price), count: String(count), expiry: expiry || '' });
let pass = 0, fail = 0;
function eq(got, exp, msg) {
  const ok = JSON.stringify(got) === JSON.stringify(exp);
  if (ok) pass++; else { fail++; console.log('FAIL', msg, '\n  got', JSON.stringify(got), '\n  exp', JSON.stringify(exp)); }
}
function be(a, b) {
  L.el.breakevenSec.hidden = true; L.el.breakevenText.textContent = '';
  const w = L.winnerOf(a, b); L.renderBreakeven(a, b, w);
  return { winner: w, hidden: L.el.breakevenSec.hidden, text: L.el.breakevenText.textContent };
}

// ---- 윤년 · 날짜 검증
[['2028-02-29', true], ['2027-02-29', false], ['2000-02-29', true], ['2100-02-29', false], ['2096-02-29', true],
 ['1999-12-31', false], ['2101-01-01', false], ['2026-02-30', false], ['2026-04-31', false], ['2026-4-1', false]]
  .forEach(([d, ok]) => eq(L.parseISO(d) !== null, ok, 'parseISO ' + d));
L.set(S());
eq(L.computeAvailable('2028-02-28', '2028-03-01'), 3, '윤년 2/28~3/1 = 3일');
eq(L.computeAvailable('2027-02-28', '2027-03-01'), 2, '평년 2/28~3/1 = 2일');
eq(L.computeAvailable('2028-01-01', '2028-12-31'), 366, '2028년 366일');
eq(L.computeAvailable('2100-01-01', '2100-12-31'), 365, '2100년 365일');
eq(L.addDaysISO('2028-02-28', 1), '2028-02-29', '2028-02-28 + 1');
eq(L.addDaysISO('2027-02-28', 1), '2027-03-01', '2027-02-28 + 1');
L.set(S({ cap: 2 }));
eq(L.listAvailableDates('2028-02-26', '2028-03-05'), ['2028-02-26', '2028-02-27', '2028-02-28', '2028-02-29'], '주당 2회 · 윤년 주차');
L.set(S({ cap: 1 }));
eq(L.computeAvailable('2026-12-28', '2027-01-03'), 1, '주당 1회 · 연 경계 같은 주');

// ---- 만료일
L.set(S());
eq(L.computePass(P(100000, 10, '2026-12-22')).availDays, 1, '만료일 = 시작일 → 1일');
eq((r => [r.availDays, r.calcOk])(L.computePass(P(100000, 10, '2026-12-21'))), [0, false], '만료일 < 시작일 → 0일 · 계산 불가');
eq(L.computePass(P(100000, 10, '2027-01-01')).availDays, 11, '만료일 > 종료일 → 연장');
L.set(S({ excluded: new Set(['2026-12-25']) }));
eq(L.computePass(P(100000, 10, '2026-12-25')).availDays, 3, '만료 범위 안 제외일');
L.set(S({ start: '2028-02-27', end: '2028-03-31' }));
eq(L.computePass(P(90000, 3, '2028-02-29')).availDays, 3, '윤년 만료일 2/29');

// ---- 동률 (표시 단위 미만 차이 = 동률)
L.set(S({ start: '2026-01-01', end: '2026-01-07' }));
eq(L.winnerOf(L.computePass(P(70000, 7)), L.computePass(P(70000, 7))), 'tie', '같은 조건 동률');
eq(L.winnerOf(L.computePass(P(70001, 7)), L.computePass(P(70000, 7))), 'tie', 'KRW 0.14원 차이 → 동률');
eq(L.winnerOf(L.computePass(P(70006, 7)), L.computePass(P(70000, 7))), 'tie', 'KRW 0.86원 차이 → 동률');
eq(L.winnerOf(L.computePass(P(70007, 7)), L.computePass(P(70000, 7))), 'B', 'KRW 1원 차이 → B 승');
L.set(S({ start: '2026-01-01', end: '2026-01-03', currency: 'USD' }));
eq(L.winnerOf(L.computePass(P(10, 3)), L.computePass(P(10, 3))), 'tie', 'USD 같은 값 동률');
L.set(S({ start: '2026-01-01', end: '2026-01-07', currency: 'USD' }));
eq(L.winnerOf(L.computePass(P(70, 7)), L.computePass(P(70, 7))), 'tie', 'USD 동률');
eq(L.winnerOf(L.computePass(P(71, 7)), L.computePass(P(70, 7))), 'B', 'USD $0.14 차이 → B 승 (단위 0.01)');
L.set(S({ start: '2026-01-01', end: '2026-01-09' }));
eq(L.winnerOf(L.computePass(P(300000, 9)), L.computePass(P(100000, 3))), 'tie', '같은 유리수 동률');
eq(L.winnerOf(L.computePass(P(0, 3)), L.computePass(P(0, 5))), 'tie', '양쪽 0원 동률');
eq(L.winnerOf(L.computePass(P('', 3)), L.computePass(P(100, 0))), null, '양쪽 계산 불가 → 승자 없음');
eq(L.winnerOf(L.computePass(P(100, 0)), L.computePass(P(100, 3))), 'B', '한쪽 계산 불가 → 다른 쪽 승');

// ---- 손익분기
L.set(S());
eq(be(L.computePass(P(300000, 10)), L.computePass(P(240000, 6))).hidden, false, '기본 예시 손익분기 표시');
eq(be(L.computePass(P(300000, 10)), L.computePass(P(300000, 10))).hidden, true, '동률 → 숨김');
eq(be(L.computePass(P(180000, 6)), L.computePass(P(210000, 6))).text, 'details.breakevenLimit · details.breakevenExtra|n=1', '한도상 불가 · 1회 더');
const free = be(L.computePass(P(0, 3)), L.computePass(P(50000, 3)));
eq([free.winner, free.hidden, free.text], ['A', false, 'details.breakevenFree'], '무료 승자 → 무료라 비교 불가');
eq(/Infinity|NaN/.test(free.text), false, '무료 승자 Infinity/NaN 없음');

// ---- SEO 정적 파일
const read = (p) => fs.readFileSync(path.join(ROOT, p), 'utf8');
const root = read('index.html');
eq((root.match(/rel="canonical" href="([^"]+)"/) || [])[1], PUBLIC, '루트 canonical = 루트(x-default)');
['ko', 'en', 'ja'].forEach((l) => eq(root.includes(`hreflang="${l}" href="${PUBLIC}${l}/"`), true, `루트 hreflang ${l} → /${l}/`));
eq(root.includes('?lang='), false, '루트 hreflang 에 ?lang= 없음');
const OG = { ko: 'ko_KR', en: 'en_US', ja: 'ja_JP' };
['ko', 'en', 'ja'].forEach((l) => {
  const h = read(l + '/index.html');
  const dict = JSON.parse(read('i18n/' + l + '.json'));
  eq(h.includes(`<html lang="${l}"`), true, `/${l}/ html lang`);
  eq((h.match(/rel="canonical" href="([^"]+)"/) || [])[1], PUBLIC + l + '/', `/${l}/ canonical 자기 자신`);
  eq((h.match(/property="og:url" content="([^"]+)"/) || [])[1], PUBLIC + l + '/', `/${l}/ og:url`);
  eq((h.match(/property="og:locale" content="([^"]+)"/) || [])[1], OG[l], `/${l}/ og:locale`);
  ['ko', 'en', 'ja'].forEach((a) => eq(h.includes(`hreflang="${a}" href="${PUBLIC}${a}/"`), true, `/${l}/ hreflang ${a}`));
  eq(h.includes(`hreflang="x-default" href="${PUBLIC}"`), true, `/${l}/ hreflang x-default`);
  eq(h.includes(`window.__PASS_FORCE_LANG__ = "${l}"`), true, `/${l}/ 강제 언어`);
  eq(/(href|src)="\.\//.test(h), false, `/${l}/ ./ 상대경로 남지 않음`);
  if (l !== 'ko') {
    const noComments = h.replace(/<!--[\s\S]*?-->/g, '');
    eq(/[\uac00-\ud7a3]/.test(noComments), false, `/${l}/ 원본 HTML 에 한국어 없음(미리 렌더링)`);
  }
  const esc = (v) => v.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  ['schedule.weekdaysLabel', 'pass.count', 'footer.disclaimer1', 'footer.hub', 'confirm', 'privacy.title']
    .filter((k) => typeof dict[k] === 'string')
    .forEach((k) => eq(h.includes('>' + esc(dict[k]) + '<'), true, `/${l}/ 원본 본문 ${k}`));
  eq(h.includes(`<span id="langCurrent">${l.toUpperCase()}</span>`), true, `/${l}/ 언어 표시 ${l.toUpperCase()}`);
  const title = dict['meta.title'].replace(/&/g, '&amp;');
  eq(h.includes('<title>' + title + '</title>'), true, `/${l}/ 원본 title`);
});
// build_i18n.py 의 예시 값 표가 app.js PRESETS.pt 와 같은지
{
  const b = read('build_i18n.py');
  const m = src.match(/pt:\s*\{ count: \[(\d+), (\d+)\], price: \{ KRW: \[(\d+), (\d+)\], USD: \[(\d+), (\d+)\], JPY: \[(\d+), (\d+)\] \} \}/);
  eq(!!m, true, 'app.js PRESETS.pt 읽기');
  if (m) {
    eq(b.includes(`"count": (${m[1]}, ${m[2]})`), true, 'build 예시 횟수 = app.js');
    eq(b.includes(`"KRW": (${m[3]}, ${m[4]}), "USD": (${m[5]}, ${m[6]}), "JPY": (${m[7]}, ${m[8]})`), true, 'build 예시 가격 = app.js');
  }
  const SYM = { en: '$', ja: '¥' };
  ['en', 'ja'].forEach((l) => {
    const h = read(l + '/index.html');
    eq(/₩\d/.test(h), false, `/${l}/ 원본 금액에 ₩ 없음`);
    eq(h.includes(`data-cur-symbol>${SYM[l]}<`), true, `/${l}/ 가격 앞 통화 기호 ${SYM[l]}`);
  });
}
const sm = read('sitemap.xml');
const SEO_SUBPAGES = ['pt', 'pilates', 'swim', 'break-even', 'expiry', 'refund', 'faq'];
eq((sm.match(/<loc>([^<]+)<\/loc>/g) || []).map((x) => x.replace(/<\/?loc>/g, '')),
  [PUBLIC, PUBLIC + 'ko/', PUBLIC + 'en/', PUBLIC + 'ja/'].concat(SEO_SUBPAGES.map((s) => PUBLIC + s + '/')).concat([PUBLIC + 'privacy']),
  'sitemap URL 12개');
eq((sm.match(/<xhtml:link /g) || []).length, 16, 'sitemap 앞 4 URL 에 hreflang 4개(서브페이지는 없음)');
// ---- 개인정보 페이지·서브페이지·공개 범위
const pv = read('privacy.html');
eq((pv.match(/rel="canonical" href="([^"]+)"/) || [])[1], PUBLIC + 'privacy', 'privacy canonical = 확장자 없는 주소');
eq((pv.match(/property="og:url" content="([^"]+)"/) || [])[1], PUBLIC + 'privacy', 'privacy og:url');
eq((root.match(/rel="privacy-policy" href="([^"]+)"/) || [])[1], PUBLIC + 'privacy', '루트 privacy-policy');
SEO_SUBPAGES.concat(['privacy']).forEach((s) => {
  const href = s === 'privacy' ? 'privacy' : s + '/';
  eq(root.includes(`<a href="./${href}"`), true, `루트 → ./${href} 링크`);
  ['ko', 'en', 'ja'].forEach((l) => eq(read(l + '/index.html').includes(`<a href="../${href}"`), true, `/${l}/ → ../${href} 링크`));
});
['index.html', 'privacy.html'].concat(SEO_SUBPAGES.map((s) => s + '/index.html')).forEach((f) => {
  const h = read(f);
  eq(h.includes(`property="og:image" content="${PUBLIC}og-image.png"`), true, `${f} og:image`);
  eq(/서버로 (전송되지|보내지) 않/.test(h), false, `${f} '서버로 전송되지 않음' 단정 문구 없음`);
});
SEO_SUBPAGES.forEach((s) => {
  const h = read(s + '/index.html');
  eq(h.includes('href="/privacy"'), true, `/${s}/ 개인정보 링크`);
  // 화면 FAQ 와 JSON-LD FAQ 가 같은지
  const ld = [...h.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].flatMap((m) => JSON.parse(m[1]));
  const faq = ld.flatMap((o) => o['@graph'] || [o]).filter((o) => o['@type'] === 'FAQPage')
    .flatMap((o) => o.mainEntity.map((q) => [q.name, q.acceptedAnswer.text]));
  const qa = [...h.matchAll(/<div class="qa"><h3>([\s\S]*?)<\/h3><p>([\s\S]*?)<\/p><\/div>/g)]
    .map((m) => [m[1], m[2]].map((v) => v.replace(/<[^>]+>/g, '').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&(#x27|#39);/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, '&')));
  eq(qa.length > 0, true, `/${s}/ 화면 FAQ 있음`);
  eq(faq, qa, `/${s}/ FAQ 화면 = JSON-LD`);
});
// ---- 공개 산출물 allowlist — 내부 문서·스크립트는 배포 산출물에 넣지 않는다
const allow = read('ops/publish_allowlist.txt').split('\n').map((l) => l.trim())
  .filter((l) => l && !l.startsWith('#'));
['CLAUDE.md', 'README.md', 'build_i18n.py', 'docs', 'ops', 'tests'].forEach((p) => eq(
  allow.some((a) => a === p || a === p + '/' || a.startsWith(p + '/')), false, `allowlist 에 내부 경로 없음: ${p}`));
['index.html', '404.html', 'privacy.html', 'sw.js', 'app.js', 'layout.js', 'styles.css', 'manifest.json',
 'robots.txt', 'sitemap.xml', '_headers', '_redirects', 'og-image.png', 'ko/index.html', 'en/index.html',
 'ja/index.html', 'expiry/index.html', 'i18n/', 'icons/', 'fonts/']
  .forEach((p) => eq(allow.includes(p), true, `allowlist 에 공개 파일 ${p}`));
const redirects = read('_redirects').split('\n');
const redirectRules = redirects.filter((l) => l.trim() && !l.trim().startsWith('#'));
eq(redirectRules.some((l) => /CLAUDE|README|build_i18n|docs\/|ops\/|tests\//.test(l)), false,
  '_redirects 에 내부 문서 규칙 없음 (allowlist 로 산출물에서 제외)');
eq(redirectRules.includes('/google958add09e59c6094.html /google958add09e59c6094.txt 200'), true, '_redirects GSC 200 프록시');
{
  // staging 결과: 내부 문서·스크립트가 없고 공개 파일이 있어야 한다.
  const os = require('os');
  const { execFileSync } = require('child_process');
  const tmpDist = fs.mkdtempSync(path.join(os.tmpdir(), 'passcal-dist-'));
  try {
    execFileSync(sysPython(), [path.join(ROOT, 'ops', 'stage_dist.py'), tmpDist], { stdio: 'pipe' });
    const walk = (d, base = '') => fs.readdirSync(d, { withFileTypes: true })
      .flatMap((e) => e.isDirectory() ? walk(path.join(d, e.name), base + e.name + '/') : [base + e.name]);
    const files = walk(tmpDist).sort();
    ['CLAUDE.md', 'README.md', 'build_i18n.py', 'docs/decisions.md', 'ops/deploy.sh', 'ops/stage_dist.py',
     'tests/verify.py', 'tests/logic-test.js'].forEach((p) => eq(files.includes(p), false, `staging 에 없음: ${p}`));
    eq(files.some((f) => /\.(md|py|sh)$/.test(f)), false, 'staging 에 문서·스크립트 없음');
    ['index.html', '404.html', 'privacy.html', 'sw.js', 'app.js', 'layout.js', 'styles.css', 'manifest.json',
     'robots.txt', 'sitemap.xml', '_headers', '_redirects', 'og-image.png', 'ko/index.html', 'en/index.html',
     'ja/index.html', 'pt/index.html', 'expiry/index.html', 'faq/index.html', 'i18n/ko.json', 'i18n/en.json',
     'i18n/ja.json', 'icons/favicon.svg', 'icons/icon-512.png', 'fonts/fonts.css', 'fonts/PretendardVariable.woff2',
     'google958add09e59c6094.html', 'google958add09e59c6094.txt', 'fonts/LICENSE-Inter.txt']
      .forEach((p) => eq(files.includes(p), true, `staging 에 있음: ${p}`));
    eq(files.includes('sw.js') && read('sw.js') === fs.readFileSync(path.join(tmpDist, 'sw.js'), 'utf8'), true,
      'staging sw.js = 원본');
  } finally {
    fs.rmSync(tmpDist, { recursive: true, force: true });
  }
}
const nf = read('404.html');
eq(nf.includes('name="robots" content="noindex"'), true, '404.html noindex');
['ko', 'en', 'ja'].forEach((l) => eq(nf.includes(`href="${PUBLIC}${l}/"`), true, `404.html → /${l}/`));
function sysPython() {
  for (const c of ['python3', 'python']) {
    try { require('child_process').execFileSync(c, ['--version'], { stdio: 'pipe' }); return c; } catch (e) { /* next */ }
  }
  throw new Error('python3 없음 — staging 검사를 실행할 수 없습니다');
}
const sw = read('sw.js');
['./ko/', './en/', './ja/'].forEach((p) => eq(sw.includes(`'${p}'`), true, `sw.js 사전 캐시 ${p}`));
eq(sw.includes("const CACHE_NAME = 'pass-calendar-v4-9-1'"), true, 'sw.js CACHE_NAME v4-9-1');
const keys = ['ko', 'en', 'ja'].map((l) => Object.keys(JSON.parse(read('i18n/' + l + '.json'))).filter((k) => !k.endsWith('One')).sort());
eq(keys[1], keys[0], 'en 키 = ko 키 (단수형 제외)');
eq(keys[2], keys[0], 'ja 키 = ko 키');

console.log(`[logic-test] ${pass} pass, ${fail} fail`);
process.exit(fail ? 1 : 0);
