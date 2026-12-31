# 횟수권 달력 비교기 (pass-calendar) — 결정·검수 기록

## 한눈에
PT·필라테스·수영·과외·공방 같은 횟수권을 2개(A vs B) 놓고, 실제 남은 날짜와 회당 가격을 한 화면에서 비교하는 정적 웹툴.
대표 주소: https://pass-calendar.pages.dev/ (GitHub Pages 사본: https://supanu-a.github.io/pass-calendar/)

## 버전 이력
| 버전 | 날짜(KST) | 커밋 | 내용 | 검증 |
| --- | --- | --- | --- | --- |
| v1 | 2026-12-22 | `b071193d` | 첫 배포(입력→결과 2스텝). 13/13 그룹 | Pages 빌드 success |
| v2 | 2026-12-22 | `a4a87af1` → `871ec176` | Wise 스타일 전면 리디자인(초대형 숫자, 애시드 그린, 흰 카드), 폰트 번들 + OFL 라이선스 추가 | 14/14 · 767 체크, 라이브 60/60 |
| v3 | 2026-12-23 | `71355c6b` | 뮤지 실화면 검수 반영: 날짜 `yyyy-mm-dd` 통일(KO/JA), 터치 타깃 40/44px, `추가 설정` 접이식, 모바일 뒤로가기 `2/2→1/2`, `CACHE_NAME = pass-calendar-v3-patch` | 18/18 · 854 체크, 라이브 52/52 |
| v4 | 2026-12-23 | `7251793a` | 본전 불가 문구, `소멸` → `기한 내 못 씀`, 기본 예시 기간 90일, 서비스 워커 캐시 갱신(`CACHE_NAME = pass-calendar-v4`) | 로컬 21/21 · 907 체크 |
| v4.1 | 2026-12-23 | `639c6cf6` | 도달하지 않는 손익분기 분기·미사용 i18n 키 삭제, `CACHE_NAME = pass-calendar-v4-1` | 로컬 21/21 · 907 체크 |
| v4.2 | 2026-12-23 | `cf872cc8` | 대표 주소를 Cloudflare Pages로 통일, `robots.txt`·`sitemap.xml`, 푸터 허브 링크, `CACHE_NAME = pass-calendar-v4-2` | 로컬 22/22 · 935 체크 |
| v4.3 | 2026-12-23 | `a5dca460` | 손익분기 실패 이유를 `횟수권 한도상 불가` / `일정상 불가`로 분리, `CACHE_NAME = pass-calendar-v4-3` | 로컬 23/23 · 994 체크 |
| v4.4 | 2026-12-24 | `656a6cc` | `/ko/ /en/ /ja/` 정적 언어 페이지·hreflang·sitemap 4개 URL, 무료 승자 `무료라 비교 불가`, 표시 단위 미만 차이 동률, `404.html`, `CACHE_NAME = pass-calendar-v4-4` | `node tests/logic-test.js` 88/88 · `verify.py` 미실행(브라우저 없음) |
| v4.5 | 2026-12-24 | `e3207c3` + 후속 | `/en/` `/ja/`(및 `/ko/`) 본문을 빌드 때 해당 언어로 미리 렌더링(예시 금액·가격 기호도 언어 기본 통화 $·¥), `og:site_name`·`apple-mobile-web-app-title` 번역, `CACHE_NAME = pass-calendar-v4-5`. 계산 로직 변경 없음 | `node tests/logic-test.js` 통과 · `verify.py` 미실행(브라우저 없음) |
| v4.6 | 2026-12-24 | (이 커밋) | 화면 안 개인정보처리방침 문구를 사실대로 수정(KO/EN/JA): 언어·통화와 마지막 입력값이 브라우저 저장소에만 남음, 현재 광고 없음. 확인할 수 없던 "개인을 식별하는 정보는 수집하지 않습니다" 문장 삭제. `CACHE_NAME = pass-calendar-v4-6` | `node tests/logic-test.js` 통과 · `verify.py` 미실행(브라우저 없음) |
| v4.7 | 2026-12-24 | (이 커밋) | 첫 화면에 `입력값 지우기` 버튼(KO/EN/JA): 저장된 마지막 입력값(`passcalc.inputs`)을 지우고 입력 칸을 비움(기간은 기본 90일로, 언어·통화 설정은 유지). 화면 안 개인정보 문구와 `privacy.html`에 안내 추가. `CACHE_NAME = pass-calendar-v4-7` | `node tests/logic-test.js` 통과 · `verify.py` 미실행(브라우저 없음) |
| v4.8 | 2026-12-27 | (이 커밋) | PC(≥1024px) 풀폭 2단 sticky 실시간 레이아웃: 440px 휴대폰 프레임 해체, 풀폭 sticky 상단 바(56px), 왼쪽 입력 / 오른쪽 `sticky` 결과 패널(476px, `top:68px`, `max-height:calc(100vh - 80px)`, 내부 스크롤), `layout.js`가 입력 변경마다 결과를 실시간 갱신(`PassCalc.desktopLive`·`restoreStep`). 모바일(<1024px) 2스텝 무변경. `CACHE_NAME = pass-calendar-v4-8` | `node tests/logic-test.js` 115/115 · `bash ops/check_i18n.sh` 통과 · `python3 tests/verify.py` 23/24 그룹·1103/1105(390×844 첫 화면 높이 893 실패 2건은 변경 전부터 있던 이 환경 폰트 메트릭 차이, 데스크톱 1280×800 전부 통과) · `ops/predeploy_check.py` 통과 63·실패 0·경고 7 |
| v4.9 | 2026-12-28 | (이 커밋) | 감사 패치: 만료일 설명 오류·개인정보 문구 정정, 내부 문서 주소 302, `/privacy` canonical, 글자 대비 4.5:1 이상, 글꼴 이중 다운로드 제거(Inter 8개 → 2개), 가이드·개인정보 링크, `og:image` 전 페이지, 모바일 첫 화면 높이 893 → 844px. `CACHE_NAME = pass-calendar-v4-9`. 계산 로직 변경 없음 | `logic-test.js` 195/195 · `check_i18n.sh` 통과 · `verify.py` 24/24 그룹·1111/1111 · `predeploy_check.py` 통과 76·실패 0·경고 0 (작업 브랜치, 미배포) |
| v4.9.1 후속 | 2026-12-30 | (이 커밋) | Windows에서도 언어 페이지가 같은 결과로 나오도록 `build_i18n.py`가 항상 LF 줄바꿈으로 저장. 공개 파일·캐시 버전 변경 없음 | `logic-test.js` 257/257 · `check_i18n.sh` 통과 · `verify.py` 26/26 그룹·1213/1213 · `predeploy_check.py` 통과 76·실패 0·경고 0 |
| v4.9.2 | 2026-12-30 | (이 커밋) | 접근성(Impeccable detect): 달력 범례(`가능일`·`제외일`·`불가`) `.legend-item` 10.5px → 12px. 캐시 `pass-calendar-v4-9-2`. | 아래 테스트 결과 참조 |
| v4.10 | 2026-12-31 | (작업 브랜치 `impeccable/design-pass`, 배포 전) | 디자인 정리(Impeccable critique→layout→bolder→polish): 결과를 연두 면으로, 쓴 횟수·못 쓴 횟수를 도장 칸으로 표시(`layout.js`가 화면 숫자만 읽음, 합계 60회까지), PC에서 A/B 나란히, 글자 12px 이상, 태블릿 터치 40px, 가이드 7장은 카드 대신 본문 중심. 계산·문구·메타 무변경. 캐시 `pass-calendar-v4-10` | `logic-test.js` 257/257 · `check_i18n.sh` 통과 · `verify.py` 26/26 그룹 · `predeploy_check.py` 통과 52·실패 0·건너뜀 1 |

