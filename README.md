# 📅 횟수권 A vs B — 실제 회당가·달력 비교기 (pass-calendar)

PT·필라테스·수영·과외·공방 등 **모든 횟수권**을 달력에 대고 비교하는 정적 웹앱입니다.
일정(시작일·종료일·가능 요일·주당 제한·제외일)을 한 번만 넣으면, 두 횟수권 A·B의 **실제 사용 가능 횟수**, **버려지는 횟수**, **표시 회당가**, **진짜 회당가**를 즉시 계산해 더 저렴한 쪽을 강조합니다.

- 라이브: https://supanu-a.github.io/pass-calendar/
- 저장소: `supanu-a/pass-calendar` (공개, `main` = `gh-pages`)
- 외부 전송 없음 · 로그인 없음 · 정적 파일만으로 동작 (빌드 명령 없음)

## 핵심 기능

1. **일정 설정 (공통 1회 입력)**
   - 시작일 / 종료일(당일 포함)
   - 가능 요일 토글 `월 화 수 목 금 토 일`
   - 주당 최대 참여 횟수 제한 (선택, 비우면 제한 없음 · 월요일 기준 주차별 `min(가능일, 제한)` 합산)
   - 인터랙티브 월간 달력: 가능일을 클릭해 **제외일** 토글, 월 이동 `◀ ▶`, 여러 달 범위 지원
   - 현재 일정 기준 **실제 가능 방문일 수** 실시간 표시 (`가능 6일`), 제외일 수 함께 표시
2. **횟수권 A vs B 고정 비교 (2개 카드)**
   - 이름(선택) · 가격 · 포함 횟수 · 개별 만료일(선택 — 비우면 공통 종료일 사용)
   - `실제 사용 가능 횟수 = min(포함 횟수, 해당 기간 내 가능 방문일 수)`
   - `버려지는 횟수 = 포함 횟수 − 실제 사용 가능 횟수`
   - `표시 회당가 = 가격 ÷ 포함 횟수`
   - `진짜 회당가 = 가격 ÷ 실제 사용 가능 횟수` (가능일 0 또는 입력 무효 → `계산 불가`, 0 나눗셈 없음)
   - 더 저렴한 쪽에 `더 저렴 · 회당 ₩10,000 절약` 배지 + 에메랄드 강조. 동률은 양쪽 `동률`, 한쪽만 계산 가능하면 `더 저렴`만 표시.
3. **종목별 원클릭 프리셋**: `PT` / `필라테스` / `수영` / `과외` / `공방` — 예시 이름·가격·횟수만 채움 (일정·제외일·만료일은 유지)
4. **공유 링크**: 모든 조건·제외일을 URL 쿼리로 인코딩(`history.replaceState`) + `조건 링크 복사` 버튼
5. **다국어**: `i18n/ko.json` · `i18n/en.json` · `i18n/ja.json`, 상단 `KO | EN | JA` 빠른 전환, 브라우저 언어 자동 감지 + `localStorage` 기억
   - 기본 통화 매핑 `ko → KRW ₩` · `en → USD $` · `ja → JPY ¥` (상단 `₩ $ ¥`로 수동 변경 가능)
   - 표시는 `Intl.NumberFormat` 사용. **환율 환산은 하지 않습니다** — 통화는 표시 형식이며, 프리셋 예시값만 통화별로 따로 정의되어 있습니다. 통화를 직접 바꾸면 프리셋이 선택된 상태에서만 예시값이 해당 통화 기준으로 바뀌고, 직접 입력한 값은 숫자 그대로 형식만 바뀝니다.
6. **법적 고지**: 하단 2줄 면책 + `개인정보처리방침` · `이용약관` · `문의` 모달 (`<dialog>`, 내부 링크 없는 정적 파일)
7. **PWA**: `manifest.json`, `icons/` (192·512·maskable·apple-touch-icon·favicon.svg), `sw.js` 앱 셸 캐시(내비게이션은 네트워크 우선 → 새 배포 즉시 반영, 오프라인 시 캐시 폴백)
8. **Cloudflare Pages 준비**: `_headers` (보안 헤더 + 캐시 제어)

