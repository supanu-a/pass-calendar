/* Pass A vs B — 횟수권 A vs B 달력 비교기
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

  // Per-currency example prices (display currency only; no FX conversion is applied to user values)
  const PRESETS = {
    pt:      { count: [10, 6], price: { KRW: [300000, 240000], USD: [240, 180], JPY: [30000, 24000] } },
    pilates: { count: [20, 10], price: { KRW: [440000, 250000], USD: [360, 200], JPY: [44000, 25000] } },
    swim:    { count: [10, 5], price: { KRW: [150000, 85000], USD: [120, 70], JPY: [15000, 8500] } },
    tutor:   { count: [10, 4], price: { KRW: [400000, 200000], USD: [320, 160], JPY: [40000, 20000] } },
    craft:   { count: [4, 2], price: { KRW: [160000, 90000], USD: [120, 70], JPY: [16000, 9000] } },
  };

  const URL_KEYS = ['lang', 'cur', 's', 'e', 'wd', 'cap', 'x', 'an', 'ap', 'ac', 'ae', 'bn', 'bp', 'bc', 'be'];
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
      end: addDaysISO(today, 5),
      weekdays: [true, true, true, true, true, true, true], // Mon..Sun
      cap: null,
      excluded: new Set(),
      passes: defaultPasses(lang, currency),
      presetKey: null,
    };

    const urlHasState = URL_KEYS.some(function (k) { return params.has(k); });
    if (urlHasState) {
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

  // ------------------------------------------------------------------ DOM cache
  function cacheEls() {
    el.start = $('#startDate');
    el.end = $('#endDate');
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
    el.cardA = $('#cardA'); el.cardB = $('#cardB');
    el.usableA = $('#usableA'); el.wastedA = $('#wastedA'); el.listPerA = $('#listPerA'); el.realPerA = $('#realPerA');
    el.usableB = $('#usableB'); el.wastedB = $('#wastedB'); el.listPerB = $('#listPerB'); el.realPerB = $('#realPerB');
    el.badgeA = $('#badgeA'); el.badgeTextA = $('#badgeTextA');
    el.badgeB = $('#badgeB'); el.badgeTextB = $('#badgeTextB');
    el.copyBtn = $('#copyLinkBtn');
    el.copyLabel = $('#copyLabel');
    el.presetBtns = $$('.preset-btn');
    el.langBtns = $$('.lang-btn');
    el.curBtns = $$('.cur-btn');
    el.curPrefixes = $$('[data-cur-symbol]');
    el.countUnitA = el.countA.parentElement ? el.countA.parentElement.querySelector('.unit') : null;
    el.countUnitB = el.countB.parentElement ? el.countB.parentElement.querySelector('.unit') : null;
  }

  function syncInputs() {
    el.start.value = state.start;
    el.end.value = state.end;
    el.cap.value = state.cap === null ? '' : String(state.cap);
    el.nameA.value = state.passes.A.name; el.priceA.value = state.passes.A.price; el.countA.value = state.passes.A.count; el.expiryA.value = state.passes.A.expiry;
    el.nameB.value = state.passes.B.name; el.priceB.value = state.passes.B.price; el.countB.value = state.passes.B.count; el.expiryB.value = state.passes.B.expiry;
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

  function paintPass(letter, res, winner, other, otherRes) {
    const isA = letter === 'A';
    const usableEl = isA ? el.usableA : el.usableB;
    const wastedEl = isA ? el.wastedA : el.wastedB;
    const listEl = isA ? el.listPerA : el.listPerB;
    const realEl = isA ? el.realPerA : el.realPerB;
    const card = isA ? el.cardA : el.cardB;
    const badge = isA ? el.badgeA : el.badgeB;
    const badgeText = isA ? el.badgeTextA : el.badgeTextB;

    // 실제 사용
    if (res.countOk) {
      usableEl.textContent = tCount('pass.usableValue', res.usable);
      usableEl.classList.toggle('is-muted', res.usable === 0);
    } else {
      usableEl.textContent = t('pass.none');
      usableEl.classList.add('is-muted');
    }
    // 버려지는 횟수
    if (res.wasted !== null) {
      wastedEl.textContent = tCount('pass.wastedValue', res.wasted);
      wastedEl.classList.toggle('has-waste', res.wasted > 0);
      wastedEl.classList.remove('is-muted');
    } else {
      wastedEl.textContent = t('pass.none');
      wastedEl.classList.remove('has-waste');
      wastedEl.classList.add('is-muted');
    }
    // 표시 회당가
    if (res.listPer !== null && Number.isFinite(res.listPer)) {
      listEl.textContent = fmtCurrency(res.listPer);
      listEl.classList.remove('is-muted');
    } else {
      listEl.textContent = t('pass.none');
      listEl.classList.add('is-muted');
    }
    // 진짜 회당가
    if (res.calcOk) {
      realEl.textContent = fmtCurrency(res.realPer);
      realEl.classList.remove('is-na');
    } else {
      realEl.textContent = t('pass.cannotCalc');
      realEl.classList.add('is-na');
    }

    // badges & winner highlight
    const isTie = winner === 'tie';
    const isWinner = winner === letter;
    card.classList.toggle('is-winner', isWinner && !isTie);
    badge.classList.toggle('is-tie', isTie);

    if (isTie) {
      badge.hidden = false;
      badgeText.textContent = t('pass.tie');
    } else if (isWinner) {
      badge.hidden = false;
      if (otherRes && otherRes.calcOk) {
        const diff = Math.abs(otherRes.realPer - res.realPer);
        const decimals = state.currency === 'USD' ? 2 : 0;
        const factor = Math.pow(10, decimals);
        const rounded = Math.round(diff * factor) / factor;
        badgeText.textContent = rounded > 0
          ? t('pass.winnerSaving', { amount: fmtCurrency(diff) })
          : t('pass.winnerSimple');
      } else {
        badgeText.textContent = t('pass.winnerSimple');
      }
    } else {
      badge.hidden = true;
      badgeText.textContent = '';
    }
  }

  function renderPasses() {
    const a = computePass(state.passes.A);
    const b = computePass(state.passes.B);
    let winner = null;
    if (a.calcOk && b.calcOk) {
      if (Math.abs(a.realPer - b.realPer) <= 1e-9) winner = 'tie';
      else winner = a.realPer < b.realPer ? 'A' : 'B';
    } else if (a.calcOk) winner = 'A';
    else if (b.calcOk) winner = 'B';

    paintPass('A', a, winner, b, b);
    paintPass('B', b, winner, a, a);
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
    try { history.replaceState(null, '', buildShareURL()); } catch (e) { /* ignore */ }
  }

  function renderAll() {
    const commonDays = computeAvailable(state.start, state.end);
    renderControls();
    renderSchedule(commonDays);
    renderCalendar();
    renderPasses();
    updateURL();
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
    el.nameA.value = state.passes.A.name; el.priceA.value = state.passes.A.price; el.countA.value = state.passes.A.count;
    el.nameB.value = state.passes.B.name; el.priceB.value = state.passes.B.price; el.countB.value = state.passes.B.count;
  }

  function applyPreset(key) {
    if (!PRESETS[key]) return;
    state.presetKey = key;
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
    let total = viewYM.y * 12 + viewYM.m + delta;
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
      renderAll();
    });

    el.cap.addEventListener('input', function () {
      const raw = el.cap.value.replace(/[^\d]/g, '');
      if (raw === '') {
        state.cap = null;
      } else {
        let n = parseInt(raw, 10);
        if (!Number.isFinite(n) || n < 1) n = 1;
        if (n > 7) n = 7;
        state.cap = n;
        if (el.cap.value !== String(n)) el.cap.value = String(n);
      }
      renderAll();
    });

    el.weekdayBtns.forEach(function (btn, i) {
      btn.addEventListener('click', function () {
        state.weekdays[i] = !state.weekdays[i];
        renderAll();
      });
    });

    el.calPrev.addEventListener('click', function () { shiftMonth(-1); });
    el.calNext.addEventListener('click', function () { shiftMonth(1); });

    el.calGrid.addEventListener('click', function (ev) {
      const btn = ev.target.closest('button.cal-day');
      if (!btn || btn.disabled) return;
      const iso = btn.dataset.date;
      if (!iso) return;
      if (state.excluded.has(iso)) state.excluded.delete(iso);
      else state.excluded.add(iso);
      renderAll();
    });

    const fields = [
      ['A', el.nameA, 'name'], ['A', el.priceA, 'price'], ['A', el.countA, 'count'], ['A', el.expiryA, 'expiry'],
      ['B', el.nameB, 'name'], ['B', el.priceB, 'price'], ['B', el.countB, 'count'], ['B', el.expiryB, 'expiry'],
    ];
    fields.forEach(function (spec) {
      const L = spec[0], input = spec[1], field = spec[2];
      const evName = field === 'expiry' ? 'change' : 'input';
      input.addEventListener(evName, function () {
        let v = input.value;
        if (field === 'name') {
          v = cleanName(v);
        } else if (field === 'price' || field === 'count') {
          const maxLen = field === 'price' ? 12 : 5;
          const clean = v.replace(/[^\d]/g, '').slice(0, maxLen);
          if (clean !== input.value) input.value = clean;
          v = clean;
        } else if (field === 'expiry') {
          v = parseISO(v) !== null ? v : '';
          if (input.value !== v) input.value = v;
        }
        state.passes[L][field] = v;
        if (field !== 'expiry') state.presetKey = null;
        renderAll();
      });
    });

    el.presetBtns.forEach(function (btn) {
      btn.addEventListener('click', function () { applyPreset(btn.dataset.preset); });
    });

    el.langBtns.forEach(function (btn) {
      btn.addEventListener('click', function () { switchLang(btn.dataset.lang); });
    });

    el.curBtns.forEach(function (btn) {
      btn.addEventListener('click', function () { switchCurrency(btn.dataset.cur); });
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

    applyI18n();
    syncInputs();
    bindEvents();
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
      };
    },
    computeAvailable: function (s, e) { return computeAvailable(s || state.start, e || state.end); },
    computePass: function (letter) { return computePass(state.passes[letter]); },
    getShareUrl: function () { return buildShareURL(); },
    formatCurrency: function (v) { return fmtCurrency(v); },
    applyPreset: applyPreset,
    switchLang: switchLang,
    switchCurrency: switchCurrency,
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