## 정한 것
- **2스텝 UI**: 입력은 가운데만 → `확인` → 결과가 다음 화면. 첫 화면에 달력·결과·고지를 다 펼치지 않는다.
- **디자인 방향**: 찬우님 선택(2026-12-22)으로 B · Wise — 큰 숫자 + 애시드 그린.
- **비교 기준**: 주당 횟수·남은 횟수·만료일·휴무 요일로 예상 소진일과 회당 가격, 손익분기 횟수 표시.
- **범위**: 무로그인·서버 없음(브라우저 계산), 입력은 `localStorage`에만 저장, 공유 링크는 URL 파라미터.
- **미확인**: 실기기 소프트 키보드 가림·세이프에어리어·하드웨어 뒤로가기는 에뮬레이션 기준이라 미확인.

## v4 변경 내용
- **손익분기**: 실제 사용 가능 횟수가 본전 횟수보다 적으면 `기간 안에는 본전 불가 · N회 더`(EN/JA 동일 취지). 이 줄은 회당가가 더 비싼 쪽에 대한 것이라 계산상 항상 이 조건에 해당한다.
- **못 쓰는 횟수**: 추정임이 드러나게 KO `기한 내 못 씀`, EN `not used by expiry`, JA `期限内に使えない分`.
- **기본 예시**: 오늘부터 90일. 직접 바꾼 입력은 저장값을 그대로 복원한다. 프리셋은 기간을 바꾸지 않는다.
- **캐시 갱신**: 설치 때 셸을 `cache: 'reload'`로 새로 받고, 새 SW로 바뀌면 세션당 1회 새로고침한다. v1~v3 캐시에서 넘어온 창은 SW가 한 번 다시 연다.
- **함께 고친 것**: 캐시 삭제를 `pass-calendar-` 접두사로 제한(같은 도메인의 다른 앱 보호), 앱 문서가 아닌 응답이 `index.html` 캐시를 덮어쓰지 않게 함.

