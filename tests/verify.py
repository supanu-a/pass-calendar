#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""횟수권 A vs B — 실제 회당가·달력 비교기 · 자동 검증 (Playwright, Python)

실행:
    python3 work/pass-calendar/tests/verify.py

- 로컬 정적 서버(127.0.0.1 임의 포트)로 work/pass-calendar 를 띄우고 headless Chromium 으로 검증한다.
- 스크린샷: downloads/pass-calendar/screenshots/ (SCREENSHOT_DIR 환경변수로 변경 가능)
  · mobile-390-top.png / mobile-390-calendar.png / desktop-1280-top.png / desktop-1280-en.png (필수 4장)
  · full-page 등 참고용(선택)
- 결과 요약은 stdout, 상세는 tests/last-run.json 에 남긴다.
"""
from __future__ import annotations

import functools
import html
import http.server
import json
import os
import re
import shutil
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE_DIR = HERE.parent                      # work/pass-calendar
WORKSPACE = HERE.parents[2]                 # /workspace
SHOT_DIR = Path(os.environ.get('SCREENSHOT_DIR', str(WORKSPACE / 'downloads' / 'pass-calendar' / 'screenshots')))
REPORT_PATH = HERE / 'last-run.json'
KST = timezone(timedelta(hours=9))


def _ensure_chrome_libs() -> str | None:
    """이 환경의 chromium_headless_shell 은 libnspr4 등이 없어, 추출해 둔 chromedeps 경로를 LD_LIBRARY_PATH에 붙인다."""
    candidates = [
        os.environ.get('CHROME_DEPS_DIR', ''),
        str(WORKSPACE / 'tmp' / 'chromedeps' / 'root' / 'usr' / 'lib' / 'x86_64-linux-gnu'),
        '/workspace/tmp/chromedeps/root/usr/lib/x86_64-linux-gnu',
    ]
    cur = os.environ.get('LD_LIBRARY_PATH', '')
    for c in candidates:
        if c and Path(c).is_dir():
            parts = [p for p in cur.split(':') if p]
            if c not in parts:
                os.environ['LD_LIBRARY_PATH'] = c + (':' + cur if cur else '')
            return c
    return None


_ensure_chrome_libs()
from playwright.sync_api import sync_playwright  # noqa: E402

BASE = ''
ORIGIN = ''
PUBLIC_BASE = 'https://pass-calendar.pages.dev/'
# 2026-12-25 SEO Phase 2 서브페이지 7장 + Google Search Console 소유권 인증 파일
SEO_SUBPAGES = ['pt', 'pilates', 'swim', 'break-even', 'expiry', 'refund', 'faq']
GSC_FILE = 'google958add09e59c6094.html'
GSC_BODY = 'google-site-verification: google958add09e59c6094.html'


# --------------------------------------------------------------------------- HTTP helpers
class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):  # 공개 호스팅처럼 /foo 요청에 foo.html 을 보여 준다
        p = super().translate_path(path)
        return p + '.html' if not os.path.exists(p) and os.path.isfile(p + '.html') else p

    def log_message(self, fmt, *args):  # noqa: D401
        pass

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server(directory: Path):
    handler = functools.partial(_QuietHandler, directory=str(directory))
    srv = _Server(('127.0.0.1', 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f'http://127.0.0.1:{port}/'


def http_get(url: str):
    req = urllib.request.Request(url, headers={'Cache-Control': 'no-store'})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.read(), dict(r.headers)


# --------------------------------------------------------------------------- test framework
class Checks:
    def __init__(self, name: str):
        self.name = name
        self.passed = 0
        self.failures: list[str] = []

    @property
    def total(self) -> int:
        return self.passed + len(self.failures)

    def ok(self, cond: bool, msg: str):
        if cond:
            self.passed += 1
        else:
            self.failures.append(msg)
            print('   FAIL:', msg)

    def eq(self, actual, expected, msg: str):
        self.ok(actual == expected, f'{msg} — expected {expected!r}, got {actual!r}')

    def ne(self, actual, unexpected, msg: str):
        self.ok(actual != unexpected, f'{msg} — did not expect {unexpected!r}')

    def contains(self, needle: str, hay, msg: str):
        hay_s = hay if isinstance(hay, str) else str(hay)
        self.ok(needle in hay_s, f'{msg} — {needle!r} not in {hay_s[:200]!r}')

    def not_contains(self, needle: str, hay, msg: str):
        hay_s = hay if isinstance(hay, str) else str(hay)
        self.ok(needle not in hay_s, f'{msg} — found forbidden {needle!r}')

    def matches(self, pattern: str, text: str, msg: str, flags: int = 0):
        self.ok(re.search(pattern, text, flags) is not None, f'{msg} — /{pattern}/ not matched in {text[:200]!r}')


# --------------------------------------------------------------------------- page helpers
def norm(s: str | None) -> str:
    return re.sub(r'\s+', ' ', s or '').strip()


def txt(page, sel: str) -> str:
    return norm(page.locator(sel).first.inner_text())


def attr(page, sel: str, name: str) -> str | None:
    return page.locator(sel).first.get_attribute(name)


def body_text(page) -> str:
    return page.evaluate('document.body.innerText')


def pstate(page) -> dict:
    return page.evaluate('window.PassCalc.getState()')


def open_page(browser, url=None, width=390, height=844, locale='ko-KR', mobile=False, dpr=1,  # 기본은 모바일(2스텝) — 데스크톱 레이아웃은 t13 이 1280×800 으로 따로 검증
              block_sw=True, clipboard=True):
    kw = dict(
        viewport={'width': width, 'height': height},
        locale=locale,
        timezone_id='Asia/Seoul',
        device_scale_factor=dpr,
    )
    if mobile:
        kw.update(is_mobile=True, has_touch=True)
    if block_sw:
        kw['service_workers'] = 'block'
    ctx = browser.new_context(**kw)
    if clipboard:
        try:
            ctx.grant_permissions(['clipboard-read', 'clipboard-write'], origin=ORIGIN)
        except Exception:
            pass
    page = ctx.new_page()
    errs: list[str] = []
    page.on('console', lambda m: errs.append('console.' + m.type + ': ' + m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
    page.goto(url or BASE, wait_until='load')
    page.wait_for_selector('html.ready', timeout=10000)
    page.wait_for_timeout(60)
    return ctx, page, errs


def safe_close(ctx):
    try:
        ctx.close()
    except Exception:
        pass


def set_dates(page, start: str, end: str):
    page.locator('#startDate').fill(start)
    page.locator('#endDate').fill(end)
    page.wait_for_timeout(40)


def set_pass(page, letter: str, name=None, price=None, count=None, expiry=None):
    L = letter.upper()
    if name is not None:
        page.locator(f'#name{L}').fill(name)
    if price is not None:
        page.locator(f'#price{L}').fill(str(price))
    if count is not None:
        page.locator(f'#count{L}').fill(str(count))
    if expiry is not None:
        open_opts(page)
        page.locator(f'#expiry{L}').fill(expiry)
    page.wait_for_timeout(30)


def pin_6days(page):
    """6일 기간을 전제한 시나리오용: 종료일 = 시작일+5 (기본 기간은 90일)."""
    start = pstate(page)['start']
    set_dates(page, start, (datetime.fromisoformat(start) + timedelta(days=5)).date().isoformat())


def click_cal(page, iso: str):
    page.locator(f'.cal-day[data-date="{iso}"]').click()
    page.wait_for_timeout(25)


def goto_month(page, iso_ym: str):
    """viewMonth를 YYYY-MM 로 맞춘다 (달력 ◀ ▶ 클릭)."""
    for _ in range(48):
        cur = pstate(page)['viewMonth']
        if cur == iso_ym:
            return
        cy, cm = [int(x) for x in cur.split('-')]
        ty, tm = [int(x) for x in iso_ym.split('-')]
        if (cy, cm) < (ty, tm):
            page.locator('#calNext').click()
        else:
            page.locator('#calPrev').click()
        page.wait_for_timeout(20)


def wait_lang(page, lang: str):
    page.wait_for_function("(l) => document.documentElement.lang === l", arg=lang, timeout=6000)
    page.wait_for_timeout(80)


def no_nan_check(c: Checks, page, label: str = ''):
    text = body_text(page)
    for bad in ('NaN', 'Infinity', 'undefined', 'null'):
        c.ok(bad not in text, f'{label} 화면에 {bad} 문자열이 없어야 함')


# --------------------------------------------------------------------------- tests
# --------------------------------------------------------------------------- 2-step helpers
def step(page) -> str:
    return page.evaluate('window.PassCalc.getStep()')


def confirm(page):
    """Step 1 → 확인 → Step 2."""
    page.locator('#confirmBtn').click()
    page.wait_for_function("window.PassCalc.getStep() === 'result'", timeout=4000)
    page.wait_for_timeout(60)


def back(page):
    """Step 2 → ← 다시 입력 → Step 1."""
    page.locator('#backBtn').click()
    page.wait_for_function("window.PassCalc.getStep() === 'input'", timeout=4000)
    page.wait_for_timeout(60)


def open_menu(page):
    if not page.locator('#langMenu').is_visible():
        page.locator('#langMenuBtn').click()
        page.wait_for_selector('#langMenu', state='visible', timeout=3000)


def choose_lang(page, lang: str):
    open_menu(page)
    page.locator(f'.lang-btn[data-lang="{lang}"]').click()


def choose_cur(page, cur: str):
    open_menu(page)
    page.locator(f'.cur-btn[data-cur="{cur}"]').click()


def open_more(page):
    """Step 2 의 '자세히 보기' 접이식 펼치기."""
    if not page.locator('#detailsPanel').evaluate('el => el.open'):
        page.locator('#detailsPanel summary').click()
        page.wait_for_timeout(50)


def open_opts(page):
    """Step 1 의 '추가 설정' 접이식 펼치기 (주당 최대 · A/B 만료일)."""
    if not page.locator('#optFold').evaluate('el => el.open'):
        page.locator('#optFold summary').click()
        page.wait_for_timeout(60)


def close_opts(page):
    if page.locator('#optFold').evaluate('el => el.open'):
        page.locator('#optFold summary').click()
        page.wait_for_timeout(60)


# --------------------------------------------------------------------------- tests
def t01_default_scenario(browser, c: Checks):
    """기본 시나리오: Step 1 입력 → 확인 → Step 2 결과. 10회 30만 vs 6회 24만 · 가능 6일
    → A 50,000원/회 · 4회 소멸, B 40,000원/회 승, 10,000원 절약."""
    ctx, page, errs = open_page(browser)
    try:
        st = pstate(page)
        c.eq(st['lang'], 'ko', '기본 언어 ko')
        c.eq(st['currency'], 'KRW', '기본 통화 KRW')
        c.eq(st['presetKey'], 'pt', '기본 프리셋 PT 활성')
        c.eq(st['step'], 'input', '기본 스텝 input')
        d0 = datetime.fromisoformat(st['start'])
        d1 = datetime.fromisoformat(st['end'])
        c.eq((d1 - d0).days + 1, 90, '기본 기간은 90일(시작일 포함)')
        c.eq(txt(page, '.avail-main'), '가능 90일', '기본 가능 방문일 90일')
        c.eq(d0.date(), datetime.now(KST).date(), '기본 시작일은 오늘(KST)')
        c.eq(st['weekdays'], [True] * 7, '기본 가능 요일은 월~일 전부')
        c.eq(st['cap'], None, '기본 주당 제한 없음')
        c.eq(st['excluded'], [], '기본 제외일 없음')
        c.eq(st['passes']['A']['name'], '10회권', '기본 A 이름')
        c.eq(st['passes']['B']['name'], '6회권', '기본 B 이름')
        # 이하 계산 시나리오는 6일 기간으로 고정한다.
        set_dates(page, st['start'], (d0 + timedelta(days=5)).date().isoformat())

        # --- Step 1 (입력 화면)
        c.eq(txt(page, '#stepTag'), '1 / 2', 'Step 1 표시 1 / 2')
        c.ok(page.locator('#step1').is_visible(), 'Step 1 입력 화면 노출')
        c.ok(page.locator('#step2').is_hidden(), '초기에는 Step 2 결과 화면 숨김')
        c.ok(page.locator('#confirmBtn').is_visible(), '확인 버튼 노출')
        c.eq(txt(page, '#confirmBtn'), '확인', '확인 버튼 라벨')
        c.eq(txt(page, '#scheduleTitle'), '일정', '일정 라벨')
        c.eq(txt(page, '.avail-main'), '가능 6일', '가능 방문일 6일 표시')
        c.ok('is-zero' not in (attr(page, '#availBox', 'class') or ''), '가능 6일일 때 is-zero 아님')
        c.eq(page.locator('#priceA').input_value(), '300,000', 'A 가격 입력값 300,000 (천 단위 표시)')
        c.eq(page.locator('#countA').input_value(), '10', 'A 포함 횟수 입력값 10')
        c.eq(page.locator('#priceB').input_value(), '240,000', 'B 가격 입력값 240,000')
        c.eq(page.locator('#countB').input_value(), '6', 'B 포함 횟수 입력값 6')

        # --- 확인 → Step 2 (결과 화면)
        confirm(page)
        c.eq(step(page), 'result', '확인 후 스텝 result')
        c.eq(txt(page, '#stepTag'), '2 / 2', 'Step 2 표시 2 / 2')
        c.ok(page.locator('#step1').is_hidden(), 'Step 2에서 Step 1 숨김')
        c.ok(page.locator('#step2').is_visible(), 'Step 2 결과 화면 노출')
        c.eq(pstate(page)['step'], 'result', '상태 step=result')

        c.eq(txt(page, '#resultWinner'), 'B안 · 회당', '승자 요약 B안 · 회당')
        c.eq(txt(page, '#resultBig'), '₩40,000', '승자 회당가 초대형 숫자 ₩40,000')
        c.eq(txt(page, '#diffText'), 'A안보다 회당 ₩10,000 더 저렴', '차이 배너 문구')
        c.ok('is-tie' not in (attr(page, '#diffBanner', 'class') or ''), '승자 있을 때 배너 is-tie 아님')

        # Pass A
        c.eq(txt(page, '#usableA'), '6회', 'A 실제 사용 6회')
        c.eq(txt(page, '#wastedA'), '4회', 'A 버려지는 횟수 4회')
        c.eq(txt(page, '#realPerA'), '₩50,000', 'A 진짜 회당가 ₩50,000')
        # Pass B
        c.eq(txt(page, '#usableB'), '6회', 'B 실제 사용 6회')
        c.eq(txt(page, '#wastedB'), '0회', 'B 버려지는 횟수 0회')
        c.eq(txt(page, '#realPerB'), '₩40,000', 'B 진짜 회당가 ₩40,000')

        # 승자 행 강조
        c.contains('is-winner', attr(page, '#cardB', 'class') or '', 'B 행 승자 강조 클래스')
        c.not_contains('is-winner', attr(page, '#cardA', 'class') or '', 'A 행 승자 강조 아님')
        c.eq(txt(page, '#cardA').replace('\n', ' '), 'A 6회 사용 · 4회 기한 내 못 씀 · ₩50,000/회', 'A 비교 행 문구')
        c.eq(txt(page, '#cardB').replace('\n', ' '), 'B 6회 사용 · 0회 기한 내 못 씀 · ₩40,000/회', 'B 비교 행 문구')

        # 자세히 보기 (표시 회당가·소진일·사용 예정일·손익분기)
        c.eq(txt(page, '#detailsPanel summary'), '자세히 보기', '자세히 보기 접이식 라벨')
        c.ok(page.locator('#breakevenText').is_hidden(), '접힌 상태에서는 손익분기 본문 숨김')
        open_more(page)
        c.eq(txt(page, '#listPerA'), '₩30,000', 'A 표시 회당가 ₩30,000')
        c.eq(txt(page, '#listPerB'), '₩40,000', 'B 표시 회당가 ₩40,000')
        c.eq(txt(page, '#detailNameA'), '10회권', '내역 A 이름')
        c.eq(txt(page, '#detailNameB'), '6회권', '내역 B 이름')
        start_d = d0.date()
        end_d = (d0 + timedelta(days=5)).date()
        ko_day = lambda d: f'{d.month}월 {d.day}일'
        c.eq(txt(page, '#depletionB'), ko_day(end_d), f'B 예상 소진일 {ko_day(end_d)}')
        c.eq(txt(page, '#depletionA'), '기간 내 소진 불가', 'A 는 기간 내 소진 불가(10회 중 6회만 가능)')
        c.contains(ko_day(start_d), txt(page, '#datesB'), f'B 사용 예정일 시작 {ko_day(start_d)}')
        c.contains(ko_day(end_d), txt(page, '#datesB'), f'B 사용 예정일 끝 {ko_day(end_d)}')
        c.eq(txt(page, '#breakevenText'), '일정상 불가 · 2회 더', '손익분기 문구 A안 8회 · 2회 더')

        # 계산 API
        pa = page.evaluate("window.PassCalc.computePass('A')")
        pb = page.evaluate("window.PassCalc.computePass('B')")
        c.eq(pa['realPer'], 50000.0, 'A realPer 정확값 50000')
        c.eq(pa['wasted'], 4, 'A wasted 정확값 4')
        c.eq(pb['realPer'], 40000.0, 'B realPer 정확값 40000')
        c.eq(pb['wasted'], 0, 'B wasted 정확값 0')
        c.eq(round(pb['realPer'] - pa['realPer'], 6), -10000.0, 'B가 회당 10,000 저렴')
        no_nan_check(c, page, '기본')
        c.eq(errs, [], '기본 페이지 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t02_zero_days(browser, c: Checks):
    """가능일 0(모든 날 제외 / 모든 요일 끔) → 계산 불가, NaN·Infinity 없음, 제외 해제 시 복원."""
    ctx, page, errs = open_page(browser)
    try:
        set_dates(page, '2026-12-22', '2026-12-27')
        c.eq(txt(page, '.avail-main'), '가능 6일', '기간 설정 후 가능 6일')
        for d in range(22, 28):
            click_cal(page, f'2026-12-{d}')
        c.eq(txt(page, '.avail-main'), '가능 0일', '6일 모두 제외 시 가능 0일')
        c.contains('is-zero', attr(page, '#availBox', 'class') or '', '가능 0일 강조(is-zero)')
        c.eq(txt(page, '#exclCount'), '제외 6일', '제외일 수 6일 표시')
        c.eq(page.locator('.cal-day.ex').count(), 6, '제외된 셀 6개')

        confirm(page)
        c.eq(txt(page, '#resultWinner'), '계산 불가', '0일 결과 요약 계산 불가')
        c.eq(txt(page, '#resultBig'), '—', '0일 결과 대형 숫자 —')
        c.ok(page.locator('#diffBanner').is_hidden(), '0일일 때 차이 배너 숨김')
        c.eq(txt(page, '#usableA'), '0회', 'A 실제 사용 0회')
        c.eq(txt(page, '#wastedA'), '10회', 'A 버려지는 횟수 10회')
        c.eq(txt(page, '#realPerA'), '계산 불가', 'A 진짜 회당가 계산 불가')
        c.eq(txt(page, '#usableB'), '0회', 'B 실제 사용 0회')
        c.eq(txt(page, '#wastedB'), '6회', 'B 버려지는 횟수 6회')
        c.eq(txt(page, '#realPerB'), '계산 불가', 'B 진짜 회당가 계산 불가')
        c.not_contains('is-winner', attr(page, '#cardA', 'class') or '', '0일일 때 A 승자 강조 없음')
        c.not_contains('is-winner', attr(page, '#cardB', 'class') or '', '0일일 때 B 승자 강조 없음')
        open_more(page)
        c.eq(txt(page, '#listPerA'), '₩30,000', 'A 표시 회당가는 그대로')
        c.ok(page.locator('#breakevenSec').is_hidden(), '0일일 때 손익분기 숨김')
        pa = page.evaluate("window.PassCalc.computePass('A')")
        c.eq(pa['realPer'], None, 'A realPer null (0 나눗셈 없음)')
        c.eq(pa['calcOk'], False, 'A calcOk false')
        c.eq(page.evaluate("window.PassCalc.computePass('B').realPer"), None, 'B realPer null')
        no_nan_check(c, page, '0일')

        # 하나 해제 → 복원: 1일 가능 → A 300,000원/회, B 240,000원/회, 절약 60,000
        back(page)
        click_cal(page, '2026-12-25')
        c.eq(txt(page, '.avail-main'), '가능 1일', '하나 해제 시 가능 1일')
        c.eq(txt(page, '#exclCount'), '제외 5일', '제외 5일')
        confirm(page)
        c.eq(txt(page, '#realPerA'), '₩300,000', '1일 가능 시 A 300,000')
        c.eq(txt(page, '#realPerB'), '₩240,000', '1일 가능 시 B 240,000')
        c.eq(txt(page, '#diffText'), 'A안보다 회당 ₩60,000 더 저렴', 'B 승 · A안보다 60,000 더 저렴')
        c.eq(txt(page, '#wastedA'), '9회', 'A 소멸 9회')
        c.contains('is-winner', attr(page, '#cardB', 'class') or '', 'B 행 승자 강조')

        # 모든 요일 끄기 → 0일
        back(page)
        for wd in range(1, 8):
            page.locator(f'.weekday-btn[data-wd="{wd}"]').click()
        page.wait_for_timeout(30)
        c.eq(txt(page, '.avail-main'), '가능 0일', '모든 요일 끔 → 가능 0일')
        # 제외일이 있어도 요일이 꺼지면 활성 제외 수는 0으로 표시
        c.ok(page.locator('#exclCount').is_hidden(), '요일 전부 꺼지면 활성 제외 표시 숨김')
        c.eq(page.locator('.cal-day.ex').count(), 0, '요일 꺼진 날은 제외 스타일 대신 불가 스타일')
        confirm(page)
        c.eq(txt(page, '#realPerA'), '계산 불가', '요일 전부 끔 → A 계산 불가')
        c.eq(txt(page, '#realPerB'), '계산 불가', '요일 전부 끔 → B 계산 불가')
        c.ok(page.locator('#diffBanner').is_hidden(), '요일 전부 끔 → 배너 숨김')
        no_nan_check(c, page, '요일 전부 끔')
        c.eq(errs, [], '0일 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t03_leap_and_month_end(browser, c: Checks):
    """윤년(2028-02-29) · 비윤년(2027-02-28) · 월말/연말 경계 · 월 이동 · 범위 밖 셀."""
    ctx, page, errs = open_page(browser)
    try:
        # --- 윤년 2028-02-28 ~ 2028-03-01 (3일)
        set_dates(page, '2028-02-28', '2028-03-01')
        c.eq(pstate(page)['viewMonth'], '2028-02', '시작일 변경 시 달력이 2028-02로 이동')
        c.contains('2028', txt(page, '#calMonthLabel'), '월 라벨 2028 포함')
        c.contains('2월', txt(page, '#calMonthLabel'), '월 라벨 2월')
        c.eq(txt(page, '.avail-main'), '가능 3일', '윤년 2/28~3/1 = 3일')
        c.ok(page.locator('.cal-day.ok[data-date="2028-02-29"]').count() == 1, '2028-02-29 가능일 셀 존재')
        c.ok(page.locator('.cal-day.ok[data-date="2028-02-28"]').count() == 1, '2028-02-28 가능일 셀 존재')
        c.eq(page.locator('#calGrid .cal-day.ok').count(), 2, '2월 달력에서 가능일 셀은 28·29 두 개')
        c.eq(page.locator('#calGrid .cal-day.off, #calGrid .cal-day.out').count() > 0, True, '범위 밖/불가 셀 존재')

        click_cal(page, '2028-02-29')
        c.eq(txt(page, '.avail-main'), '가능 2일', '윤년 2/29 제외 → 가능 2일')
        c.contains('ex', attr(page, '.cal-day[data-date="2028-02-29"]', 'class') or '', '2/29 제외 스타일')
        c.eq(txt(page, '#exclCount'), '제외 1일', '제외 1일')

        page.locator('#calNext').click()
        page.wait_for_timeout(40)
        c.eq(pstate(page)['viewMonth'], '2028-03', '▶ 클릭 시 2028-03 이동')
        c.contains('2028', txt(page, '#calMonthLabel'), '3월 라벨 연도')
        c.contains('3월', txt(page, '#calMonthLabel'), '3월 라벨')
        c.ok(page.locator('.cal-day.ok[data-date="2028-03-01"]').count() == 1, '3/1 가능일 셀 존재')
        cls0302 = attr(page, '.cal-day[data-date="2028-03-02"]', 'class') or ''
        c.contains('out', cls0302, '3/2 범위 밖(out) 셀')
        click_cal(page, '2028-03-01')
        c.eq(txt(page, '.avail-main'), '가능 1일', '2/29·3/1 제외 → 가능 1일')
        c.eq(page.locator('.cal-day.ex[data-date="2028-03-01"]').count(), 1, '3/1 제외 스타일')

        # --- 비윤년 2027-02-26 ~ 2027-03-01 (4일, 2/29 없음)
        set_dates(page, '2027-02-26', '2027-03-01')
        c.eq(txt(page, '.avail-main'), '가능 4일', '2027-02-26~03-01 = 4일')
        c.contains('2027', txt(page, '#calMonthLabel'), '2027-02 라벨 연도')
        c.ok(page.locator('.cal-day[data-date="2027-02-29"]').count() == 0, '비윤년에는 2027-02-29 셀 없음')
        c.eq(txt(page, '.cal-day[data-date="2027-02-28"]'), '28', '2027-02 마지막 날 = 28일')
        c.ok(page.locator('.cal-day.ok[data-date="2027-02-26"]').count() == 1, '2027-02-26 가능일')
        c.ok(page.locator('.cal-day.ok[data-date="2027-02-28"]').count() == 1, '2027-02-28 가능일')
        c.eq(pstate(page)['excluded'], [], '범위 밖이 된 이전 제외일 정리')

        # --- 연말/월말 2026-12-30 ~ 2027-01-02 (4일)
        set_dates(page, '2026-12-30', '2027-01-02')
        c.eq(pstate(page)['viewMonth'], '2026-12', '연말 범위 시작월 2026-12')
        c.eq(txt(page, '.avail-main'), '가능 4일', '2026-12-30~2027-01-02 = 4일')
        c.ok(page.locator('.cal-day.ok[data-date="2026-12-30"]').count() == 1, '12/30 가능일')
        c.ok(page.locator('.cal-day.ok[data-date="2026-12-31"]').count() == 1, '12/31 가능일')
        c.ok(page.locator('.cal-day[data-date="2026-12-29"]').count() == 1 and
             'ok' not in (attr(page, '.cal-day[data-date="2026-12-29"]', 'class') or ''), '12/29는 가능일 아님')
        page.locator('#calNext').click()
        page.wait_for_timeout(40)
        c.eq(pstate(page)['viewMonth'], '2027-01', '▶ 클릭 시 2027-01')
        c.contains('2027', txt(page, '#calMonthLabel'), '2027년 라벨')
        c.contains('1월', txt(page, '#calMonthLabel'), '1월 라벨')
        c.ok(page.locator('.cal-day.ok[data-date="2027-01-01"]').count() == 1, '2027-01-01 가능일')
        c.ok(page.locator('.cal-day.ok[data-date="2027-01-02"]').count() == 1, '2027-01-02 가능일')
        c.contains('out', attr(page, '.cal-day[data-date="2027-01-03"]', 'class') or '', '2027-01-03 범위 밖')
        page.locator('#calPrev').click()
        page.wait_for_timeout(40)
        c.eq(pstate(page)['viewMonth'], '2026-12', '◀ 클릭 시 2026-12 복귀')
        click_cal(page, '2026-12-31')
        c.eq(txt(page, '.avail-main'), '가능 3일', '12/31 제외 → 가능 3일')
        url = page.evaluate('window.PassCalc.getShareUrl()')
        c.contains('x=2026-12-31', url.replace('%2C', ','), 'URL x 파라미터에 2026-12-31')

        # --- 시작일을 종료일보다 뒤로 → 기간 자동 보정
        page.locator('#startDate').fill('2027-01-05')
        page.wait_for_timeout(50)
        st = pstate(page)
        c.eq(st['start'], '2027-01-05', '시작일 뒤로 이동')
        c.eq(st['end'], '2027-01-05', '시작일이 종료일보다 뒤면 종료일이 따라옴')
        c.eq(st['viewMonth'], '2027-01', '시작일 월로 달력 이동')
        c.eq(txt(page, '.avail-main'), '가능 1일', '하루 범위 → 가능 1일')
        c.eq(st['excluded'], [], '범위 밖 제외일 정리(2026-12-31)')
        c.eq(errs, [], '윤년·경계 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t04_weekly_cap_and_weekdays(browser, c: Checks):
    """가능 요일 토글과 주당 최대 제한(월요일 시작 주차) 계산."""
    ctx, page, errs = open_page(browser)
    try:
        set_dates(page, '2026-12-21', '2027-01-03')  # 월~일 2주 = 14일
        c.eq(txt(page, '.avail-main'), '가능 14일', '2주 전부 가능 = 14일')

        # 주당 최대 2 → 주당 2일 × 2주 = 4일
        open_opts(page)
        page.locator('#weeklyCap').fill('2')
        page.wait_for_timeout(40)
        c.eq(pstate(page)['cap'], 2, '주당 제한 상태 2')
        c.eq(txt(page, '.avail-main'), '가능 4일', '주당 2회 × 2주 = 가능 4일')
        pa = page.evaluate("window.PassCalc.computePass('A')")
        pb = page.evaluate("window.PassCalc.computePass('B')")
        c.eq(pa['usable'], 4, 'A 실제 사용 4회 (주당 제한 반영)')
        c.eq(pa['wasted'], 6, 'A 버려지는 횟수 6회')
        c.eq(pa['realPer'], 75000.0, 'A 진짜 회당가 75,000')
        c.eq(pb['usable'], 4, 'B 실제 사용 4회')
        c.eq(pb['wasted'], 2, 'B 버려지는 횟수 2회')
        c.eq(pb['realPer'], 60000.0, 'B 진짜 회당가 60,000')

        # 첫 주에서 2일 제외해도 주당 2일 상한이라 변화 없음
        click_cal(page, '2026-12-21')
        click_cal(page, '2026-12-22')
        c.eq(txt(page, '.avail-main'), '가능 4일', '제외 2일이어도 1주차 가능일 5≥2라 4일 유지')
        c.eq(txt(page, '#exclCount'), '제외 2일', '제외 2일 표시')

        # 주당 1 → 2주 × 1 = 2일
        page.locator('#weeklyCap').fill('1')
        page.wait_for_timeout(40)
        c.eq(txt(page, '.avail-main'), '가능 2일', '주당 1회 × 2주 = 가능 2일')

        # 제한 해제 → 14 - 2 = 12일
        page.locator('#weeklyCap').fill('')
        page.wait_for_timeout(40)
        c.eq(pstate(page)['cap'], None, '주당 제한 비움 → null')
        c.eq(txt(page, '.avail-main'), '가능 12일', '제한 해제 시 14-2 = 12일')

        # 주당 제한 범위 밖 값: 9 → 7로 보정
        page.locator('#weeklyCap').fill('9')
        page.wait_for_timeout(40)
        c.eq(page.locator('#weeklyCap').input_value(), '7', '주당 최대 9 입력 → 7로 보정')
        c.eq(pstate(page)['cap'], 7, 'cap 7')
        page.locator('#weeklyCap').fill('')
        page.wait_for_timeout(30)

        # 요일 토글: 토·일 끄기 → 10일 - 제외 2일(월,화) = 8일
        page.locator('.weekday-btn[data-wd="6"]').click()
        page.locator('.weekday-btn[data-wd="7"]').click()
        page.wait_for_timeout(40)
        c.eq(txt(page, '.avail-main'), '가능 8일', '토·일 끄면 10일 중 2일 제외 = 8일')
        c.eq(attr(page, '.weekday-btn[data-wd="6"]', 'aria-pressed'), 'false', '토 버튼 aria-pressed=false')
        c.eq(attr(page, '.weekday-btn[data-wd="1"]', 'aria-pressed'), 'true', '월 버튼 aria-pressed=true')
        cls_sat = attr(page, '.cal-day[data-date="2026-12-26"]', 'class') or ''
        c.contains('off', cls_sat, '토요일 셀은 off(불가)')
        c.ok(page.locator('.cal-day[data-date="2026-12-26"]').is_disabled(), '요일 꺼진 셀은 비활성')
        # 다시 켜기 → 제외 2일 유지로 12일
        page.locator('.weekday-btn[data-wd="6"]').click()
        page.locator('.weekday-btn[data-wd="7"]').click()
        page.wait_for_timeout(40)
        c.eq(txt(page, '.avail-main'), '가능 12일', '토·일 다시 켜면 12일 복귀')
        st = pstate(page)
        c.eq(st['weekdays'], [True] * 7, '요일 전부 켜짐 상태')
        c.eq(st['excluded'], ['2026-12-21', '2026-12-22'], '제외일 유지')
        c.eq(errs, [], '주당 제한 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)



def t05_individual_expiry(browser, c: Checks):
    """A/B 개별 만료일 상이 케이스 (공통 종료일 무시·덮어쓰기, 시작일 이전 만료 → 0일)."""
    ctx, page, errs = open_page(browser)
    try:
        set_dates(page, '2026-12-22', '2027-01-04')  # 14일
        c.eq(txt(page, '.avail-main'), '가능 14일', '공통 14일')
        set_pass(page, 'A', name='10회권', price=300000, count=10)
        set_pass(page, 'B', name='6회권', price=240000, count=6)

        # A 만료 2026-12-27 (6일) → 6회 사용·4회 소멸·50,000원/회
        set_pass(page, 'A', expiry='2026-12-27')
        c.eq(txt(page, '.avail-main'), '가능 14일', '개별 만료일은 공통 가능일 표시를 바꾸지 않음')
        confirm(page)
        c.eq(txt(page, '#usableA'), '6회', 'A 만료 12/27 → 사용 6회')
        c.eq(txt(page, '#wastedA'), '4회', 'A 소멸 4회')
        c.eq(txt(page, '#realPerA'), '₩50,000', 'A 진짜 회당가 ₩50,000')
        c.eq(txt(page, '#usableB'), '6회', 'B(공통 종료일 1/4, 14일) 사용 6회')
        c.eq(txt(page, '#wastedB'), '0회', 'B 소멸 0회')
        c.eq(txt(page, '#realPerB'), '₩40,000', 'B 진짜 회당가 ₩40,000')
        c.eq(txt(page, '#diffText'), 'A안보다 회당 ₩10,000 더 저렴', 'B 승 · 10,000 더 저렴')
        st = pstate(page)
        c.eq(st['passes']['A']['expiry'], '2026-12-27', '상태 A expiry')
        c.eq(st['passes']['B']['expiry'], '', '상태 B expiry 빈 값')
        url = page.evaluate('window.PassCalc.getShareUrl()')
        c.contains('ae=2026-12-27', url, 'URL ae=2026-12-27')
        c.contains('be=&', url + '&', 'URL be 빈 값')

        # A 만료 2027-01-01 (11일) → 10회 모두 사용 가능(30,000원/회) → A 승
        back(page)
        set_pass(page, 'A', expiry='2027-01-01')
        confirm(page)
        c.eq(txt(page, '#usableA'), '10회', 'A 11일 가능 → 10회 모두 사용')
        c.eq(txt(page, '#wastedA'), '0회', 'A 소멸 0회')
        c.eq(txt(page, '#realPerA'), '₩30,000', 'A 진짜 회당가 ₩30,000')
        c.eq(txt(page, '#diffText'), 'B안보다 회당 ₩10,000 더 저렴', 'A 승 · 10,000 더 저렴')
        c.contains('is-winner', attr(page, '#cardA', 'class') or '', 'A 행 승자 강조')
        c.not_contains('is-winner', attr(page, '#cardB', 'class') or '', 'B 행 강조 해제')

        # B 만료 2026-12-24 (3일) → B 사용 3회·소멸 3회·80,000원/회 → A 승 50,000 절약
        back(page)
        set_pass(page, 'B', expiry='2026-12-24')
        confirm(page)
        c.eq(txt(page, '#usableB'), '3회', 'B 3일 가능 → 3회 사용')
        c.eq(txt(page, '#wastedB'), '3회', 'B 소멸 3회')
        c.eq(txt(page, '#realPerB'), '₩80,000', 'B 진짜 회당가 ₩80,000')
        c.eq(txt(page, '#diffText'), 'B안보다 회당 ₩50,000 더 저렴', 'A 승 · 50,000 더 저렴')

        # B 만료가 시작일보다 이전(2026-12-01) → 가능일 0 → 계산 불가 & A는 '더 저렴'만
        back(page)
        set_pass(page, 'B', expiry='2026-12-01')
        confirm(page)
        c.eq(txt(page, '#usableB'), '0회', 'B 시작일 이전 만료 → 0회')
        c.eq(txt(page, '#wastedB'), '6회', 'B 소멸 6회')
        c.eq(txt(page, '#realPerB'), '계산 불가', 'B 계산 불가')
        c.eq(txt(page, '#diffText'), '더 저렴', '상대 계산 불가 시 배너는 더 저렴만')
        c.contains('is-winner', attr(page, '#cardA', 'class') or '', 'A 행만 승자 강조')
        no_nan_check(c, page, '개별 만료일')

        # 만료일 모두 비우면 공통 종료일(14일) 사용: A 10회(30,000) vs B 6회(40,000)
        back(page)
        set_pass(page, 'A', expiry='')
        set_pass(page, 'B', expiry='')
        confirm(page)
        c.eq(txt(page, '#usableA'), '10회', '만료일 비움 → A 10회 사용')
        c.eq(txt(page, '#usableB'), '6회', '만료일 비움 → B 6회 사용')
        c.eq(txt(page, '#realPerA'), '₩30,000', 'A 30,000')
        c.eq(txt(page, '#realPerB'), '₩40,000', 'B 40,000')
        c.eq(txt(page, '#diffText'), 'B안보다 회당 ₩10,000 더 저렴', 'A 승 · 10,000 더 저렴')
        c.eq(errs, [], '개별 만료일 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t06_tie_and_edges(browser, c: Checks):
    """동률 배너, 한쪽만 계산 불가, 빈 가격·0회 등 무효 입력, 음수/소수 입력 정리."""
    ctx, page, errs = open_page(browser)
    try:
        set_dates(page, '2026-12-22', '2026-12-27')  # 6일
        # 동률: A·B 모두 300,000원 / 10회 → 6일 가능 → 50,000원/회 동일
        set_pass(page, 'A', price=300000, count=10)
        set_pass(page, 'B', price=300000, count=10)
        confirm(page)
        c.eq(txt(page, '#realPerA'), '₩50,000', '동률 A 50,000')
        c.eq(txt(page, '#realPerB'), '₩50,000', '동률 B 50,000')
        c.eq(txt(page, '#resultWinner'), '동률 · 회당', '동률 요약')
        c.eq(txt(page, '#resultBig'), '₩50,000', '동률 대형 숫자 ₩50,000')
        c.eq(txt(page, '#diffText'), '동률', '동률 배너')
        c.contains('is-tie', attr(page, '#diffBanner', 'class') or '', '동률 배너 is-tie')
        c.not_contains('is-winner', attr(page, '#cardA', 'class') or '', '동률 A 강조 없음')
        c.not_contains('is-winner', attr(page, '#cardB', 'class') or '', '동률 B 강조 없음')
        open_more(page)
        c.ok(page.locator('#breakevenSec').is_hidden(), '동률일 때 손익분기 숨김')

        # 한쪽 가격 비움 → A 계산 불가, B '더 저렴'(단독)
        back(page)
        page.locator('#priceA').fill('')
        page.wait_for_timeout(40)
        confirm(page)
        c.eq(txt(page, '#usableA'), '6회', '가격이 비어도 실제 사용 6회는 계산')
        c.eq(txt(page, '#realPerA'), '계산 불가', '가격 비움 → 계산 불가')
        c.eq(txt(page, '#diffText'), '더 저렴', 'B 단독 더 저렴(상대 계산 불가)')
        c.contains('is-winner', attr(page, '#cardB', 'class') or '', 'B 행만 승자 강조')
        open_more(page)
        c.eq(txt(page, '#listPerA'), '—', '가격 비움 → 표시 회당가 —')
        no_nan_check(c, page, '가격 비움')

        # 0회 입력 → 계산 불가·—, NaN 없음
        back(page)
        set_pass(page, 'A', price=300000, count=0)
        confirm(page)
        c.eq(txt(page, '#usableA'), '—', '포함 횟수 0 → 실제 사용 —')
        c.eq(txt(page, '#wastedA'), '—', '포함 횟수 0 → 버려지는 횟수 —')
        c.eq(txt(page, '#realPerA'), '계산 불가', '포함 횟수 0 → 계산 불가')
        open_more(page)
        c.eq(txt(page, '#listPerA'), '—', '포함 횟수 0 → 표시 회당가 —')
        no_nan_check(c, page, '0회')

        # 음수 입력 → 숫자만 남김 (-500 → 500), 소수점(12.5 → 125)
        back(page)
        set_pass(page, 'A', count=10)
        page.locator('#priceA').fill('-500')
        page.wait_for_timeout(40)
        c.eq(pstate(page)['passes']['A']['price'], '500', '음수 -500 → 500으로 정리')
        page.locator('#priceA').fill('12.5')
        page.wait_for_timeout(40)
        c.eq(pstate(page)['passes']['A']['price'], '125', '소수 12.5 → 125로 정리')
        confirm(page)
        c.eq(txt(page, '#realPerA'), '₩21', '125 ÷ 6 = 20.83 → ₩21')
        no_nan_check(c, page, '이상 입력')

        # count 빈 값 → —, 계산 불가
        back(page)
        page.locator('#countA').fill('')
        page.wait_for_timeout(40)
        confirm(page)
        c.eq(txt(page, '#usableA'), '—', '빈 포함 횟수 → —')
        c.eq(txt(page, '#realPerA'), '계산 불가', '빈 포함 횟수 → 계산 불가')

        # 무효 입력이어도 새로고침/URL 복원이 죽지 않음
        url = page.evaluate('window.PassCalc.getShareUrl()')
        ctx2, p2, errs2 = open_page(browser, url=url)
        try:
            c.eq(p2.locator('#countA').input_value(), '', '빈 count 입력값 유지')
            confirm(p2)
            c.eq(txt(p2, '#realPerA'), '계산 불가', '빈 count URL 복원 시에도 계산 불가')
            no_nan_check(c, p2, '빈 값 URL 복원')
        finally:
            safe_close(ctx2)
        c.eq(errs, [], '동률·무효 입력 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t07_url_copy_restore(browser, c: Checks):
    """조건 링크 복사 → 클립보드 URL → 새 컨텍스트에서 재오픈 시 상태·UI 완전 복원."""
    ctx, page, errs = open_page(browser)
    try:
        set_dates(page, '2026-12-21', '2027-01-03')
        # 월(1) 화(2) 수(3) 목(4) 금(5) 토(6) 일(7) → 수·일 끄기
        page.locator('.weekday-btn[data-wd="3"]').click()
        page.locator('.weekday-btn[data-wd="7"]').click()
        open_opts(page)
        page.locator('#weeklyCap').fill('2')
        page.wait_for_timeout(40)
        # 제외일: 2026-12-25(금), 2026-12-31(목) — 둘 다 가능 요일
        click_cal(page, '2026-12-25')
        click_cal(page, '2026-12-31')
        set_pass(page, 'A', name='헬스 10회', price=350000, count=10, expiry='2026-12-31')
        set_pass(page, 'B', name='헬스 6회', price=210000, count=6, expiry='')
        page.wait_for_timeout(60)

        st1 = pstate(page)
        pre1 = {'avail': txt(page, '.avail-main'), 'excl': txt(page, '#exclCount')}
        c.eq(st1['excluded'], ['2026-12-25', '2026-12-31'], '제외일 2개 정렬 상태')
        c.eq(st1['weekdays'], [True, True, False, True, True, True, False], '요일 상태 월화목금토')
        c.eq(st1['cap'], 2, '주당 제한 2 상태')

        confirm(page)
        res1 = {
            'winner': txt(page, '#resultWinner'), 'big': txt(page, '#resultBig'), 'diff': txt(page, '#diffText'),
            'rA': txt(page, '#realPerA'), 'rB': txt(page, '#realPerB'),
            'wA': txt(page, '#wastedA'), 'wB': txt(page, '#wastedB'),
            'uA': txt(page, '#usableA'), 'uB': txt(page, '#usableB'),
            'cA': attr(page, '#cardA', 'class') or '', 'cB': attr(page, '#cardB', 'class') or '',
        }
        # 복사 버튼 (자세히 보기 안)
        open_more(page)
        page.locator('#copyLinkBtn').click()
        page.wait_for_function("document.querySelector('#copyLabel').textContent === '복사됨'", timeout=4000)
        c.eq(txt(page, '#copyLabel'), '복사됨', '복사 버튼 라벨 복사됨')
        c.contains('is-copied', attr(page, '#copyLinkBtn', 'class') or '', '복사 버튼 강조 클래스')
        clip = page.evaluate('navigator.clipboard.readText()')
        c.ok(isinstance(clip, str) and clip.startswith(BASE.split('?')[0]), f'클립보드 URL이 사이트 주소로 시작 ({clip[:60]!r})')
        params = page.evaluate("(u) => { const p = new URL(u).searchParams; return {lang:p.get('lang'), cur:p.get('cur'), s:p.get('s'), e:p.get('e'), wd:p.get('wd'), cap:p.get('cap'), x:p.get('x'), an:p.get('an'), ap:p.get('ap'), ac:p.get('ac'), ae:p.get('ae'), bn:p.get('bn'), bp:p.get('bp'), bc:p.get('bc'), be:p.get('be'), step:p.get('step')}; }", clip)
        c.eq(params['s'], '2026-12-21', 'URL s')
        c.eq(params['e'], '2027-01-03', 'URL e')
        c.eq(params['wd'], '12456', 'URL wd = 월화목금토 (12456)')
        c.eq(params['cap'], '2', 'URL cap=2')
        c.eq(params['x'], '2026-12-25,2026-12-31', 'URL x 두 제외일')
        c.eq(params['an'], '헬스 10회', 'URL an 한글 이름 인코딩/디코딩')
        c.eq(params['ap'], '350000', 'URL ap')
        c.eq(params['ac'], '10', 'URL ac')
        c.eq(params['ae'], '2026-12-31', 'URL ae')
        c.eq(params['bn'], '헬스 6회', 'URL bn')
        c.eq(params['bp'], '210000', 'URL bp')
        c.eq(params['bc'], '6', 'URL bc')
        c.eq(params['be'], '', 'URL be 빈 값')
        c.eq(params['lang'], 'ko', 'URL lang')
        c.eq(params['cur'], 'KRW', 'URL cur')

        # 1.6초 후 라벨 복귀
        page.wait_for_function("document.querySelector('#copyLabel').textContent === '조건 링크 복사'", timeout=4000)
        c.eq(txt(page, '#copyLabel'), '조건 링크 복사', '1.6초 후 라벨 원복')

        # 새 컨텍스트에서 클립보드 URL 재오픈 (입력 화면부터 시작)
        ctx2, page2, errs2 = open_page(browser, url=clip)
        try:
            st2 = pstate(page2)
            c.eq(st2['lang'], st1['lang'], '복원 언어')
            c.eq(st2['currency'], st1['currency'], '복원 통화')
            c.eq(st2['start'], st1['start'], '복원 시작일')
            c.eq(st2['end'], st1['end'], '복원 종료일')
            c.eq(st2['weekdays'], st1['weekdays'], '복원 요일')
            c.eq(st2['cap'], st1['cap'], '복원 주당 제한')
            c.eq(st2['excluded'], st1['excluded'], '복원 제외일')
            c.eq(st2['passes'], st1['passes'], '복원 A/B 입력값 전체')
            c.eq(st2['viewMonth'], st1['viewMonth'], '복원 달력 월')
            c.eq(step(page2), 'input', '복원 후 입력 화면 시작')
            c.eq(page2.locator('#startDate').input_value(), '2026-12-21', '복원 시작일 입력값')
            c.eq(page2.locator('#endDate').input_value(), '2027-01-03', '복원 종료일 입력값')
            c.eq(page2.locator('#weeklyCap').input_value(), '2', '복원 주당 제한 입력값')
            c.eq(page2.locator('#nameA').input_value(), '헬스 10회', '복원 A 이름 입력값')
            c.eq(page2.locator('#priceB').input_value(), '210,000', '복원 B 가격 입력값 210,000')
            c.eq(page2.locator('#expiryA').input_value(), '2026-12-31', '복원 A 만료일 입력값')
            c.eq(page2.locator('#expiryB').input_value(), '', '복원 B 만료일 빈 값')
            c.eq(page2.locator('.cal-day.ex').count(), 2, '복원 제외 셀 2개 스타일')
            c.contains('ex', attr(page2, '.cal-day[data-date="2026-12-25"]', 'class') or '', '복원 12/25 제외 셀')
            c.contains('ex', attr(page2, '.cal-day[data-date="2026-12-31"]', 'class') or '', '복원 12/31 제외 셀')
            c.eq(attr(page2, '.weekday-btn[data-wd="3"]', 'aria-pressed'), 'false', '복원 수요일 꺼짐')
            c.eq(attr(page2, '.weekday-btn[data-wd="7"]', 'aria-pressed'), 'false', '복원 일요일 꺼짐')
            c.eq(attr(page2, '.weekday-btn[data-wd="2"]', 'aria-pressed'), 'true', '복원 화요일 켜짐')
            c.eq(attr(page2, '.preset-btn[data-preset="pt"]', 'aria-pressed'), 'false', '직접 수정한 상태는 프리셋 비활성')
            pre2 = {'avail': txt(page2, '.avail-main'), 'excl': txt(page2, '#exclCount')}
            c.eq(pre2, pre1, '복원 후 입력 화면 가능일 표시 동일')

            confirm(page2)
            res2 = {
                'winner': txt(page2, '#resultWinner'), 'big': txt(page2, '#resultBig'), 'diff': txt(page2, '#diffText'),
                'rA': txt(page2, '#realPerA'), 'rB': txt(page2, '#realPerB'),
                'wA': txt(page2, '#wastedA'), 'wB': txt(page2, '#wastedB'),
                'uA': txt(page2, '#usableA'), 'uB': txt(page2, '#usableB'),
                'cA': attr(page2, '#cardA', 'class') or '', 'cB': attr(page2, '#cardB', 'class') or '',
            }
            c.eq(res2, res1, '복원 후 결과 화면 UI 동일')
            c.eq(errs2, [], '복원 페이지 콘솔 오류 0')
        finally:
            safe_close(ctx2)
        c.eq(errs, [], 'URL 복사 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t08_i18n_language_currency(browser, c: Checks):
    """KO → EN → JA 전환: UI·통화·프리셋 이름, localStorage·재로드, 브라우저 언어 자동 감지,
    수동 통화 변경, 직접 입력값 형식만 변경, 금지 문구(AI 티·v1·json·NaN) 비노출."""
    ctx, page, errs = open_page(browser)
    try:
        pin_6days(page)
        forbidden_ko = r'(여기에|눌러|클릭하|자동으로 계산|할 수 있어요|해 보세요|입력하면)'
        forbidden_any = r'(?i)(\bv1\b|json|NaN|Infinity|undefined|prices\.json)'
        forbidden_en = r'(?i)\b(click here|tap here|just enter|automatically calculate|it\'s easy)\b'
        forbidden_extra = r'(?i)(\bAI\b|\bv2\b|테스트|テスト)'

        # KO (Step 1)
        c.eq(page.evaluate('document.documentElement.lang'), 'ko', '초기 html lang=ko')
        c.eq(txt(page, '#scheduleTitle'), '일정', 'KO 일정 라벨')
        c.eq(txt(page, '#confirmBtn'), '확인', 'KO 확인 버튼')
        body_ko1 = body_text(page)
        c.ok(re.search(forbidden_ko, body_ko1) is None, f'KO Step 1 AI 티 문구 없음 — {re.search(forbidden_ko, body_ko1)}')
        c.ok(re.search(forbidden_any, body_ko1) is None, f'KO Step 1 v1/json/NaN 등 없음 — {re.search(forbidden_any, body_ko1)}')
        c.ok(re.search(forbidden_extra, body_ko1) is None, f'KO Step 1 내부 용어(AI·v2·테스트) 없음 — {re.search(forbidden_extra, body_ko1)}')

        # KO (Step 2)
        confirm(page)
        c.eq(txt(page, '#realPerA'), '₩50,000', 'KO A ₩50,000')
        c.eq(txt(page, '#diffText'), 'A안보다 회당 ₩10,000 더 저렴', 'KO 차이 배너')
        open_more(page)
        c.eq(txt(page, '#listPerA'), '₩30,000', 'KO A 표시 회당가 ₩30,000')
        body_ko2 = body_text(page)
        c.ok(re.search(forbidden_ko, body_ko2) is None, f'KO Step 2 AI 티 문구 없음 — {re.search(forbidden_ko, body_ko2)}')
        c.ok(re.search(forbidden_any, body_ko2) is None, f'KO Step 2 v1/json/NaN 등 없음 — {re.search(forbidden_any, body_ko2)}')
        c.ok(re.search(forbidden_extra, body_ko2) is None, f'KO Step 2 내부 용어 없음 — {re.search(forbidden_extra, body_ko2)}')
        back(page)

        # EN
        choose_lang(page, 'en')
        wait_lang(page, 'en')
        c.eq(txt(page, '#scheduleTitle'), 'Schedule', 'EN 일정 라벨')
        c.eq(txt(page, '#confirmBtn'), 'See result', 'EN 확인 버튼')
        c.eq(txt(page, '.avail-main'), 'Available 6 days', 'EN 가능 6일')
        c.eq(page.locator('#nameA').input_value(), '10-session pass', 'EN 프리셋 A 이름')
        c.eq(page.locator('#nameB').input_value(), '6-session pass', 'EN 프리셋 B 이름')
        c.eq(txt(page, '#calMonthLabel'), 'December 2026', 'EN 월 라벨')
        c.ok('is-active' in (attr(page, '.cur-btn[data-cur="USD"]', 'class') or ''), 'EN 통화 USD 활성')
        c.eq(norm(page.locator('.cur-prefix').first.inner_text()), '$', 'EN 가격 접두 심볼 $')
        c.eq(page.locator('.preset-btn[data-preset="pilates"]').inner_text(), 'Pilates', 'EN 프리셋 라벨 Pilates')
        c.eq(page.evaluate('localStorage.getItem("passcalc.lang")'), 'en', 'localStorage lang=en')
        url_en = page.evaluate('location.href')
        c.contains('lang=en', url_en, 'URL lang=en')
        c.contains('cur=USD', url_en, 'URL cur=USD')
        body_en1 = body_text(page)
        c.ok(re.search(forbidden_any, body_en1) is None, f'EN Step 1 v1/json/NaN 등 없음 — {re.search(forbidden_any, body_en1)}')
        c.ok(re.search(forbidden_en, body_en1) is None, f'EN Step 1 튜토리얼 문구 없음 — {re.search(forbidden_en, body_en1)}')

        confirm(page)
        c.eq(txt(page, '#usableA'), '6 sessions', 'EN 실제 사용 6 sessions')
        c.eq(txt(page, '#wastedA'), '4 sessions', 'EN 버려지는 횟수 4 sessions')
        c.eq(txt(page, '#realPerA'), '$40', 'EN A 진짜 회당가 $40')
        c.eq(txt(page, '#realPerB'), '$30', 'EN B 진짜 회당가 $30')
        c.eq(txt(page, '#resultWinner'), 'B pass · per visit', 'EN 승자 요약')
        c.eq(txt(page, '#resultBig'), '$30', 'EN 대형 숫자 $30')
        c.eq(txt(page, '#diffText'), 'Cheaper than A by $10 per visit', 'EN 차이 배너')
        open_more(page)
        c.eq(txt(page, '#listPerA'), '$24', 'EN A 표시 회당가 $24')
        c.eq(txt(page, '#breakevenText'), "Can't break even on this schedule · 2 more", 'EN 손익분기')
        body_en2 = body_text(page)
        c.ok(re.search(forbidden_any, body_en2) is None, f'EN Step 2 v1/json/NaN 등 없음 — {re.search(forbidden_any, body_en2)}')
        c.ok(re.search(forbidden_en, body_en2) is None, f'EN Step 2 튜토리얼 문구 없음 — {re.search(forbidden_en, body_en2)}')
        back(page)

        # JA
        choose_lang(page, 'ja')
        wait_lang(page, 'ja')
        c.eq(page.evaluate('document.title'), '回数券 A vs B — 実際の1回あたり料金・カレンダー比較', 'JA 문서 제목')
        c.eq(txt(page, '#scheduleTitle'), '日程', 'JA 일정 라벨')
        c.eq(txt(page, '#confirmBtn'), '確認', 'JA 확인 버튼')
        c.eq(txt(page, '.avail-main'), '可能 6日', 'JA 가능 6일')
        c.eq(page.locator('#nameA').input_value(), '10回券', 'JA 프리셋 A 이름')
        c.eq(txt(page, '#calMonthLabel'), '2026年12月', 'JA 월 라벨')
        c.eq(norm(page.locator('.cur-prefix').first.inner_text()), '¥', 'JA 가격 접두 심볼 ¥ (반각)')
        c.ok('is-active' in (attr(page, '.cur-btn[data-cur="JPY"]', 'class') or ''), 'JA 통화 JPY 활성')
        url_ja = page.evaluate('location.href')
        c.contains('lang=ja', url_ja, 'URL lang=ja')
        c.contains('cur=JPY', url_ja, 'URL cur=JPY')
        c.eq(page.evaluate('localStorage.getItem("passcalc.lang")'), 'ja', 'localStorage lang=ja')
        body_ja1 = body_text(page)
        c.ok(re.search(forbidden_any, body_ja1) is None, f'JA Step 1 v1/json/NaN 등 없음 — {re.search(forbidden_any, body_ja1)}')
        c.ok(re.search(r'(ここに入力|クリックして|タップして)', body_ja1) is None, 'JA Step 1 튜토리얼 문구 없음')

        confirm(page)
        c.eq(txt(page, '#usableA'), '6回', 'JA 실제 사용 6回')
        c.eq(txt(page, '#realPerA'), '¥5,000', 'JA A 진짜 회당가 ¥5,000')
        c.eq(txt(page, '#realPerB'), '¥4,000', 'JA B 진짜 회당가 ¥4,000')
        c.eq(txt(page, '#resultWinner'), 'B案 · 1回あたり', 'JA 승자 요약')
        c.eq(txt(page, '#diffText'), 'A案より1回あたり¥1,000節約', 'JA 차이 배너')
        open_more(page)
        c.eq(txt(page, '#listPerA'), '¥3,000', 'JA A 표시 회당가 ¥3,000')
        body_ja2 = body_text(page)
        c.ok(re.search(forbidden_any, body_ja2) is None, f'JA Step 2 v1/json/NaN 등 없음 — {re.search(forbidden_any, body_ja2)}')
        back(page)

        # 새로고침 후 JA 유지 (입력 화면부터)
        page.reload(wait_until='load')
        page.wait_for_selector('html.ready', timeout=10000)
        page.wait_for_timeout(60)
        c.eq(page.evaluate('document.documentElement.lang'), 'ja', '재로드 후 JA 유지')
        c.eq(step(page), 'input', '재로드 후 입력 화면 시작')
        confirm(page)
        c.eq(txt(page, '#realPerA'), '¥5,000', '재로드 후 JA 통화 유지 ¥5,000')
        back(page)

        # 수동 통화 변경: JA 화면에서 ₩ 선택 (프리셋 활성 상태 → KRW 예시값으로 교체, 언어는 JA 유지)
        choose_cur(page, 'KRW')
        page.wait_for_function("window.PassCalc.getState().currency === 'KRW'", timeout=3000)
        page.wait_for_timeout(50)
        st = pstate(page)
        c.eq(st['lang'], 'ja', '통화만 바꿔도 언어 JA 유지')
        c.eq(st['currency'], 'KRW', '수동 통화 KRW')
        c.eq(st['currencyAuto'], False, '수동 통화는 currencyAuto=false')
        confirm(page)
        c.eq(txt(page, '#realPerA'), '₩50,000', 'JA+KRW A ₩50,000')
        c.eq(txt(page, '#realPerB'), '₩40,000', 'JA+KRW B ₩40,000')
        c.eq(txt(page, '#diffText'), 'A案より1回あたり₩10,000節約', 'JA 문구 + KRW 기호')
        c.contains('cur=KRW', page.evaluate('location.href'), 'URL cur=KRW')
        back(page)
        # 이 상태에서 EN 선택 → 수동 통화라 KRW 유지
        choose_lang(page, 'en')
        wait_lang(page, 'en')
        st = pstate(page)
        c.eq(st['currency'], 'KRW', '수동 통화는 언어 전환에도 유지(KRW)')
        confirm(page)
        c.eq(txt(page, '#realPerA'), '₩50,000', 'EN+KRW A ₩50,000')
        c.eq(txt(page, '#diffText'), 'Cheaper than A by ₩10,000 per visit', 'EN 문구 + KRW 기호')
        back(page)
        # 직접 입력값은 통화 형식만 바뀜(환산 없음)
        page.locator('#priceA').fill('350000')
        page.wait_for_timeout(40)
        choose_cur(page, 'USD')
        page.wait_for_function("window.PassCalc.getState().currency === 'USD'", timeout=3000)
        page.wait_for_timeout(50)
        st = pstate(page)
        c.eq(st['passes']['A']['price'], '350000', '직접 입력값은 통화 변경에도 숫자 유지(환산 없음)')
        c.eq(st['currency'], 'USD', '수동 USD')
        c.eq(norm(page.locator('.cur-prefix').first.inner_text()), '$', 'USD 접두 심볼 $')
        confirm(page)
        c.eq(txt(page, '#realPerA'), '$58,333.33', '350000 ÷ 6 → $58,333.33 (형식만 변경)')
        c.eq(txt(page, '#wastedB'), '0 sessions', 'EN 0 sessions')
        no_nan_check(c, page, 'EN+USD')
        c.eq(errs, [], '언어 전환 테스트 콘솔 오류 0')

        # 브라우저 언어 자동 감지 (localStorage 없는 새 컨텍스트)
        for loc, lang, cur_sym, rA in [('ja-JP', 'ja', '¥', '¥5,000'), ('en-US', 'en', '$', '$40')]:
            ctx2, p2, errs2 = open_page(browser, locale=loc)
            try:
                c.eq(p2.evaluate('document.documentElement.lang'), lang, f'브라우저 언어 {loc} 자동 감지 → {lang}')
                c.eq(pstate(p2)['currency'], 'JPY' if lang == 'ja' else 'USD', f'{lang} 기본 통화 매핑')
                c.eq(norm(p2.locator('.cur-prefix').first.inner_text()), cur_sym, f'{lang} 기본 통화 기호 {cur_sym}')
                pin_6days(p2)
                confirm(p2)
                c.eq(txt(p2, '#realPerA'), rA, f'{lang} 기본 진짜 회당가 {rA}')
                c.eq(p2.evaluate('localStorage.getItem("passcalc.lang")'), None, f'{lang} 자동 감지는 localStorage에 쓰지 않음')
                c.eq(errs2, [], f'{loc} 자동 감지 콘솔 오류 0')
            finally:
                safe_close(ctx2)
    finally:
        safe_close(ctx)


def t09_presets(browser, c: Checks):
    """종목별 원클릭 프리셋 5종: 이름·가격·횟수만 채우고 일정·만료일 유지, 수정 시 활성 해제, EN/USD 값."""
    ctx, page, errs = open_page(browser)
    try:
        set_dates(page, '2026-12-22', '2026-12-27')  # 6일
        c.eq(txt(page, '.avail-main'), '가능 6일', '프리셋 전 가능 6일')
        expected = {
            'pilates': ('필라테스 20회', '440000', '20', '필라테스 10회', '250000', '10'),
            'swim': ('수영 10회', '150000', '10', '수영 5회', '85000', '5'),
            'tutor': ('과외 10회', '400000', '10', '과외 4회', '200000', '4'),
            'craft': ('공방 4회', '160000', '4', '공방 2회', '90000', '2'),
            'pt': ('10회권', '300000', '10', '6회권', '240000', '6'),
        }
        for key, (nA, pA, cntA, nB, pB, cntB) in expected.items():
            page.locator(f'.preset-btn[data-preset="{key}"]').click()
            page.wait_for_timeout(40)
            st = pstate(page)
            c.eq(st['passes']['A']['name'], nA, f'{key} A 이름')
            c.eq(st['passes']['A']['price'], pA, f'{key} A 가격')
            c.eq(st['passes']['A']['count'], cntA, f'{key} A 포함 횟수')
            c.eq(st['passes']['B']['name'], nB, f'{key} B 이름')
            c.eq(st['passes']['B']['price'], pB, f'{key} B 가격')
            c.eq(st['passes']['B']['count'], cntB, f'{key} B 포함 횟수')
            c.eq(page.locator(f'#nameA').input_value(), nA, f'{key} A 이름 입력값')
            c.eq(page.locator(f'#priceB').input_value(), f'{int(pB):,}', f'{key} B 가격 입력값(천 단위)')
            c.eq(st['presetKey'], key, f'{key} 활성 프리셋')
            c.eq(attr(page, f'.preset-btn[data-preset="{key}"]', 'aria-pressed'), 'true', f'{key} aria-pressed=true')
            c.eq(page.locator('.preset-btn[aria-pressed="true"]').count(), 1, f'{key} 활성 칩 1개만')
            c.eq(txt(page, '.avail-main'), '가능 6일', f'{key} 클릭이 일정·제외일을 바꾸지 않음')
            c.eq(page.locator('#expiryA').input_value(), '', f'{key} 클릭 전 빈 만료일은 그대로 빈 값')
            pa = page.evaluate("window.PassCalc.computePass('A')")
            pb = page.evaluate("window.PassCalc.computePass('B')")
            c.ok(pa['calcOk'] and pb['calcOk'], f'{key} 계산 가능')
            c.ok(pa['usable'] == min(int(cntA), 6) and pb['usable'] == min(int(cntB), 6), f'{key} 실제 사용 = min(포함, 6)')
            confirm(page)
            c.ok(page.locator('#cardA').get_attribute('class').find('is-winner') >= 0 or page.locator('#cardB').get_attribute('class').find('is-winner') >= 0,
                 f'{key} 승자 행 강조 노출')
            c.eq(txt(page, '#resultWinner').endswith('회당'), True, f'{key} 승자 요약 표시')
            back(page)

        # 만료일은 프리셋이 건드리지 않음: 설정해 둔 만료일 유지 → A는 3일만 가능
        set_pass(page, 'A', expiry='2026-12-24')
        page.locator('.preset-btn[data-preset="pilates"]').click()
        page.wait_for_timeout(40)
        c.eq(page.locator('#expiryA').input_value(), '2026-12-24', '프리셋 클릭이 설정된 만료일을 유지')
        confirm(page)
        c.eq(txt(page, '#usableA'), '3회', '만료일 12/24 유지 시 A 실제 사용 3회')
        c.eq(txt(page, '#wastedA'), '17회', '만료일 유지 시 A 소멸 17회')
        c.eq(txt(page, '#realPerA'), '₩146,667', '440,000 ÷ 3 = ₩146,667')
        back(page)
        set_pass(page, 'A', expiry='')
        page.wait_for_timeout(40)

        # 필라테스 계산 검증(만료일 비움, 6일): A 440,000/20 → 73,333.33, B 250,000/10 → 41,666.67
        page.locator('.preset-btn[data-preset="pilates"]').click()
        page.wait_for_timeout(40)
        confirm(page)
        c.eq(txt(page, '#usableA'), '6회', '필라테스 A 6회 사용')
        c.eq(txt(page, '#wastedA'), '14회', '필라테스 A 14회 소멸')
        c.eq(txt(page, '#realPerA'), '₩73,333', '필라테스 A 진짜 회당가 ₩73,333')
        c.eq(txt(page, '#realPerB'), '₩41,667', '필라테스 B 진짜 회당가 ₩41,667')
        c.eq(txt(page, '#diffText'), 'A안보다 회당 ₩31,667 더 저렴', '필라테스 B 승 · 31,667 더 저렴')
        back(page)

        # 직접 수정 시 프리셋 활성 해제
        page.locator('#priceA').fill('450000')
        page.wait_for_timeout(40)
        c.eq(pstate(page)['presetKey'], None, '값 직접 수정 시 presetKey null')
        c.eq(page.locator('.preset-btn[aria-pressed="true"]').count(), 0, '활성 프리셋 칩 없음')

        # EN(USD)에서 프리셋 값이 USD 기준으로 채워짐
        choose_lang(page, 'en')
        wait_lang(page, 'en')
        page.locator('.preset-btn[data-preset="swim"]').click()
        page.wait_for_timeout(40)
        st = pstate(page)
        c.eq(st['currency'], 'USD', 'EN 통화 USD')
        c.eq(st['passes']['A']['name'], 'Swim 10-pass', 'EN 수영 프리셋 A 이름')
        c.eq(st['passes']['A']['price'], '120', 'EN 수영 프리셋 A 가격 $120')
        c.eq(st['passes']['B']['price'], '70', 'EN 수영 프리셋 B 가격 $70')
        confirm(page)
        c.eq(txt(page, '#realPerA'), '$20', 'EN 수영 A 6일 사용 → 120 ÷ 6 = $20')
        c.eq(txt(page, '#realPerB'), '$14', 'EN 수영 B 5회 모두 사용 → 70 ÷ 5 = $14')
        c.eq(txt(page, '#usableB'), '5 sessions', 'EN 수영 B 실제 사용 5 sessions')
        c.eq(txt(page, '#diffText'), 'Cheaper than A by $6 per visit', 'EN 수영 B 승 · $6 더 저렴')
        c.eq(errs, [], '프리셋 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t10_footer_and_dialogs(browser, c: Checks):
    """Step 2 자세히 보기 안: 면책 2줄 · 개인정보처리방침/이용약관/문의 다이얼로그 · EN 번역."""
    ctx, page, errs = open_page(browser)
    try:
        # Step 1 에서는 면책·법적 고지가 보이지 않음
        body1 = body_text(page)
        c.not_contains('단순 참고용 계산입니다', body1, 'Step 1 에는 면책 문구 비노출')
        c.eq(page.locator('.disclaimer').count(), 2, '면책 요소 2개 (Step 2 자세히 보기 안)')

        confirm(page)
        c.not_contains('단순 참고용 계산입니다', body_text(page), '접힌 자세히 보기에서는 면책 비노출')
        open_more(page)
        body = body_text(page)
        c.contains('단순 참고용 계산입니다. 환불·보강·홀딩 권리는 각 업체 계약서를 기준으로 합니다.', body, '면책 1 문구')
        c.contains('비공식 독립 도구 · 입력값을 따로 저장하는 서버는 없습니다.', body, '면책 2 문구')
        c.eq(page.locator('.disclaimer').count(), 2, '면책 2줄')
        for dlg_id, link_text, title_expected in [
            ('dlgPrivacy', '개인정보처리방침', '개인정보처리방침'),
            ('dlgTerms', '이용약관', '이용약관'),
            ('dlgContact', '문의', '문의'),
        ]:
            page.locator(f'[data-dialog="{dlg_id}"]').click()
            page.wait_for_timeout(60)
            c.ok(page.locator(f'#{dlg_id}').evaluate('el => el.open && el.matches(":modal")'), f'{dlg_id} 모달 열림')
            c.eq(txt(page, f'#{dlg_id} .dialog-title'), title_expected, f'{dlg_id} 제목')
            paras = page.locator(f'#{dlg_id} .dialog-body p').all_inner_texts()
            c.ok(len(paras) >= 1 and all(len(p.strip()) > 10 for p in paras), f'{dlg_id} 본문 문단 존재')
            if dlg_id == 'dlgPrivacy':
                c.ok(any('저장하는 서버는 없습니다' in p for p in paras), '개인정보처리방침: 저장 서버 없음 안내')
                c.ok(any('주소(URL)' in p and '호스팅 사업자' in p for p in paras), '개인정보처리방침: 주소에 담긴 조건 전달 안내')
                c.ok(any('연락처 전용 입력란' in p and '상품명만' in p and '민감정보' in p for p in paras),
                     '개인정보처리방침: 연락처 전용 입력란 없음 · 상품명만 · 민감정보 금지')
                c.ok(any('Referer' in p and '방문 기록' in p and '지워지지 않습니다' in p for p in paras),
                     '개인정보처리방침: URL·Referer·방문 기록은 지워지지 않음 경고')
                c.ok(any('되돌리기' in p and '메모리' in p for p in paras), '개인정보처리방침: 되돌리기는 화면 메모리에만')
            if dlg_id == 'dlgContact':
                href = page.locator(f'#{dlg_id} .dialog-body a').get_attribute('href')
                c.eq(href, 'https://github.com/supanu-a/pass-calendar/issues', '문의 다이얼로그 GitHub Issues 링크')
            page.locator(f'#{dlg_id} [data-close]').click()
            page.wait_for_timeout(60)
            c.ok(not page.locator(f'#{dlg_id}').evaluate('el => el.open'), f'{dlg_id} 닫기 버튼으로 닫힘')

        # ESC 닫기
        page.locator('[data-dialog="dlgTerms"]').click()
        page.wait_for_timeout(50)
        page.keyboard.press('Escape')
        page.wait_for_timeout(60)
        c.ok(not page.locator('#dlgTerms').evaluate('el => el.open'), 'ESC로 다이얼로그 닫힘')

        # EN 번역
        choose_lang(page, 'en')
        wait_lang(page, 'en')
        body_en = body_text(page)
        c.contains('For reference only. Refund, make-up, and hold rights follow each provider\'s contract.', body_en, 'EN 면책 1')
        c.contains('Unofficial independent tool · No server of ours stores what you enter.', body_en, 'EN 면책 2')
        page.locator('[data-dialog="dlgPrivacy"]').click()
        page.wait_for_timeout(60)
        c.eq(txt(page, '#dlgPrivacy .dialog-title'), 'Privacy policy', 'EN 개인정보 제목')
        en_paras = page.locator('#dlgPrivacy .dialog-body p').all_inner_texts()
        c.ok(any('contact-only' in p and 'sensitive' in p for p in en_paras), 'EN 개인정보: 연락처 전용 입력란·민감정보 금지')
        c.ok(any('Referer' in p and 'history' in p and 'access logs' in p for p in en_paras), 'EN 개인정보: Referer·기록 경고')
        page.locator('#dlgPrivacy [data-close]').click()
        c.eq(errs, [], '푸터·다이얼로그 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)

    # privacy.html 전문에도 같은 내용이 있어야 한다.
    pv = (SITE_DIR / 'privacy.html').read_text(encoding='utf-8')
    for kw in ('연락처 전용 입력란', '상품명만', '민감정보', 'an·bn', 'Referer', '방문 기록', '지워지지 않습니다', '되돌리기'):
        c.contains(kw, pv, f'privacy.html: {kw}')
    for kw in ('contact-only', 'referer', 'Undo'):
        c.ok(kw.lower() in pv.lower(), f'privacy.html EN/JA: {kw}')


def t11_pwa_static(browser, c: Checks):
    """PWA(매니페스트·아이콘·서비스 워커 캐시 v4-9-1·폰트) · hreflang/canonical/OG 메타 · _headers · README."""
    # --- manifest & icons over HTTP
    status, raw, _ = http_get(BASE + 'manifest.json')
    c.eq(status, 200, 'manifest.json HTTP 200')
    man = json.loads(raw.decode('utf-8'))
    c.contains('횟수권', man.get('name', ''), 'manifest name')
    c.eq(man.get('short_name'), '횟수권 A vs B', 'manifest short_name')
    c.eq(man.get('start_url'), './', 'manifest start_url 상대경로')
    c.eq(man.get('scope'), './', 'manifest scope 상대경로')
    c.eq(man.get('display'), 'standalone', 'manifest display standalone')
    c.eq(man.get('theme_color'), '#9FE870', 'manifest theme_color 애시드 그린')
    c.eq(man.get('background_color'), '#F5F8F0', 'manifest background_color 연그린 톤')
    icon_srcs = [i.get('src') for i in man.get('icons', [])]
    c.ok('icons/icon-192.png' in icon_srcs and 'icons/icon-512.png' in icon_srcs, 'manifest 아이콘 192·512 등록')
    c.ok(any(i.get('purpose') == 'maskable' for i in man.get('icons', [])), 'manifest maskable 아이콘')

    expect_sizes = {
        'icons/icon-192.png': (192, 192), 'icons/icon-512.png': (512, 512),
        'icons/apple-touch-icon.png': (180, 180),
        'icons/icon-maskable-192.png': (192, 192), 'icons/icon-maskable-512.png': (512, 512),
    }
    for rel, (w, h) in expect_sizes.items():
        st, data, _ = http_get(BASE + rel)
        ok_png = data[:8] == b'\x89PNG\r\n\x1a\n'
        c.ok(st == 200 and ok_png, f'{rel} HTTP 200 PNG')
        if ok_png:
            pw, ph = struct.unpack('>II', data[16:24])
            c.eq((pw, ph), (w, h), f'{rel} 크기 {w}×{h}')
    st, data, _ = http_get(BASE + 'icons/favicon.svg')
    c.ok(st == 200 and b'<svg' in data, 'favicon.svg HTTP 200')

    # --- 로컬 폰트 파일
    for rel in ['fonts/fonts.css', 'fonts/PretendardVariable.woff2', 'fonts/Inter-latin.woff2',
                'fonts/Inter-latin-ext.woff2']:
        st, data, _ = http_get(BASE + rel)
        ok_font = data.count(b'@font-face') == 3 if rel.endswith('.css') else data[:4] == b'wOF2' and len(data) > 1000
        c.ok(st == 200 and ok_font, f'{rel} HTTP {st} ({len(data)} bytes)')
    sw_txt = (SITE_DIR / 'sw.js').read_text(encoding='utf-8')
    c.contains("pass-calendar-v4-9-1", sw_txt, 'sw.js CACHE_NAME pass-calendar-v4-9-1')

    # --- 서비스 워커가 실제 등록되고 앱 셸(폰트 포함)을 사전 캐시하는지 (SW 허용 컨텍스트)
    ctx, page, errs = open_page(browser, block_sw=False)
    try:
        c.eq(page.locator('link[rel="manifest"]').get_attribute('href'), './manifest.json', 'HTML manifest 링크')
        c.eq(page.locator('link[rel="apple-touch-icon"]').get_attribute('href'), './icons/apple-touch-icon.png', 'HTML apple-touch-icon 링크')
        sw_info = page.evaluate("""() => navigator.serviceWorker.ready.then((reg) => new Promise((resolve) => {
            const done = () => resolve({
                scope: reg.scope, active: !!(reg.active && reg.active.state === 'activated')
            });
            if (reg.active && reg.active.state === 'activated') return done();
            const w = reg.installing || reg.waiting || reg.active;
            if (w) w.addEventListener('statechange', () => { if (w.state === 'activated') done(); });
            setTimeout(done, 4000);
        }))""")
        c.eq(sw_info['scope'], BASE, '서비스 워커 scope = 사이트 루트')
        c.ok(sw_info['active'], '서비스 워커 activated')
        cache_info = page.evaluate("""async () => {
            const keys = await caches.keys();
            const c = await caches.open('pass-calendar-v4-9-1');
            const reqs = await c.keys();
            return { keys, paths: reqs.map((r) => new URL(r.url).pathname).sort() };
        }""")
        c.ok('pass-calendar-v4-9-1' in cache_info['keys'], '캐시 pass-calendar-v4-9-1 생성')
        for need in ['/index.html', '/styles.css', '/app.js', '/i18n/ko.json', '/i18n/en.json', '/i18n/ja.json',
                     '/manifest.json', '/icons/icon-192.png', '/icons/icon-512.png',
                     '/fonts/fonts.css', '/fonts/PretendardVariable.woff2', '/fonts/Inter-latin.woff2',
                     '/fonts/Inter-latin-ext.woff2']:
            c.ok(need in cache_info['paths'], f'앱 셸 사전 캐시: {need}')

        # hreflang · canonical · 메타
        alts = page.eval_on_selector_all('link[rel="alternate"][hreflang]', 'els => els.map(e => [e.hreflang, e.href])')
        alt_map = {k: v for k, v in alts}
        for l in ('ko', 'en', 'ja'):
            c.eq(alt_map.get(l), PUBLIC_BASE + l + '/', f'hreflang {l}')
        c.eq(alt_map.get('x-default'), PUBLIC_BASE, 'hreflang x-default')
        c.eq(page.locator('link[rel="canonical"]').get_attribute('href'), PUBLIC_BASE, 'canonical URL')
        c.eq(page.locator('meta[name="theme-color"]').get_attribute('content'), '#9FE870', 'theme-color 메타 애시드 그린')
        c.eq(page.locator('meta[name="viewport"]').get_attribute('content').find('width=device-width') >= 0, True, 'viewport 메타')
        c.ok(page.title().startswith('횟수권 A vs B'), f'문서 제목 계약 ({page.title()!r})')
        c.ok(len(page.locator('meta[name="description"]').get_attribute('content') or '') > 30, 'meta description 존재')
        c.eq(page.locator('meta[property="og:title"]').get_attribute('content'), '횟수권 A vs B — 실제 회당가·달력 비교기', 'og:title')

        # SW 등록 오류 없음
        c.eq([e for e in errs if 'sw.js' in e.lower() or 'serviceworker' in e.lower()], [], '서비스 워커 등록 콘솔 오류 0')
        c.eq(errs, [], 'PWA 페이지 콘솔 오류 0')
    finally:
        safe_close(ctx)

    # --- 정적 파일 계약
    headers_txt = (SITE_DIR / '_headers').read_text(encoding='utf-8')
    for head in ('X-Content-Type-Options: nosniff', 'X-Frame-Options: DENY', 'Referrer-Policy:',
                 'Permissions-Policy:', 'Cache-Control: no-cache, must-revalidate'):
        c.contains(head, headers_txt, f'_headers: {head}')
    c.contains('/sw.js', headers_txt, '_headers: sw.js 캐시 제어')
    readme = (SITE_DIR / 'README.md').read_text(encoding='utf-8')
    for kw in ('Cloudflare Pages', 'ops/stage_dist.py', 'Build command', 'Build output directory', 'gh-pages', 'ops/publish_allowlist.txt'):
        c.contains(kw, readme, f'README: {kw}')
    for f in ('index.html', 'styles.css', 'app.js', 'manifest.json', 'sw.js', '_headers', 'build_i18n.py',
              'i18n/ko.json', 'i18n/en.json', 'i18n/ja.json', 'fonts/fonts.css', 'fonts/PretendardVariable.woff2'):
        c.ok((SITE_DIR / f).is_file(), f'필수 파일 존재: {f}')

    # i18n 키 구조 동일성 (ko 기준)
    ko = json.loads((SITE_DIR / 'i18n' / 'ko.json').read_text(encoding='utf-8'))
    for l in ('en', 'ja'):
        d = json.loads((SITE_DIR / 'i18n' / f'{l}.json').read_text(encoding='utf-8'))
        miss = sorted(set(ko.keys()) - set(d.keys()))
        extra = sorted(set(d.keys()) - set(ko.keys()))
        # 영어는 단수형(*One) 키 3개를 추가로 가진다 (1 sessions → 1 session 방지)
        extra_unexpected = [k for k in extra if not (l == 'en' and k.endswith('One'))]
        c.eq(miss, [], f'i18n {l} 누락 키 없음')
        c.eq(extra_unexpected, [], f'i18n {l} 예상 밖 추가 키 없음')
        if l == 'en':
            c.eq(sorted(extra), ['pass.usableValueOne', 'pass.wastedValueOne', 'schedule.availValueOne'], 'i18n en 단수형 키 3개')
        else:
            c.eq(len(d), len(ko), f'i18n {l} 키 개수 일치 ({len(ko)})')


def t12_build_i18n_script(browser, c: Checks):
    """선택 스크립트 build_i18n.py: 임시 사본에서 /ko/ /en/ /ja/ 정적 페이지 생성·영어 자동 로드 확인."""
    tmp = Path(tempfile.mkdtemp(prefix='pass-calendar-i18n-'))
    srv2 = None
    ctx = None
    try:
        site_copy = tmp / 'site'
        shutil.copytree(SITE_DIR, site_copy, ignore=shutil.ignore_patterns('dist-i18n', 'last-run.json', '__pycache__'))
        srv2, base2 = start_server(site_copy)
        proc = subprocess.run(
            [sys.executable, str(site_copy / 'build_i18n.py'), '--root', str(site_copy), '--out', str(site_copy), '--base-url', base2],
            capture_output=True, text=True, timeout=60,
        )
        c.eq(proc.returncode, 0, f'build_i18n.py 종료 코드 0 (stdout={proc.stdout[-120:]!r}, stderr={proc.stderr[-200:]!r})')
        for lang in ('ko', 'en', 'ja'):
            f = site_copy / lang / 'index.html'
            c.ok(f.is_file(), f'생성 파일 {lang}/index.html')
            if f.is_file():
                html_txt = f.read_text(encoding='utf-8')
                c.contains(f'<html lang="{lang}"', html_txt, f'{lang}/index.html html lang')
                c.contains('window.__PASS_BASE__ = "../"', html_txt, f'{lang}/index.html 상대 경로 base')
                c.contains(f'window.__PASS_FORCE_LANG__ = "{lang}"', html_txt, f'{lang}/index.html 강제 언어')
                c.contains('href="../styles.css"', html_txt, f'{lang}/index.html ../styles.css')
                c.contains('src="../app.js"', html_txt, f'{lang}/index.html ../app.js')
                c.contains(f'rel="canonical" href="{base2}{lang}/"', html_txt, f'{lang}/index.html canonical')

        # /en/ 페이지를 ko-KR 브라우저로 열어도 영어로 시작하는지
        kw = dict(viewport={'width': 390, 'height': 844}, locale='ko-KR', timezone_id='Asia/Seoul', service_workers='block')
        ctx = browser.new_context(**kw)
        page = ctx.new_page()
        errs = []
        page.on('console', lambda m: errs.append('console.' + m.type + ': ' + m.text) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
        page.goto(base2 + 'en/', wait_until='load')
        page.wait_for_selector('html.ready', timeout=10000)
        page.wait_for_timeout(100)
        c.eq(page.evaluate('document.documentElement.lang'), 'en', '/en/ 정적 페이지 영어 시작')
        c.eq(txt(page, '#scheduleTitle'), 'Schedule', '/en/ Schedule 라벨')
        c.eq(txt(page, '#confirmBtn'), 'See result', '/en/ See result 버튼')
        c.eq(page.locator('link[rel="canonical"]').get_attribute('href'), base2 + 'en/', '/en/ canonical')
        # 스타일시트 적용 (Wise 카드 radius 24px)
        radius = page.evaluate("getComputedStyle(document.querySelector('.card-sched')).borderTopLeftRadius")
        c.eq(radius, '24px', '/en/ stylesheet 적용 (카드 radius 24px)')
        pin_6days(page)
        confirm(page)
        c.eq(txt(page, '#realPerA'), '$40', '/en/ USD $40')
        back(page)
        # 페이지 내 언어 전환도 동작 (헤더 메뉴)
        choose_lang(page, 'ko')
        wait_lang(page, 'ko')
        c.eq(txt(page, '#scheduleTitle'), '일정', '/en/ 페이지에서 KO 전환 동작')
        c.eq(errs, [], '/en/ 정적 페이지 콘솔 오류 0')
    finally:
        if ctx is not None:
            safe_close(ctx)
        if srv2 is not None:
            srv2.shutdown()
            srv2.server_close()
        shutil.rmtree(tmp, ignore_errors=True)


def t13_layout_screenshots(browser, c: Checks):
    """390×844 모바일 / 1280×800 데스크톱: Step 1·Step 2 가로 스크롤 0, 레이아웃, ₩ 글리프, 콘솔 오류 0, 스크린샷."""
    SHOT_DIR.mkdir(parents=True, exist_ok=True)

    # ================= Desktop 1280×800 (PC 2단: 풀폭 sticky 상단 바 + 왼쪽 입력 / 오른쪽 sticky 실시간 결과) =================
    ctx, page, errs = open_page(browser, width=1280, height=800, dpr=1, locale='ko-KR')
    try:
        metrics = page.evaluate("""() => ({
            sw: document.documentElement.scrollWidth, iw: window.innerWidth,
            bw: document.body.scrollWidth, sh: document.documentElement.scrollHeight, ih: window.innerHeight,
            bodyBg: getComputedStyle(document.body).backgroundColor,
        })""")
        c.ok(metrics['sw'] <= metrics['iw'], f'데스크톱 1280 Step1 가로 스크롤 없음 (scrollWidth {metrics["sw"]} ≤ {metrics["iw"]})')
        c.ok(metrics['bw'] <= metrics['iw'], '데스크톱 1280 Step1 body 가로 넘침 없음')
        c.eq(metrics['bodyBg'], 'rgb(245, 248, 240)', '데스크톱 바탕 연그린 #F5F8F0')

        head = page.evaluate("""() => { const el = document.querySelector('.app-head'); const cs = getComputedStyle(el); const b = el.getBoundingClientRect();
            return { pos: cs.position, h: Math.round(b.height), w: Math.round(b.width) }; }""")
        c.eq(head['pos'], 'sticky', '데스크톱 상단 바 sticky')
        c.eq(head['w'], 1280, '데스크톱 상단 바 풀폭')
        c.eq(head['h'], 56, '데스크톱 상단 바 높이 56px')

        # 760px 이상의 440px 휴대폰 프레임 해체
        app_cs = page.evaluate("""() => { const cs = getComputedStyle(document.getElementById('app')); const b = document.getElementById('app').getBoundingClientRect();
            return { w: Math.round(b.width), radius: cs.borderTopLeftRadius, shadow: cs.boxShadow }; }""")
        c.eq(app_cs['w'], 1280, '데스크톱 프레임 해체 — 풀폭 1280')
        c.eq(app_cs['radius'], '0px', '데스크톱 프레임 둥근 모서리 0')
        c.eq(app_cs['shadow'], 'none', '데스크톱 프레임 그림자 없음')

        s1 = page.locator('#step1').bounding_box()
        s2 = page.locator('#step2').bounding_box()
        c.ok(s1 and s1['width'] > 600, f'데스크톱 왼쪽 입력 컬럼 넓음 ({s1 and s1["width"]})')
        c.ok(s2 and 440 <= s2['width'] <= 500, f'데스크톱 오른쪽 결과 패널 476px ({s2 and s2["width"]})')
        c.ok(s1 and s2 and s2['x'] >= s1['x'] + s1['width'], '데스크톱 좌우 2단 배치')
        st = page.evaluate("""() => { const cs = getComputedStyle(document.getElementById('step2'));
            return { pos: cs.position, top: cs.top, maxH: cs.maxHeight, oy: cs.overflowY }; }""")
        c.eq(st['pos'], 'sticky', '데스크톱 결과 패널 sticky')
        c.eq(st['top'], '68px', '데스크톱 결과 패널 top 68px')
        c.eq(st['maxH'], '720px', '데스크톱 결과 패널 max-height calc(100vh - 80px)')
        c.eq(st['oy'], 'auto', '데스크톱 결과 패널 내부 스크롤')
        c.ok(page.locator('#step2').is_visible(), '데스크톱: 클릭 없이 결과 패널 표시')
        c.eq(page.locator('#step2').get_attribute('hidden'), None, '데스크톱: 결과 패널 항상 렌더(실시간)')
        c.eq(txt(page, '#resultBig'), '₩30,000', '데스크톱: 첫 화면부터 기본 결과 표시 (A 10회 300,000)')

        # 입력 변경 → 버튼 클릭 없이 실시간 결과 갱신 (A 600,000 → 회당 60,000 → B ₩40,000 승)
        page.locator('#priceA').fill('600000')
        page.wait_for_timeout(150)
        c.eq(txt(page, '#resultBig'), '₩40,000', '데스크톱: 입력 즉시 결과 갱신')
        c.eq(step(page), 'input', '데스크톱: 버튼 없이 실시간(step input 유지)')
        page.locator('#priceA').fill('300000')
        page.wait_for_timeout(150)
        c.eq(txt(page, '#resultBig'), '₩30,000', '데스크톱: 값 되돌리면 결과 복귀')

        # Step 1: 달력·입력 카드, CTA
        cta_box = page.locator('#confirmBtn').bounding_box()
        c.ok(cta_box and cta_box['y'] + cta_box['height'] <= 800, '데스크톱 확인 버튼이 뷰포트 안')
        cta_r = page.evaluate("""() => { const b = document.querySelector('#confirmBtn').getBoundingClientRect(); const cs = getComputedStyle(document.querySelector('#confirmBtn')); return { bg: cs.backgroundColor, radius: cs.borderTopLeftRadius, h: b.height }; }""")
        c.eq(cta_r['bg'], 'rgb(159, 232, 112)', '확인 버튼 애시드 그린 배경')
        c.eq(cta_r['radius'], '999px', '확인 버튼 알약형 radius')
        c.ok(cta_r['h'] >= 48, f'확인 버튼 높이 충분 ({cta_r["h"]:.1f}px)')

        page.screenshot(path=str(SHOT_DIR / 'wise-desktop-step1.png'))
        c.ok((SHOT_DIR / 'wise-desktop-step1.png').stat().st_size > 20000, 'wise-desktop-step1.png 저장')

        # Step 2
        confirm(page)
        page.wait_for_timeout(350)
        m2 = page.evaluate("""() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth,
            sh: document.documentElement.scrollHeight, big: document.querySelector('#resultBig').getBoundingClientRect().toJSON(),
            bigFont: getComputedStyle(document.querySelector('#resultBig')).fontSize,
            bigColor: getComputedStyle(document.querySelector('#resultBig')).color,
            bannerBg: getComputedStyle(document.querySelector('#diffBanner')).backgroundColor })""")
        c.ok(m2['sw'] <= m2['iw'], '데스크톱 1280 Step2 가로 스크롤 없음')
        c.eq(m2['bigFont'], '54px', '데스크톱 대형 숫자 54px')
        c.eq(m2['bigColor'], 'rgb(22, 51, 0)', '대형 숫자 잉크 #163300')
        c.eq(m2['bannerBg'], 'rgb(226, 246, 213)', '차이 배너 연민트 #E2F6D5')
        c.ok(page.locator('#step1').is_visible(), '데스크톱: 확인 후에도 입력 단 유지')
        page.screenshot(path=str(SHOT_DIR / 'wise-desktop-step2.png'))
        c.ok((SHOT_DIR / 'wise-desktop-step2.png').stat().st_size > 20000, 'wise-desktop-step2.png 저장')
        open_more(page)
        page.wait_for_timeout(250)
        sw3 = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw3[0] <= sw3[1], '데스크톱 Step2 자세히 보기 펼침 가로 스크롤 없음')
        panel_scroll = page.evaluate("""() => { const p = document.getElementById('step2');
            return { scrollable: p.scrollHeight > p.clientHeight + 1, sh: p.scrollHeight, ch: p.clientHeight }; }""")
        c.ok(panel_scroll['scrollable'], f'데스크톱: 자세히 보기 펼치면 결과 패널 내부 스크롤 ({panel_scroll["sh"]}>{panel_scroll["ch"]})')
        page.screenshot(path=str(SHOT_DIR / 'wise-desktop-step2-details.png'), full_page=True)

        # EN / JA 데스크톱 (2단 동시 노출 — 다시 입력 없이 언어 전환)
        choose_lang(page, 'en')
        wait_lang(page, 'en')
        sw_en = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw_en[0] <= sw_en[1], f'데스크톱 1280 EN 가로 스크롤 없음 ({sw_en[0]} ≤ {sw_en[1]})')
        c.eq(txt(page, '#scheduleTitle'), 'Schedule', '데스크톱 EN 라벨')
        page.screenshot(path=str(SHOT_DIR / 'wise-desktop-step1-en.png'))
        sw_en2 = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw_en2[0] <= sw_en2[1], '데스크톱 1280 EN Step2 가로 스크롤 없음')
        page.screenshot(path=str(SHOT_DIR / 'wise-desktop-step2-en.png'))
        choose_lang(page, 'ja')
        wait_lang(page, 'ja')
        sw_ja = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw_ja[0] <= sw_ja[1], f'데스크톱 1280 JA 가로 스크롤 없음 ({sw_ja[0]} ≤ {sw_ja[1]})')
        page.screenshot(path=str(SHOT_DIR / 'wise-desktop-step1-ja.png'))
        choose_lang(page, 'ko')
        wait_lang(page, 'ko')
        c.eq(errs, [], '데스크톱 레이아웃 콘솔 오류 0')
    finally:
        safe_close(ctx)

    # ================= Mobile 390×844 =================
    ctx, page, errs = open_page(browser, width=390, height=844, dpr=2, locale='ko-KR', mobile=True)
    try:
        pin_6days(page)
        metrics = page.evaluate("""() => ({
            sw: document.documentElement.scrollWidth, iw: window.innerWidth,
            bw: document.body.scrollWidth, sh: document.documentElement.scrollHeight, ih: window.innerHeight,
            appBg: getComputedStyle(document.querySelector('#app')).backgroundColor,
            appRadius: getComputedStyle(document.querySelector('#app')).borderTopLeftRadius,
        })""")
        c.ok(metrics['sw'] <= metrics['iw'], f'모바일 390 Step1 가로 스크롤 없음 (scrollWidth {metrics["sw"]} ≤ {metrics["iw"]})')
        c.ok(metrics['bw'] <= metrics['iw'], '모바일 390 Step1 body 가로 넘침 없음')
        c.ok(metrics['sh'] <= 846, f'모바일 390×844 Step1 한 화면에 들어옴 (실측 높이 {metrics["sh"]})')
        c.eq(metrics['appBg'], 'rgb(245, 248, 240)', '모바일 배경 연그린 #F5F8F0')
        c.eq(metrics['appRadius'], '0px', '모바일은 풀블리드(라운드 없음)')

        # 카드 radius 24px·그림자
        card_style = page.evaluate("""() => { const cs = getComputedStyle(document.querySelector('.card-sched')); return { r: cs.borderTopLeftRadius, shadow: cs.boxShadow }; }""")
        c.eq(card_style['r'], '24px', '모바일 카드 radius 24px')
        c.ok(card_style['shadow'] != 'none', '모바일 카드 은은한 그림자')

        # 달력 셀·요일 칩 터치 크기
        cell_box = page.locator('.cal-day.ok').first.bounding_box()
        c.ok(cell_box is not None and cell_box['width'] >= 36 and cell_box['height'] >= 30,
             f'모바일 달력 가능일 셀 크기 충분 (실측 {cell_box["width"]:.1f}×{cell_box["height"]:.1f})')
        wd_box = page.locator('.weekday-btn').first.bounding_box()
        c.ok(wd_box is not None and wd_box['width'] >= 36 and wd_box['height'] >= 34,
             f'모바일 요일 버튼 크기 충분 (실측 {wd_box["width"]:.1f}×{wd_box["height"]:.1f})')
        cta_box = page.locator('#confirmBtn').bounding_box()
        c.ok(cta_box is not None and cta_box['y'] + cta_box['height'] <= 844, '모바일 확인 버튼이 844 뷰포트 안')
        # 프레임 밖으로 넘치는 요소 없음
        overflow_items = page.evaluate("""() => {
            const bad = [];
            document.querySelectorAll('#step1 input, #step1 .card, #confirmBtn, .app-head *').forEach((el) => {
                const r = el.getBoundingClientRect();
                if (r.width > 0 && (r.left < -1 || r.right > window.innerWidth + 1)) bad.push(el.id || el.className);
            });
            return bad;
        }""")
        c.eq(overflow_items, [], '모바일 Step1 요소가 뷰포트 밖으로 넘치지 않음')

        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-step1.png'))
        c.ok((SHOT_DIR / 'wise-mobile-step1.png').stat().st_size > 20000, 'wise-mobile-step1.png 저장')

        # Step 2
        confirm(page)
        page.wait_for_timeout(350)
        m2 = page.evaluate("""() => { const big = document.querySelector('#resultBig');
            return { sw: document.documentElement.scrollWidth, iw: window.innerWidth,
              sh: document.documentElement.scrollHeight, ih: window.innerHeight,
              bigFont: getComputedStyle(big).fontSize, bigText: big.textContent,
              bigScrollW: big.scrollWidth, bigClientW: big.clientWidth,
              bigColor: getComputedStyle(big).color,
              bannerBg: getComputedStyle(document.querySelector('#diffBanner')).backgroundColor,
              bannerRadius: getComputedStyle(document.querySelector('#diffBanner')).borderTopLeftRadius }; }""")
        c.ok(m2['sw'] <= m2['iw'], f'모바일 390 Step2 가로 스크롤 없음 (scrollWidth {m2["sw"]} ≤ {m2["iw"]})')
        c.eq(m2['bigFont'], '56px', '모바일 대형 숫자 56px')
        c.eq(m2['bigText'], '₩40,000', '모바일 대형 숫자 ₩40,000')
        c.ok(m2['bigScrollW'] <= m2['bigClientW'] + 1, f'모바일 대형 숫자 잘림 없음 ({m2["bigScrollW"]} ≤ {m2["bigClientW"]})')
        c.eq(m2['bigColor'], 'rgb(22, 51, 0)', '대형 숫자 잉크 #163300')
        c.eq(m2['bannerBg'], 'rgb(226, 246, 213)', '차이 배너 연민트 #E2F6D5')
        c.eq(m2['bannerRadius'], '20px', '차이 배너 radius 20px')

        # ₩ 글리프: Inter 800 로드·표시 확인
        glyph = page.evaluate("""async () => {
            await document.fonts.ready;
            const faces = await document.fonts.load('800 56px Inter', '₩40,000');
            const cs = getComputedStyle(document.querySelector('#resultBig'));
            return { loadedFaces: faces.length, check: document.fonts.check('800 56px Inter', '₩40,000'),
                     fontFamily: cs.fontFamily, text: document.querySelector('#resultBig').textContent };
        }""")
        c.ok(glyph['loadedFaces'] >= 1, f"Inter 800 폰트 로드 ({glyph['loadedFaces']})")
        c.ok(glyph['check'] is True, "Inter 800 로 '₩40,000' 글리프 사용 가능 (두부 없음)")
        c.contains('Inter', glyph['fontFamily'], '대형 숫자 폰트 스택 Inter')
        c.ok(glyph['text'].startswith('₩'), '대형 숫자가 ₩ 로 시작')
        # Pretendard 로드 확인
        pret = page.evaluate("async () => { await document.fonts.ready; const f = await document.fonts.load('700 16px Pretendard', '횟수권 비교'); return { n: f.length, check: document.fonts.check('700 16px Pretendard', '횟수권 비교') }; }")
        c.ok(pret['n'] >= 1 and pret['check'] is True, 'Pretendard 한글 폰트 로드')

        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-step2.png'))
        c.ok((SHOT_DIR / 'wise-mobile-step2.png').stat().st_size > 20000, 'wise-mobile-step2.png 저장')

        # 자세히 보기 펼침
        open_more(page)
        page.wait_for_timeout(250)
        sw_d = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw_d[0] <= sw_d[1], '모바일 Step2 자세히 보기 펼침 가로 스크롤 없음')
        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-step2-details.png'), full_page=True)
        # 다시 입력으로 Step 1 복귀
        back(page)
        c.ok(page.locator('#step1').is_visible(), '모바일 다시 입력 → Step 1 복귀')

        # 모바일 EN / JA 가로 넘침 없음 (Step 1·Step 2)
        choose_lang(page, 'en')
        wait_lang(page, 'en')
        sw_en = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw_en[0] <= sw_en[1], f'모바일 390 EN Step1 가로 스크롤 없음 ({sw_en[0]} ≤ {sw_en[1]})')
        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-step1-en.png'))
        confirm(page)
        page.wait_for_timeout(350)
        sw_en2 = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw_en2[0] <= sw_en2[1], f'모바일 390 EN Step2 가로 스크롤 없음 ({sw_en2[0]} ≤ {sw_en2[1]})')
        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-step2-en.png'))
        back(page)
        choose_lang(page, 'ja')
        wait_lang(page, 'ja')
        sw_ja = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw_ja[0] <= sw_ja[1], f'모바일 390 JA Step1 가로 스크롤 없음 ({sw_ja[0]} ≤ {sw_ja[1]})')
        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-step1-ja.png'))
        confirm(page)
        page.wait_for_timeout(350)
        sw_ja2 = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw_ja2[0] <= sw_ja2[1], f'모바일 390 JA Step2 가로 스크롤 없음 ({sw_ja2[0]} ≤ {sw_ja2[1]})')
        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-step2-ja.png'))
        c.eq(errs, [], '모바일 레이아웃 콘솔 오류 0')
    finally:
        safe_close(ctx)

    # 필수 4장 존재 확인
    for name in ('wise-mobile-step1.png', 'wise-mobile-step2.png', 'wise-desktop-step1.png', 'wise-desktop-step2.png'):
        p = SHOT_DIR / name
        c.ok(p.is_file() and p.stat().st_size > 20000, f'필수 스크린샷 존재: {name}')


def t14_two_step_transition(browser, c: Checks):
    """2스텝 전환: Step 1 입력 → 확인 → Step 2 표시 → ← 다시 입력 → Step 1 복귀·입력값 유지·재확인 시 갱신."""
    ctx, page, errs = open_page(browser, width=390, height=844, dpr=2, locale='ko-KR', mobile=True)
    try:
        # 초기: Step 1 만 보이고 결과는 숨김
        c.eq(step(page), 'input', '초기 스텝 input')
        c.ok(page.locator('#step1').is_visible(), '초기 Step 1 노출')
        c.ok(page.locator('#step2').is_hidden(), '초기 Step 2 숨김')
        c.eq(txt(page, '#stepTag'), '1 / 2', '초기 단계 표시 1 / 2')
        c.ok(page.locator('#resultBig').is_hidden(), '초기 대형 숫자 숨김')
        c.ok(page.locator('#diffBanner').is_hidden(), '초기 차이 배너 숨김')
        c.ok(page.locator('#backBtn').is_hidden(), '초기 다시 입력 버튼 숨김')
        c.ok(page.locator('#confirmBtn').is_visible(), '초기 확인 버튼 노출')

        # Step 1 에 설명문·긴 고지문 없음
        b1 = body_text(page)
        for forbidden_text in ('단순 참고용 계산입니다', '비공식 독립 도구', '개인정보처리방침', '이용약관'):
            c.not_contains(forbidden_text, b1, f'Step 1 에 {forbidden_text} 비노출')

        # 값 입력 후 확인
        set_dates(page, '2026-12-22', '2026-12-27')
        c.eq(txt(page, '.avail-main'), '가능 6일', '기간 설정 후 가능 6일')
        confirm(page)

        c.eq(step(page), 'result', '확인 클릭 → 스텝 result')
        c.eq(txt(page, '#stepTag'), '2 / 2', 'Step 2 단계 표시 2 / 2')
        c.ok(page.locator('#step1').is_hidden(), 'Step 2 에서 Step 1 숨김')
        c.ok(page.locator('#step2').is_visible(), 'Step 2 결과 화면 표시')
        c.eq(page.locator('#confirmBtn').is_hidden(), True, 'Step 2 에서 확인 버튼 숨김')
        c.eq(page.evaluate('document.querySelector("#app").dataset.step'), 'result', '앱 데이터 스텝 result')
        # 스크롤 상단으로 이동
        c.eq(page.evaluate('window.scrollY'), 0, 'Step 2 진입 시 스크롤 최상단')
        # 핵심 결과 즉시 표시
        c.eq(txt(page, '#resultWinner'), 'B안 · 회당', 'Step 2 승자 요약')
        c.eq(txt(page, '#resultBig'), '₩40,000', 'Step 2 초대형 숫자 ₩40,000')
        c.eq(txt(page, '#diffText'), 'A안보다 회당 ₩10,000 더 저렴', 'Step 2 차이 한 줄 배너')
        c.ok(page.locator('#backBtn').is_visible(), 'Step 2 다시 입력 버튼 노출')
        c.contains('다시 입력', txt(page, '#backBtn'), '다시 입력 버튼 라벨')
        # 첫 화면에 세부 정보는 접혀 있음
        c.ok(page.locator('#detailsPanel').evaluate('el => !el.open'), 'Step 2 진입 시 자세히 보기 접힘')
        c.ok(page.locator('#detailsPanel summary').is_visible(), '자세히 보기 요약 노출')
        b2 = body_text(page)
        c.not_contains('단순 참고용 계산입니다', b2, 'Step 2 첫 화면에 면책 비노출(접힘)')
        c.not_contains('손익분기', b2, 'Step 2 첫 화면에 손익분기 비노출(접힘)')
        # Step 2 에서 입력값 유지
        st2 = pstate(page)
        c.eq(st2['start'], '2026-12-22', 'Step 2 상태 시작일 유지')
        c.eq(st2['end'], '2026-12-27', 'Step 2 상태 종료일 유지')
        c.eq(st2['passes']['A']['price'], '300000', 'Step 2 상태 A 가격 유지')

        # ← 다시 입력 → Step 1 복귀 · 입력값 유지
        back(page)
        c.eq(step(page), 'input', '다시 입력 클릭 → 스텝 input')
        c.eq(txt(page, '#stepTag'), '1 / 2', 'Step 1 단계 표시 1 / 2')
        c.ok(page.locator('#step1').is_visible(), 'Step 1 복귀 표시')
        c.ok(page.locator('#step2').is_hidden(), 'Step 1 복귀 시 Step 2 숨김')
        c.eq(page.locator('#startDate').input_value(), '2026-12-22', '복귀 후 시작일 입력값 유지')
        c.eq(page.locator('#endDate').input_value(), '2026-12-27', '복귀 후 종료일 입력값 유지')
        c.eq(page.locator('#priceA').input_value(), '300,000', '복귀 후 A 가격 입력값 유지')
        c.eq(page.locator('#countA').input_value(), '10', '복귀 후 A 횟수 입력값 유지')
        c.eq(page.locator('#priceB').input_value(), '240,000', '복귀 후 B 가격 입력값 유지')
        c.eq(txt(page, '.avail-main'), '가능 6일', '복귀 후 가능일 표시 유지')

        # 값 수정 후 재확인 → 결과 갱신
        page.locator('#priceA').fill('360000')  # 360,000 ÷ 6 = 60,000 → B 40,000 승, 차이 20,000
        page.wait_for_timeout(40)
        confirm(page)
        c.eq(txt(page, '#resultBig'), '₩40,000', '재확인 대형 숫자 ₩40,000')
        c.eq(txt(page, '#diffText'), 'A안보다 회당 ₩20,000 더 저렴', '재확인 차이 배너 20,000 갱신')
        c.eq(txt(page, '#realPerA'), '₩60,000', '재확인 A 회당가 ₩60,000 갱신')
        back(page)
        c.eq(page.locator('#priceA').input_value(), '360,000', '다시 복귀해도 수정값 유지')

        # 2스텝 모두에서 언어 메뉴 접근 가능
        c.ok(page.locator('#langMenuBtn').is_visible(), 'Step 1 헤더 언어 메뉴 버튼 노출')
        confirm(page)
        c.ok(page.locator('#langMenuBtn').is_visible(), 'Step 2 헤더 언어 메뉴 버튼 노출')
        open_menu(page)
        c.ok(page.locator('#langMenu .lang-btn[data-lang="en"]').is_visible(), '언어 메뉴 열림(EN)')
        page.keyboard.press('Escape')
        page.wait_for_timeout(80)
        c.ok(page.locator('#langMenu').is_hidden(), 'ESC 로 언어 메뉴 닫힘')
        # 다시 입력은 입력값과 무관하게 항상 Step 1
        back(page)
        c.eq(step(page), 'input', '두 번째 다시 입력도 Step 1 복귀')
        no_nan_check(c, page, '2스텝 전환')
        c.eq(errs, [], '2스텝 전환 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t15_date_format_iso(browser, c: Checks):
    """한국어·일본어 화면 날짜 yyyy-mm-dd 통일 · 영어는 네이티브 유지 · 값·aria 동기화."""
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    ctx, page, errs = open_page(browser, width=390, height=844, dpr=2, locale='ko-KR', mobile=True)
    try:
        set_dates(page, '2026-12-22', '2026-12-27')
        c.eq(txt(page, '#startDateText'), '2026-12-22', 'KO 시작일 표시 yyyy-mm-dd')
        c.eq(txt(page, '#endDateText'), '2026-12-27', 'KO 종료일 표시 yyyy-mm-dd')
        c.ok(page.locator('#startDateText').is_visible(), 'KO 날짜 텍스트 표시')
        c.ok(page.locator('#endDateText').is_visible(), 'KO 종료일 텍스트 표시')
        c.contains('iso', attr(page, '[data-date-field]', 'class') or '', 'KO date-field iso 클래스')
        c.eq(page.locator('#startDate').input_value(), '2026-12-22', '시작일 input 값 유지')
        c.eq(page.locator('#endDate').input_value(), '2026-12-27', '종료일 input 값 유지')
        for sel in ('#startDateText', '#endDateText'):
            tt = txt(page, sel)
            c.ok('/' not in tt and '.' not in tt, f'{sel} 미국식 구분자 없음 ({tt})')
        # 달력 셀 aria-label 도 ISO
        c.contains('2026-12-22', attr(page, '.cal-day[data-date="2026-12-22"]', 'aria-label') or '', '달력 셀 aria-label ISO 날짜')
        # 빈 만료일은 YYYY-MM-DD 플레이스홀더 (접힌 상태에서도 텍스트는 동기화됨)
        c.eq(txt(page, '#expiryAText'), 'YYYY-MM-DD', '빈 만료일 플레이스홀더 YYYY-MM-DD')
        c.contains('is-empty', attr(page, '#expiryAText', 'class') or '', '빈 만료일 is-empty 클래스')
        # 만료일 입력 → yyyy-mm-dd 표시
        open_opts(page)
        page.locator('#expiryA').fill('2026-12-24')
        page.wait_for_timeout(60)
        c.eq(txt(page, '#expiryAText'), '2026-12-24', 'KO 만료일 표시 yyyy-mm-dd')
        c.not_contains('is-empty', attr(page, '#expiryAText', 'class') or '', '값이 있으면 is-empty 아님')
        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-390-step1-optopen.png'))
        c.ok((SHOT_DIR / 'wise-mobile-390-step1-optopen.png').stat().st_size > 20000, '390 추가 설정 펼침 스크린샷 저장')
        close_opts(page)
        # 날짜 변경 → 표시 갱신
        page.locator('#startDate').fill('2027-01-05')
        page.wait_for_timeout(60)
        c.eq(txt(page, '#startDateText'), '2027-01-05', '시작일 변경 시 표시 갱신')
        c.eq(txt(page, '#endDateText'), '2027-01-05', '종료일 자동 보정 표시 갱신')
        # 영어: 네이티브 로케일 표시 유지 (커스텀 텍스트 숨김)
        choose_lang(page, 'en')
        wait_lang(page, 'en')
        c.not_contains('iso', attr(page, '[data-date-field]', 'class') or '', 'EN date-field iso 해제')
        c.ok(page.locator('#startDateText').is_hidden(), 'EN 커스텀 날짜 텍스트 숨김')
        c.ok(page.locator('#startDate').is_visible(), 'EN 네이티브 날짜 입력 노출')
        c.eq(page.locator('#startDate').input_value(), '2027-01-05', 'EN 전환 후 시작일 값 유지')
        # 일본어: 다시 yyyy-mm-dd
        choose_lang(page, 'ja')
        wait_lang(page, 'ja')
        c.contains('iso', attr(page, '[data-date-field]', 'class') or '', 'JA date-field iso 클래스')
        c.eq(txt(page, '#startDateText'), '2027-01-05', 'JA 날짜 표시 yyyy-mm-dd')
        choose_lang(page, 'ko')
        wait_lang(page, 'ko')
        c.eq(txt(page, '#startDateText'), '2027-01-05', 'KO 복귀 날짜 표시 유지')
        c.eq(errs, [], '날짜 형식 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t16_touch_targets(browser, c: Checks):
    """모바일 터치 타깃 확대 (달력 셀·요일·종목 칩·날짜 입력·추가 설정·탭 등) · 440px 뷰포트."""
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    ctx, page, errs = open_page(browser, width=390, height=844, dpr=2, locale='ko-KR', mobile=True)
    try:
        def bbox(sel):
            return page.locator(sel).first.bounding_box()

        cell = bbox('.cal-day.ok')
        c.ok(cell is not None and cell['height'] >= 40 and cell['width'] >= 40,
             f'달력 셀 터치 타깃 ≥ 40px (실측 {cell["width"]:.1f}×{cell["height"]:.1f})')
        wd = bbox('.weekday-btn')
        c.ok(wd is not None and wd['height'] >= 40 and wd['width'] >= 40,
             f'요일 버튼 ≥ 40px (실측 {wd["width"]:.1f}×{wd["height"]:.1f})')
        pr = bbox('.preset-btn')
        c.ok(pr is not None and pr['height'] >= 40 and pr['width'] >= 40,
             f'종목 칩 ≥ 40px (실측 {pr["width"]:.1f}×{pr["height"]:.1f})')
        df = bbox('.date-field')
        c.ok(df is not None and df['height'] >= 40,
             f'날짜 입력 터치 영역 ≥ 40px (실측 높이 {df["height"]:.1f})')
        df2 = page.locator('.date-field').nth(1).bounding_box()
        c.ok(df2 is not None and df2['height'] >= 40, f'종료일 입력 터치 영역 ≥ 40px ({df2["height"]:.1f})')
        op = bbox('#optFold summary')
        c.ok(op is not None and op['height'] >= 40 and op['width'] >= 40,
             f'추가 설정 요약 ≥ 40px (실측 {op["width"]:.1f}×{op["height"]:.1f})')
        nav = bbox('#calPrev')
        c.ok(nav is not None and nav['height'] >= 40 and nav['width'] >= 40,
             f'달력 월 이동 버튼 ≥ 40px (실측 {nav["width"]:.1f}×{nav["height"]:.1f})')
        lg = bbox('#langMenuBtn')
        c.ok(lg is not None and lg['height'] >= 36 and lg['width'] >= 40,
             f'언어 메뉴 버튼 ≥ 36px (실측 {lg["width"]:.1f}×{lg["height"]:.1f})')
        cta = bbox('#confirmBtn')
        c.ok(cta is not None and cta['height'] >= 48, f'확인 버튼 높이 48px↑ ({cta["height"]:.1f})')
        # 추가 설정 패널 안: 주당 최대·만료일 44px
        open_opts(page)
        cap = bbox('#weeklyCap')
        exp = bbox('#expiryA')
        c.ok(cap is not None and cap['height'] >= 44, f'주당 최대 입력 44px↑ ({cap["height"]:.1f})')
        c.ok(exp is not None and exp['height'] >= 44, f'만료일 입력 44px↑ ({exp["height"]:.1f})')
        close_opts(page)
        # 440px 모바일 뷰포트: 가로 스크롤 0 · 터치 크기 유지 · 스크린샷
        page.set_viewport_size({'width': 440, 'height': 844})
        page.wait_for_timeout(120)
        sw = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw[0] <= sw[1], f'440px 가로 스크롤 없음 ({sw[0]} ≤ {sw[1]})')
        cell440 = bbox('.cal-day.ok')
        c.ok(cell440 is not None and cell440['height'] >= 40 and cell440['width'] >= 44,
             f'440px 달력 셀 ≥ 44px ({cell440["width"]:.1f}×{cell440["height"]:.1f})')
        open_opts(page)
        page.wait_for_timeout(100)
        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-440-step1-optopen.png'))
        c.ok((SHOT_DIR / 'wise-mobile-440-step1-optopen.png').stat().st_size > 20000, '440 추가 설정 펼침 스크린샷 저장')
        close_opts(page)
        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-440-step1.png'))
        # Step 2 자세히 보기 펼침 상태 440 스크린샷
        confirm(page)
        page.wait_for_timeout(300)
        open_more(page)
        page.wait_for_timeout(200)
        sw2 = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw2[0] <= sw2[1], '440px Step2 자세히 보기 펼침 가로 스크롤 없음')
        page.screenshot(path=str(SHOT_DIR / 'wise-mobile-440-step2-details.png'), full_page=True)
        c.ok((SHOT_DIR / 'wise-mobile-440-step2-details.png').stat().st_size > 20000, '440 자세히 보기 스크린샷 저장')
        c.eq(errs, [], '터치 타깃 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t17_optional_settings_fold(browser, c: Checks):
    """추가 설정 접이식: 기본 접힘 · 펼치면 주당 최대/만료일 · 계산 반영 · URL/localStorage 복원."""
    ctx, page, errs = open_page(browser, width=390, height=844, dpr=2, locale='ko-KR', mobile=True)
    try:
        c.eq(page.locator('#optFold').evaluate('el => el.open'), False, '추가 설정 기본 접힘')
        c.ok(page.locator('#optPanel').is_hidden(), '추가 설정 패널 기본 숨김')
        c.ok(page.locator('#weeklyCap').is_hidden(), '접힌 상태에서 주당 최대 숨김')
        c.ok(page.locator('#expiryA').is_hidden(), '접힌 상태에서 만료일 숨김')
        b1 = body_text(page)
        c.not_contains('주당 최대', b1, '접힌 첫 화면에 주당 최대 비노출')
        c.not_contains('만료일', b1, '접힌 첫 화면에 만료일 비노출')
        # 펼치기
        page.locator('#optFold summary').click()
        page.wait_for_timeout(100)
        c.eq(page.locator('#optFold').evaluate('el => el.open'), True, '추가 설정 펼침')
        c.ok(page.locator('#optPanel').is_visible(), '추가 설정 패널 노출')
        c.ok(page.locator('#weeklyCap').is_visible() and page.locator('#expiryA').is_visible(), '주당 최대·만료일 노출')
        c.eq(txt(page, '#optFold summary'), '추가 설정', '추가 설정 요약 문구')
        sw = page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')
        c.ok(sw[0] <= sw[1], f'펼친 상태 가로 스크롤 없음 ({sw[0]} ≤ {sw[1]})')
        # 접기
        page.locator('#optFold summary').click()
        page.wait_for_timeout(100)
        c.ok(page.locator('#optPanel').is_hidden(), '다시 접으면 패널 숨김')
        c.eq(page.locator('#optFold').evaluate('el => el.open'), False, '추가 설정 접힘')
        # 펼쳐서 값 설정: 12-22~12-27 · 주당 2 · A 만료 12-24
        set_dates(page, '2026-12-22', '2026-12-27')
        open_opts(page)
        page.locator('#weeklyCap').fill('2')
        page.locator('#expiryA').fill('2026-12-24')
        page.wait_for_timeout(60)
        st = pstate(page)
        c.eq(st['cap'], 2, '주당 최대 2 상태')
        c.eq(st['passes']['A']['expiry'], '2026-12-24', 'A 만료일 2026-12-24 상태')
        c.eq(txt(page, '.avail-main'), '가능 2일', '주당 2회 × 1주 = 가능 2일')
        url = page.evaluate('window.PassCalc.getShareUrl()')
        c.contains('cap=2', url, '공유 URL cap=2')
        c.contains('ae=2026-12-24', url, '공유 URL ae=2026-12-24')
        # 계산 반영: A 300,000÷2=150,000 · B 240,000÷2=120,000 → B 승 30,000
        confirm(page)
        c.eq(txt(page, '#usableA'), '2회', 'A 실제 사용 2회 (주당 제한)')
        c.eq(txt(page, '#realPerA'), '₩150,000', 'A 300,000÷2 = ₩150,000')
        c.eq(txt(page, '#realPerB'), '₩120,000', 'B 240,000÷2 = ₩120,000')
        c.eq(txt(page, '#diffText'), 'A안보다 회당 ₩30,000 더 저렴', 'B 승 ₩30,000 더 저렴')
        back(page)
        c.eq(page.locator('#weeklyCap').input_value(), '2', '복귀 후 주당 최대 값 유지')
        c.eq(page.locator('#expiryA').input_value(), '2026-12-24', '복귀 후 만료일 값 유지')
        # localStorage 복원: 쿼리 없는 새 페이지
        p2 = ctx.new_page()
        p2_errs = []
        p2.on('pageerror', lambda e: p2_errs.append(str(e)))
        p2.goto(BASE, wait_until='load')
        p2.wait_for_selector('html.ready', timeout=10000)
        p2.wait_for_timeout(100)
        st2 = pstate(p2)
        c.eq(st2['cap'], 2, 'localStorage 복원 주당 최대 2')
        c.eq(st2['passes']['A']['expiry'], '2026-12-24', 'localStorage 복원 A 만료일')
        c.eq(st2['start'], '2026-12-22', 'localStorage 복원 시작일')
        c.eq(st2['end'], '2026-12-27', 'localStorage 복원 종료일')
        c.eq(p2_errs, [], '복원 페이지 예외 0')
        p2.close()
        c.eq(errs, [], '추가 설정 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t18_mobile_back_history(browser, c: Checks):
    """모바일 뒤로가기(2 / 2 → 1 / 2) · 앞으로가기 · ← 다시 입력 버튼 동선."""
    ctx, page, errs = open_page(browser, width=390, height=844, dpr=2, locale='ko-KR', mobile=True)
    try:
        set_dates(page, '2026-12-22', '2026-12-27')
        confirm(page)
        c.eq(step(page), 'result', '확인 후 결과 화면')
        # 브라우저 뒤로가기 → Step 1
        page.go_back()
        page.wait_for_function("window.PassCalc.getStep() === 'input'", timeout=4000)
        page.wait_for_timeout(80)
        c.eq(step(page), 'input', '브라우저 뒤로가기 → Step 1')
        c.ok(page.locator('#step1').is_visible() and page.locator('#step2').is_hidden(), '뒤로가기 후 Step 1 표시')
        c.eq(page.locator('#startDate').input_value(), '2026-12-22', '뒤로가기 후 입력값 유지')
        c.eq(txt(page, '#stepTag'), '1 / 2', '뒤로가기 후 단계 표시 1 / 2')
        # 앞으로가기 → 결과 화면 유지
        page.go_forward()
        page.wait_for_function("window.PassCalc.getStep() === 'result'", timeout=4000)
        page.wait_for_timeout(80)
        c.eq(step(page), 'result', '앞으로가기 → 결과 화면')
        c.eq(txt(page, '#resultBig'), '₩40,000', '앞으로가기 결과 유지 ₩40,000')
        page.go_back()
        page.wait_for_function("window.PassCalc.getStep() === 'input'", timeout=4000)
        page.wait_for_timeout(60)
        # 수정 → 재확인 → UI 다시 입력 버튼
        page.locator('#priceA').fill('360000')
        page.wait_for_timeout(40)
        confirm(page)
        c.eq(txt(page, '#diffText'), 'A안보다 회당 ₩20,000 더 저렴', '수정 후 재확인 결과 갱신')
        back(page)
        c.eq(step(page), 'input', 'UI 다시 입력 → Step 1')
        c.eq(page.locator('#priceA').input_value(), '360,000', '다시 입력 후 수정값 유지')
        no_nan_check(c, page, '뒤로가기')
        c.eq(errs, [], '뒤로가기 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)

# --------------------------------------------------------------------------- v4
def t19_wording(browser, c: Checks):
    """손익분기 불가 이유 · 기한 내 못 씀 문구 (KO/EN/JA)."""
    ctx, page, errs = open_page(browser)
    try:
        set_dates(page, '2026-12-22', '2026-12-27')  # 6일 → A 4회 남음
        confirm(page)
        open_more(page)
        expected = {
            'ko': ('일정상 불가 · 2회 더', '기한 내 못 씀', ['소멸', '사용해야', '기간 안에는 본전 불가']),
            'en': ("Can't break even on this schedule · 2 more", 'not used by expiry',
                   ['unused', 'needs 8 visits', "Break-even isn't possible in this period"]),
            'ja': ('日程内では元が取れません · あと2回', '期限内に使えない分', ['失効', '回で', '期間内の損益分岐はできません']),
        }
        for lang, (be, waste, banned) in expected.items():
            if lang != 'ko':
                choose_lang(page, lang)
                wait_lang(page, lang)
            c.eq(txt(page, '#breakevenText'), be, f'{lang} 본전 불가 문구')
            c.contains(waste, txt(page, '#cardA'), f'{lang} A 행 못 쓰는 횟수 표현')
            body = body_text(page)
            for word in banned:
                c.not_contains(word, body, f'{lang} 이전 표현 없음')
        choose_lang(page, 'ko')
        wait_lang(page, 'ko')
        # 진 쪽의 포함 횟수가 본전 횟수보다 적으면 횟수권 한도 안내
        back(page)
        set_pass(page, 'A', count=6, price=300000)
        set_pass(page, 'B', count=6, price=240000)
        confirm(page)
        open_more(page)
        c.eq(txt(page, '#breakevenText'), '횟수권 한도상 불가 · 2회 더', '횟수가 모자란 경우')
        c.eq(errs, [], '문구 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t20_default_period(browser, c: Checks):
    """기본 예시 기간 90일 · 프리셋은 기간을 바꾸지 않음 · 저장된 입력 우선."""
    ctx, page, errs = open_page(browser)
    try:
        st = pstate(page)
        start = datetime.fromisoformat(st['start']).date()
        c.eq(start, datetime.now(KST).date(), '시작일은 오늘')
        c.eq(st['end'], (start + timedelta(days=89)).isoformat(), '종료일은 오늘+89일')
        c.eq(txt(page, '.avail-main'), '가능 90일', '가능 90일')
        for key in ['pilates', 'swim', 'tutor', 'craft', 'pt']:
            page.locator(f'.preset-btn[data-preset="{key}"]').click()
            now = pstate(page)
            c.eq((now['start'], now['end']), (st['start'], st['end']), f'{key} 프리셋은 기간 유지')
        confirm(page)
        c.eq(txt(page, '#resultBig'), '₩30,000', '90일 기본값: A 30,000원/회')
        c.contains('is-winner', attr(page, '#cardA', 'class') or '', '90일 기본값: A 우세')
        back(page)
        short = (start + timedelta(days=13)).isoformat()
        set_dates(page, st['start'], short)
        page.goto(BASE, wait_until='load')
        page.wait_for_selector('html.ready')
        c.eq(pstate(page)['end'], short, '직접 바꾼 기간은 저장값 유지')
        c.eq(errs, [], '기본 기간 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


class _RedirectIndexHandler(_QuietHandler):
    """Cloudflare Pages 처럼 /index.html 을 / 로 리다이렉트한다."""

    def do_GET(self):  # noqa: N802
        if self.path.split('?')[0] == '/index.html':
            self.send_response(308)
            self.send_header('Location', '/')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        super().do_GET()


def t22_canonical_and_hub(browser, c: Checks):
    """대표 주소(CF Pages) 메타 · robots/sitemap · 푸터 허브 링크 · 리다이렉트 환경 오프라인."""
    ctx, page, errs = open_page(browser, width=390, height=844, mobile=True)
    try:
        c.eq(attr(page, 'meta[property="og:url"]', 'content'), PUBLIC_BASE, 'og:url')
        c.eq(attr(page, 'link[rel="canonical"]', 'href'), PUBLIC_BASE, 'canonical')
        alts = dict(page.eval_on_selector_all(
            'link[rel="alternate"][hreflang]', 'els => els.map(e => [e.hreflang, e.getAttribute("href")])'))
        c.eq(alts, {'ko': PUBLIC_BASE + 'ko/', 'en': PUBLIC_BASE + 'en/',
                    'ja': PUBLIC_BASE + 'ja/', 'x-default': PUBLIC_BASE}, 'hreflang 4종')
        for name in ['index.html', 'sitemap.xml', 'robots.txt', 'build_i18n.py']:
            text = (SITE_DIR / name).read_text(encoding='utf-8')
            c.not_contains('supanu-a.github.io', text, f'{name} 에 이전 대표 주소 없음')
        for name in ['robots.txt', 'sitemap.xml']:
            status, data, _ = http_get(BASE + name)
            c.eq(status, 200, f'{name} HTTP 200')
            c.contains(PUBLIC_BASE, data.decode('utf-8'), f'{name} CF 주소 포함')
        root = ET.fromstring((SITE_DIR / 'sitemap.xml').read_bytes())
        ns = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9', 'x': 'http://www.w3.org/1999/xhtml'}
        c.eq([e.text for e in root.findall('s:url/s:loc', ns)],
             [PUBLIC_BASE, PUBLIC_BASE + 'ko/', PUBLIC_BASE + 'en/', PUBLIC_BASE + 'ja/']
             + [PUBLIC_BASE + s + '/' for s in SEO_SUBPAGES] + [PUBLIC_BASE + 'privacy'], 'sitemap URL 12개')
        c.eq([e.text for e in root.findall('s:url/s:lastmod', ns)], ['2026-12-28'] * 12,
             'sitemap lastmod')
        for u in root.findall('s:url', ns)[:4]:
            c.eq({e.get('hreflang'): e.get('href') for e in u.findall('x:link', ns)}, alts,
                 f'sitemap {u.find("s:loc", ns).text} hreflang 4종')
        c.eq({e.get('hreflang'): e.get('href') for e in root.findall('s:url/x:link', ns)}, alts, 'sitemap hreflang')
        for u in root.findall('s:url', ns)[4:]:
            c.eq(u.findall('x:link', ns), [], f'sitemap {u.find("s:loc", ns).text} 서브페이지 hreflang 없음')
        g = page.request.get(BASE + GSC_FILE)
        c.eq(g.status, 200, 'GSC 인증 파일 200')
        c.eq(g.text(), GSC_BODY, 'GSC 인증 파일 본문')
        red = (SITE_DIR / '_redirects').read_text(encoding='utf-8')
        c.contains(f'/{GSC_FILE} /google958add09e59c6094.txt 200', red, '_redirects: GSC 인증 파일 200 프록시')
        for internal in ('/CLAUDE.md', '/README.md', '/build_i18n.py', '/docs/*', '/ops/*', '/tests/*'):
            c.not_contains(internal, red, f'_redirects: 내부 문서 규칙 없음({internal}) — allowlist 산출물 제외')
        allow_txt = (SITE_DIR / 'ops' / 'publish_allowlist.txt').read_text(encoding='utf-8')
        for internal in ('CLAUDE.md', 'README.md', 'build_i18n.py', 'docs/', 'ops/', 'tests/'):
            c.ok(all(not ln.strip().startswith(internal) for ln in allow_txt.splitlines()),
                 f'publish_allowlist: 내부 경로 없음({internal})')
        c.eq(attr(page, 'meta[property="og:image"]', 'content'), PUBLIC_BASE + 'og-image.png', 'og:image')
        for s in SEO_SUBPAGES:
            r = page.request.get(BASE + f'{s}/')
            sub = r.text() if r.status == 200 else ''
            c.eq(r.status, 200, f'/{s}/ 200')
            c.ok('noindex' not in sub, f'/{s}/ noindex 없음')
            c.eq(re.findall(r'<meta name="robots"', sub), [], f'/{s}/ robots 메타 없음')
            c.eq(re.findall(r'<link rel="canonical" href="([^"]+)"', sub), [PUBLIC_BASE + s + '/'], f'/{s}/ canonical')

        confirm(page)
        open_more(page)
        link = page.locator('.detail-legal a.hub-link')
        c.eq(link.get_attribute('href'), 'https://tools-123.pages.dev', '허브 링크 href')
        c.eq(link.get_attribute('target'), '_blank', '허브 링크 target')
        c.eq(link.get_attribute('rel'), 'noopener noreferrer', '허브 링크 rel')
        guides = page.locator('.detail-legal .guide-links a')
        c.eq([a.get_attribute('href') for a in guides.all()], [f'./{s}/' for s in SEO_SUBPAGES] + ['./privacy'], '가이드·개인정보 링크 8개')
        for i in range(guides.count()):
            b = guides.nth(i).bounding_box()
            c.ok(b['height'] >= 44, f'가이드 링크 {i + 1} 터치 높이 44px 이상')
        c.eq(page.request.get(BASE + 'privacy').status, 200, '/privacy 200')
        for lang, label in [('ko', '다른 계산기 보기'), ('en', 'More tools'), ('ja', '他の計算ツール')]:
            choose_lang(page, lang)
            wait_lang(page, lang)
            open_more(page)
            link.scroll_into_view_if_needed()
            c.ok(link.is_visible(), f'{lang} 허브 링크 보임')
            c.eq(txt(page, '.hub-link'), label, f'{lang} 허브 라벨')
            c.ok(link.bounding_box()['height'] >= 44, f'{lang} 허브 터치 높이 44px 이상')
        c.eq(errs, [], '대표 주소·허브 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)

    srv = _Server(('127.0.0.1', 0), functools.partial(_RedirectIndexHandler, directory=str(SITE_DIR)))
    url = f'http://127.0.0.1:{srv.server_address[1]}/'
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ctx = browser.new_context(locale='ko-KR', timezone_id='Asia/Seoul')
    stopped = False
    try:
        page = ctx.new_page()
        page.goto(url)
        page.wait_for_function('!!navigator.serviceWorker.controller')
        srv.shutdown()
        srv.server_close()
        stopped = True
        page.reload()
        page.wait_for_selector('html.ready', timeout=8000)
        c.eq(txt(page, '#stepTag'), '1 / 2', '/index.html 리다이렉트 환경: 첫 방문 직후 오프라인 열기')
    finally:
        safe_close(ctx)
        if not stopped:
            srv.shutdown()
            srv.server_close()


class _PagesLikeHandler(http.server.SimpleHTTPRequestHandler):
    """GitHub Pages 처럼 HTTP 캐시(max-age=600)를 허용한다."""

    def log_message(self, fmt, *args):  # noqa: D401
        pass

    def end_headers(self):
        self.send_header('Cache-Control', 'max-age=600')
        super().end_headers()


def _build_site(dst: Path, version: str, old_cache: str | None = None):
    """현재 사이트를 복사해 version 표식을 단다. old_cache 를 주면 v3 방식의 이전 배포로 만든다."""
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(SITE_DIR, dst, ignore=shutil.ignore_patterns('tests', '.git', 'docs', 'dist-i18n'))
    app = (dst / 'app.js').read_text(encoding='utf-8')
    if old_cache:
        # v3 는 Inter 를 굵기별 파일 8개로 배포했다(내용은 지금의 두 파일과 같음).
        for w in (500, 600, 700, 800):
            for part in ('latin', 'latin-ext'):
                shutil.copyfile(dst / 'fonts' / f'Inter-{part}.woff2', dst / 'fonts' / f'Inter-{w}-{part}.woff2')
        sw = (HERE / 'fixtures' / 'sw-v3-patch.js').read_text(encoding='utf-8')
        (dst / 'sw.js').write_text(sw.replace('pass-calendar-v3-patch', old_cache), encoding='utf-8')
        app, n = re.subn(r"navigator\.serviceWorker\.addEventListener\('controllerchange'",
                         "(function () {})('controllerchange'", app)
        assert n == 1
    (dst / 'app.js').write_text(app + f"\nwindow.__VER = '{version}';\n", encoding='utf-8')
    # 배포마다 파일 시각이 달라지도록 해 304 재사용을 막는다.
    stamp = time.time() + {'old': -3600, 'new': 0, 'next': 3600}[version]
    for f in dst.rglob('*'):
        os.utime(f, (stamp, stamp))


def _wait_ver(page, version: str) -> bool:
    end = time.time() + 15
    while time.time() < end:
        try:
            if page.evaluate('window.__VER') == version and page.evaluate(
                    "document.documentElement.classList.contains('ready')"):
                return True
        except Exception:  # 새로고침 중
            pass
        page.wait_for_timeout(100)
    return False


def _cache_keys(page) -> list:
    return sorted(page.evaluate('caches.keys()'))


def _upgrade_case(browser, c: Checks, old_cache: str):
    tmp = Path(tempfile.mkdtemp(prefix='passcal-sw-'))
    site = tmp / 'site'
    _build_site(site, 'old', old_cache)
    srv = _Server(('127.0.0.1', 0), functools.partial(_PagesLikeHandler, directory=str(site)))
    url = f'http://127.0.0.1:{srv.server_address[1]}/'
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ctx = browser.new_context(locale='ko-KR', timezone_id='Asia/Seoul')
    stopped = False
    try:
        page = ctx.new_page()
        loads: list = []
        page.on('load', lambda _p: loads.append(1))
        page.goto(url)
        page.evaluate('navigator.serviceWorker.ready.then(() => true)')
        page.wait_for_function('!!navigator.serviceWorker.controller')
        page.reload()
        c.ok(_wait_ver(page, 'old'), f'{old_cache}: 이전 버전이 SW 제어 중')
        page.evaluate("caches.open('other-app-v1')")
        c.eq(_cache_keys(page), sorted(['other-app-v1', old_cache]), f'{old_cache}: 구 캐시 존재')

        _build_site(site, 'new')
        loads.clear()
        page.goto(url)
        c.ok(_wait_ver(page, 'new'), f'{old_cache}: 첫 진입에서 새 버전 표시')
        page.wait_for_timeout(2500)
        settled = len(loads)
        page.wait_for_timeout(1500)
        c.eq(len(loads), settled, f'{old_cache}: 새로고침 반복 없음')
        c.ok(settled <= 3, f'{old_cache}: 진입+다시 열기 {settled}회 이내(3)')
        c.eq(_cache_keys(page), sorted(['other-app-v1', 'pass-calendar-v4-9-1']),
             f'{old_cache}: 구 캐시 삭제 · 다른 앱 캐시 유지')
        loads.clear()
        page.reload()
        c.ok(_wait_ver(page, 'new'), f'{old_cache}: 새로고침에도 새 버전')
        page.wait_for_timeout(1500)
        c.eq(len(loads), 1, f'{old_cache}: 수동 새로고침 1회만 로드')

        # 앱 문서가 아닌 이동이 index.html 캐시를 덮어쓰지 않는다.
        other = ctx.new_page()
        other.goto(url + 'README.md')
        other.close()

        srv.shutdown()
        srv.server_close()
        stopped = True
        page.reload()
        c.ok(_wait_ver(page, 'new'), f'{old_cache}: 오프라인(서버 중단)에서도 새 버전 열림')
        c.eq(txt(page, '#stepTag'), '1 / 2', f'{old_cache}: 오프라인 화면 정상')
    finally:
        safe_close(ctx)
        if not stopped:
            srv.shutdown()
            srv.server_close()
        shutil.rmtree(tmp, ignore_errors=True)


def t21_sw_upgrade(browser, c: Checks):
    """이전 SW 캐시 → v4 교체, controllerchange 1회 새로고침, 첫 방문 무새로고침."""
    for old_cache in ['pass-calendar-v3-patch', 'pass-calendar-v2-wise']:
        _upgrade_case(browser, c, old_cache)

    # 첫 방문은 새로고침하지 않고, v4 → 다음 버전은 app.js 가 1회만 새로고침한다.
    tmp = Path(tempfile.mkdtemp(prefix='passcal-sw-'))
    site = tmp / 'site'
    _build_site(site, 'new')
    srv = _Server(('127.0.0.1', 0), functools.partial(_PagesLikeHandler, directory=str(site)))
    url = f'http://127.0.0.1:{srv.server_address[1]}/'
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ctx = browser.new_context(locale='ko-KR', timezone_id='Asia/Seoul')
    try:
        page = ctx.new_page()
        loads: list = []
        page.on('load', lambda _p: loads.append(1))
        page.goto(url)
        page.wait_for_function('!!navigator.serviceWorker.controller')
        page.wait_for_timeout(2000)
        c.eq(len(loads), 1, '첫 방문은 새로고침 없음')
        c.eq(page.evaluate("sessionStorage.getItem('pc.swReloaded')"), None, '첫 방문 가드 키 없음')

        page.reload()
        _wait_ver(page, 'new')
        _build_site(site, 'next')
        sw = site / 'sw.js'
        sw.write_text(sw.read_text(encoding='utf-8').replace("'pass-calendar-v4-9-1'", "'pass-calendar-v4-9-1-next'"),
                      encoding='utf-8')
        loads.clear()
        page.evaluate('navigator.serviceWorker.getRegistration().then((r) => r.update())')
        c.ok(_wait_ver(page, 'next'), 'controllerchange 후 다음 버전 자동 표시')
        page.wait_for_timeout(2000)
        c.eq(len(loads), 1, '자동 새로고침 정확히 1회')
        c.eq(page.evaluate("sessionStorage.getItem('pc.swReloaded')"), '1', '세션 가드 기록')
        c.eq(_cache_keys(page), ['pass-calendar-v4-9-1-next'], '이전 v4 캐시 삭제')
    finally:
        safe_close(ctx)
        srv.shutdown()
        srv.server_close()
        shutil.rmtree(tmp, ignore_errors=True)


# --------------------------------------------------------------------------- v4.3
OLD_BREAKEVEN = ['기간 안에는 본전 불가', "Break-even isn't possible in this period", '期間内の損益分岐はできません']
BREAKEVEN_TEXT = {
    'ko': ('횟수권 한도상 불가', '일정상 불가'),
    'en': ("Can't break even within the pass's sessions", "Can't break even on this schedule"),
    'ja': ('回数上限では元が取れません', '日程内では元が取れません'),
}


def t23_breakeven_reasons(browser, c: Checks):
    """손익분기 실패 이유 분리: 횟수권 한도(n > 구매) vs 일정(사용 < n ≤ 구매)."""
    ctx, page, errs = open_page(browser)
    try:
        def case(label, expected, start=None, end=None, a=None, b=None, exclude=None):
            """Step 1 에서 값을 바꾸고 결과를 확인. expected=None 이면 손익분기 숨김."""
            if step(page) == 'result':
                back(page)
            if start:
                set_dates(page, start, end)
            if a:
                set_pass(page, 'A', **a)
            if b:
                set_pass(page, 'B', **b)
            if exclude:
                goto_month(page, exclude[:7])
                click_cal(page, exclude)
            confirm(page)
            open_more(page)
            hidden = page.locator('#breakevenSec').evaluate('e => e.hidden')
            if expected is None:
                c.ok(hidden, f'{label}: 손익분기 숨김')
            else:
                c.ok(not hidden, f'{label}: 손익분기 표시')
                c.eq(txt(page, '#breakevenText'), expected, label)

        def languages(label, index, more):
            for lang, suffix in [('ko', f'{more}회 더'), ('en', f'{more} more'), ('ja', f'あと{more}回')]:
                choose_lang(page, lang)
                wait_lang(page, lang)
                open_more(page)
                c.eq(txt(page, '#breakevenText'), f'{BREAKEVEN_TEXT[lang][index]} · {suffix}', f'{lang} {label}')
                for old in OLD_BREAKEVEN:
                    c.not_contains(old, body_text(page), f'{lang} 이전 통합 문구 없음')
            choose_lang(page, 'ko')
            wait_lang(page, 'ko')

        case('90일 기본 예시: 한도상', '횟수권 한도상 불가 · 2회 더')
        languages('한도상 불가', 0, 2)

        case('6일: 일정상', '일정상 불가 · 2회 더', '2026-12-22', '2026-12-27')
        languages('일정상 불가', 1, 2)

        case('본전 8 == 구매 8', '일정상 불가 · 3회 더', '2026-12-22', '2027-01-04',
             b={'count': 8, 'price': 240000, 'expiry': '2026-12-26'})
        case('본전 8 == 구매 7+1', '횟수권 한도상 불가 · 1회 더', b={'count': 7})

        case('만료일 29일 포함 8일 → 동률', None, b={'count': 8, 'expiry': '2026-12-29'})
        case('만료일 28일 7일', '일정상 불가 · 1회 더', b={'expiry': '2026-12-28'})
        case('만료일이 시작 전 → 계산 불가', None, b={'expiry': '2026-12-21'})
        case('만료일 29일 + 제외 1일', '일정상 불가 · 1회 더', b={'expiry': '2026-12-29'}, exclude='2026-12-29')

        case('윤년 3일', '일정상 불가 · 1회 더', '2028-02-28', '2028-03-01',
             a={'count': 10, 'price': 300000, 'expiry': ''}, b={'count': 8, 'price': 240000, 'expiry': ''})
        case('윤년 A 만료 2/29', '일정상 불가 · 2회 더', a={'expiry': '2028-02-29'})
        case('윤년 A 만료 시작 전', None, a={'expiry': '2028-02-27'})

        case('동률', None, '2026-12-22', '2026-12-27',
             a={'count': 10, 'price': 300000, 'expiry': ''}, b={'count': 10, 'price': 300000, 'expiry': ''})

        for lang, (limit, sched) in BREAKEVEN_TEXT.items():
            data = json.loads((SITE_DIR / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
            c.eq(data.get('details.breakevenLimit'), limit, f'{lang} breakevenLimit 값')
            c.eq(data.get('details.breakevenSchedule'), sched, f'{lang} breakevenSchedule 값')
            c.ok('details.breakevenImpossible' not in data, f'{lang} 이전 키 없음')
        c.not_contains('breakevenImpossible', (SITE_DIR / 'app.js').read_text(encoding='utf-8'), 'app.js 이전 키 참조 없음')
        c.contains("const CACHE_NAME = 'pass-calendar-v4-9-1'", (SITE_DIR / 'sw.js').read_text(encoding='utf-8'), 'sw.js 캐시명')
        c.eq(errs, [], '손익분기 이유 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)


def t24_lang_pages_free_tie_404(browser, c: Checks):
    """v4.4: /ko/ /en/ /ja/ 정적 언어 페이지 · 무료 승자 손익분기 · 표시 단위 미만 동률 · 404.html."""
    # --- 정적 언어 페이지: 원본 HTML 메타
    for lang, loc in [('ko', 'ko_KR'), ('en', 'en_US'), ('ja', 'ja_JP')]:
        status, data, _ = http_get(BASE + lang + '/')
        html_txt = data.decode('utf-8')
        c.eq(status, 200, f'/{lang}/ HTTP 200')
        c.contains(f'<html lang="{lang}"', html_txt, f'/{lang}/ html lang')
        c.contains(f'rel="canonical" href="{PUBLIC_BASE}{lang}/"', html_txt, f'/{lang}/ canonical 자기 자신')
        c.contains(f'property="og:url" content="{PUBLIC_BASE}{lang}/"', html_txt, f'/{lang}/ og:url')
        c.contains(f'property="og:locale" content="{loc}"', html_txt, f'/{lang}/ og:locale')
        for alt in ('ko', 'en', 'ja'):
            c.contains(f'hreflang="{alt}" href="{PUBLIC_BASE}{alt}/"', html_txt, f'/{lang}/ hreflang {alt}')
        c.contains(f'hreflang="x-default" href="{PUBLIC_BASE}"', html_txt, f'/{lang}/ hreflang x-default')
        title = json.loads((SITE_DIR / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))['meta.title']
        c.contains(html.escape(title), html_txt, f'/{lang}/ 원본 title')
        if lang != 'ko':
            c.ok(not re.search('[\uac00-\ud7a3]', re.sub(r'<!--.*?-->', '', html_txt, flags=re.S)),
                 f'/{lang}/ 원본 HTML 에 한국어 없음(미리 렌더링)')
    # 저장소에 커밋된 언어 페이지가 build_i18n.py 결과와 같은지
    tmp = Path(tempfile.mkdtemp(prefix='pc-i18n-sync-'))
    try:
        subprocess.run([sys.executable, str(SITE_DIR / 'build_i18n.py'), '--root', str(SITE_DIR), '--out', str(tmp)],
                       check=True, capture_output=True)
        for lang in ('ko', 'en', 'ja'):
            c.eq((tmp / lang / 'index.html').read_text(encoding='utf-8'),
                 (SITE_DIR / lang / 'index.html').read_text(encoding='utf-8'), f'/{lang}/ 빌드 결과와 동일')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # --- /en/ 은 저장된 언어와 상관없이 영어로 열린다
    ctx, page, errs = open_page(browser, url=BASE + 'en/')
    try:
        wait_lang(page, 'en')
        c.eq(pstate(page)['lang'], 'en', '/en/ 첫 진입 en')
        page.evaluate("localStorage.setItem('passcalc.lang', 'ja')")
        page.goto(BASE + 'en/', wait_until='load')
        page.wait_for_selector('html.ready', timeout=10000)
        c.eq(pstate(page)['lang'], 'en', '/en/ 은 저장된 ja 보다 우선')
        c.ok(page.locator('#resultBig').count() == 1, '/en/ 앱 로드(상대경로 자산)')
        c.eq(errs, [], '/en/ 콘솔 오류 0')
    finally:
        safe_close(ctx)

    # --- 무료 승자 · 표시 단위 미만 동률
    ctx, page, errs = open_page(browser)
    try:
        pin_6days(page)
        set_pass(page, 'A', price=0, count=3)
        set_pass(page, 'B', price=50000, count=3)
        confirm(page)
        open_more(page)
        c.ok(not page.locator('#breakevenSec').evaluate('e => e.hidden'), '무료 승자: 손익분기 줄 표시')
        c.eq(txt(page, '#breakevenText'), '무료라 비교 불가', '무료 승자 문구')
        c.not_contains('Infinity', body_text(page), 'Infinity 비노출')
        back(page)
        set_pass(page, 'A', price=60001, count=6)
        set_pass(page, 'B', price=60000, count=6)
        confirm(page)
        c.eq(txt(page, '#diffText'), '동률', '회당 0.17원 차이 → 동률')
        back(page)
        set_pass(page, 'A', price=60006, count=6)
        confirm(page)
        c.ne(txt(page, '#diffText'), '동률', '회당 1원 차이 → 승자 있음')
        c.eq(errs, [], '무료·동률 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)
    for lang, text in [('ko', '무료라 비교 불가'), ('en', "Free, so there's no break-even to compare"),
                       ('ja', '無料のため比較できません')]:
        data = json.loads((SITE_DIR / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
        c.eq(data.get('details.breakevenFree'), text, f'{lang} breakevenFree 값')

    # --- 404.html
    nf = (SITE_DIR / '404.html').read_text(encoding='utf-8')
    c.contains('name="robots" content="noindex"', nf, '404.html noindex')
    for lang in ('ko', 'en', 'ja'):
        c.contains(f'href="{PUBLIC_BASE}{lang}/"', nf, f'404.html → /{lang}/ 링크')


# --------------------------------------------------------------------------- v4.9.1
def t25_clear_undo_and_narrow(browser, c: Checks):
    """모바일 '입력값 지우기' 오탭 복구(되돌리기 토스트) · 320px EN/KO/JA 버튼 겹침·잘림 0."""
    # --- 390×844 KO: 지우기 → 토스트 → 되돌리기 → 값·저장 복원
    ctx, page, errs = open_page(browser, width=390, height=844, dpr=2, locale='ko-KR', mobile=True)
    try:
        set_pass(page, 'A', name='테스트권 A', price=123000, count=8)
        set_pass(page, 'B', name='테스트권 B', price=99000, count=4)
        page.wait_for_timeout(80)
        saved_before = page.evaluate("localStorage.getItem('passcalc.inputs')")
        c.ok(saved_before is not None and '테스트권 A' in saved_before, '입력 변경 → localStorage 저장')
        c.ok(not page.locator('#clearToast').is_visible(), '처음에는 되돌리기 토스트 숨김')

        page.locator('#clearInputsBtn').click()
        page.wait_for_timeout(120)
        c.eq(page.locator('#nameA').input_value(), '', '지우기: nameA 비움')
        c.eq(page.locator('#priceA').input_value(), '', '지우기: priceA 비움')
        c.eq(page.locator('#countB').input_value(), '', '지우기: countB 비움')
        c.eq(page.evaluate("localStorage.getItem('passcalc.inputs')"), None, '지우기: 저장값 삭제')
        c.ok(page.locator('#clearToast').is_visible(), '지우기 직후 되돌리기 토스트 표시')
        c.eq(txt(page, '#clearToast .toast-text'), '입력값을 지웠어요', '토스트 문구 KO')
        c.eq(txt(page, '#clearUndoBtn'), '되돌리기', '되돌리기 버튼 문구 KO')
        toast_box = page.locator('#clearToast').bounding_box()
        c.ok(toast_box is not None and toast_box['x'] >= 0 and toast_box['x'] + toast_box['width'] <= 390,
             f'390 토스트 뷰포트 안 (x={toast_box and round(toast_box["x"], 1)} w={toast_box and round(toast_box["width"], 1)})')
        c.ok(page.locator('#clearInputsBtn').bounding_box()['height'] >= 40, '지우기 버튼 터치 높이 40px↑')

        page.locator('#clearUndoBtn').click()
        page.wait_for_timeout(120)
        c.eq(page.locator('#nameA').input_value(), '테스트권 A', '되돌리기: nameA 복원')
        c.eq(page.locator('#priceA').input_value(), '123,000', '되돌리기: priceA 복원')
        c.eq(page.locator('#countA').input_value(), '8', '되돌리기: countA 복원')
        c.eq(page.locator('#nameB').input_value(), '테스트권 B', '되돌리기: nameB 복원')
        c.eq(page.locator('#priceB').input_value(), '99,000', '되돌리기: priceB 복원')
        c.eq(page.locator('#countB').input_value(), '4', '되돌리기: countB 복원')
        c.eq(page.evaluate("localStorage.getItem('passcalc.inputs')"), saved_before, '되돌리기: localStorage 원목')
        c.ok(not page.locator('#clearToast').is_visible(), '되돌리기 후 토스트 숨김')

        # 지운 뒤 입력을 건드리면 토스트를 거둔다(그 뒤 되돌리기 불가)
        page.locator('#clearInputsBtn').click()
        page.wait_for_timeout(80)
        c.ok(page.locator('#clearToast').is_visible(), '두 번째 지우기 → 토스트')
        page.locator('#nameA').fill('새 입력')
        page.wait_for_timeout(80)
        c.ok(not page.locator('#clearToast').is_visible(), '입력을 바꾸면 토스트 숨김')
        c.eq(page.locator('#nameA').input_value(), '새 입력', '새 입력 유지')

        # 토스트는 7초 뒤 스스로 사라진다
        page.locator('#countA').fill('9')
        page.locator('#clearInputsBtn').click()
        page.wait_for_timeout(120)
        c.ok(page.locator('#clearToast').is_visible(), '세 번째 지우기 → 토스트')
        page.wait_for_selector('#clearToast', state='hidden', timeout=9000)
        c.ok(not page.locator('#clearToast').is_visible(), '토스트 자동 숨김(7초)')
        c.eq(page.locator('#countA').input_value(), '', '자동 숨김 뒤 입력값은 비어 있음')
        c.eq(errs, [], '390 되돌리기 테스트 콘솔 오류 0')
    finally:
        safe_close(ctx)

    # --- 320px 좁은 화면: EN/KO/JA 모두 지우기·확인 버튼이 겹치거나 잘리지 않는다
    for lang, undo_text, cleared_text in [('en', 'Undo', 'Inputs cleared'), ('ko', '되돌리기', '입력값을 지웠어요'),
                                         ('ja', '元に戻す', '入力を消去しました')]:
        loc = {'ko': 'ko-KR', 'en': 'en-US', 'ja': 'ja-JP'}[lang]
        ctx, page, errs = open_page(browser, url=BASE + f'?lang={lang}', width=320, height=640, dpr=2, locale=loc, mobile=True)
        try:
            m = page.evaluate("""() => {
                const box = (sel) => { const e = document.querySelector(sel); const r = e.getBoundingClientRect();
                    return {left: r.left, right: r.right, top: r.top, width: r.width, height: r.height,
                            sw: e.scrollWidth, cw: e.clientWidth}; };
                return { iw: window.innerWidth, docSW: document.documentElement.scrollWidth,
                         clear: box('#clearInputsBtn'), cta: box('#confirmBtn') };
            }""")
            c.ok(m['docSW'] <= m['iw'], f'320 {lang}: 가로 스크롤 없음 ({m["docSW"]} ≤ {m["iw"]})')
            c.ok(m['clear']['left'] >= 0 and m['cta']['right'] <= m['iw'] + 0.5,
                 f'320 {lang}: 두 버튼이 화면 안 (clear {m["clear"]["left"]:.1f}~{m["clear"]["right"]:.1f}, cta ~{m["cta"]["right"]:.1f})')
            c.ok(m['clear']['right'] + 1 <= m['cta']['left'],
                 f'320 {lang}: 지우기·확인 겹침 0 (간격 {m["cta"]["left"] - m["clear"]["right"]:.1f}px)')
            c.ok(m['clear']['sw'] <= m['clear']['cw'] + 1, f'320 {lang}: 지우기 글자 잘림 없음 ({m["clear"]["sw"]} ≤ {m["clear"]["cw"]})')
            c.ok(m['cta']['sw'] <= m['cta']['cw'] + 1, f'320 {lang}: 확인 글자 잘림 없음 ({m["cta"]["sw"]} ≤ {m["cta"]["cw"]})')
            c.ok(m['clear']['height'] >= 40 and m['cta']['height'] >= 48, f'320 {lang}: 버튼 터치 높이 충분')

            # 320에서도 토스트가 화면 밖으로 넘치지 않고 되돌리기가 동작한다
            page.locator('#clearInputsBtn').click()
            page.wait_for_timeout(120)
            t = page.evaluate("""() => { const e = document.querySelector('#clearToast'); const r = e.getBoundingClientRect();
                const u = document.querySelector('#clearUndoBtn').getBoundingClientRect();
                return {left: r.left, right: r.right, sw: e.scrollWidth, cw: e.clientWidth, uw: u.width, uh: u.height}; }""")
            c.ok(t['left'] >= 0 and t['right'] <= m['iw'] + 0.5 and t['sw'] <= t['cw'] + 1,
                 f'320 {lang}: 토스트 화면 안·잘림 없음 ({t["left"]:.1f}~{t["right"]:.1f}, sw {t["sw"]} cw {t["cw"]})')
            c.ok(t['uw'] >= 40 and t['uh'] >= 40, f'320 {lang}: 되돌리기 버튼 충분 ({t["uw"]:.1f}×{t["uh"]:.1f})')
            c.eq(txt(page, '#clearToast .toast-text'), cleared_text, f'320 {lang}: 토스트 문구')
            c.eq(txt(page, '#clearUndoBtn'), undo_text, f'320 {lang}: 되돌리기 문구')
            c.eq(errs, [], f'320 {lang}: 콘솔 오류 0')
        finally:
            safe_close(ctx)


def t26_sw_offline_documents(browser, c: Checks):
    """서비스 워커 오프라인 폴백 — 앱 셸만 계산기 화면, /expiry/·/privacy.html 등 문서는 오프라인 안내."""
    srv = _Server(('127.0.0.1', 0), functools.partial(_RedirectIndexHandler, directory=str(SITE_DIR)))
    url = f'http://127.0.0.1:{srv.server_address[1]}/'
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ctx = browser.new_context(locale='ko-KR', timezone_id='Asia/Seoul')
    stopped = False
    try:
        page = ctx.new_page()
        page.goto(url)
        page.wait_for_function('!!navigator.serviceWorker.controller')
        page.wait_for_selector('html.ready', timeout=8000)
        # 온라인에서는 /expiry/ 문서가 정상적으로 열린다
        resp = page.goto(url + 'expiry/')
        c.eq(resp.status, 200, '온라인 /expiry/ HTTP 200')
        c.contains('유효기간', page.content(), '온라인 /expiry/ 문서 내용')
        page.goto(url)
        page.wait_for_selector('html.ready', timeout=8000)

        srv.shutdown()
        srv.server_close()
        stopped = True

        # 1) 앱 셸 루트는 오프라인에서도 계산기가 열린다
        page.reload()
        page.wait_for_selector('html.ready', timeout=8000)
        c.eq(txt(page, '#stepTag'), '1 / 2', '오프라인 루트: 계산기 앱 열림')

        # 2) 문서 /expiry/ 는 계산기 HTML이 아니라 오프라인 안내(503)
        resp = page.goto(url + 'expiry/', wait_until='load')
        c.eq(resp.status if resp else None, 503, '오프라인 /expiry/: HTTP 503 안내')
        c.contains('오프라인', page.locator('body').inner_text(), '오프라인 /expiry/: 오프라인 안내 문구')
        c.eq(page.locator('#confirmBtn').count(), 0, '오프라인 /expiry/: 계산기 화면 아님')
        c.eq(page.locator('#stepTag').count(), 0, '오프라인 /expiry/: 계산기 헤더 없음')
        c.eq(page.locator('a').first.get_attribute('href'), '/', '오프라인 /expiry/: 앱 홈 링크')

        # 3) 문서 /privacy.html 도 같다
        resp = page.goto(url + 'privacy.html', wait_until='load')
        c.eq(resp.status if resp else None, 503, '오프라인 /privacy.html: HTTP 503 안내')
        c.contains('오프라인', page.locator('body').inner_text(), '오프라인 /privacy.html: 안내 문구')
        c.eq(page.locator('#stepTag').count(), 0, '오프라인 /privacy.html: 계산기 화면 아님')

        # 4) 캐시된 언어 페이지 /ko/ 는 자기 언어 앱으로 열린다
        resp = page.goto(url + 'ko/', wait_until='load')
        c.eq(resp.status if resp else None, 200, '오프라인 /ko/: HTTP 200')
        page.wait_for_selector('html.ready', timeout=8000)
        c.eq(page.evaluate('document.documentElement.lang'), 'ko', '오프라인 /ko/: 한국어 앱')
        c.eq(txt(page, '#stepTag'), '1 / 2', '오프라인 /ko/: 계산기 앱 열림')

        # 5) 오프라인 안내의 홈 링크로 돌아오면 계산기가 열린다
        page.goto(url + 'faq/', wait_until='load')
        page.locator('a').first.click()
        page.wait_for_selector('html.ready', timeout=8000)
        c.eq(txt(page, '#stepTag'), '1 / 2', '오프라인 안내의 홈 링크 → 계산기')
    finally:
        safe_close(ctx)
        if not stopped:
            srv.shutdown()
            srv.server_close()


TESTS = [
    ('01 기본 시나리오 — Step1 입력 → 확인 → Step2 결과: 10회 30만 vs 6회 24만 · 가능 6일 → B 승 · 10,000원 절약', t01_default_scenario),
    ('02 가능일 0일 — 모든 날 제외/모든 요일 끔 → 계산 불가 · NaN/Infinity 없음', t02_zero_days),
    ('03 윤년(2028-02-29) · 비윤년 · 월말/연말 경계 · 월 이동', t03_leap_and_month_end),
    ('04 가능 요일 토글 · 주당 최대 참여 제한(월요일 시작 주차)', t04_weekly_cap_and_weekdays),
    ('05 A/B 개별 만료일 상이 케이스', t05_individual_expiry),
    ('06 동률·한쪽만 계산 불가·무효 입력·음수/소수 정리', t06_tie_and_edges),
    ('07 URL 링크 복사 → 재오픈 상태 복원', t07_url_copy_restore),
    ('08 KO→EN→JA 언어·통화 전환 · 자동 감지 · 금지 문구 비노출', t08_i18n_language_currency),
    ('09 종목별 프리셋 5종 (이름·가격·횟수만 채움)', t09_presets),
    ('10 Step2 자세히 보기: 면책 2줄 · 개인정보처리방침/이용약관/문의 다이얼로그', t10_footer_and_dialogs),
    ('11 PWA(매니페스트·아이콘·서비스 워커 캐시 v4-9-1·폰트) · 메타 · _headers · README', t11_pwa_static),
    ('12 build_i18n.py 정적 다국어 페이지 생성(선택 기능)', t12_build_i18n_script),
    ('13 390×844 모바일 / 1280×800 데스크톱 Step1·Step2 레이아웃 · 가로 스크롤 0 · ₩ 글리프 · 콘솔 오류 0 · 스크린샷', t13_layout_screenshots),
    ('14 2스텝 전환 — 확인 → Step2 표시 → ← 다시 입력 → Step1 복귀·값 유지·재확인 갱신', t14_two_step_transition),
    ('15 한국어·일본어 날짜 표시 yyyy-mm-dd 통일 · 영어 네이티브 유지 · 값 동기화', t15_date_format_iso),
    ('16 모바일 터치 타깃 확대(달력 셀·요일·종목 칩·날짜 입력·추가 설정 등 ≥ 40px) · 440px 확인', t16_touch_targets),
    ('17 추가 설정 접이식(주당 최대·만료일) · 계산 반영 · URL/localStorage 복원', t17_optional_settings_fold),
    ('18 모바일 뒤로가기(2 / 2 → 1 / 2) · 앞으로가기 · ← 다시 입력 동선', t18_mobile_back_history),
    ('19 본전 불가 · 기한 내 못 씀 문구 KO/EN/JA', t19_wording),
    ('20 기본 예시 기간 90일 · 프리셋 기간 유지 · 저장값 우선', t20_default_period),
    ('21 서비스 워커 교체 — v3·v2 캐시 → v4-9-1, 자동 새로고침 1회, 첫 방문 무새로고침, 오프라인', t21_sw_upgrade),
    ('22 대표 주소(CF Pages) 메타 · robots/sitemap · 푸터 허브 링크 KO/EN/JA · 리다이렉트 환경 오프라인', t22_canonical_and_hub),
    ('23 손익분기 실패 이유 — 횟수권 한도 vs 일정 · 경계·만료·윤년·동률 · KO/EN/JA', t23_breakeven_reasons),
    ('24 /ko/ /en/ /ja/ 정적 언어 페이지 · 무료 승자 손익분기 · 표시 단위 미만 동률 · 404.html', t24_lang_pages_free_tie_404),
    ('25 입력값 지우기 되돌리기 토스트(오탭 복구·7초 자동 숨김·입력 시 숨김) · 320px EN/KO/JA 버튼 겹침·잘림 0', t25_clear_undo_and_narrow),
    ('26 서비스 워커 오프라인 폴백 — 앱 셸만 계산기, /expiry/·/privacy.html 문서는 오프라인 안내(503)', t26_sw_offline_documents),
]


def main() -> int:
    global BASE, ORIGIN
    srv, BASE = start_server(SITE_DIR)
    ORIGIN = BASE.rstrip('/')
    print(f'[pass-calendar verify] serving {SITE_DIR} at {BASE}')
    print(f'[pass-calendar verify] screenshots -> {SHOT_DIR}')
    SHOT_DIR.mkdir(parents=True, exist_ok=True)

    results = []
    started = time.time()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            for name, fn in TESTS:
                c = Checks(name)
                t0 = time.time()
                print(f'\n▶ {name}')
                try:
                    fn(browser, c)
                except Exception as e:  # noqa: BLE001
                    c.failures.append('EXCEPTION: ' + repr(e))
                    traceback.print_exc()
                dur = round(time.time() - t0, 2)
                status = 'PASS' if not c.failures else 'FAIL'
                results.append({
                    'name': name,
                    'status': status,
                    'passed': c.passed,
                    'failed': len(c.failures),
                    'total': c.total,
                    'seconds': dur,
                    'failures': c.failures,
                })
                print(f'  → {status}  {c.passed}/{c.total} checks  ({dur}s)')
                for f in c.failures:
                    print(f'     - {f}')
        finally:
            browser.close()
    srv.shutdown()
    srv.server_close()

    passed_tests = sum(1 for r in results if r['status'] == 'PASS')
    total_checks = sum(r['total'] for r in results)
    passed_checks = sum(r['passed'] for r in results)
    failed_checks = total_checks - passed_checks
    report = {
        'generated_at': datetime.now(KST).isoformat(timespec='seconds'),
        'duration_seconds': round(time.time() - started, 2),
        'site_dir': str(SITE_DIR),
        'screenshot_dir': str(SHOT_DIR),
        'tests': results,
        'summary': {
            'tests_passed': passed_tests,
            'tests_total': len(results),
            'checks_passed': passed_checks,
            'checks_total': total_checks,
            'checks_failed': failed_checks,
        },
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    print('\n' + '=' * 72)
    print(f'RESULT  tests {passed_tests}/{len(results)} PASS · checks {passed_checks}/{total_checks} PASS · failed checks {failed_checks}')
    for r in results:
        mark = '✓' if r['status'] == 'PASS' else '✗'
        print(f'  {mark} {r["name"]}  [{r["passed"]}/{r["total"]}]')
    print(f'report: {REPORT_PATH}')
    return 0 if passed_tests == len(results) and failed_checks == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
