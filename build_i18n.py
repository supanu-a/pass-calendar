#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""정적 다국어 페이지 빌드 (선택 사항).

기본(v1)은 index.html 하나에서 KO | EN | JA 즉시 전환 + hreflang 메타 구조만 사용한다.
검색엔진용 정적 색인 페이지가 필요할 때만 이 스크립트로 /ko/, /en/, /ja/ 사본을 만든다.

사용:
    python3 build_i18n.py                          # -> ./dist-i18n/{ko,en,ja}/index.html
    python3 build_i18n.py --out /tmp/i18n-build    # 다른 출력 폴더
    python3 build_i18n.py --base-url https://pass-calendar.pages.dev/

생성된 폴더는 사이트 루트(assets와 같은 위치)에 두고 그대로 서빙하면 된다.
예: dist-i18n 안의 ko·en·ja 폴더를 사이트 루트로 복사 → /ko/, /en/, /ja/ 로 접근.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
LANGS = ["ko", "en", "ja"]
OG_LOCALE = {"ko": "ko_KR", "en": "en_US", "ja": "ja_JP"}
BASE_MARKER = '<script>window.__PASS_BASE__ = "";</script>'


def load_dicts(root: Path) -> dict[str, dict]:
    out = {}
    for lang in LANGS:
        p = root / "i18n" / f"{lang}.json"
        out[lang] = json.loads(p.read_text(encoding="utf-8"))
    return out


def replace_meta_content(doc: str, attr_name: str, attr_val: str, content: str) -> str:
    pat = re.compile(r'(<meta\s+' + re.escape(attr_name) + r'="' + re.escape(attr_val) + r'"\s+content=")[^"]*(")', re.I)
    return pat.sub(lambda m: m.group(1) + html.escape(content, quote=True) + m.group(2), doc, count=1)


VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# app.js PRESETS.pt 와 같은 값(tests/logic-test.js 가 일치 여부를 검사). 기본 예시는 10회 vs 6회, 가능 6일.
DEFAULT_CUR = {"ko": "KRW", "en": "USD", "ja": "JPY"}
CUR_SYMBOL = {"KRW": "₩", "USD": "$", "JPY": "¥"}
PRESET_PT = {"count": (10, 6), "price": {"KRW": (300000, 240000), "USD": (240, 180), "JPY": (30000, 24000)}}
EXAMPLE_DAYS = 6


def _money(cur: str, v: float) -> str:
    if cur == "USD":
        txt = f"{v:,.2f}".rstrip("0").rstrip(".")
    else:
        txt = f"{round(v):,}"
    return CUR_SYMBOL[cur] + txt


MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December"]


class _Locator(HTMLParser):
    """시작 태그마다 (태그, 속성, 시작 태그 범위, 안쪽 내용 범위)를 원문 오프셋으로 기록한다."""

    def __init__(self, text: str):
        super().__init__(convert_charrefs=False)
        self.text = text
        self.line_starts = [0]
        for m in re.finditer("\n", text):
            self.line_starts.append(m.end())
        self.stack: list[dict] = []
        self.elements: list[dict] = []

    def _offset(self) -> int:
        line, col = self.getpos()
        return self.line_starts[line - 1] + col

    def handle_starttag(self, tag, attrs):
        start = self._offset()
        raw = self.get_starttag_text() or ""
        el = {"tag": tag, "attrs": dict(attrs), "start": start, "tag_end": start + len(raw),
              "inner_start": start + len(raw), "inner_end": None}
        self.elements.append(el)
        if tag not in VOID_TAGS:
            self.stack.append(el)

    def handle_endtag(self, tag):
        pos = self._offset()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                for el in self.stack[i:]:
                    if el["inner_end"] is None:
                        el["inner_end"] = pos
                del self.stack[i:]
                return


def _fmt(s: str, **kw) -> str:
    for k, v in kw.items():
        s = s.replace("{" + k + "}", str(v))
    return s