## v4.1 변경 내용
- **손익분기**: `기간 안에는 본전 불가 · N회 더`만 남기고 `details.breakeven` 분기와 KO/EN/JA 키를 삭제. 오차로 더 필요한 횟수가 0 이하이면 손익분기 영역을 숨긴다.
- **캐시**: `pass-calendar-v4-1`. v4에서는 기존 `controllerchange` 1회 새로고침으로 교체된다.

## v4.2 변경 내용
- **대표 주소**: `https://pass-calendar.pages.dev/`. canonical·og:url·hreflang·sitemap·robots·`build_i18n.py` 기본값을 교체. GitHub Pages는 삭제·리다이렉트 없이 유지.
- **푸터**: `자세히 보기` 법적 고지 아래에 허브 링크(KO `다른 계산기 보기` / EN `More tools` / JA `他の計算ツール`), 터치 높이 44px.
- **오프라인**: Cloudflare Pages의 `/index.html` → `/` 리다이렉트 때문에 첫 방문 직후 오프라인 열기가 실패할 수 있어, 리다이렉트 표시를 제거한 응답으로 폴백(로컬에서 리다이렉트를 흉내 내어 재현·확인).

## v4.3 변경 내용
- **이유 분리**: 본전 횟수 n이 구매 횟수보다 많으면 `횟수권 한도상 불가 · (n-구매)회 더`, n이 구매 횟수 이하이고 사용 가능 횟수보다 많으면 `일정상 불가 · (n-사용)회 더`. 그 외에는 숨김.
- **기본 90일 예시**: 이제 `횟수권 한도상 불가 · 2회 더`로 표시된다(본전 8회 > 6회권).
- **i18n**: KO/EN/JA에서 `details.breakevenImpossible`을 지우고 `details.breakevenLimit`·`details.breakevenSchedule`을 추가.
- **회귀 테스트**: 23번 그룹 추가(두 이유, n = 구매·구매+1 경계, 만료일 포함·제외일, 윤년, 동률, 3개 언어, 키·캐시명).
- **캐시**: `pass-calendar-v4-3`.

## 남은 일
- 다국어(i18n) 정적 빌드 — 이미 `i18n/`·`build_i18n.py` 기반 KO/EN/JA 지원

## 참여
파누(총괄) · Dots(계산 명세·테스트) · 뮤지(UX 배치안·실화면 검수) · Gem(라벨·AI 티 검수) · Claude(구현·배포)

