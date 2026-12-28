#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공개 산출물 staging — ops/publish_allowlist.txt 에 적은 파일·폴더만 새 폴더로 복사한다.

사용:
    python3 ops/stage_dist.py dist             # 저장소 루트 → dist 폴더
    python3 ops/stage_dist.py /tmp/out --quiet

왜:
    Cloudflare Pages(빌드 없음 · 출력 `/`)와 GitHub Pages(`gh-pages`)는 저장소 루트를 그대로 배포했다.
    `_redirects` 302는 Cloudflare에만 적용되는 라우팅일 뿐 접근 제어가 아니어서, GitHub Pages 사본에서는
    CLAUDE.md·README.md·docs/·ops/·tests/·build_i18n.py 가 누구나 읽을 수 있었다.
    이 스크립트는 allowlist 밖의 파일을 애초에 복사하지 않는다. 복사 뒤 금지 파일이 없는지, 꼭 있어야 할
    공개 파일이 있는지 한 번 더 확인하고, 하나라도 어긋나면 종료 코드 1로 멈춘다.

배포 연결:
    - Cloudflare Pages 프로젝트 설정: Build command `python3 ops/stage_dist.py dist` · Build output directory `dist`
    - GitHub Pages: ops/deploy.sh 가 같은 staging 폴더를 그대로 gh-pages 브랜치 커밋 트리로 푸시한다.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = ROOT / "ops" / "publish_allowlist.txt"

# 산출물에 있으면 안 되는 내부 경로(최상위 이름)
FORBIDDEN_TOP = ["CLAUDE.md", "README.md", "build_i18n.py", "docs", "ops", "tests", "audit", ".git", ".github"]
# 산출물에 어쨌든 없어야 하는 확장자(문서·스크립트)
FORBIDDEN_SUFFIX = {".md", ".py", ".sh", ".yml", ".yaml"}
# 산출물에 반드시 있어야 하는 공개 파일(사이트가 동작하려면)
REQUIRED = [
    "index.html", "404.html", "privacy.html",
    "ko/index.html", "en/index.html", "ja/index.html",
    "pt/index.html", "pilates/index.html", "swim/index.html", "break-even/index.html",
    "expiry/index.html", "refund/index.html", "faq/index.html",
    "styles.css", "app.js", "layout.js", "manifest.json", "sw.js", "og-image.png",
    "robots.txt", "sitemap.xml", "_headers", "_redirects",
    "google958add09e59c6094.html", "google958add09e59c6094.txt",
    "i18n/ko.json", "i18n/en.json", "i18n/ja.json",
    "icons/favicon.svg", "icons/icon-192.png", "fonts/fonts.css", "fonts/PretendardVariable.woff2",
]
JUNK_NAMES = {".DS_Store", "Thumbs.db", "__pycache__"}


def load_allowlist() -> list[str]:
    if not ALLOWLIST.is_file():
        raise SystemExit(f"[stage_dist] allowlist 없음: {ALLOWLIST}")
    entries = []
    for raw in ALLOWLIST.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("/") or ".." in Path(line).parts:
            raise SystemExit(f"[stage_dist] allowlist 경로는 저장소 안 상대 경로여야 합니다: {line}")
        entries.append(line)
    return entries


def is_forbidden(entry: str) -> bool:
    top = entry.rstrip("/").split("/")[0]
    return top.startswith(".") or top in FORBIDDEN_TOP


def copy_entry(src_root: Path, out_dir: Path, entry: str) -> list[str]:
    src = src_root / entry.rstrip("/")
    if not src.exists():
        raise SystemExit(f"[stage_dist] allowlist 항목이 저장소에 없음: {entry}")
    copied = []
    if src.is_dir():
        for p in sorted(src.rglob("*")):
            if p.is_dir() or p.is_symlink():
                continue
            if not p.resolve().is_relative_to(src_root):
                raise SystemExit(f"[stage_dist] 저장소 밖을 가리키는 링크: {p}")
            sub = p.relative_to(src)
            if any(part in JUNK_NAMES or part.startswith(".") for part in sub.parts):
                continue
            rel = p.relative_to(src_root).as_posix()
            target = out_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, target)
            shutil.copymode(p, target)
            copied.append(rel)
    else:
        dst = out_dir / entry
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        shutil.copymode(src, dst)
        copied.append(entry)
    return copied


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--quiet")]
    if len(args) != 1:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    out_dir = Path(args[0]).resolve()
    if out_dir == ROOT or out_dir in ROOT.parents:
        print(f"[stage_dist] 출력 폴더가 저장소 루트이거나 그 상위입니다: {out_dir}", file=sys.stderr)
        return 2
    if out_dir.exists():
        if out_dir.is_dir():
            shutil.rmtree(out_dir)
        else:
            out_dir.unlink()
    out_dir.mkdir(parents=True)

    entries = load_allowlist()
    for entry in entries:
        if is_forbidden(entry):
            print(f"[stage_dist] 내부 경로는 allowlist에 넣을 수 없습니다: {entry}", file=sys.stderr)
            return 1
        copy_entry(ROOT, out_dir, entry)

    files = sorted(p.relative_to(out_dir).as_posix() for p in out_dir.rglob("*") if p.is_file())
    problems = []
    for f in files:
        top = f.split("/")[0]
        if top.startswith(".") or top in FORBIDDEN_TOP:
            problems.append(f"내부 경로가 산출물에 있음: {f}")
        if Path(f).suffix.lower() in FORBIDDEN_SUFFIX:
            problems.append(f"문서·스크립트가 산출물에 있음: {f}")
    for need in REQUIRED:
        if need not in files:
            problems.append(f"필수 공개 파일이 산출물에 없음: {need}")
    if problems:
        for p in problems:
            print("[stage_dist] 실패:", p, file=sys.stderr)
        return 1

    total = sum((out_dir / f).stat().st_size for f in files)
    if "--quiet" not in argv:
        print(f"[stage_dist] 공개 파일 {len(files)}개 · {total:,} bytes → {out_dir}")
        allowed_tops = {e.rstrip("/").split("/")[0] for e in entries}
        skipped = sorted(p.name for p in ROOT.iterdir()
                         if p.name not in allowed_tops and not p.name.startswith(".") and p.name != "dist")
        print("[stage_dist] 복사하지 않은 루트 항목: " + ", ".join(skipped))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
