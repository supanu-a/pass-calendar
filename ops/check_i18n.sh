#!/usr/bin/env bash
# ko/ en/ ja/ 페이지가 build_i18n.py 결과와 같은지 확인 (index.html·i18n 수정 후 재생성을 잊지 않게)
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
python3 build_i18n.py --out "$tmp" >/dev/null
bad=0
for l in ko en ja; do
  if cmp -s "$tmp/$l/index.html" "$l/index.html"; then echo "[통과] $l/index.html = 빌드 결과";
  else echo "[실패] $l/index.html 이 빌드 결과와 다름 → python3 build_i18n.py --out . 후 함께 커밋"; bad=1; fi
done
exit $bad