## v4.4 변경 내용 (2026-12-24, 찬우님 결정: 감사 리포트 추천대로)
- **다국어 색인**: `?lang=` 주소가 모두 루트를 canonical로 가리켜 hreflang이 성립하지 않던 문제를 `/ko/ /en/ /ja/` 정적 페이지로 해결. 루트는 x-default·자기 canonical 유지. `?lang=` 주소는 그대로 동작하고 canonical은 루트.
- **무료 승자**: 이긴 쪽 회당가가 0이면 손익분기 줄에 `무료라 비교 불가`(EN `Free, so there's no break-even to compare` / JA `無料のため比較できません`). 이전에는 `Infinity회 더`가 나왔음.
- **동률**: 회당가 차이가 표시 통화 최소 단위(원·엔 1, 달러 0.01)보다 작으면 동률.
- **404**: `404.html` 추가(`noindex`). 이전에는 없는 주소도 메인 페이지가 200으로 열렸음.
- **서비스 워커**: 언어 페이지 3개를 사전 캐시하고, 오프라인일 때 `/en/` 등은 자기 언어 페이지로 폴백.
- **감사 리포트**: `audit/2026-12-24` 브랜치 `docs/audit-2026-12-24.md`.

## v4.5 변경 내용 (2026-12-24, 찬우님 결정: 추천대로)
- **언어 페이지 미리 렌더링**: v4.4에서는 `/en/` `/ja/` 원본 HTML의 본문이 한국어였고 JS가 바꿨음(검색·미리보기에 불리). `build_i18n.py`가 `applyI18n()`과 같은 번역을 정적 HTML에 넣어, JS 없이 받은 HTML도 영어·일본어로 읽힘. `app.js`·계산 로직은 그대로.
- **예시 금액**: 언어 페이지의 기본 예시 가격·통화 기호·결과 예시 금액을 그 언어의 기본 통화(EN `$`, JA `¥`)로 맞춤. 값은 `app.js` `PRESETS.pt`와 같고 `tests/logic-test.js`가 일치를 검사.

## 2026-12-24 법적·공유 페이지 (찬우님 결정: 추천대로)
- `privacy.html`(개인정보처리방침, 코드에서 확인한 브라우저 저장값·외부 요청만 기재, 문의는 GitHub Issues), `og-image.png`(1200×630 공유 이미지)와 `og:image` 태그, 첫 페이지 `<link rel="privacy-policy">` 추가.
- 계산 로직·기존 화면 문구는 그대로. 서비스 워커 캐시 이름은 올리지 않음(첫 페이지는 네트워크 우선이라 바로 반영).
- `ops/predeploy.json`의 `optional`을 비워 404·privacy·og:image를 필수 점검으로 올림.

## 2026-12-25 SEO Phase 2 서브페이지 7장 · GSC 인증 파일(2026-12-25 아침 GitHub 동기화)
- 라이브에 먼저 올라간(2026-12-25 07:31 KST Cloudflare Pages 직접 업로드 `c9d8819c`) `/pt/` `/pilates/` `/swim/` `/break-even/` `/expiry/` `/refund/` `/faq/` 7장과 `sitemap.xml`(11 URL = 기존 `/` `/ko/` `/en/` `/ja/` 4 URL + hreflang 4종 유지 + 서브 7 URL, `lastmod` 2026-12-25)을 `main`·`gh-pages`에 같은 byte로 커밋했다. 화면 문구·계산 로직·서비스 워커 캐시(`pass-calendar-v4-7`)는 바꾸지 않음.
- `google958add09e59c6094.html`(53B) + 같은 내용 `google958add09e59c6094.txt` + `_redirects`(GSC `.html` 주소만 `.txt`로 200 프록시 — Pages 기본 308 회피) + `_headers` 1항목 추가. Google Search Console `https://pass-calendar.pages.dev/` 속성 HTML 파일 인증·`sitemap.xml` 제출용.
- 서브페이지 7장은 공유 이미지가 없다(`twitter:card` summary) → `ops/predeploy.json` `optional`에 `og:image`를 되돌려 이 항목만 경고로 둔다. 첫 페이지 `og:image`는 `tests/verify.py` 22에서 확인.
- `tests/verify.py` 22: sitemap 기대값을 11 URL·`lastmod`(앞 4개 2026-12-24, 서브 7개 2026-12-25)로 갱신, 앞 4 URL의 hreflang 4종 유지·서브 7 URL에는 hreflang 없음, 7장 200·noindex 없음·`<meta name="robots">` 없음·canonical, GSC 인증 파일 200·본문, `_redirects` 규칙 확인 추가. `tests/logic-test.js`의 sitemap 기대값도 11 URL로 갱신.
- 상세: `docs/seo-phase2.md`.

