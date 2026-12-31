/* Pass A vs B — 횟수권 A vs B 달력 비교기 · Wise 2-step UI
   Vanilla JS, no dependencies. Static, client-side only. */
(function () {
  'use strict';

  const LOCALE_TAG = { ko: 'ko-KR', en: 'en-US', ja: 'ja-JP' };
  const DEFAULT_CUR = { ko: 'KRW', en: 'USD', ja: 'JPY' };
  const CURRENCIES = ['KRW', 'USD', 'JPY'];
  const CURRENCY_SYMBOL = { KRW: '₩', USD: '$', JPY: '¥' };
  const LANGS = ['ko', 'en', 'ja'];
  const DAY_MS = 86400000;
  const MIN_YEAR = 2000;
  const MAX_YEAR = 2100;
  const INPUTS_KEY = 'passcalc.inputs';
  const DEFAULT_PERIOD_DAYS = 90; // 기본 예시 기간 (시작일 포함)
  const SW_RELOAD_KEY = 'pc.swReloaded';

  // Per-currency example prices (display currency only; no FX conversion is applied to user values)
  const PRESETS = {
    pt:      { count: [10, 6], price: { KRW: [300000, 240000], USD: [240, 180], JPY: [30000, 24000] } },
    pilates: { count: [20, 10], price: { KRW: [440000, 250000], USD: [360, 200], JPY: [44000, 25000] } },
    swim:    { count: [10, 5], price: { KRW: [150000, 85000], USD: [120, 70], JPY: [15000, 8500] } },
    tutor:   { count: [10, 4], price: { KRW: [400000, 200000], USD: [320, 160], JPY: [40000, 20000] } },
    craft:   { count: [4, 2], price: { KRW: [160000, 90000], USD: [120, 70], JPY: [16000, 9000] } },
  };

  const URL_KEYS = ['lang', 'cur', 's', 'e', 'wd', 'cap', 'x', 'an', 'ap', 'ac', 'ae', 'bn', 'bp', 'bc', 'be'];
  const STATE_KEYS = ['s', 'e', 'wd', 'cap', 'x', 'an', 'ap', 'ac', 'ae', 'bn', 'bp', 'bc', 'be'];
  const BASE = (typeof window.__PASS_BASE__ === 'string' && window.__PASS_BASE__) || '';
  const asset = (p) => BASE + p;

  // ------------------------------------------------------------------ helpers
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  function pad2(n) { return String(n).padStart(2, '0'); }

  // Calendar dates are handled as UTC midnight of the Y-M-D values (no DST drift).
  function parseISO(s) {
    if (typeof s !== 'string') return null;
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if (!m) return null;
    const y = +m[1], mo = +m[2], d = +m[3];
    if (y < MIN_YEAR || y > MAX_YEAR || mo < 1 || mo > 12 || d < 1 || d > 31) return null;
    const ms = Date.UTC(y, mo - 1, d);
    const dt = new Date(ms);
    if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) return null;
    return ms;
  }
  function isoOf(ms) {
    const d = new Date(ms);
    return d.getUTCFullYear() + '-' + pad2(d.getUTCMonth() + 1) + '-' + pad2(d.getUTCDate());
  }
  function addDaysISO(iso, n) {
    const ms = parseISO(iso);
    if (ms === null) return iso;
    return isoOf(ms + n * DAY_MS);
  }
  function weekdayMon(ms) { return (new Date(ms).getUTCDay() + 6) % 7; } // 0=Mon … 6=Sun
  function weekStart(ms) { return ms - weekdayMon(ms) * DAY_MS; }
  function localTodayISO() {
    const n = new Date();
    return n.getFullYear() + '-' + pad2(n.getMonth() + 1) + '-' + pad2(n.getDate());
  }
  function ymOfISO(iso) {
    const ms = parseISO(iso);
    const d = new Date(ms === null ? Date.now() : ms);
    if (ms === null) return { y: d.getFullYear(), m: d.getMonth() };
    return { y: d.getUTCFullYear(), m: d.getUTCMonth() };
  }

  function parseAmount(v) {
    if (typeof v !== 'string') v = v == null ? '' : String(v);
    v = v.trim();
    if (!/^\d{1,12}$/.test(v)) return null;
    const n = Number(v);
    return Number.isSafeInteger(n) && n >= 0 ? n : null;
  }

  // Dots 경계값 수정 (2026-12-31): 가격·횟수 입력에서 음수·소수·지수표기·문자 혼입·자릿수 초과를
  // 문자를 지워 숫자로 바꾸지 않는다. 허용 형식(0 이상 정수 · 천 단위 콤마)만 통과시키고
  // 그 외는 오류를 보여 주고 판정을 멈춘다.
  function validatePriceInput(raw) {
    const s = String(raw == null ? '' : raw).trim();
    if (s === '') return { ok: true, digits: '' };
    if (s.charAt(0) === '-') return { ok: false, code: 'Negative' };
    if (s.charAt(0) === '+') return { ok: false, code: 'Format' };
    if (!/^(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$/.test(s)) return { ok: false, code: 'Format' };
    if (s.indexOf('.') !== -1) return { ok: false, code: 'Decimal' };
    const digits = s.replace(/,/g, '').replace(/^0+(?=\d)/, '');
    if (digits.length > 12) return { ok: false, code: 'Long' };
    return { ok: true, digits: digits };
  }
  function validateCountInput(raw) {
    const s = String(raw == null ? '' : raw).trim();
    if (s === '') return { ok: true, digits: '' };
    if (s.charAt(0) === '-') return { ok: false, code: 'Negative' };
    if (!/^(?:\d{1,3}(?:,\d{3})+|\d+)$/.test(s)) return { ok: false, code: 'Int' };
    const digits = s.replace(/,/g, '').replace(/^0+(?=\d)/, '');
    if (digits.length > 5) return { ok: false, code: 'Long' };
    return { ok: true, digits: digits };
  }
  function fieldIssue(letter) {
    const p = state.passes[letter];
    const pr = validatePriceInput(p.price);
    if (!pr.ok) return { letter: letter, field: 'price', code: pr.code };
    const cr = validateCountInput(p.count);
    if (!cr.ok) return { letter: letter, field: 'count', code: cr.code };
    return null;
  }
  function issueMessage(issue) {
    return t(issue.field === 'price' ? ('pass.errPrice' + issue.code) : ('pass.errCount' + issue.code));
  }
  function displayPriceValue(v) {
    const chk = validatePriceInput(v);
    return chk.ok ? formatPriceDisplay(chk.digits) : String(v == null ? '' : v);
  }
  function parseCount(v) {
    if (typeof v !== 'string') v = v == null ? '' : String(v);
    v = v.trim();
    if (!/^\d{1,5}$/.test(v)) return null;
    const n = Number(v);
    return Number.isInteger(n) && n >= 0 && n <= 99999 ? n : null;
  }
  function cleanName(v) {
    return String(v == null ? '' : v).replace(/[\u0000-\u001f\u007f]/g, '').slice(0, 40);
  }
  function cleanDigits(v, maxLen) {
    const s = String(v == null ? '' : v).replace(/[^\d]/g, '').slice(0, maxLen);
    return s.replace(/^0+(?=\d)/, '');
  }
  function formatPriceDisplay(digits) {
    if (!digits) return '';
    return String(digits).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }
  function sizeCountInput(input) {
    const len = Math.max(1, String(input.value || '').length);
    input.style.width = len + 'ch';
  }
  function caretAfterDigits(formatted, nDigits) {
    if (nDigits <= 0) return 0;
    let seen = 0;
    for (let i = 0; i < formatted.length; i++) {
      if (/\d/.test(formatted[i])) {
        seen++;
        if (seen === nDigits) return i + 1;
      }
    }
    return formatted.length;
  }

  // ------------------------------------------------------------------ i18n
  const dictCache = {};
  let dict = {};

  function has(key) { return Object.prototype.hasOwnProperty.call(dict, key); }
  function t(key, vars) {
    let s = has(key) ? dict[key] : key;
    if (typeof s !== 'string') return s;
    if (vars) {
      for (const k of Object.keys(vars)) s = s.split('{' + k + '}').join(String(vars[k]));
    }
    return s;
  }
  function tCount(key, n, vars) {
    const k = (n === 1 && has(key + 'One')) ? key + 'One' : key;
    const merged = Object.assign({ n: n }, vars || {});
    return t(k, merged);
  }
  async function loadDict(lang) {
    if (dictCache[lang]) { dict = dictCache[lang]; return dict; }
    const res = await fetch(asset('i18n/' + lang + '.json'), { cache: 'no-cache' });
    if (!res.ok) throw new Error('i18n load failed: ' + lang);
    dictCache[lang] = await res.json();
    dict = dictCache[lang];
    return dict;
  }

  // ------------------------------------------------------------------ state
  let state = null;
  let viewYM = { y: 2026, m: 0 };
  const el = {};

  function detectLang() {
    const params = new URLSearchParams(location.search);
    const ql = params.get('lang');
    if (LANGS.includes(ql)) return ql;
    if (LANGS.includes(window.__PASS_FORCE_LANG__)) return window.__PASS_FORCE_LANG__;
    try {
      const saved = localStorage.getItem('passcalc.lang');
      if (LANGS.includes(saved)) return saved;
    } catch (e) { /* storage blocked */ }
    const nav = String(navigator.language || 'ko').toLowerCase();
    if (nav.indexOf('ko') === 0) return 'ko';
    if (nav.indexOf('ja') === 0) return 'ja';
    if (nav.indexOf('en') === 0) return 'en';
    return 'en';
  }

  function defaultPasses(lang, currency) {
    const p = PRESETS.pt;
    const pr = p.price[currency] || p.price.KRW;
    return {
      A: { name: String(dict['presets.pt.nameA'] || ''), price: String(pr[0]), count: String(p.count[0]), expiry: '' },
      B: { name: String(dict['presets.pt.nameB'] || ''), price: String(pr[1]), count: String(p.count[1]), expiry: '' },
    };
  }

  function restoreInputs(st) {
    let raw = null;
    try { raw = localStorage.getItem(INPUTS_KEY); } catch (e) { return false; }
    if (!raw) return false;
    try {
      const o = JSON.parse(raw);
      if (!o || typeof o !== 'object') return false;
      if (parseISO(o.start) !== null) st.start = o.start;
      if (parseISO(o.end) !== null) st.end = o.end;
      if (parseISO(st.end) === null || parseISO(st.end) < parseISO(st.start)) st.end = st.start;
      if (Array.isArray(o.weekdays) && o.weekdays.length === 7) st.weekdays = o.weekdays.map(Boolean);
      if (o.cap === null || (Number.isInteger(o.cap) && o.cap >= 1 && o.cap <= 7)) st.cap = o.cap;
      const ex = new Set();
      if (Array.isArray(o.excluded)) {
        o.excluded.forEach(function (x) {
          if (parseISO(x) !== null && x >= st.start && x <= st.end) ex.add(x);
        });
      }
      st.excluded = ex;
      if (o.passes && o.passes.A && o.passes.B) {
        ['A', 'B'].forEach(function (L) {
          const p = o.passes[L] || {};
          st.passes[L].name = cleanName(p.name || '');
          st.passes[L].price = cleanDigits(p.price, 12);
          st.passes[L].count = cleanDigits(p.count, 5);
          st.passes[L].expiry = (parseISO(p.expiry) !== null) ? p.expiry : '';
        });
      }
      return true;
    } catch (e) {
      return false;
    }
  }

  function persistInputs() {
    try {
      localStorage.setItem(INPUTS_KEY, JSON.stringify({
        start: state.start,
        end: state.end,
        weekdays: state.weekdays,
        cap: state.cap,
        excluded: Array.from(state.excluded).sort(),
        passes: { A: Object.assign({}, state.passes.A), B: Object.assign({}, state.passes.B) },
      }));
    } catch (e) { /* storage blocked */ }
  }

  function buildInitialState() {
    const params = new URLSearchParams(location.search);
    const lang = detectLang();

    let currency;
    let currencyAuto = true;
    const qc = params.get('cur');
    if (CURRENCIES.includes(qc)) {
      currency = qc;
      currencyAuto = (qc === DEFAULT_CUR[lang]);
    } else {
      let saved = null;
      try { saved = localStorage.getItem('passcalc.currency'); } catch (e) { /* ignore */ }
      if (CURRENCIES.includes(saved)) { currency = saved; currencyAuto = false; }
      else { currency = DEFAULT_CUR[lang]; currencyAuto = true; }
    }

    const today = localTodayISO();
    const st = {
      lang: lang,
      currency: currency,
      currencyAuto: currencyAuto,
      start: today,
      end: addDaysISO(today, DEFAULT_PERIOD_DAYS - 1),
      weekdays: [true, true, true, true, true, true, true], // Mon..Sun
      cap: null,
      excluded: new Set(),
      passes: defaultPasses(lang, currency),
      presetKey: null,
      step: 'input',
      dirty: false,
    };

    const hasStateParams = STATE_KEYS.some(function (k) { return params.has(k); });
    if (hasStateParams) {
      if (params.has('s') && parseISO(params.get('s')) !== null) st.start = params.get('s');
      if (params.has('e') && parseISO(params.get('e')) !== null) st.end = params.get('e');
      if (parseISO(st.end) < parseISO(st.start)) st.end = st.start;

      if (params.has('wd')) {
        const wd = String(params.get('wd') || '').replace(/[^1-7]/g, '');
        st.weekdays = [0, 1, 2, 3, 4, 5, 6].map(function (i) { return wd.indexOf(String(i + 1)) !== -1; });
      }
      if (params.has('cap')) {
        const c = parseInt(String(params.get('cap') || ''), 10);
        st.cap = (Number.isInteger(c) && c >= 1 && c <= 7) ? c : null;
      }
      if (params.has('x')) {
        String(params.get('x') || '').split(',').forEach(function (raw) {
          const x = raw.trim();
          if (parseISO(x) !== null && x >= st.start && x <= st.end) st.excluded.add(x);
        });
      }
      if (params.has('an')) st.passes.A.name = cleanName(params.get('an'));
      if (params.has('ap')) st.passes.A.price = cleanDigits(params.get('ap'), 12);
      if (params.has('ac')) st.passes.A.count = cleanDigits(params.get('ac'), 5);
      if (params.has('ae') && parseISO(params.get('ae')) !== null) st.passes.A.expiry = params.get('ae');
      if (params.has('bn')) st.passes.B.name = cleanName(params.get('bn'));
      if (params.has('bp')) st.passes.B.price = cleanDigits(params.get('bp'), 12);
      if (params.has('bc')) st.passes.B.count = cleanDigits(params.get('bc'), 5);
      if (params.has('be') && parseISO(params.get('be')) !== null) st.passes.B.expiry = params.get('be');
    } else {
      restoreInputs(st);
    }
    return st;
  }

  function matchPreset() {
    const keys = Object.keys(PRESETS);
    for (let i = 0; i < keys.length; i++) {
      const key = keys[i];
      const p = PRESETS[key];
      const pr = p.price[state.currency] || p.price.KRW;
      const A = state.passes.A, B = state.passes.B;
      if (A.name === t('presets.' + key + '.nameA') && B.name === t('presets.' + key + '.nameB') &&
          parseAmount(A.price) === pr[0] && parseAmount(B.price) === pr[1] &&
          parseCount(A.count) === p.count[0] && parseCount(B.count) === p.count[1]) {
        return key;
      }
    }
    return null;
  }

  function pruneExcluded() {
    state.excluded.forEach(function (iso) {
      if (iso < state.start || iso > state.end) state.excluded.delete(iso);
    });
  }

  // ------------------------------------------------------------------ core calculations
  function computeAvailable(startISO, endISO) {
    const s = parseISO(startISO);
    const e = parseISO(endISO);
    if (s === null || e === null || e < s) return 0;
    let total = 0;
    const weekly = state.cap ? new Map() : null;
    for (let ms = s; ms <= e; ms += DAY_MS) {
      if (!state.weekdays[weekdayMon(ms)]) continue;
      if (state.excluded.has(isoOf(ms))) continue;
      if (weekly) {
        const wk = weekStart(ms);
        weekly.set(wk, (weekly.get(wk) || 0) + 1);
      } else {
        total++;
      }
    }
    if (weekly) {
      weekly.forEach(function (c) { total += Math.min(c, state.cap); });
    }
    return total;
  }

  // Available visit dates in order (weekly cap keeps the earliest days of each week).
  function listAvailableDates(startISO, endISO) {
    const s = parseISO(startISO);
    const e = parseISO(endISO);
    if (s === null || e === null || e < s) return [];
    const out = [];
    const weekly = state.cap ? new Map() : null;
    for (let ms = s; ms <= e; ms += DAY_MS) {
      if (!state.weekdays[weekdayMon(ms)]) continue;
      const iso = isoOf(ms);
      if (state.excluded.has(iso)) continue;
      if (weekly) {
        const wk = weekStart(ms);
        const c = weekly.get(wk) || 0;
        if (c >= state.cap) continue;
        weekly.set(wk, c + 1);
      }
      out.push(iso);
    }
    return out;
  }

  function computePass(p) {
    const price = parseAmount(p.price);
    const count = parseCount(p.count);
    const countOk = count !== null && count >= 1;
    const effEnd = (p.expiry && parseISO(p.expiry) !== null) ? p.expiry : state.end;
    const availDays = computeAvailable(state.start, effEnd);
    const usable = countOk ? Math.min(count, availDays) : 0;
    const wasted = countOk ? Math.max(0, count - availDays) : null;
    const listPer = (countOk && price !== null) ? price / count : null;
    const realPer = (countOk && usable > 0 && price !== null) ? price / usable : null;
    const calcOk = realPer !== null && Number.isFinite(realPer);
    return {
      price: price, count: count, countOk: countOk, availDays: availDays,
      usable: usable, wasted: wasted, listPer: listPer, realPer: realPer, calcOk: calcOk,
    };
  }

  function fmtCurrency(v) {
    if (v === null || v === undefined || !Number.isFinite(v)) return t('pass.none');
    const maxFrac = state.currency === 'USD' ? 2 : 0;
    try {
      const formatted = new Intl.NumberFormat(LOCALE_TAG[state.lang] || 'en-US', {
        style: 'currency',
        currency: state.currency,
        currencyDisplay: 'narrowSymbol',
        minimumFractionDigits: 0,
        maximumFractionDigits: maxFrac,
      }).format(v);
      // ja-JP renders JPY with full-width ￥; keep a single half-width ¥ symbol across locales.
      return formatted.replace(/\uFFE5/g, '¥');
    } catch (e) {
      return (CURRENCY_SYMBOL[state.currency] || '') + String(Math.round(v * 100) / 100);
    }
  }

  function fmtDay(iso) {
    const ms = parseISO(iso);
    if (ms === null) return iso || '';
    try {
      return new Intl.DateTimeFormat(LOCALE_TAG[state.lang] || 'en-US', { month: 'long', day: 'numeric', timeZone: 'UTC' }).format(new Date(ms));
    } catch (e) {
      const d = new Date(ms);
      return (d.getUTCMonth() + 1) + '/' + d.getUTCDate();
    }
  }

  function countActiveExcluded() {
    let c = 0;
    state.excluded.forEach(function (iso) {
      const ms = parseISO(iso);
      if (ms === null) return;
      if (iso < state.start || iso > state.end) return;
      if (!state.weekdays[weekdayMon(ms)]) return;
      c++;
    });
    return c;
  }

  // 표시 통화의 최소 단위(원·엔 1, 달러 0.01). 이보다 작은 회당가 차이는 동률로 본다.
  function tieUnit() { return state.currency === 'USD' ? 0.01 : 1; }

  function winnerOf(a, b) {
    if (a.calcOk && b.calcOk) {
      if (Math.abs(a.realPer - b.realPer) < tieUnit() * (1 - 1e-9)) return 'tie';
      return a.realPer < b.realPer ? 'A' : 'B';
    }
    if (a.calcOk) return 'A';
    if (b.calcOk) return 'B';
    return null;
  }

  // ------------------------------------------------------------------ DOM cache
  function cacheEls() {
    el.app = $('#app');
    el.stepTag = $('#stepTag');
    el.step1 = $('#step1');
    el.step2 = $('#step2');
    el.langMenuBtn = $('#langMenuBtn');
    el.langMenu = $('#langMenu');
    el.langCurrent = $('#langCurrent');

    el.start = $('#startDate');
    el.end = $('#endDate');
    el.startText = $('#startDateText');
    el.endText = $('#endDateText');
    el.dateFields = $$('[data-date-field]');
    el.optFold = $('#optFold');
    el.optPanel = $('#optPanel');
    el.cap = $('#weeklyCap');
    el.capUnit = $('#capUnit');
    el.availBox = $('#availBox');
    el.availCount = $('#availCount');
    el.exclCount = $('#exclCount');
    el.weekdayBtns = $$('.weekday-btn');
    el.calPrev = $('#calPrev');
    el.calNext = $('#calNext');
    el.calMonth = $('#calMonthLabel');
    el.calWeekdays = $('#calWeekdays');
    el.calGrid = $('#calGrid');
    el.calPanel = $('#calendarPanel');

    el.nameA = $('#nameA'); el.priceA = $('#priceA'); el.countA = $('#countA'); el.expiryA = $('#expiryA');
    el.nameB = $('#nameB'); el.priceB = $('#priceB'); el.countB = $('#countB'); el.expiryB = $('#expiryB');
    [['A', el.priceA], ['B', el.priceB]].forEach(function (spec) {
      const box = spec[1].closest('.pass-fields');
      if (!box) return;
      const p = document.createElement('p');
      p.className = 'pass-err';
      p.id = 'passErr' + spec[0];
      p.setAttribute('role', 'alert');
      p.hidden = true;
      box.insertAdjacentElement('afterend', p);
    });
    el.expiryAText = $('#expiryAText'); el.expiryBText = $('#expiryBText');

    el.confirmBtn = $('#confirmBtn');
    el.clearInputsBtn = $('#clearInputsBtn');
    el.clearToast = $('#clearToast');
    el.clearUndoBtn = $('#clearUndoBtn');
    el.backBtn = $('#backBtn');

    el.cardA = $('#cardA'); el.cardB = $('#cardB');
    el.usableA = $('#usableA'); el.wastedA = $('#wastedA'); el.realPerA = $('#realPerA'); el.perUnitA = $('#perUnitA');
    el.usableB = $('#usableB'); el.wastedB = $('#wastedB'); el.realPerB = $('#realPerB'); el.perUnitB = $('#perUnitB');
    el.resultWinner = $('#resultWinner');
    el.resultBig = $('#resultBig');
    el.diffBanner = $('#diffBanner');
    el.diffText = $('#diffText');
    el.detailsPanel = $('#detailsPanel');

    el.detailNameA = $('#detailNameA'); el.detailNameB = $('#detailNameB');
    el.listPerA = $('#listPerA'); el.listPerB = $('#listPerB');
    el.datesA = $('#datesA'); el.datesB = $('#datesB');
    el.depletionA = $('#depletionA'); el.depletionB = $('#depletionB');
    el.breakevenSec = $('#breakevenSec');
    el.breakevenText = $('#breakevenText');

    el.copyBtn = $('#copyLinkBtn');
    el.copyLabel = $('#copyLabel');
    el.presetBtns = $$('.preset-btn');
    el.langBtns = $$('.lang-btn');
    el.curBtns = $$('.cur-btn');
    el.curPrefixes = $$('[data-cur-symbol]');
  }

  function syncInputs() {
    el.start.value = state.start;
    el.end.value = state.end;
    el.cap.value = state.cap === null ? '' : String(state.cap);

    el.nameA.value = state.passes.A.name;
    el.priceA.value = displayPriceValue(state.passes.A.price);
    el.countA.value = state.passes.A.count;
    sizeCountInput(el.countA);
    el.expiryA.value = state.passes.A.expiry;

    el.nameB.value = state.passes.B.name;
    el.priceB.value = displayPriceValue(state.passes.B.price);
    el.countB.value = state.passes.B.count;
    sizeCountInput(el.countB);
    el.expiryB.value = state.passes.B.expiry;
    renderDateTexts();
  }

  // 한국어·일본어 화면에서는 날짜를 yyyy-mm-dd 로 통일해 보여 준다(영어는 네이티브 로케일 표시 유지).
  function renderDateTexts() {
    const iso = state.lang !== 'en';
    el.dateFields.forEach(function (f) { f.classList.toggle('iso', iso); });
    if (el.startText) el.startText.textContent = state.start || '';
    if (el.endText) el.endText.textContent = state.end || '';
    [['A', el.expiryAText], ['B', el.expiryBText]].forEach(function (spec) {
      const span = spec[1];
      if (!span) return;
      const v = state.passes[spec[0]].expiry;
      span.textContent = v || 'YYYY-MM-DD';
      span.classList.toggle('is-empty', !v);
    });
  }

  // ------------------------------------------------------------------ i18n application
  function setMeta(attrName, attrVal, content) {
    const m = document.head.querySelector('meta[' + attrName + '="' + attrVal + '"]');
    if (m) m.setAttribute('content', content);
  }

  function fillDialog(id, titleKey, bodyKey) {
    const dlg = document.getElementById(id);
    if (!dlg) return;
    const titleEl = dlg.querySelector('.dialog-title');
    if (titleEl) titleEl.textContent = t(titleKey);
    const bodyEl = dlg.querySelector('.dialog-body');
    if (!bodyEl) return;
    bodyEl.replaceChildren();
    const arr = Array.isArray(dict[bodyKey]) ? dict[bodyKey] : [];
    arr.forEach(function (txt) {
      const p = document.createElement('p');
      p.textContent = txt;
      bodyEl.appendChild(p);
    });
    if (id === 'dlgContact') {
      const p = document.createElement('p');
      const a = document.createElement('a');
      a.href = 'https://github.com/supanu-a/pass-calendar/issues';
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.textContent = t('contact.link');
      p.appendChild(a);
      bodyEl.appendChild(p);
    }
  }

  function applyI18n() {
    document.documentElement.lang = state.lang;
    document.title = t('meta.title');
    setMeta('name', 'description', t('meta.description'));
    setMeta('property', 'og:title', t('meta.title'));
    setMeta('property', 'og:description', t('meta.description'));
    setMeta('property', 'og:locale', { ko: 'ko_KR', en: 'en_US', ja: 'ja_JP' }[state.lang] || 'ko_KR');
    setMeta('name', 'twitter:title', t('meta.title'));
    setMeta('name', 'twitter:description', t('meta.description'));

    $$('[data-i18n]').forEach(function (node) {
      const key = node.getAttribute('data-i18n');
      if (typeof dict[key] === 'string') node.textContent = dict[key];
    });
    $$('[data-i18n-placeholder]').forEach(function (node) {
      const val = dict[node.getAttribute('data-i18n-placeholder')];
      if (typeof val === 'string') node.setAttribute('placeholder', val);
    });
    $$('[data-i18n-aria-label]').forEach(function (node) {
      const val = dict[node.getAttribute('data-i18n-aria-label')];
      if (typeof val === 'string') node.setAttribute('aria-label', val);
    });

    const ws = dict['schedule.weekdayShort'] || [];
    const wf = dict['schedule.weekdayFull'] || [];
    el.weekdayBtns.forEach(function (btn, i) {
      if (typeof ws[i] === 'string') btn.textContent = ws[i];
      if (typeof wf[i] === 'string') btn.setAttribute('aria-label', wf[i]);
    });

    if (el.langCurrent) el.langCurrent.textContent = String(state.lang).toUpperCase();

    fillDialog('dlgPrivacy', 'privacy.title', 'privacy.body');
    fillDialog('dlgTerms', 'terms.title', 'terms.body');
    fillDialog('dlgContact', 'contact.title', 'contact.body');
  }

  // ------------------------------------------------------------------ renderers
  function renderControls() {
    el.langBtns.forEach(function (b) {
      const on = b.dataset.lang === state.lang;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    el.curBtns.forEach(function (b) {
      const on = b.dataset.cur === state.currency;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    el.curPrefixes.forEach(function (n) { n.textContent = CURRENCY_SYMBOL[state.currency] || ''; });
    el.presetBtns.forEach(function (b) {
      const on = b.dataset.preset === state.presetKey;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function renderSchedule(commonDays) {
    el.weekdayBtns.forEach(function (btn, i) {
      btn.setAttribute('aria-pressed', state.weekdays[i] ? 'true' : 'false');
    });
    el.availCount.textContent = tCount('schedule.availValue', commonDays);
    el.availBox.classList.toggle('is-zero', commonDays === 0);
    const ex = countActiveExcluded();
    if (ex > 0) {
      el.exclCount.hidden = false;
      el.exclCount.textContent = tCount('schedule.exclValue', ex);
    } else {
      el.exclCount.hidden = true;
      el.exclCount.textContent = '';
    }
  }

  function renderCalendar() {
    const y = viewYM.y, m = viewYM.m;
    const first = Date.UTC(y, m, 1);
    let label;
    try {
      label = new Intl.DateTimeFormat(LOCALE_TAG[state.lang] || 'en-US', { year: 'numeric', month: 'long', timeZone: 'UTC' }).format(new Date(first));
    } catch (e) {
      label = y + '.' + (m + 1);
    }
    el.calMonth.textContent = label;

    const wds = dict['calendar.weekdays'] || [];
    $$('.cal-wd', el.calWeekdays).forEach(function (sp, i) {
      if (typeof wds[i] === 'string') sp.textContent = wds[i];
    });

    const frag = document.createDocumentFragment();
    const firstDow = (new Date(first).getUTCDay() + 6) % 7; // 0=Mon
    const daysInMonth = new Date(Date.UTC(y, m + 1, 0)).getUTCDate();
    const totalCells = Math.ceil((firstDow + daysInMonth) / 7) * 7;
    const startMs = parseISO(state.start);
    const endMs = parseISO(state.end);
    const todayISO = localTodayISO();

    for (let i = 0; i < totalCells; i++) {
      const dayNum = i - firstDow + 1;
      const cell = document.createElement('button');
      cell.type = 'button';
      if (dayNum < 1 || dayNum > daysInMonth) {
        cell.className = 'cal-day blank';
        cell.disabled = true;
        cell.tabIndex = -1;
        cell.setAttribute('aria-hidden', 'true');
        frag.appendChild(cell);
        continue;
      }
      const ms = Date.UTC(y, m, dayNum);
      const iso = isoOf(ms);
      const inRange = startMs !== null && endMs !== null && ms >= startMs && ms <= endMs;
      const wdOk = state.weekdays[weekdayMon(ms)];
      const isEx = state.excluded.has(iso);
      let cls = 'out';
      if (inRange) cls = !wdOk ? 'off' : (isEx ? 'ex' : 'ok');

      cell.className = 'cal-day ' + cls + (iso === todayISO ? ' today' : '');
      cell.dataset.date = iso;
      if (cls === 'ok' || cls === 'ex') {
        cell.setAttribute('aria-pressed', cls === 'ex' ? 'true' : 'false');
        cell.setAttribute('aria-label', t(cls === 'ex' ? 'calendar.ariaEx' : 'calendar.ariaOk', { date: iso }));
      } else {
        cell.disabled = true;
        cell.tabIndex = -1;
        cell.setAttribute('aria-hidden', 'true');
      }
      cell.textContent = String(dayNum);
      frag.appendChild(cell);
    }
    el.calGrid.replaceChildren(frag);
  }

  function paintRow(letter, res, winner) {
    const isA = letter === 'A';
    const usableEl = isA ? el.usableA : el.usableB;
    const wastedEl = isA ? el.wastedA : el.wastedB;
    const realEl = isA ? el.realPerA : el.realPerB;
    const perUnitEl = isA ? el.perUnitA : el.perUnitB;
    const card = isA ? el.cardA : el.cardB;

    if (res.countOk) {
      usableEl.textContent = tCount('pass.usableValue', res.usable);
      usableEl.classList.toggle('is-muted', res.usable === 0);
    } else {
      usableEl.textContent = t('pass.none');
      usableEl.classList.add('is-muted');
    }
    if (res.wasted !== null) {
      wastedEl.textContent = tCount('pass.wastedValue', res.wasted);
      wastedEl.classList.toggle('has-waste', res.wasted > 0);
      wastedEl.classList.remove('is-muted');
    } else {
      wastedEl.textContent = t('pass.none');
      wastedEl.classList.remove('has-waste');
      wastedEl.classList.add('is-muted');
    }
    if (res.calcOk) {
      realEl.textContent = fmtCurrency(res.realPer);
      realEl.classList.remove('is-na', 'is-muted');
      perUnitEl.hidden = false;
    } else {
      realEl.textContent = t('pass.cannotCalc');
      realEl.classList.add('is-na');
      perUnitEl.hidden = true;
    }

    const isTie = winner === 'tie';
    const isWinner = winner === letter;
    card.classList.toggle('is-winner', isWinner && !isTie);
  }

  function paintDetail(letter, res) {
    const isA = letter === 'A';
    const nameEl = isA ? el.detailNameA : el.detailNameB;
    const listEl = isA ? el.listPerA : el.listPerB;
    const datesEl = isA ? el.datesA : el.datesB;
    const depEl = isA ? el.depletionA : el.depletionB;
    const pass = state.passes[letter];

    nameEl.textContent = pass.name || t(isA ? 'pass.cardAriaA' : 'pass.cardAriaB');

    if (res.listPer !== null && Number.isFinite(res.listPer)) {
      listEl.textContent = fmtCurrency(res.listPer);
      listEl.classList.remove('is-muted');
    } else {
      listEl.textContent = t('pass.none');
      listEl.classList.add('is-muted');
    }

    const effEnd = (pass.expiry && parseISO(pass.expiry) !== null) ? pass.expiry : state.end;
    const dates = listAvailableDates(state.start, effEnd);
    const count = parseCount(pass.count);
    const countOk = count !== null && count >= 1;

    if (!countOk) {
      datesEl.textContent = t('pass.none');
      depEl.textContent = t('pass.none');
      return;
    }
    const used = dates.slice(0, Math.min(count, dates.length));
    datesEl.textContent = used.length ? used.map(fmtDay).join(', ') : t('pass.none');
    depEl.textContent = dates.length >= count ? fmtDay(dates[count - 1]) : t('details.notExhausted');
  }

  function renderBreakeven(a, b, winner) {
    if (winner !== 'A' && winner !== 'B') {
      el.breakevenSec.hidden = true;
      el.breakevenText.textContent = '';
      return;
    }
    const wRes = winner === 'A' ? a : b;
    const lRes = winner === 'A' ? b : a;
    if (!wRes.calcOk || !lRes.calcOk || lRes.price === null || lRes.price <= 0) {
      el.breakevenSec.hidden = true;
      el.breakevenText.textContent = '';
      return;
    }
    // 이긴 쪽이 무료(회당 0)면 본전 횟수를 셀 수 없다.
    if (!(wRes.realPer > 0)) {
      el.breakevenSec.hidden = false;
      el.breakevenText.textContent = t('details.breakevenFree');
      return;
    }
    const n = Math.max(1, Math.ceil(lRes.price / wRes.realPer - 1e-9));
    // 실패 이유: 산 횟수보다 본전 횟수가 많으면 횟수권 한도, 아니면 일정(사용 가능일) 때문이다.
    const show = function (key, shortBy) {
      el.breakevenSec.hidden = false;
      el.breakevenText.textContent = t(key) + ' · ' + t('details.breakevenExtra', { n: shortBy });
    };
    if (n > lRes.count) { show('details.breakevenLimit', n - lRes.count); return; }
    if (n > lRes.usable) { show('details.breakevenSchedule', n - lRes.usable); return; }
    el.breakevenSec.hidden = true;
    el.breakevenText.textContent = '';
  }

  function renderResult() {
    const a = computePass(state.passes.A);
    const b = computePass(state.passes.B);
    const winner = winnerOf(a, b);

    paintRow('A', a, winner);
    paintRow('B', b, winner);
    paintDetail('A', a);
    paintDetail('B', b);
    renderBreakeven(a, b, winner);

    // 입력 오류 표시 (가격·횟수) — 오류가 있으면 이전 결과를 숨기고 이유를 보여 주며 판정을 멈춘다.
    ['A', 'B'].forEach(function (L) {
      const issue = fieldIssue(L);
      const errEl = document.getElementById('passErr' + L);
      const priceEl = L === 'A' ? el.priceA : el.priceB;
      const countEl = L === 'A' ? el.countA : el.countB;
      priceEl.removeAttribute('aria-invalid');
      countEl.removeAttribute('aria-invalid');
      if (errEl) { errEl.hidden = !issue; errEl.textContent = issue ? issueMessage(issue) : ''; }
      if (issue) (issue.field === 'price' ? priceEl : countEl).setAttribute('aria-invalid', 'true');
    });
    const firstIssue = fieldIssue('A') || fieldIssue('B');
    if (firstIssue) {
      el.resultWinner.textContent = t('pass.errResultTitle');
      el.resultBig.textContent = t('pass.cannotCalc');
      el.resultBig.classList.remove('is-long');
      el.resultBig.classList.add('is-na');
      el.diffBanner.hidden = false;
      el.diffBanner.classList.remove('is-tie');
      el.diffBanner.classList.add('is-na');
      el.diffText.textContent = issueMessage(firstIssue);
      return;
    }

    el.resultBig.classList.remove('is-long', 'is-na');
    el.diffBanner.classList.remove('is-tie', 'is-na');
    el.diffBanner.hidden = false;

    if (winner === 'A' || winner === 'B') {
      const wRes = winner === 'A' ? a : b;
      const otherRes = winner === 'A' ? b : a;
      const otherL = winner === 'A' ? 'B' : 'A';
      el.resultWinner.textContent = t('result.perVisit', { letter: winner });
      el.resultBig.textContent = fmtCurrency(wRes.realPer);
      if (el.resultBig.textContent.length > 8) el.resultBig.classList.add('is-long');
      if (otherRes.calcOk) {
        const diff = Math.abs(otherRes.realPer - wRes.realPer);
        const decimals = state.currency === 'USD' ? 2 : 0;
        const factor = Math.pow(10, decimals);
        const rounded = Math.round(diff * factor) / factor;
        el.diffText.textContent = rounded > 0
          ? t('result.diffCheaper', { other: otherL, amount: fmtCurrency(diff) })
          : t('pass.winnerSimple');
      } else {
        el.diffText.textContent = t('pass.winnerSimple');
      }
    } else if (winner === 'tie') {
      el.resultWinner.textContent = t('result.tieLine');
      el.resultBig.textContent = fmtCurrency(a.realPer);
      if (el.resultBig.textContent.length > 8) el.resultBig.classList.add('is-long');
      el.diffBanner.classList.add('is-tie');
      el.diffText.textContent = t('pass.tie');
    } else {
      el.resultWinner.textContent = t('result.naLine');
      el.resultBig.textContent = t('pass.none');
      el.resultBig.classList.add('is-na');
      el.diffBanner.hidden = true;
      el.diffText.textContent = '';
    }
  }

  function buildShareURL() {
    const p = new URLSearchParams();
    p.set('lang', state.lang);
    p.set('cur', state.currency);
    p.set('s', state.start);
    p.set('e', state.end);
    p.set('wd', [1, 2, 3, 4, 5, 6, 7].filter(function (n, i) { return state.weekdays[i]; }).join(''));
    p.set('cap', state.cap === null ? '' : String(state.cap));
    p.set('x', Array.from(state.excluded).sort().join(','));
    p.set('an', state.passes.A.name);
    p.set('ap', state.passes.A.price);
    p.set('ac', state.passes.A.count);
    p.set('ae', state.passes.A.expiry);
    p.set('bn', state.passes.B.name);
    p.set('bp', state.passes.B.price);
    p.set('bc', state.passes.B.count);
    p.set('be', state.passes.B.expiry);
    return location.origin + location.pathname + '?' + p.toString();
  }

  function updateURL() {
    try { history.replaceState(history.state, '', buildShareURL()); } catch (e) { /* ignore */ }
  }

  function renderAll() {
    const commonDays = computeAvailable(state.start, state.end);
    renderControls();
    renderSchedule(commonDays);
    renderCalendar();
    renderDateTexts();
    renderResult();
    updateURL();
    if (state.dirty) persistInputs();
  }

  // '입력값 지우기': 저장된 마지막 입력값(passcalc.inputs)을 지우고 입력 칸을 비운다.
  // 언어·통화 설정은 그대로 둔다. 기간은 비울 수 없어 기본 기간(오늘부터)으로 되돌린다.
  function clearInputs() {
    try { localStorage.removeItem(INPUTS_KEY); } catch (e) { /* storage blocked */ }
    const today = localTodayISO();
    state.start = today;
    state.end = addDaysISO(today, DEFAULT_PERIOD_DAYS - 1);
    state.weekdays = [true, true, true, true, true, true, true];
    state.cap = null;
    state.excluded = new Set();
    ['A', 'B'].forEach(function (L) { state.passes[L] = { name: '', price: '', count: '', expiry: '' }; });
    state.presetKey = null;
    state.dirty = false;
    syncInputs();
    renderAll();
  }

  // '입력값 지우기' 되돌리기 — 오탭 대비: 방금 지운 입력값을 잠시 보관했다가 토스트의 '되돌리기'로 복원한다.
  // 보관한 값은 화면 메모리에만 있고(새 저장 키 없음), 토스트가 사라지거나 입력을 바꾸면 바로 버린다.
  const CLEAR_UNDO_MS = 7000;
  let clearUndo = null;

  function hideClearToast() {
    if (clearUndo && clearUndo.timer) clearTimeout(clearUndo.timer);
    clearUndo = null;
    if (el.clearToast) el.clearToast.hidden = true;
  }

  function snapshotBeforeClear() {
    let savedRaw = null;
    try { savedRaw = localStorage.getItem(INPUTS_KEY); } catch (e) { /* storage blocked */ }
    return {
      savedRaw: savedRaw,
      start: state.start,
      end: state.end,
      weekdays: state.weekdays.slice(),
      cap: state.cap,
      excluded: Array.from(state.excluded),
      passes: { A: Object.assign({}, state.passes.A), B: Object.assign({}, state.passes.B) },
      presetKey: state.presetKey,
      dirty: state.dirty,
    };
  }

  function restoreBeforeClear(snap) {
    try {
      if (snap.savedRaw === null) localStorage.removeItem(INPUTS_KEY);
      else localStorage.setItem(INPUTS_KEY, snap.savedRaw);
    } catch (e) { /* storage blocked */ }
    state.start = snap.start;
    state.end = snap.end;
    state.weekdays = snap.weekdays.slice();
    state.cap = snap.cap;
    state.excluded = new Set(snap.excluded);
    state.passes = { A: Object.assign({}, snap.passes.A), B: Object.assign({}, snap.passes.B) };
    state.presetKey = snap.presetKey;
    state.dirty = snap.dirty;
    viewYM = ymOfISO(state.start);
    syncInputs();
    renderAll();
  }

  // ------------------------------------------------------------------ steps & menu
  function setStep(step, opts) {
    const o = opts || {};
    const next = step === 'result' ? 'result' : 'input';
    const was = state.step;
    state.step = next;
    const isResult = state.step === 'result';
    el.step1.hidden = isResult;
    el.step2.hidden = !isResult;
    el.stepTag.textContent = isResult ? '2 / 2' : '1 / 2';
    if (el.app) el.app.dataset.step = state.step;
    closeMenu();
    try { window.scrollTo(0, 0); } catch (e) { /* ignore */ }
    if (!o.fromHistory && next === 'result' && was !== 'result') {
      // 모바일 뒤로가기(2 / 2 → 1 / 2 수정 동선)를 위해 결과 화면을 히스토리에 올린다.
      try { history.pushState({ passStep: 'result' }, '', buildShareURL()); } catch (e) { /* ignore */ }
    }
  }

  function openMenu() {
    el.langMenu.hidden = false;
    el.langMenuBtn.setAttribute('aria-expanded', 'true');
  }
  function closeMenu() {
    if (!el.langMenu || el.langMenu.hidden) return;
    el.langMenu.hidden = true;
    el.langMenuBtn.setAttribute('aria-expanded', 'false');
  }

  // ------------------------------------------------------------------ presets & settings
  function refillPresetFields() {
    const key = state.presetKey;
    if (!key || !PRESETS[key]) return;
    const p = PRESETS[key];
    const pr = p.price[state.currency] || p.price.KRW;
    state.passes.A.name = t('presets.' + key + '.nameA');
    state.passes.A.price = String(pr[0]);
    state.passes.A.count = String(p.count[0]);
    state.passes.B.name = t('presets.' + key + '.nameB');
    state.passes.B.price = String(pr[1]);
    state.passes.B.count = String(p.count[1]);
    el.nameA.value = state.passes.A.name;
    el.priceA.value = displayPriceValue(state.passes.A.price);
    el.countA.value = state.passes.A.count;
    sizeCountInput(el.countA);
    el.nameB.value = state.passes.B.name;
    el.priceB.value = displayPriceValue(state.passes.B.price);
    el.countB.value = state.passes.B.count;
    sizeCountInput(el.countB);
  }

  function applyPreset(key) {
    if (!PRESETS[key]) return;
    state.presetKey = key;
    state.dirty = true;
    refillPresetFields();
    renderAll();
  }

  async function switchLang(lang) {
    if (!LANGS.includes(lang) || lang === state.lang) return;
    try { await loadDict(lang); } catch (e) { return; }
    state.lang = lang;
    try { localStorage.setItem('passcalc.lang', lang); } catch (e) { /* ignore */ }
    if (state.currencyAuto) state.currency = DEFAULT_CUR[lang];
    if (state.presetKey) refillPresetFields();
    applyI18n();
    renderAll();
  }

  function switchCurrency(cur) {
    if (!CURRENCIES.includes(cur) || cur === state.currency) return;
    state.currency = cur;
    state.currencyAuto = (cur === DEFAULT_CUR[state.lang]);
    try {
      if (state.currencyAuto) localStorage.removeItem('passcalc.currency');
      else localStorage.setItem('passcalc.currency', cur);
    } catch (e) { /* ignore */ }
    if (state.presetKey) refillPresetFields();
    renderAll();
  }

  let copyTimer = null;
  async function copyShareLink() {
    updateURL();
    const url = buildShareURL();
    let ok = false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(url);
        ok = true;
      }
    } catch (e) { ok = false; }
    if (!ok) {
      try {
        const ta = document.createElement('textarea');
        ta.value = url;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.left = '-9999px';
        document.body.appendChild(ta);
        ta.select();
        ok = document.execCommand('copy');
        ta.remove();
      } catch (e) { ok = false; }
    }
    if (ok) {
      if (copyTimer) clearTimeout(copyTimer);
      el.copyBtn.classList.add('is-copied');
      el.copyLabel.textContent = t('actions.copied');
      copyTimer = setTimeout(function () {
        el.copyBtn.classList.remove('is-copied');
        el.copyLabel.textContent = t('actions.copy');
        copyTimer = null;
      }, 1600);
    }
    return ok;
  }

  function shiftMonth(delta) {
    const total = viewYM.y * 12 + viewYM.m + delta;
    viewYM.y = Math.floor(total / 12);
    viewYM.m = ((total % 12) + 12) % 12;
    renderCalendar();
  }

  // ------------------------------------------------------------------ events
  function bindEvents() {
    el.start.addEventListener('change', function () {
      if (parseISO(el.start.value) === null) { el.start.value = state.start; return; }
      state.start = el.start.value;
      if (parseISO(state.end) === null || state.end < state.start) {
        state.end = state.start;
        el.end.value = state.end;
      }
      pruneExcluded();
      viewYM = ymOfISO(state.start);
      state.dirty = true;
      renderAll();
    });

    el.end.addEventListener('change', function () {
      if (parseISO(el.end.value) === null) { el.end.value = state.end; return; }
      state.end = el.end.value;
      if (state.end < state.start) {
        state.start = state.end;
        el.start.value = state.start;
        viewYM = ymOfISO(state.start);
      }
      pruneExcluded();
      state.dirty = true;
      renderAll();
    });

    el.cap.addEventListener('input', function () {
      const raw = el.cap.value.replace(/[^\d]/g, '');
      if (raw === '') {
        state.cap = null;
        if (el.cap.value !== '') el.cap.value = '';
      } else {
        let n = parseInt(raw, 10);
        if (!Number.isFinite(n) || n < 1) n = 1;
        if (n > 7) n = 7;
        state.cap = n;
        if (el.cap.value !== String(n)) el.cap.value = String(n);
      }
      state.dirty = true;
      renderAll();
    });

    el.weekdayBtns.forEach(function (btn, i) {
      btn.addEventListener('click', function () {
        state.weekdays[i] = !state.weekdays[i];
        state.dirty = true;
        renderAll();
      });
    });

    if (el.optFold && el.optPanel) {
      el.optFold.addEventListener('toggle', function () {
        el.optPanel.hidden = !el.optFold.open;
      });
    }

    el.calPrev.addEventListener('click', function () { shiftMonth(-1); });
    el.calNext.addEventListener('click', function () { shiftMonth(1); });

    el.calGrid.addEventListener('click', function (ev) {
      const btn = ev.target.closest('button.cal-day');
      if (!btn || btn.disabled) return;
      const iso = btn.dataset.date;
      if (!iso) return;
      if (state.excluded.has(iso)) state.excluded.delete(iso);
      else state.excluded.add(iso);
      state.dirty = true;
      renderAll();
    });

    // name inputs
    [['A', el.nameA], ['B', el.nameB]].forEach(function (spec) {
      const L = spec[0], input = spec[1];
      input.addEventListener('input', function () {
        const v = cleanName(input.value);
        if (v !== input.value) input.value = v;
        state.passes[L].name = v;
        state.presetKey = null;
        state.dirty = true;
        renderAll();
      });
    });

    // price inputs (digits stored, grouped display)
    [['A', el.priceA], ['B', el.priceB]].forEach(function (spec) {
      const L = spec[0], input = spec[1];
      input.addEventListener('input', function () {
        const raw = input.value;
        const res = validatePriceInput(raw);
        if (!res.ok) {
          // 허용 외 입력(음수·소수·지수표기·문자·잘못된 쉼표·자릿수 초과): 원문 유지 + 오류 표시, 계산 중단
          state.passes[L].price = raw;
          state.presetKey = null;
          state.dirty = true;
          renderAll();
          return;
        }
        const caret = input.selectionStart === null ? raw.length : input.selectionStart;
        const digitsBefore = raw.slice(0, caret).replace(/\D/g, '').length;
        const digits = res.digits;
        const formatted = formatPriceDisplay(digits);
        if (input.value !== formatted) {
          input.value = formatted;
          if (document.activeElement === input) {
            const pos = caretAfterDigits(formatted, Math.min(digitsBefore, digits.length));
            try { input.setSelectionRange(pos, pos); } catch (e) { /* ignore */ }
          }
        }
        state.passes[L].price = digits;
        state.presetKey = null;
        state.dirty = true;
        renderAll();
      });
    });

    // count inputs
    [['A', el.countA], ['B', el.countB]].forEach(function (spec) {
      const L = spec[0], input = spec[1];
      input.addEventListener('input', function () {
        const res = validateCountInput(input.value);
        if (!res.ok) {
          state.passes[L].count = input.value;
          state.presetKey = null;
          state.dirty = true;
          renderAll();
          return;
        }
        const clean = res.digits;
        if (clean !== input.value) input.value = clean;
        sizeCountInput(input);
        state.passes[L].count = clean;
        state.presetKey = null;
        state.dirty = true;
        renderAll();
      });
    });

    // expiry inputs
    [['A', el.expiryA], ['B', el.expiryB]].forEach(function (spec) {
      const L = spec[0], input = spec[1];
      input.addEventListener('change', function () {
        const v = parseISO(input.value) !== null ? input.value : '';
        if (input.value !== v) input.value = v;
        state.passes[L].expiry = v;
        state.dirty = true;
        renderAll();
      });
    });

    el.presetBtns.forEach(function (btn) {
      btn.addEventListener('click', function () { applyPreset(btn.dataset.preset); });
    });

    if (el.clearInputsBtn) {
      el.clearInputsBtn.addEventListener('click', function () {
        const snap = snapshotBeforeClear();
        clearInputs();
        if (el.clearToast) {
          if (clearUndo && clearUndo.timer) clearTimeout(clearUndo.timer);
          clearUndo = { snap: snap, timer: 0 };
          el.clearToast.hidden = false;
          clearUndo.timer = setTimeout(hideClearToast, CLEAR_UNDO_MS);
        }
        el.clearInputsBtn.textContent = t('action.cleared');
        setTimeout(function () { el.clearInputsBtn.textContent = t('action.clearInputs'); }, 2000);
      });
    }
    if (el.clearUndoBtn) {
      el.clearUndoBtn.addEventListener('click', function () {
        if (!clearUndo) return;
        const snap = clearUndo.snap;
        hideClearToast();
        restoreBeforeClear(snap);
        if (el.clearInputsBtn) {
          el.clearInputsBtn.textContent = t('action.clearInputs');
          try { el.clearInputsBtn.focus({ preventScroll: true }); } catch (e) { /* ignore */ }
        }
      });
    }
    if (el.step1) {
      // 지운 뒤 입력을 다시 건드리면 방금 지운 값을 되돌릴 수 없게 토스트를 거둔다.
      el.step1.addEventListener('input', function () { if (clearUndo) hideClearToast(); });
    }
    el.confirmBtn.addEventListener('click', function () {
      hideClearToast();
      const issue = fieldIssue('A') || fieldIssue('B');
      if (issue) {
        // 입력 오류가 있으면 결과 단계로 넘어가지 않고 오류 필드로 되돌린다.
        const inp = issue.letter === 'A'
          ? (issue.field === 'price' ? el.priceA : el.countA)
          : (issue.field === 'price' ? el.priceB : el.countB);
        renderAll();
        try { inp.focus({ preventScroll: true }); } catch (e) { /* ignore */ }
        return;
      }
      setStep('result');
      try { el.resultBig.focus({ preventScroll: true }); } catch (e) { /* ignore */ }
    });
    el.backBtn.addEventListener('click', function () {
      if (history.state && history.state.passStep === 'result') {
        // 뒤로가기 항목이 있으면 히스토리를 되돌려 popstate 가 Step 1 로 돌린다.
        history.back();
      } else {
        setStep('input');
      }
      try { el.confirmBtn.focus({ preventScroll: true }); } catch (e) { /* ignore */ }
    });
    window.addEventListener('popstate', function (ev) {
      const want = (ev.state && ev.state.passStep === 'result') ? 'result' : 'input';
      if (state.step === want) return;
      setStep(want, { fromHistory: true });
      try {
        if (want === 'result') el.resultBig.focus({ preventScroll: true });
        else el.confirmBtn.focus({ preventScroll: true });
      } catch (e) { /* ignore */ }
    });

    el.langMenuBtn.addEventListener('click', function () {
      if (el.langMenu.hidden) openMenu(); else closeMenu();
    });
    document.addEventListener('click', function (ev) {
      if (el.langMenu.hidden) return;
      if (el.langMenu.contains(ev.target) || el.langMenuBtn.contains(ev.target)) return;
      closeMenu();
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape' && !el.langMenu.hidden) {
        closeMenu();
        el.langMenuBtn.focus();
      }
    });

    el.langBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        const lang = btn.dataset.lang;
        closeMenu();
        switchLang(lang);
      });
    });

    el.curBtns.forEach(function (btn) {
      btn.addEventListener('click', function () {
        const cur = btn.dataset.cur;
        closeMenu();
        switchCurrency(cur);
      });
    });

    el.copyBtn.addEventListener('click', function () { copyShareLink(); });

    $$('[data-dialog]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        const dlg = document.getElementById(btn.dataset.dialog);
        if (dlg && typeof dlg.showModal === 'function') dlg.showModal();
      });
    });
    $$('dialog.dialog').forEach(function (dlg) {
      dlg.addEventListener('click', function (e) {
        if (e.target === dlg) dlg.close();
      });
      const closeBtn = dlg.querySelector('[data-close]');
      if (closeBtn) closeBtn.addEventListener('click', function () { dlg.close(); });
    });
  }

  function registerSW() {
    if (!('serviceWorker' in navigator)) return;
    const proto = location.protocol;
    const host = location.hostname;
    if (!(proto === 'https:' || host === 'localhost' || host === '127.0.0.1')) return;
    // 첫 방문(처음부터 컨트롤러 없음)은 제외하고, 새 서비스 워커로 바뀌면 세션당 1회만 새로고침한다.
    const hadController = !!navigator.serviceWorker.controller;
    navigator.serviceWorker.addEventListener('controllerchange', function () {
      if (!hadController) return;
      try {
        if (sessionStorage.getItem(SW_RELOAD_KEY)) return;
        sessionStorage.setItem(SW_RELOAD_KEY, '1');
      } catch (e) { return; } // 가드를 남길 수 없으면 반복 방지를 위해 새로고침하지 않는다.
      location.reload();
    });
    navigator.serviceWorker.register(asset('sw.js'), { scope: BASE || './' }).catch(function () { /* offline-first is best effort */ });
  }

  // ------------------------------------------------------------------ boot
  async function init() {
    cacheEls();
    const initialLang = detectLang();
    try {
      await loadDict(initialLang);
    } catch (e) {
      try { await loadDict('ko'); } catch (e2) { dict = {}; }
    }
    state = buildInitialState();
    if (state.lang !== initialLang && !dictCache[state.lang]) {
      try { await loadDict(state.lang); } catch (e) { /* keep previous dict */ }
    }
    state.presetKey = matchPreset();
    viewYM = ymOfISO(state.start);
    el.resultBig.setAttribute('tabindex', '-1');

    // 새로고침 후 히스토리에 남은 결과 상태 항목이 있으면 정리한다.
    try {
      if (history.state && history.state.passStep === 'result') history.replaceState(null, '', location.href);
    } catch (e) { /* ignore */ }

    applyI18n();
    syncInputs();
    bindEvents();
    setStep('input');
    renderAll();
    document.documentElement.classList.add('ready');
    registerSW();
  }

  window.PassCalc = {
    getState: function () {
      return {
        lang: state.lang, currency: state.currency, currencyAuto: state.currencyAuto,
        start: state.start, end: state.end, weekdays: state.weekdays.slice(), cap: state.cap,
        excluded: Array.from(state.excluded).sort(),
        passes: { A: Object.assign({}, state.passes.A), B: Object.assign({}, state.passes.B) },
        presetKey: state.presetKey, viewMonth: viewYM.y + '-' + pad2(viewYM.m + 1),
        step: state.step,
      };
    },
    getStep: function () { return state.step; },
    computeAvailable: function (s, e) { return computeAvailable(s || state.start, e || state.end); },
    computePass: function (letter) { return computePass(state.passes[letter]); },
    getShareUrl: function () { return buildShareURL(); },
    formatCurrency: function (v) { return fmtCurrency(v); },
    applyPreset: applyPreset,
    switchLang: switchLang,
    switchCurrency: switchCurrency,
    // 데스크톱(>=1024px) 2단 실시간 브리지(layout.js)가 호출 — 입력과 결과를 함께 보여 주고 다시 그린다.
    desktopLive: function () {
      const needShow = el.step1.hidden || el.step2.hidden;
      if (el.step1.hidden) el.step1.hidden = false;
      if (el.step2.hidden) el.step2.hidden = false;
      if (needShow) renderAll();
      return true;
    },
    // 데스크톱에서 다시 모바일(<1024px) 폭으로 돌아갈 때 기존 2스텝 화면 상태 복원
    restoreStep: function () {
      const isResult = state.step === 'result';
      el.step1.hidden = isResult;
      el.step2.hidden = !isResult;
    },
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