def _set_attr(start_tag: str, name: str, value: str) -> str:
    esc = html.escape(value, quote=True)
    pat = re.compile(r'(\s' + re.escape(name) + r'=")[^"]*(")')
    if pat.search(start_tag):
        return pat.sub(lambda m: m.group(1) + esc + m.group(2), start_tag, count=1)
    close = "/>" if start_tag.endswith("/>") else ">"
    return start_tag[: -len(close)] + f' {name}="{esc}"' + close


def prerender_body(doc: str, lang: str, d: dict) -> str:
    """app.js applyI18n()가 하는 번역을 정적 HTML에 미리 넣는다(JS 없이도 해당 언어 본문)."""
    loc = _Locator(doc)
    loc.feed(doc)
    loc.close()
    edits: list[tuple[int, int, str]] = []  # (start, end, replacement)

    def text(key: str):
        v = d.get(key)
        return v if isinstance(v, str) else None

    cur = DEFAULT_CUR[lang]
    prices = PRESET_PT["price"][cur]
    ca, cb = PRESET_PT["count"]
    real_a, real_b = prices[0] / min(ca, EXAMPLE_DAYS), prices[1] / min(cb, EXAMPLE_DAYS)
    money_text = {"realPerA": _money(cur, real_a), "realPerB": _money(cur, real_b),
                  "listPerA": _money(cur, prices[0] / ca), "listPerB": _money(cur, prices[1] / cb),
                  "resultBig": _money(cur, min(real_a, real_b))}
    month_counter = {"wd": 0, "cal": 0}
    ws = d.get("schedule.weekdayShort") or []
    wf = d.get("schedule.weekdayFull") or []
    cw = d.get("calendar.weekdays") or []
    for el in loc.elements:
        a = el["attrs"]
        tag_txt = doc[el["start"]:el["tag_end"]]
        new_tag = tag_txt
        inner = None
        if a.get("data-i18n-placeholder") and text(a["data-i18n-placeholder"]) is not None:
            new_tag = _set_attr(new_tag, "placeholder", text(a["data-i18n-placeholder"]))
        if a.get("data-i18n-aria-label") and text(a["data-i18n-aria-label"]) is not None:
            new_tag = _set_attr(new_tag, "aria-label", text(a["data-i18n-aria-label"]))
        cls = (a.get("class") or "").split()
        eid = a.get("id")
        if a.get("data-i18n") and text(a["data-i18n"]) is not None:
            inner = html.escape(text(a["data-i18n"]), quote=False)
        elif "weekday-btn" in cls:
            i = month_counter["wd"]; month_counter["wd"] += 1
            if i < len(ws): inner = html.escape(ws[i], quote=False)
            if i < len(wf): new_tag = _set_attr(new_tag, "aria-label", wf[i])
        elif "cal-wd" in cls:
            i = month_counter["cal"]; month_counter["cal"] += 1
            if i < len(cw): inner = html.escape(cw[i], quote=False)
        elif eid == "langCurrent":
            inner = lang.upper()
        elif eid == "calMonthLabel":
            m = re.match(r"\s*(\d{4})\D+(\d{1,2})", doc[el["inner_start"]:el["inner_end"] or el["inner_start"]])
            if m:
                y, mo = int(m.group(1)), int(m.group(2))
                inner = {"en": f"{MONTHS_EN[mo - 1]} {y}", "ja": f"{y}年{mo}月", "ko": f"{y}년 {mo}월"}[lang]
        elif eid == "availCount":
            m = re.search(r"\d+", doc[el["inner_start"]:el["inner_end"] or el["inner_start"]])
            n = int(m.group(0)) if m else 0
            key = "schedule.availValueOne" if n == 1 and text("schedule.availValueOne") else "schedule.availValue"
            if text(key): inner = html.escape(_fmt(text(key), n=n), quote=False)
        elif eid in ("usableA", "usableB", "wastedA", "wastedB"):
            m = re.search(r"\d+", doc[el["inner_start"]:el["inner_end"] or el["inner_start"]])
            n = int(m.group(0)) if m else 0
            base_key = "pass.usableValue" if eid.startswith("usable") else "pass.wastedValue"
            key = base_key + "One" if n == 1 and text(base_key + "One") else base_key
            if text(key): inner = html.escape(_fmt(text(key), n=n), quote=False)
        elif eid == "resultWinner" and text("result.perVisit"):
            inner = html.escape(_fmt(text("result.perVisit"), letter="B"), quote=False)
        elif eid == "diffText" and text("pass.winnerSimple"):
            inner = html.escape(text("pass.winnerSimple"), quote=False)
        elif eid == "detailNameA" and text("presets.pt.nameA"):
            inner = html.escape(text("presets.pt.nameA"), quote=False)
        elif eid == "detailNameB" and text("presets.pt.nameB"):
            inner = html.escape(text("presets.pt.nameB"), quote=False)
        elif "dialog-title" in cls and eid:
            key = {"dlgPrivacyTitle": "privacy.title", "dlgTermsTitle": "terms.title",
                   "dlgContactTitle": "contact.title"}.get(eid)
            if key and text(key): inner = html.escape(text(key), quote=False)
        if el["tag"] == "input" and eid in ("priceA", "priceB"):
            new_tag = _set_attr(new_tag, "value", str(prices[0 if eid == "priceA" else 1]))
        if "data-cur-symbol" in a:
            inner = CUR_SYMBOL[cur]
        elif eid in money_text:
            inner = money_text[eid]
        if el["tag"] == "input" and eid in ("nameA", "nameB"):
            key = "presets.pt.nameA" if eid == "nameA" else "presets.pt.nameB"
            if text(key): new_tag = _set_attr(new_tag, "value", text(key))
        if new_tag != tag_txt:
            edits.append((el["start"], el["tag_end"], new_tag))
        if inner is not None and el["inner_end"] is not None:
            edits.append((el["inner_start"], el["inner_end"], inner))

    # 다이얼로그 본문: fillDialog()와 같은 문단 구조
    dialog_keys = {"dlgPrivacy": "privacy.body", "dlgTerms": "terms.body", "dlgContact": "contact.body"}
    for el in loc.elements:
        did = el["attrs"].get("id")
        if did not in dialog_keys:
            continue
        for sub in loc.elements:
            if (sub["start"] > el["start"] and el["inner_end"] and sub["start"] < el["inner_end"]
                    and "dialog-body" in (sub["attrs"].get("class") or "").split() and sub["inner_end"] is not None):
                paras = [f"<p>{html.escape(t, quote=False)}</p>" for t in (d.get(dialog_keys[did]) or [])
                         if isinstance(t, str)]
                if did == "dlgContact" and text("contact.link"):
                    paras.append('<p><a href="https://github.com/supanu-a/pass-calendar/issues" target="_blank" '
                                 f'rel="noopener noreferrer">{html.escape(text("contact.link"), quote=False)}</a></p>')
                edits.append((sub["inner_start"], sub["inner_end"], "".join(paras)))
                break

    # 겹치는 편집(바깥 요소 안쪽 + 안쪽 요소)은 없어야 한다: 바깥 data-i18n 이 자식을 덮으면 안쪽 편집은 버린다.
    edits.sort(key=lambda e: (e[0], -e[1]))
    kept: list[tuple[int, int, str]] = []
    for e in edits:
        if kept and e[0] < kept[-1][1] and not (e[1] <= kept[-1][0]):
            prev = kept[-1]
            if prev[0] <= e[0] and e[1] <= prev[1] and prev[0] != prev[1]:
                # 시작 태그 편집은 그 요소 안쪽 편집과 겹치지 않는다(범위가 붙어 있을 뿐). 진짜 포함만 버린다.
                continue
        kept.append(e)
    out = doc
    for start, end, rep in sorted(kept, key=lambda e: e[0], reverse=True):
        out = out[:start] + rep + out[end:]
    return out