## v4.8 변경 내용 (2026-12-27, PC 풀폭·2단 sticky)
- **데스크톱 ≥1024px**: `@media (min-width: 1024px)` 블록만 추가(모바일 규칙 무변경). `html, body` 배경을 연그린으로, `.shell`/`.app` 프레임 해체(폭 100%, 둥근 모서리·그림자·overflow 해제).
- **상단 바**: `.app-head` 풀폭 `sticky; top:0; height:56px; z-index:50`, 좌우 패딩 `max(24px, calc((100% - 1280px)/2))`.
- **2단 격자**: `.app-main` `grid-template-columns: minmax(0,1fr) 476px; column-gap:20px; max-width:1280px`. 왼쪽 `#step1`(입력) / 오른쪽 `#step2`(결과)를 `hidden`이어도 `display:flex !important`로 항상 표시. `#step2`는 `position:sticky; top:68px; max-height:calc(100vh - 80px); overflow-y:auto`.
- **실시간 브리지 `layout.js`(신규)**: `window.PassCalc.desktopLive()`로 두 단을 함께 보여 주고 다시 그리며, 입력·변경·클릭·언어 전환마다 결과 갱신. 모바일 폭으로 돌아가면 `restoreStep()`으로 기존 2스텝 상태 복원. 계산 로직 변경 없음.
- **서비스 워커**: `CACHE_NAME = pass-calendar-v4-8`, 사전 캐시에 `./layout.js` 추가.
- **테스트**: `tests/verify.py` t13 데스크톱 검사를 2단·sticky·실시간 갱신(가격 300,000→600,000 ⇒ 회당 ₩40,000)으로 교체, 기본 뷰포트를 모바일 390×844로 되돌림. 이 환경 결과 23/24 그룹·1103/1105 — 390×844 첫 화면 높이 893 실패 2건은 변경 전 스냅샷과 같은 수치의 기존 실패다. t11의 '서비스 워커 activated' 검사는 간헐적으로 1회 실패했다가 단독 재실행에서 91/91 통과했다.

## v4.9 변경 내용 (2026-12-28, 찬우님 결정: 감사 TOP 10 패치를 작업 브랜치에만 적용)
- **문구 정정**: `/expiry/`의 "만료일이 종료일보다 늦으면 종료일까지만"은 계산(만료일까지 셈)과 반대여서 고침. 입력 조건은 URL에 들어가 새로고침·링크 열기·페이지 이동 때 호스팅 사업자에게 전달될 수 있으므로 "서버로 전송되지 않습니다"를 `입력값을 따로 저장하는 서버는 없습니다`로 바꾸고 `privacy.html`·i18n `privacy.body`에 설명(시행일 2026-12-28).
- **공개 범위**: `_redirects`로 `CLAUDE.md`·`README.md`·`build_i18n.py`·`docs/`·`ops/`·`tests/`를 첫 페이지로 302. GitHub Pages 사본에는 적용되지 않는다.
- **주소**: 개인정보 페이지의 canonical·og:url·sitemap·링크를 `/privacy`로 통일(Pages가 `/privacy.html`을 308로 옮김). 로컬 점검 서버도 `/foo` → `foo.html`을 흉내 낸다.
- **대비**: `--ink-2 #4F6841`, `--ink-3 #587047`, `--ink-4 #5A7349`(비활성 날짜 제외 4.5:1 이상).
- **글꼴**: Inter 굵기별 파일 8개는 같은 가변 글꼴의 사본이라 `Inter-latin(-ext).woff2` 2개로 줄임. 서비스 워커는 `.woff2`만 HTTP 캐시를 재사용. 로컬 첫 방문 전송량 5,316,814B → 약 2.59MB.
- **링크·공유**: `자세히 보기` 아래에 가이드 7개와 `/privacy` 링크(KO/EN/JA), 서브페이지 푸터에 개인정보 링크, 서브페이지·`privacy.html`에 `og:image`. `ops/predeploy.json` `optional`은 다시 비움.
- **모바일 높이**: v4.8 기록의 "환경 폰트 메트릭 차이"는 잘못된 판단이었다. 같은 환경에서 v4.6은 844px, `입력값 지우기` 버튼이 들어간 v4.7부터 893px이다. 759px 이하에서 이 버튼을 `확인`과 한 줄에 두어 844px로 되돌림.

