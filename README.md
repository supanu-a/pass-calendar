# 📅 횟수권 A vs B — 실제 회당가·달력 비교기 (pass-calendar)

PT·필라테스·수영·과외·공방 등 **모든 횟수권**을 달력에 대고 비교하는 정적 웹앱입니다.
**2스텝 Wise 스타일**(애시드 그린 `#9FE870` · 딥포레스트 잉크 `#163300` · 연민트 `#E2F6D5`)로, 첫 화면(`1 / 2`)에서는 입력만, `확인`을 누르면 결과(`2 / 2`)가 큰 숫자로 나옵니다.

- 라이브(대표 주소): https://pass-calendar.pages.dev/
- GitHub Pages 사본: https://supanu-a.github.io/pass-calendar/ (canonical은 대표 주소를 가리킴)
- 저장소: `supanu-a/pass-calendar` (공개, `main` = 소스, `gh-pages` = 공개 산출물만)
- 외부 전송 없음 · 로그인 없음 · 정적 파일만으로 동작 (빌드 명령 없음)

## 화면 흐름

### Step 1 · 입력 (`1 / 2`)
- **일정 카드**: 시작일 / 종료일(한국어·일본어 화면은 `yyyy-mm-dd`, 영어는 네이티브 날짜 입력), 가능 요일 알약 칩 `월~일`, 우측 `추가 설정` 접이식(주당 최대 참여 횟수·A/B 만료일), 컴팩트 월간 달력(가능일 클릭 → 제외일 토글, `◀ ▶` 월 이동), 우측 상단 `가능 N일` 배지(+ 제외일 수)
- **A/B 카드**: 종목 예시 칩(`PT` `필라테스` `수영` `과외` `공방`), A/B 이름·포함 횟수·가격 (만료일은 `추가 설정` 안)
- 터치 타깃: 달력 셀·요일·종목 칩·날짜 입력·`추가 설정` 등 약 40~44px
- 모바일 뒤로가기: 결과(`2 / 2`)에서 뒤로가기 → 입력(`1 / 2`)으로 복귀
- 하단 애시드 그린 알약 **`확인`** 버튼
- 설명문·면책·법적 고지 없음 (모두 Step 2 `자세히 보기` 안)

### Step 2 · 결과 (`2 / 2`)
- 승자 요약 `B안 · 회당` + 초대형 숫자(`₩40,000`, 56px bold tabular-nums)
- 연민트 배너 한 줄: `A안보다 회당 ₩10,000 더 저렴` (동률 → `동률`, 한쪽 계산 불가 → `더 저렴`, 양쪽 불가 → 배너 숨김)
- A/B 비교 카드 2줄: `6회 사용 · 4회 기한 내 못 씀 · ₩50,000/회` 형식 (승자 행 강조)
- **`자세히 보기`** 접이식 안:
  - 내역: 이름, 표시 회당가, 소진일(예상 소진일 / 기간 내 소진 불가), 사용 예정일 목록
  - 손익분기: `일정상 불가 · 2회 더`
  - `조건 링크 복사` 버튼
  - 면책 2줄 + `개인정보처리방침` · `이용약관` · `문의` 다이얼로그
- 하단 **`← 다시 입력`** 버튼 → Step 1 즉시 복귀(입력값 유지)
- 헤더 우측 `KO ▾` 드롭다운: 언어(KO/EN/JA)와 통화(₩/$/¥) 전환

## 계산 규칙 상세

| 항목 | 규칙 |
| --- | --- |
| 범위 | 시작일 ~ 종료일 **당일 포함**. 기본 예시 기간은 오늘부터 90일. 종료일을 시작일보다 앞으로 바꾸면 다른 쪽이 자동으로 맞춰짐 |
| 가능일 | 범위 안 · 선택한 요일 · 제외일 아님 |
| 주당 제한 | 월요일 시작 주차(월~일)별 `min(그 주 가능일 수, 제한)`의 합. 사용 예정일은 각 주의 앞선 날부터 채움 |
| 개별 만료일 | 입력하면 그 날짜를 종료일로 사용(공통 시작일부터 계산). 공통 종료일보다 이를 수도, 늦을 수도 있음. 시작일보다 이르면 가능일 0 |
| 개별 만료일과 제외일 | 제외일은 공통 범위 달력에서만 토글되며, 개별 만료일이 공통 종료일을 넘어가도 요일·주당 제한은 그대로 적용 |
| 포함 횟수 0/빈칸, 가격 빈칸 | 0 나눗셈 금지: 실제 사용 `—`, 표시 회당가 `—`, 진짜 회당가 `계산 불가` |
| 동률 판정 | 두 진짜 회당가의 차이가 표시 통화의 최소 단위(원·엔 1, 달러 0.01)보다 작으면 동률 |
| 차이 금액 | `|A 진짜 회당가 − B 진짜 회당가|`를 통화 형식으로 반올림. 반올림 결과 0이면 `더 저렴`만 표시 |
| 소진일 | 포함 횟수번째 사용 예정일. 가능일보다 포함 횟수가 많으면 `기간 내 소진 불가` |
| 손익분기 | 이긴 쪽이 무료(회당 0)면 `무료라 비교 불가`. 그 밖에는 진 쪽이 이긴 쪽 회당가와 같아지려면 필요한 총 사용 횟수 `ceil(진 쪽 가격 ÷ 이긴 쪽 진짜 회당가)`, 구매 횟수보다 많으면 `횟수권 한도상 불가`, 구매 횟수 이하이고 실제 사용 가능 횟수보다 많으면 `일정상 불가` (뒤에 ` · N회 더`) |