def build_lang(template: str, lang: str, d: dict, base_url: str) -> str:
    base = base_url if base_url.endswith("/") else base_url + "/"
    doc = template

    # 1) root attributes & <head> palette
    doc = re.sub(r'<html\s+lang="[^"]*"', f'<html lang="{lang}"', doc, count=1)
    title = str(d.get("meta.title", ""))
    desc = str(d.get("meta.description", ""))
    if title:
        doc = re.sub(r"<title>.*?</title>", "<title>" + html.escape(title) + "</title>", doc, count=1, flags=re.S)
        doc = replace_meta_content(doc, "property", "og:title", title)
        doc = replace_meta_content(doc, "name", "twitter:title", title)
    if desc:
        doc = replace_meta_content(doc, "name", "description", desc)
        doc = replace_meta_content(doc, "property", "og:description", desc)
        doc = replace_meta_content(doc, "name", "twitter:description", desc)
    doc = replace_meta_content(doc, "property", "og:locale", OG_LOCALE.get(lang, "ko_KR"))
    doc = replace_meta_content(doc, "property", "og:url", base + lang + "/")

    # 2) canonical + hreflang
    doc = re.sub(r'(<link\s+rel="canonical"\s+href=")[^"]*(")', lambda m: m.group(1) + base + lang + "/" + m.group(2), doc, count=1)
    for alt in LANGS:
        doc = re.sub(
            r'(<link\s+rel="alternate"\s+hreflang="' + alt + r'"\s+href=")[^"]*(")',
            lambda m, a=alt: m.group(1) + base + a + "/" + m.group(2),
            doc, count=1,
        )
    doc = re.sub(
        r'(<link\s+rel="alternate"\s+hreflang="x-default"\s+href=")[^"]*(")',
        lambda m: m.group(1) + base + m.group(2), doc, count=1,
    )

    site_name = title.split(" — ")[0] if title else ""
    if site_name:
        doc = replace_meta_content(doc, "property", "og:site_name", site_name)
        doc = replace_meta_content(doc, "name", "apple-mobile-web-app-title", site_name)

    # 2b) body text pre-rendered in this language (same as app.js applyI18n, so the HTML reads right without JS)
    doc = prerender_body(doc, lang, d)

    # 3) relative asset paths -> parent folder (pages live one level down)
    doc = re.sub(r'\b(href|src)="\./', r'\1="../', doc)

    # 4) base + forced initial language for this static page
    injection = ('<script>window.__PASS_BASE__ = "../";'
                 f' window.__PASS_FORCE_LANG__ = "{lang}";</script>')
    if BASE_MARKER in doc:
        doc = doc.replace(BASE_MARKER, injection, 1)
    else:
        doc = re.sub(r'<script>window\.__PASS_BASE__\s*=.*?</script>', injection, doc, count=1, flags=re.S)
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="정적 다국어 /ko/ /en/ /ja/ 페이지 빌드 (선택 사항)")
    ap.add_argument("--root", default=str(HERE), help="사이트 루트 (기본: 이 스크립트 폴더)")
    ap.add_argument("--out", default=None, help="출력 폴더 (기본: <root>/dist-i18n)")
    ap.add_argument("--base-url", default="https://pass-calendar.pages.dev/",
                    help="canonical·hreflang에 쓸 공개 기본 URL")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    out_dir = Path(args.out).resolve() if args.out else (root / "dist-i18n")
    template_path = root / "index.html"
    if not template_path.is_file():
        print(f"[build_i18n] index.html not found: {template_path}", file=sys.stderr)
        return 1

    template = template_path.read_text(encoding="utf-8")
    dicts = load_dicts(root)
    out_dir.mkdir(parents=True, exist_ok=True)
    for lang in LANGS:
        page = build_lang(template, lang, dicts[lang], args.base_url)
        target = out_dir / lang / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page, encoding="utf-8", newline="\n")
        print(f"[build_i18n] wrote {target}  (lang={lang}, {len(page.encode('utf-8'))} bytes)")

    print(f"[build_i18n] done: {len(LANGS)} pages -> {out_dir}")
    print("[build_i18n] serve them from the site root so ../styles.css, ../app.js, ../i18n/* resolve.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
