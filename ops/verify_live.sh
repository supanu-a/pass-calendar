#!/usr/bin/env bash
# 공개 주소 점검: ops/predeploy.json 의 live_urls 를 차례로 predeploy_check.py 로 확인하고,
# 내부 문서가 없는지(ops/check_publish.py)도 확인한다.
set -uo pipefail
cd "$(dirname "$0")/.."
base=$(python3 -c "import json;print(json.load(open('ops/predeploy.json'))['canonical_base'])")
urls=$(python3 -c "import json;print(' '.join(json.load(open('ops/predeploy.json'))['live_urls']))")
fail=0
for u in $urls; do
  echo "================ $u"
  python3 ops/predeploy_check.py "$u" --base "$base" --config ops/predeploy.json "$@" || fail=1
done
echo "================ 내부 문서 비공개 확인"
python3 ops/check_publish.py || fail=1
exit $fail
