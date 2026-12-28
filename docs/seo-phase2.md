# SEO Phase 2 — 서브페이지 7장 (2026-12-25)

- 대표 주소: `https://pass-calendar.pages.dev/`
- 초안 근거: `work/seo-phase2-drafts/MANIFEST.md`(같은 날 로컬 초안 — 이 저장소 밖 작업 기록). 숫자는 라이브 `app.js`의 `computeAvailable`·`listAvailableDates`·`computePass`·`winnerOf`·`renderBreakeven`·`fmtCurrency` 규칙을 복제해 만들었고, 조건 URL 19개 시나리오를 라이브 계산기에서 직접 열어 결과 DOM과 대조했다(19/19 일치).
- 7장 모두 자체 완결형 `index.html`(인라인 CSS·JSON-LD, 외부 JS 0). 폰트만 `../fonts/fonts.css`(Inter·Pretendard)를 참조한다.
- 모든 페이지: `canonical` = `og:url` = 자기 주소, breadcrumb 3단(계산기 → 도구 홈 → 페이지), 상단 `← 계산기로`(`/`), 푸터에 허브 `https://tools-123.pages.dev/`. `aggregateRating`·`review` 없음, 광고·제휴 링크 0.
- 공통 면책: "단순 참고용 계산입니다" · "비공식 독립 도구" · 기준일 2026-12-25. `/refund/`는 "환불액 계산기가 아닙니다"·법률 자문 아님을 명시.
- 공유 이미지: 2026-12-28(v4.9)부터 7장 모두 첫 페이지와 같은 `og-image.png`, `twitter:card` = `summary_large_image`. 그 전에는 없었다.
- 서브페이지 7장은 한국어 단일 문서다. `/ko/` `/en/` `/ja/` 정적 언어 페이지는 그대로 유지한다.

| 슬러그 | `<title>` | H1 | JSON-LD | FAQ(화면=LD) |
|---|---|---|---|---|
| `/pt/` | PT 10회권 실제 회당 가격 — 못 간 날 빼고 진짜 단가 | PT 10회권, 진짜 회당 얼마일까? | BreadcrumbList, WebApplication, FAQPage | 5 |
| `/pilates/` | 필라테스 10회권 회당 가격·유효기간 계산 — 못 간 날 반영 | 필라테스 10회권, 기한 안에 다 쓸 수 있을까? | BreadcrumbList, WebApplication, FAQPage | 4 |
| `/swim/` | 수영장 횟수권 회당 가격 계산 — 제외일·만료일 반영 | 수영 횟수권, 실제 회당 얼마인가요? | BreadcrumbList, WebApplication, FAQPage | 4 |
| `/break-even/` | 횟수권 손익분기 계산법 — 몇 회 써야 본전인가(공식·예시) | 횟수권, 몇 번 써야 본전일까? | BreadcrumbList, Article, FAQPage | 4 |
| `/expiry/` | 횟수권 유효기간·제외일 계산 — 기한 내 가능한 횟수 | 유효기간 안에 몇 번 갈 수 있나요? | BreadcrumbList, Article, FAQPage | 5 |
| `/refund/` | 횟수권 중도 해지 환불 계산과 위약금 10% 기준 정리 | 중간에 그만두면 환불은 어떻게 계산되나요? | BreadcrumbList, Article, FAQPage | 5 |
| `/faq/` | 횟수권 비교 계산기 자주 묻는 질문 — 가능일·제외일·만료 | 자주 묻는 질문 | BreadcrumbList, FAQPage | 7 |

- `sitemap.xml`: 기존 4 URL(`/` `/ko/` `/en/` `/ja/` + hreflang 4종, `lastmod` 2026-12-24) 유지 + 서브 7 URL(`lastmod` 2026-12-25) = 11 URL. 2026-12-28에 `/privacy`를 더해 12 URL, `lastmod`는 모두 2026-12-28.
- 배포 이력: 2026-12-25 07:31 KST Cloudflare Pages 직접 업로드(`c9d8819c-640a-42d0-ae18-899d34a4f80f`)로 먼저 라이브에 올라갔고, 2026-12-25 아침 GitHub `main`에 동기화했다(같은 파일 byte 동일). GSC 소유권 인증 파일(`google958add09e59c6094.html`)과 `_redirects`(GSC `.html` → `.txt` 200 프록시)·`_headers` 항목을 같은 커밋에 넣었다.