## 계산 규칙 상세

| 항목 | 규칙 |
| --- | --- |
| 범위 | 시작일 ~ 종료일 **당일 포함**. 종료일을 시작일보다 앞으로 바꾸면 다른 쪽이 자동으로 맞춰짐 |
| 가능일 | 범위 안 · 선택한 요일 · 제외일 아님 |
| 주당 제한 | 월요일 시작 주차(월~일)별 `min(그 주 가능일 수, 제한)`의 합. 범위가 주 중간에 시작/끝나도 그 주에 실제로 걸친 가능일만 셈 |
| 개별 만료일 | 입력하면 그 날짜를 종료일로 사용(공통 시작일부터 계산). 공통 종료일보다 이를 수도, 늦을 수도 있음. 시작일보다 이르면 가능일 0 |
| 개별 만료일과 제외일 | 제외일은 공통 범위 달력에서만 토글되며, 개별 만료일이 공통 종료일을 넘어가도 요일·주당 제한은 그대로 적용 |
| 포함 횟수 0/빈칸, 가격 빈칸 | 0 나눗셈 금지: 표시 회당가는 `—`, 진짜 회당가는 `계산 불가` |
| 동률 판정 | 두 진짜 회당가의 정확한 값 비교(`|a−b| ≤ 1e-9`) |
| 절약액 | `|A 진짜 회당가 − B 진짜 회당가|`를 통화 형식으로 반올림. 반올림 결과 0이면 `더 저렴`만 표시 |

## URL 쿼리 파라미터

| 키 | 의미 | 예 |
| --- | --- | --- |
| `lang` | 언어 `ko`/`en`/`ja` | `lang=ko` |
| `cur` | 통화 `KRW`/`USD`/`JPY` | `cur=KRW` |
| `s`, `e` | 시작일, 종료일 (`YYYY-MM-DD`) | `s=2026-12-22&e=2026-12-27` |
| `wd` | 가능 요일 (1=월 … 7=일, 숫자 나열, 없으면 전부 끔) | `wd=12345` |
| `cap` | 주당 최대 (1~7, 비면 제한 없음) | `cap=2` |
| `x` | 제외일 ISO 날짜 쉼표 구분 (정렬) | `x=2026-12-25,2026-12-31` |
| `an`, `ap`, `ac`, `ae` | A 이름·가격·포함 횟수·만료일 | `ap=300000&ac=10&ae=` |
| `bn`, `bp`, `bc`, `be` | B 이름·가격·포함 횟수·만료일 | `bp=240000&bc=6&be=` |

예: `?lang=ko&cur=KRW&s=2026-12-22&e=2026-12-27&wd=1234567&cap=&x=&an=10회권&ap=300000&ac=10&ae=&bn=6회권&bp=240000&bc=6&be=`

## 파일 구성

| 파일 | 설명 |
| --- | --- |
| `index.html` | 단일 정적 페이지 (SEO·hreflang·OG·PWA 메타, 일정·달력·비교 카드·푸터·법적 고지 다이얼로그) |
| `styles.css` | 화이트·슬레이트·에메랄드 스타일. 모바일 우선(390px 가로 스크롤 0), 900px↑ 달력 2컬럼 |
| `app.js` | 상태·날짜 계산(UTC 달력 날짜 기준) · 렌더링 · i18n · 달력 · URL 공유 · 테스트용 `window.PassCalc` |
| `i18n/ko.json`, `i18n/en.json`, `i18n/ja.json` | UI 문구·법적 고지·프리셋 이름 (키 동일) |
| `build_i18n.py` | (선택) 정적 `/ko/`, `/en/`, `/ja/` 색인 페이지 생성 스크립트. 기본 v1은 빠른 전환 + `hreflang` 메타만 사용 |
| `manifest.json` | PWA 매니페스트 (상대경로 `start_url: "./"`, `scope: "./"`, `display: "standalone"`) |
| `sw.js` | 서비스 워커 — 앱 셸·i18n·아이콘 사전 캐시, 내비게이션 네트워크 우선 |
| `icons/` | `icon-192.png`, `icon-512.png`, `icon-maskable-192.png`, `icon-maskable-512.png`, `apple-touch-icon.png`(180×180), `favicon.svg` |
| `_headers` | Cloudflare Pages 응답 헤더 (GitHub Pages에서는 `_` 시작 파일이 서빙되지 않아 무시됨) |
| `tests/verify.py` | Playwright 자동 검증 (아래 실행법) |
| `tests/last-run.json` | 마지막 테스트 실행 리포트 (테스트가 생성) |
| `README.md` | 이 문서 |