## 상태 저장 · 복원

- 모든 입력값은 URL 쿼리로 `history.replaceState` 되고, `조건 링크 복사`로 공유할 수 있습니다.
- 사용자가 입력을 바꾸면 같은 값이 `localStorage`(`passcalc.inputs`)에도 저장되어, 쿼리 없는 주소로 다시 열어도 이전 입력이 복원됩니다.
- 언어(`passcalc.lang`)와 수동 통화(`passcalc.currency`)도 `localStorage`에 기억합니다.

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
| `ko/index.html`, `en/index.html`, `ja/index.html` | 언어별 정적 페이지 (`build_i18n.py --out .` 로 생성해 커밋). 각자 자기 주소가 canonical, 서로 hreflang, 원본 HTML의 lang·title·description·og:locale·og:url이 해당 언어 |
| `404.html` | 없는 주소용 안내 페이지 (`noindex`, KO/EN/JA 페이지 링크) |
| `index.html` | 단일 정적 페이지 (Step 1 입력·Step 2 결과·`자세히 보기`·법적 고지 다이얼로그, SEO·hreflang·OG·PWA 메타) |
| `styles.css` | Wise 스타일(애시드 그린·딥포레스트 잉크·연민트). 모바일 우선 390×844 한 화면, 760px↑ 애시드 그린 캔버스 + 중앙 440px 앱 프레임. 1024px↑(PC)는 풀폭 sticky 상단 바 + 왼쪽 입력 / 오른쪽 `sticky` 결과 패널 2단 |
| `layout.js` | PC(≥1024px) 전용 보조 스크립트 — 입력이 바뀔 때마다 `window.PassCalc.desktopLive()`로 오른쪽 결과 패널을 실시간 갱신, 모바일 폭으로 돌아가면 `restoreStep()`으로 2스텝 상태 복원 |
| `app.js` | 상태·날짜 계산(UTC 달력 날짜 기준) · 2스텝 전환 · 렌더링 · i18n · 달력 · URL/localStorage · 테스트용 `window.PassCalc` |
| `i18n/ko.json`, `i18n/en.json`, `i18n/ja.json` | UI 문구·프리셋 이름·법적 고지 (키 동일, EN만 단수형 `*One` 키 3개 추가) |
| `fonts/` | `fonts.css`(@font-face) · `PretendardVariable.woff2` · `Inter-latin(-ext).woff2`(가변 글꼴, 500~800) (로컬 폰트, 오프라인 캐시 포함). `₩`는 Inter latin-ext 글리프 사용. 라이선스: `LICENSE-Pretendard.txt`, `LICENSE-Inter.txt` (SIL Open Font License 1.1) |
| `build_i18n.py` | (선택) 정적 `/ko/`, `/en/`, `/ja/` 색인 페이지 생성 스크립트 |
| `manifest.json` | PWA 매니페스트 (`theme_color: #9FE870`, `background_color: #F5F8F0`, 상대경로 `start_url: "./"`, `scope: "./"`, `display: "standalone"`) |
| `sw.js` | 서비스 워커 — 앱 셸·폰트·i18n·아이콘 사전 캐시(`pass-calendar-v4-9-1`), 내비게이션 네트워크 우선 + 앱 셸(`/`·`/index.html`·`/ko/`·`/en/`·`/ja/`)만 캐시 폴백. 그 밖의 문서(`/privacy`·`/expiry/` 등)는 오프라인일 때 계산기 화면 대신 문서용 오프라인 안내(503) |
| `icons/` | 애시드 그린·포레스트 잉크 아이콘: `icon-192.png`, `icon-512.png`, `icon-maskable-192.png`, `icon-maskable-512.png`, `apple-touch-icon.png`(180×180), `favicon.svg` |
| `_headers` | Cloudflare Pages 응답 헤더 (GitHub Pages에서는 `_` 시작 파일이 서빙되지 않아 무시됨) |
| `_redirects` | Cloudflare Pages 리디렉트 — GSC 인증 `.html` 주소만 `.txt`로 200 프록시 (308 회피). 내부 문서는 산출물 allowlist(`ops/publish_allowlist.txt`)에서 빠져 404 |
| `google958add09e59c6094.html` · `google958add09e59c6094.txt` | Google Search Console HTML 파일 소유권 인증(53B). `.txt`는 Cloudflare Pages 200 프록시용 사본 |
| `robots.txt`, `sitemap.xml` | 검색 색인용 (대표 주소 기준, 12 URL = `/` `/ko/` `/en/` `/ja/` + 서브페이지 7 + `/privacy`) |
| `pt/` · `pilates/` · `swim/` · `break-even/` · `expiry/` · `refund/` · `faq/` | SEO 서브페이지 7장 (`index.html` — 자체 완결형, 인라인 CSS·JSON-LD). 2026-12-25 Phase 2, canonical은 각자 주소 |
| `docs/seo-phase2.md` | SEO Phase 2 서브페이지 7장 — 슬러그·title·JSON-LD·숫자 대조 근거 요약 |
| `tests/verify.py` | Playwright 자동 검증 (아래 실행법) |
| `tests/logic-test.js` | 브라우저 없이 도는 계산 경계(윤년·만료일·동률·손익분기)·SEO 정적 점검 (`node tests/logic-test.js`) |
| `tests/fixtures/sw-v3-patch.js` | 캐시 교체 회귀 테스트용 v3 서비스 워커 사본 |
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
# 저장소 루트(pass-calendar/)에서 바로 실행할 때는: python3 tests/verify.py
```

- 로컬 정적 서버(127.0.0.1 임의 포트) + headless Chromium(Playwright, Python)
- 이 환경의 Chromium은 `libnspr4` 등이 없어 `/workspace/tmp/chromedeps/...`를 자동으로 `LD_LIBRARY_PATH`에 붙입니다 (`CHROME_DEPS_DIR`로 변경 가능)
- 스크린샷 저장: `downloads/pass-calendar/screenshots/` (`SCREENSHOT_DIR` 환경변수로 변경 가능)
  - Wise 리디자인 필수 4장: `wise-mobile-step1.png`, `wise-mobile-step2.png`, `wise-desktop-step1.png`, `wise-desktop-step2.png` (+ `-details`, `-en`, `-ja` 변형)
- 상세 결과: `tests/last-run.json`
- 브라우저 없이: `node tests/logic-test.js` (계산 경계·canonical·hreflang·sitemap·404)
- 테스트 26그룹: 기본 시나리오(2스텝), 가능일 0일, 윤년·월말 경계, 주당 제한·요일, 개별 만료일, 동률·무효 입력, URL 링크 복원, 다국어·통화, 프리셋 5종, `자세히 보기`·법적 고지, PWA·폰트·메타, `build_i18n.py`, 390×844·1280×800 레이아웃(가로 스크롤 0·₩ 글리프·콘솔 오류 0), 2스텝 전환(`확인` → Step 2 → `← 다시 입력` → Step 1 복귀·값 유지·재확인 갱신), 한국어·일본어 날짜 표시 yyyy-mm-dd 통일, 모바일 터치 타깃 확대(440px 포함), 추가 설정 접이식(주당 최대·만료일) 계산·복원, 모바일 뒤로가기(2 / 2 → 1 / 2) 동선, 본전 불가·기한 내 못 씀 문구(KO/EN/JA), 기본 기간 90일, 서비스 워커 캐시 교체(v3·v2 → v4-9-1, 자동 새로고침 1회, 오프라인), 대표 주소 메타·robots·sitemap(12 URL)·서브페이지 7장·GSC 인증 파일·푸터 허브 링크, 손익분기 실패 이유(횟수권 한도·일정) 분리, `/ko/ /en/ /ja/` 언어 페이지·무료 승자·표시 단위 미만 동률·404, 입력값 지우기 되돌리기 토스트·320px EN/KO/JA 버튼 겹침 0, 오프라인 문서 안내(503)

## 다국어 페이지 (`/ko/` `/en/` `/ja/`)

검색엔진이 언어별 페이지를 따로 색인하도록 언어마다 정적 페이지를 둡니다(v4.4). 루트 `/`는 x-default(방문자 환경으로 언어 자동 선택)이고, `/ko/` `/en/` `/ja/`는 각자 자기 주소가 canonical이며 서로를 hreflang으로 가리킵니다. `sitemap.xml`에는 네 주소가 각각 들어 있습니다.

`index.html`이나 `i18n/*.json`의 제목·설명을 바꾸면 언어 페이지를 다시 만들어 함께 커밋합니다 (Cloudflare Pages는 빌드 명령이 없음):

```bash
python3 build_i18n.py --out .
# 결과: ko/index.html, en/index.html, ja/index.html
```

생성 페이지는 본문까지 해당 언어로 미리 렌더링됩니다(v4.5): `data-i18n`·`data-i18n-placeholder`·`data-i18n-aria-label`, 요일 버튼, 달력 요일, 기본 예시 문구, 법적 고지 다이얼로그를 `app.js`의 `applyI18n()`과 같은 값으로 채우므로 JS 없이 받은 HTML도 그 언어입니다. 계산 결과처럼 입력에 따라 바뀌는 숫자는 JS가 다시 그립니다. 생성 페이지는 `../styles.css`, `../app.js`, `../fonts/*`, `../i18n/*` 상대경로와 `window.__PASS_FORCE_LANG__`으로 해당 언어를 기본으로 엽니다(`?lang=`이 있으면 그 값이 우선). `--base-url`로 canonical·hreflang·og:url 공개 URL을 지정합니다. `node tests/logic-test.js`가 커밋된 페이지의 메타를 확인하고, `tests/verify.py` 24번 그룹이 빌드 결과와 같은지 비교합니다.

## 배포

### 공개 산출물 allowlist (Cloudflare Pages·GitHub Pages 공통)

- 저장소 루트를 그대로 올리지 않는다. **`ops/publish_allowlist.txt`에 적은 파일·폴더만** `ops/stage_dist.py`가 새 폴더로 복사한다. 내부 문서(`CLAUDE.md`·`README.md`·`docs/`·`ops/`·`tests/`·`build_i18n.py`)는 산출물에 들어가지 않는다.
- `ops/stage_dist.py`는 복사 뒤 ① 금지 파일·문서·스크립트가 없음 ② 필수 공개 파일이 있음 을 확인하고, 어긋나면 종료 코드 1로 멈춘다. `node tests/logic-test.js`·`bash ops/verify.sh`도 staging 결과를 검사한다.
- 공개 파일을 새로 만들면 `ops/publish_allowlist.txt`에 추가한다(빠지면 404가 된다).
- `_redirects`는 이제 접근 제어가 아니라 GSC 인증 200 프록시로만 쓴다.
- 참고: Cloudflare Pages는 지운 자산을 자체 보존 캐시에 최대 1주일가량 남길 수 있다. 예전 배포에 있던 파일이 바로 404가 되지 않으면 배포 후 `bash ops/verify_live.sh`로 확인한다.

### Cloudflare Pages (대표 주소)

- https://pass-calendar.pages.dev/ — GitHub 저장소 `main`과 연결되어 push하면 자동 재배포됩니다. 프로젝트 설정: Framework preset **None** · **Build command** `python3 ops/stage_dist.py dist` · **Build output directory** `dist`.
- 이 빌드 명령이 비어 있으면 저장소 루트가 그대로 배포되어 내부 문서가 다시 공개됩니다. 다시 연결할 때도 같은 설정을 넣는다.
- canonical·og:url·hreflang·sitemap·robots는 이 주소를 가리킵니다.

### GitHub Pages (사본)

- 배포 원본은 **`gh-pages` 브랜치**이며 `main`과 같은 커밋이 아니다. `ops/deploy.sh`가 `ops/stage_dist.py`의 공개 산출물 폴더 그대로 `gh-pages` 커밋 트리를 만들어 푸시한다(내부 문서 없음).
- `main`을 고치고 커밋 → `bash ops/deploy.sh` (verify → staging → main push → gh-pages push).
- `sw.js`의 `CACHE_NAME`을 올리면 재방문자 캐시가 갱신됩니다 (현재 `pass-calendar-v4-9-1`). 새 서비스 워커가 적용되면 `app.js`가 세션당 1회 새로고침하고, 이 기능이 없던 v1~v3 캐시에서 넘어온 창은 `sw.js`가 한 번 다시 엽니다. 삭제 대상은 `pass-calendar-` 접두사 캐시뿐입니다.

## 알려진 한계

- 환율 환산 없음: 통화 전환은 표시 형식 변경이며, 프리셋 예시값만 통화별로 따로 정의됩니다.
- 제외일은 공통 일정 범위 달력에서만 지정할 수 있습니다 (개별 만료일이 공통 종료일을 넘는 구간은 요일·주당 제한만 적용).
- 계산은 참고용이며 업체의 실제 환불·보강·홀딩 규정이 우선합니다.
- `_headers`는 GitHub Pages에서 서빙되지 않습니다 (저장소 원본에는 포함).
- 한국어·일본어 화면의 날짜는 `yyyy-mm-dd`로 표시하며(탭하면 네이티브 날짜 피커), 영어 화면은 열람 브라우저의 로케일 표시를 따릅니다.
