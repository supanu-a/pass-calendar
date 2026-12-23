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
        target.write_text(page, encoding="utf-8")
        print(f"[build_i18n] wrote {target}  (lang={lang}, {len(page.encode('utf-8'))} bytes)")

    print(f"[build_i18n] done: {len(LANGS)} pages -> {out_dir}")
    print("[build_i18n] serve them from the site root so ../styles.css, ../app.js, ../i18n/* resolve.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