## 로컬 실행

정적 파일이므로 임의의 HTTP 서버로 열면 됩니다. (i18n JSON을 `fetch`하므로 `file://` 직접 열기는 지원하지 않습니다.)

```bash
cd work/pass-calendar
python3 -m http.server 8000
# http://127.0.0.1:8000/
```

## 자동 검증

```bash
python3 work/pass-calendar/tests/verify.py
```

- 로컬 정적 서버(127.0.0.1 임의 포트) + headless Chromium(Playwright, Python)
- 이 환경의 Chromium은 `libnspr4` 등이 없어 `/workspace/tmp/chromedeps/...`를 자동으로 `LD_LIBRARY_PATH`에 붙입니다 (`CHROME_DEPS_DIR`로 변경 가능)
- 스크린샷 저장: `downloads/pass-calendar/screenshots/` (`SCREENSHOT_DIR` 환경변수로 변경 가능)
- 상세 결과: `tests/last-run.json`

## 정적 다국어 페이지 빌드 (선택)

기본 v1은 한 페이지에서 KO/EN/JA를 즉시 전환하고 `<link rel="alternate" hreflang="...">` 메타만 준비해 둡니다. 검색 색인용 정적 페이지가 필요할 때만:

```bash
python3 work/pass-calendar/build_i18n.py --out work/pass-calendar/dist-i18n
# 결과: dist-i18n/{ko,en,ja}/index.html (사이트 루트에 두고 /ko/ /en/ /ja/ 로 서빙)
```

생성 페이지는 `../styles.css`, `../app.js`, `../i18n/*` 상대경로와 `window.__PASS_FORCE_LANG__`으로 해당 언어를 기본으로 엽니다. `--base-url`로 canonical·hreflang 공개 URL을 지정합니다.

## 배포

### GitHub Pages (현재)

- 배포 원본은 **`gh-pages` 브랜치**이며 `main`과 항상 같은 내용을 유지합니다.
- `main`과 `gh-pages`가 같은 커밋을 가리키면 `https://supanu-a.github.io/pass-calendar/` 가 그대로 서빙됩니다.
- 수정 후: 사이트 루트 파일을 커밋 → `main` 푸시 → 같은 커밋을 `gh-pages`에도 푸시.
- `sw.js`의 `CACHE_NAME`을 올리면 재방문자 캐시가 갱신됩니다 (현재 `pass-calendar-v1`).

### Cloudflare Pages 무료 연결 (3줄)

1. Cloudflare 대시보드 → **Workers & Pages → Create → Pages → Connect to Git**에서 `supanu-a/pass-calendar` 저장소 선택
2. Framework preset **None** · **Build command 비움** · **Output directory** `/`
3. **Save and Deploy** — `_headers`가 자동 적용됩니다 (GitHub 저장소 루트를 그대로 읽음)

## 알려진 한계

- 환율 환산 없음: 통화 전환은 표시 형식 변경이며, 프리셋 예시값만 통화별로 따로 정의됩니다.
- 제외일은 공통 일정 범위 달력에서만 지정할 수 있습니다 (개별 만료일이 공통 종료일을 넘는 구간은 요일·주당 제한만 적용).
- 계산은 참고용이며 업체의 실제 환불·보강·홀딩 규정이 우선합니다.
- `_headers`는 GitHub Pages에서 서빙되지 않습니다 (저장소 원본에는 포함).
