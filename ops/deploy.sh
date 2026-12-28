#!/usr/bin/env bash
# 배포 순서: main 확인 → 깨끗한 작업 트리 → origin/main 최신 → ops/verify.sh 통과
#   → main 푸시 (Cloudflare Pages: Build command `python3 ops/stage_dist.py dist` · Output directory `dist`)
#   → 같은 공개 산출물 폴더를 gh-pages 브랜치 커밋으로 푸시 (GitHub Pages)
# 공개 파일 목록은 ops/publish_allowlist.txt 하나뿐이다. 내부 문서(CLAUDE.md·README.md·docs/·ops/·tests/·
# build_i18n.py)는 산출물에 복사되지 않아 어느 호스트에도 올라가지 않는다(ops/stage_dist.py 가 확인).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$(pwd)
branch=$(git rev-parse --abbrev-ref HEAD)
[ "$branch" = main ] || { echo "main 브랜치에서만 배포해요 (지금: $branch)"; exit 1; }
if [ -n "$(git status --porcelain)" ]; then echo "커밋 안 된 변경이 있어요. 커밋한 뒤 다시 실행하세요."; git status --short; exit 1; fi
git fetch -q origin main
git merge-base --is-ancestor origin/main HEAD || { echo "origin/main에 내 쪽에 없는 커밋이 있어요. git pull --rebase origin main 후 다시 실행하세요."; exit 1; }
bash ops/verify.sh

DIST=$(mktemp -d)
IDX=$(mktemp)
cleanup() { rm -rf "$DIST" "$IDX"; }
trap cleanup EXIT

# 1) 공개 산출물 staging — allowlist 밖 파일은 복사하지 않고, 금지 파일·필수 파일을 점검한다.
python3 ops/stage_dist.py "$DIST"

# 2) GitHub 소스(main) 푸시 → Cloudflare Pages가 프로젝트 빌드 설정대로 dist 를 배포한다.
echo "참고: Cloudflare Pages 프로젝트가 main 푸시로 자동 배포됩니다."
echo "      프로젝트 설정: Build command 'python3 ops/stage_dist.py dist' · Build output directory 'dist'"
echo "      (설정이 빈 값이면 저장소 루트가 배포되어 내부 문서가 다시 공개될 수 있어요 — README '배포' 참고)"
git push origin HEAD:main

# 3) GitHub Pages: main 커밋이 아니라 공개 산출물 폴더 그대로 gh-pages 커밋 트리를 만든다.
GITDIR=$(git rev-parse --absolute-git-dir)
git fetch -q origin gh-pages
PARENT=$(git rev-parse FETCH_HEAD)
rm -f "$IDX"
( cd "$DIST" && GIT_DIR="$GITDIR" GIT_WORK_TREE="$DIST" GIT_INDEX_FILE="$IDX" git add -A -f . )
TREE=$(GIT_DIR="$GITDIR" GIT_INDEX_FILE="$IDX" git write-tree)
# 산출물 트리에 내부 문서가 없는지 한 번 더 확인한다.
if GIT_DIR="$GITDIR" git ls-tree -r --name-only "$TREE" | grep -Eq '(^|/)(CLAUDE\.md|README\.md|build_i18n\.py)$|^(docs|ops|tests)/|\.(md|py|sh)$'; then
  echo "공개 산출물 트리에 내부 문서가 있어 중단합니다."; exit 1
fi
COMMIT=$(GIT_DIR="$GITDIR" git commit-tree "$TREE" -p "$PARENT" \
  -m "publish: $(git rev-parse --short HEAD) — 공개 산출물만 (ops/publish_allowlist.txt)")
git push origin "$COMMIT:gh-pages"

echo "푸시 완료: main $(git rev-parse --short HEAD) · gh-pages $(git rev-parse --short "$COMMIT") (공개 파일만)"
echo "다음: 1~2분 뒤 bash ops/verify_live.sh 로 공개 주소 확인 (내부 문서 404 포함)"
