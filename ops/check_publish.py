#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공개 주소에 내부 문서가 없는지 확인한다.

사용법
  python3 ops/check_publish.py                      # ops/predeploy.json 의 live_urls 전부
  python3 ops/check_publish.py https://example.pages.dev/

allowlist(ops/publish_allowlist.txt) 밖의 내부 문서·스크립트가 두 호스트 어디에서도 200·302 로 열리지 않아야 한다.
공개 파일 몇 개(index.html·privacy·sw.js)도 함께 200 으로 확인한다. 실패가 하나라도 있으면 종료 코드 1.
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "pass-calendar-publish-check/1.0"
TIMEOUT = 20

# 배포 산출물에 없어야 하는 내부 문서(최상위 경로). 404 여야 정상.
INTERNAL = [
    "CLAUDE.md", "README.md", "build_i18n.py",
    "docs/decisions.md", "docs/seo-phase2.md",
    "ops/deploy.sh", "ops/verify.sh", "ops/predeploy_check.py", "ops/stage_dist.py",
    "tests/verify.py", "tests/logic-test.js", "tests/last-run.json",
]
# 공개되어야 하는 대표 파일. 200 이어야 정상.
PUBLIC = ["", "privacy", "sw.js", "manifest.json", "robots.txt", "sitemap.xml",
          "ko/", "en/", "ja/", "pt/", "expiry/", "faq/"]


def get(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, r.read(4096).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001
        return -1, f"{type(e).__name__}: {e}"


def check_base(base: str) -> int:
    base = base if base.endswith("/") else base + "/"
    fails = 0
    for path in INTERNAL:
        status, _ = get(urllib.parse.urljoin(base, path))
        ok = status == 404
        print(f"[{'통과' if ok else '실패'}] 내부 문서 비공개 {base}{path} — HTTP {status}")
        if not ok:
            fails += 1
    for path in PUBLIC:
        status, _ = get(urllib.parse.urljoin(base, path))
        ok = status == 200
        print(f"[{'통과' if ok else '실패'}] 공개 파일 {base}{path} — HTTP {status}")
        if not ok:
            fails += 1
    return fails


def main(argv: list[str]) -> int:
    bases = argv
    if not bases:
        cfg = json.loads((ROOT / "ops" / "predeploy.json").read_text(encoding="utf-8"))
        bases = cfg.get("live_urls", [])
    if not bases:
        print("점검할 주소가 없습니다.", file=sys.stderr)
        return 2
    fails = sum(check_base(b) for b in bases)
    print(f"합계: 실패 {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