## v4.9.1 변경 내용 (2026-12-28, 찬우님 승인: 3인 교차 검증 보완 3건)
- **① 입력값 지우기 오탭 복구**: 모바일 `확인` 바로 옆(6px)의 `입력값 지우기`를 잘못 눌러도 바로 잃지 않도록, 지운 입력값을 화면 메모리에 7초 보관하고 `입력값을 지웠어요 · 되돌리기` 토스트(`#clearToast`·`#clearUndoBtn`, `role="status"`)로 복원한다. 입력을 다시 바꾸거나 `확인`을 누르면 토스트를 거두고, 되돌리기용 값은 localStorage에 새로 쓰지 않는다. 360px 이하 푸터 간격·여백을 줄여 320px 영어 `Clear inputs`·`See result`가 겹치거나 잘리지 않게 함.
- **② 서비스 워커 오프라인 폴백**: 오프라인일 때 `/privacy`·`/expiry/` 같은 문서에도 루트 계산기 HTML을 돌려주던 문제를 고침. 캐시 폴백은 앱 셸(`/`·`/index.html`·`/ko/`·`/en/`·`/ja/`)만 하고, 그 밖의 문서는 문서용 오프라인 안내(HTTP 503, KO/EN/JA, 홈 링크)를 보여 준다. `CACHE_NAME = pass-calendar-v4-9-1`.
- **③ 개인정보 문구·내부 문서 allowlist**: 화면 개인정보 다이얼로그(KO/EN/JA)와 `privacy.html`에 `연락처 전용 입력란 없음 · A/B 이름 칸에는 상품명만 · 민감정보 금지`, 횟수권 이름(`an`·`bn`)이 URL에 들어감, 같은 출처 Referer, 지우기·되돌리기 뒤에도 지워지지 않는 방문 기록·보낸 링크·호스팅 접속 기록 경고를 추가. 배포는 `ops/publish_allowlist.txt`의 allowlist만 `ops/stage_dist.py`가 새 폴더로 복사하고, `ops/deploy.sh`가 그 산출물로 `gh-pages` 커밋을 만든다. `_redirects`의 내부 문서 302는 제거(GSC 200 프록시만 남김). `ops/check_publish.py`가 라이브에서 내부 문서 404를 확인한다.
- **테스트**: `logic-test.js`에 allowlist·staging 검사 추가, `tests/verify.py`에 25(되돌리기 토스트·320px)·26(오프라인 문서 안내) 그룹 추가, 캐시명 v4-9-1 갱신. t11의 서비스 워커 상태 확인은 `activated`가 될 때까지 기다리도록 고쳐 간헐적 1회 실패를 없앰.

## 2026-12-31 톤 통일 (작업 브랜치 `impeccable/unify-tone`, 배포 전)
- tools-123·4호와 같은 헤더·카드·버튼 톤(뉴트럴 바탕, 얇은 선, 카드 14px·컨트롤 10px, 먹색 버튼, 인디고 강조). 계산식·데이터·head 메타·id/data-* 무변경.
- 캐시명 `pass-calendar-v4-11`. 연두(Wise) 팔레트·알약 버튼 교체에 맞춰 `tests/verify.py`의 색·라운드 기대값 갱신(manifest·theme-color 메타는 유지).
- 검증: 로직 테스트 + `tests/verify.py` 통과.
