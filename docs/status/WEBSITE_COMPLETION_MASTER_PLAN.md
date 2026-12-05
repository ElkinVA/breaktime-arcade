# BREAKTIME ARCADE — WEBSITE COMPLETION MASTER PLAN

## Краткий вывод для владельца

Сайт технически сильный, но **не завершён для запуска**. Работают каталог,
карточки, аккаунты, рейтинги, лидерборды, ZIP/CRM-пайплайн, две опубликованные
игры и Live Room; изолированный browser E2E ранее прошёл 59/59. Публичный
запуск по-прежнему блокируют: отсутствие минимальных legal-страниц и
утверждённых текстов, реального production/staging развёртывания, backup/DR,
monitoring и email-провайдера, а также отсутствие финального staging gate.
Часть ранее открытых продуктовых решений закрыта владельцем 2026-12-04:
четыре игры целевого релиза утверждены, языковая/SEO/Live Room/PB/backup
политика зафиксирована, Part B отложена после запуска, candidate retention
утверждён. Draft PR #11 содержит production runtime/Part A и защиту
snapshot-таксономии, но **не merged**, production deploy не выполнялся.
AI HQ заморожен до приёмки сайта. Точные P0/P1 и следующий bounded launch-блок
— ниже.

**Date:** 2026-12-04. **Current package start HEAD:**
`601662e9f9711f20ba50cf719a620a9a6b99ccf7` (Draft integration branch PR #11;
**not merged into `main`**, `main` unchanged). **Legal package start:**
`cce1c5263d962dfc9187d984374d98277edfa822`; **last full website audit HEAD:**
`c9f1b6fc627f73b0977be8146fd63501f5fd7af5`. The current plan is updated by
`ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001`.
**Normative basis:** BA-PLAT-4.2 (12.11.2026), BA-GAME-2.2, BA-SDK-1.1,
BA-ENV-1.1. **Scope:** the public Breaktime Arcade website and its owner
workflow. AI Headquarters expansion is explicitly out of scope until this plan
is accepted and the site is accepted by the owner.

## 0. Verdict

Breaktime Arcade is a substantial dev/demo product, not yet a launch-complete
website. The public catalogue, two published party games, accounts, ratings,
leaderboards, ZIP/CRM pipeline, Live Room extension and isolated browser E2E
have real technical evidence. Launch is still blocked by missing production
infrastructure, legal/email gates, a real staging/final-QA gate and owner
acceptance. Part A draft isolation and the production runtime template are
implemented on Draft PR #11, not merged or deployed; scheduled publish is
owner-approved post-launch. Unit tests alone are not acceptance.

**Do not call the site finished or Production Ready.** Current dev site was
also found down during this audit (HTTP 502, `web` PermissionError on source
files); the immediate cause was repaired by restoring source permissions, but
the recurrence needs a guard.

Readiness summary:

| Area | State | Highest priority |
|---|---|---|
| Public portal, catalogue, cards, filters, search, genres, SEO basics | Implemented; technical evidence; card experience owner-accepted | P2 polish |
| Game detail/play/results | Implemented; published games verified in isolated E2E | P1 final staging run |
| Games/portfolio | Owner-approved target set: Who's Undercover Pass & Play, Who's Undercover Live, Archer, Neon Snake; per-game readiness/rights acceptance still open | P1 owner |
| Accounts/auth/profile | Largely implemented; legal/email gates open | P0 external |
| Ratings/leaderboards | Implemented and tested; PB visibility policy approved; implementation verification item remains | P1/P2 |
| Live Room | Owner extension; current implementation/rates and 5-min/120-s rules approved; R-074/R-075 remain open | P1 verification |
| Economy/progression | **Not in the specification; no work** | n/a |
| CRM/package pipeline | Part A candidate/snapshot flow implemented on Draft PR #11; independent review/owner acceptance pending; Part B deferred post-launch | P1 verification |
| i18n | EN primary/fallback; RU status must be verified; DE/NL/FR/ES fall back; policy resolved | P1 verification |
| Accessibility/responsive | Targeted E2E green; formal WCAG/EN 301 549 audit absent | P1/P2 |
| Security code | Strong deny-by-default/CSRF/CSP/2FA/ZIP isolation at code level | P1 hardening |
| Backup/DR/monitoring | Owner targets approved: daily encrypted off-site, 30 days, RPO/RTO <=24 h; real target/restore/monitoring absent | P0 external |
| Production deployment | Production compose/nginx template implemented and integration-tested on Draft PR #11; domains/TLS/proxy/email/monitoring/backup values absent | P0 external |
| Final QA | Current SEO/PB evidence: SEO implementation `5207dbb` with focused 58/broader 191/account-core-legal 64, full fresh-DB **1777/1755/22/0** (CI quality `47506017229`), browser E2E passed; PB implementation `7e61f6d` full fresh-DB **1768/1747/21/0** (CI `47496357268`), targeted profile 14 + leaderboard/results 43, browser E2E passed. Legal closeout remains historical: 1739/21/0 on `b13e39b`, legal E2E 7, CI `47353801409`/`47375676794`/`47378902530`/`47383578633`/`47386124716`; staging/browser release gate outside this package | P0/1 |

## 1. What is actually implemented

Evidence is current code/tests plus the latest accepted reports; no historical
PARTIAL claim is treated as current without code.

- Public catalogue: home, list, detail, genre pages, filters (genre,
  additional genre, tags, language, mobile, duration), search/FTS+trigram,
  sorting, pagination, canonical/hreflang/sitemap/robots, structured data.
  Card experience (16:9 cover/placeholder, Play CTA, 120-character clamp,
  duration buckets, EN/RU labels, responsive screenshots) is owner-accepted.
- Game runtime: published `whos_undercover` 1.0.1 (Pass & Play) and
  `whos_undercover_live` 1.0.0 (Live Room, SDK ^1.2); isolated browser E2E
  previously passed 59/59 including LR-3 host loss with a real import/publish.
- Accounts: registration/login/logout, profile, optional email, verification
  and reset flows, password change, export/deletion request, staff TOTP 2FA,
  owner recovery, login events, rate limiting. Email delivery is not
  production-configured.
- Ratings: 1–5 stars, playtime eligibility, vote limits, moderation and
  aggregate recalculation. Leaderboards: TOP-10/TOP-100 pagination, personal
  section, per-game epoch, rank and quarantine checks. Current published
  party games intentionally set `leaderboard.enabled=false`.
- CRM/pipeline: ZIP-only wizard, isolated zip-worker extraction, validation,
  SDK injection/runtime bundle, preview/autotest, publish/rollback, versions,
  artifacts, quota and retention. Part A candidate/draft isolation, exact-current
  runtime gate and snapshot taxonomy PROTECT are implemented on Draft PR #11;
  independent review, owner acceptance and production deployment remain open.
- Production runtime: parameterized `compose.prod.yml` / Nginx template,
  `auth_request` gate and real-stack E2E are on Draft PR #11; owner
  domains/TLS/proxy/email/monitoring/off-site backup parameters are absent.
  `main` and PR #6/#9/#10 were not changed.
- Live Room: PostgreSQL-authoritative lobby/roles/clues/vote/Mr. White/tie/
  restart, reconnect/stale handling, host claim, cleanup, CSRF and
  subject/IP throttles. This is an owner extension, not a BA-PLAT normative
  section; its product acceptance is separate.
- Security code: deny-by-default DRF, explicit CSRF for public writes, Argon2,
  staff 2FA, step-up, CSP nonce, separate Redis instances, game-origin
  isolation, ZIP worker isolation, identity-free throttle telemetry.

## 2. What is partial or missing

### 2.1 P0 — launch blockers and critical defects

| ID | Gap / defect | Evidence | Owner or internal | Required acceptance |
|---|---|---|---|---|
| P0-LEGAL-001 | **Draft implementation complete and closeout-reviewed:** EN draft Terms & Game Rules and Privacy Notice with the factual cookie inventory are served at `/en/legal/terms/` and `/en/legal/privacy/`; legacy URLs redirect; registration/footer links are locale-aware; acceptance versions come from the displayed settings; production `check`/WSGI/ASGI fail closed on draft/placeholder versions. The actual `django_language` setter on `/games/<slug>/play/` is documented and E2E-tested. Controller identity, address, contact, jurisdiction, effective date, provider/safeguard details, game rights and RU completeness remain owner/legal inputs. | `apps/core/legal.py`, `apps/content/legal_views.py`, `templates/legal/privacy_en.html`, `tests/e2e/test_legal_e2e.py`; `LEGAL_AND_INFRA_OWNER_INPUTS.md`; OD-LEGAL-001 | **Owner/legal approval remaining; internal draft/closeout done** | Complete `LEGAL_AND_INFRA_OWNER_INPUTS.md` A–F and approve the version labels; do not claim legal approval or Production Ready before owner/legal sign-off; keep the production fail-closed gate. |
| P0-PROD-001 | Production compose/Nginx templates and the real-stack runtime gate are implemented and tested on Draft PR #11 (not 0-byte), but production deployment is absent and owner domains/TLS/proxy CIDRs/hosting values are not selected. | PR #11 head `601662e`; integration report; `LEGAL_AND_INFRA_OWNER_INPUTS.md` F1–F8; OD-INFRA-001 | **Owner infrastructure facts + internal staging verification** | Supply/verify real domains, TLS/DNS, hosting, trusted proxies and server; run staging/production preflight; do not invent values. |
| P0-BACKUP-001 | Owner approved daily encrypted off-site backups, 30-day retention, RPO/RTO <=24 h. Code for encryption/off-site/readiness exists on Draft PR #11, but real target/passphrase, restore drill and RPO/RTO evidence remain absent. | `apps/crm/services/backup.py`; R-078/R-081/R-082; OD-BACKUP-001 | **Owner target + restore drill; internal evidence** | Verify real off-site target, encrypted restore/restore-check and measured RPO/RTO; missing/stale backup must fail readiness. Targets are not evidence. |
| P0-MON-001 | Monitoring/alerting is absent: `infra/monitoring/prometheus.yml` and `alerts.yml` are 0 bytes; Sentry is optional and DSN empty; throttle fail-open has no external alert. | file sizes; `config/settings/prod.py:39-47`; R-075 | **Owner destination + internal templates** | Metrics/alerts template, real destination configured by owner, fail-open alert tested; no claim before delivery. |
| P0-EMAIL-001 | Transactional email provider is not configured: production settings require `EMAIL_HOST/USER/PASSWORD`/From but no provider/SPF/DKIM/DMARC/bounce webhook exists. Password reset/verification cannot work in production. | `config/settings/prod.py:23-35`; owner action B2 | **Owner provider + internal bounce flow** | Real EU provider, deliverability, bounce handling, staging mail-sandbox E2E for verification/reset. |
| P0-UPDATE-001 | Part A draft isolation is implemented on Draft PR #11, including candidate snapshots and rollback; it is not merged/deployed, and independent code/security review plus owner acceptance remain pending. | PR #11; `apps/pipeline/services/snapshot.py`; `tests/integration/test_draft_isolation.py`; report | **Independent review + owner acceptance** | Keep `V_PUBLISHED_UPDATE_BLOCKED` effective until review/staging; do not bypass; accept only after owner-visible update/rollback evidence and review. |
| P0-DEV-001 | **Fixed in dev 2026-11-29:** `worker` was false-unhealthy because its 5-second `celery inspect ping` deadline was too short; the process was alive and `-t 10` succeeded. A mode-600 source file made `web` return 502. `make up` starts Beat (base `beat` plus dev-lite `manual` compose profiles); the earlier profile-mismatch premise was wrong. Beat/worker are healthy, all three 5-minute tasks were observed, `rooms-expire` completed 40 expired/54 cleaned, and the backup task repaired `/readyz`. | `compose.yml:112-121`; `8fefa24`; `ARCADE-LIVE-BEAT-VERIFY-001_REPORT.md`; live stack | **Completed in dev; staging/production still separate** | Worker healthy after `make up`; Beat schedule/tasks observed; source permissions guarded; `web`/`/en/`/`/readyz` recorded. |
| P0-CATALOG-001 | Owner approved the target launch set: Who's Undercover — Pass & Play, Who's Undercover Live — Live Room, Archer, Neon Snake. This is not a readiness claim; per-game quality, rights/licenses and product acceptance remain open. | OD-LAUNCH-001; live catalogue; game manifests; `PRODUCT_ACCEPTANCE_REPORT.md` | **Owner per-game acceptance + rights evidence** | Record rights/licenses and per-game acceptance; no automatic publication; keep the four-game scope while resolving readiness. |
| P0-FINAL-QA-001 | No final staging gate. Current Draft-PR evidence is green: SEO `5207dbb` focused 58/broader 191/account-core-legal 64, full fresh-DB **1777/1755/22/0** (CI quality `47506017229`), browser E2E passed; PB `7e61f6d` full fresh-DB 1768/1747/21/0 (CI `47496357268`), profile 14 + leaderboard/results 43. Legal closeout remains historical: 1739/21/0 on `b13e39b`, legal E2E 7, CI `47353801409`/`47375676794`/`47378902530`/`47383578633`/`47386124716`. No staging acceptance; no production hide writer; leaderboard index policy open. | current PR #11 evidence; earlier isolated 59/59 at `37df8d7`; staging absent | **Internal after infrastructure + owner staging** | Fresh-DB Python gate, isolated browser E2E, staging browser/API, security, backup/restore and performance evidence at the release commit; no critical/major findings. |

`P0-SCHEDULE-001` is **not a pre-launch blocker** after OD-SCHEDULE-001.
Target-bound scheduled publish, Beat claim/cancel/retry and schedule UI remain a
post-launch Part B; `Game.publish_at` must not be treated as an active scheduler.

### 2.2 P1 — required product quality and owner decisions

| ID | Gap | Evidence / decision |
|---|---|---|
| P1-I18N-001 | Policy resolved by OD-LANG-001: EN primary/fallback, manual switch, browser auto-detection only for fully ready/enabled locales, no incomplete language presented as ready. SEO now gates canonical/hreflang/sitemap to active EN + `ui_ready_at`; locale-readiness management and RU/DE/NL/FR/ES approval remain owner/operational inputs. | `apps/i18n` data; `apps/i18n/services/language_registry.py`; `ARCADE-SEO-OWNER-POLICY-IMPLEMENTATION-001_REPORT.md`; tests; owner policy |
| P1-LIVE-001 | Policy resolved by OD-LIVE-001: current implementation and throttling values, 5-minute forfeit/timeout and 120-second host claim/transfer are approved for the first release; no rate changes without confirmed user data. R-074 false 429s at 4+ full rooms/NAT and R-075 fail-open/proxy/alerting remain open until measurements and staging/production verification. | `ADR-LIVE-ROOM-001`; `RISK_REGISTER` R-074/R-075; OD-LIVE-001 |
| P1-PROXY-001 | Default trusted-proxy networks include all RFC1918; a LAN/VPC peer could spoof XFF and evade IP buckets. Production must require explicit trusted proxies; prod topology remains blocked. | `config/settings/base.py:235-241`; security audit. |
| P1-READYZ-001 | **Done for readiness semantics:** missing/stale backup now returns 503 when backup checking is enabled; the actual dev backup ran successfully and live `/readyz` is ready. Production off-site/encrypted target/restore remains P0. | `apps/core/health.py`; `tests/unit/test_quality_002.py`; live `/readyz`. |
| P1-PAGES-001 | **Public route + sitemap implemented:** `ContentPage` has `/<lang>/pages/<slug>/` view, template, language fallback, canonical/hreflang and integration tests; published pages translated into a language are included in that language's sitemap (untranslated fallbacks are not indexed). General about/help content still needs owner/CRM data; legal draft pages and the production version gate are implemented, with owner/legal approval still P0. | `apps/content/views.py`, `urls.py`, `page.html`; `apps/core/sitemap.py`; `tests/integration/test_content_pages.py`, `test_seo_sitemap.py`. |
| P1-ANALYTICS-001 | CRM analytics aggregates existing records, but the spec's `AnalyticsEvent` raw event/partition/90-day retention pipeline is absent (`apps/analytics/models` empty, no migrations). Decide if internal analytics is launch-required and implement it safely. | §2.18; `apps/analytics`; CRM template exists. |
| P1-A11Y-001 | Targeted accessibility E2E exists, not a formal WCAG 2.2 AA / EN 301 549 audit of public, account, CRM and game screens. | Spec §2.7; card report. |
| P1-PERF-001 | Spec performance budgets (TTFB/LCP/INP/CLS, catalog HTML, S1–S4 on staging) were not measured on staging; only local/isolated evidence. | §2.7; staging absent. |
| P1-STAGING-001 | No live staging run; `.env.staging` presence is contradictory in docs; browser autotest gate disabled in staging; insufficient RAM historically. | `config/settings/staging.py`; `FIRST_WORKING_VERSION.md`. |
| P1-SEO-001 | **Implemented:** clean home/catalog, published game detail, genre with published games and published ContentPage with a real ready-locale translation are indexable; search/filter/sort/query variants, empty genres, deep pages, play shell, account/auth and non-ready locales are noindex. Canonical/hreflang and sitemap use active EN + existing `ui_ready_at`; empty/non-published/untranslated entries are excluded. Focused 58, broader 191, account/core/legal 64, full fresh-DB **1777/1755/22/0** (CI quality `47506017229`), browser E2E passed, CI all five jobs; code/security ACCEPT; no migration. Residual: game fallback in a ready locale and leaderboard-page policy. | OD-SEO-001/OD-LANG-001; `ARCADE-SEO-OWNER-POLICY-IMPLEMENTATION-001_REPORT.md`; sitemap/robots tests. |
| P1-PB-001 | **Implemented read-side visibility:** public PB/leaderboard remain `is_public=true`; the authenticated owner's profile shows hidden `LeaderboardEntry`/`GameResult` with EN/RU “Hidden result” markers and no public rank. Public/hidden coexistence keeps the public PB ranked and shows the hidden value separately; public APIs/rank calculations are unchanged. Targeted tests 14 + 43, full fresh-DB 1768 collected/1747 passed/21 skipped/0 failed, browser E2E passed, code/security ACCEPT. No production hide writer yet; owner acceptance pending. | OD-PB-001; `apps/leaderboards/services/queries.py`; `apps/accounts/services/game_records.py`; `apps/accounts/templates/accounts/profile.html`; `ARCADE-PB-HIDDEN-VISIBILITY-001_REPORT.md` |
| P1-ACCOUNT-001 | Owner decisions pending: device cookie + cookie-policy consent, PoW/progressive challenge after IP thresholds, hard-limit semantics, account-lockout DoS policy. | `ARCADE-OWNER-THROTTLE-DIVERGENCE-001`; spec Appendix E. |
| P1-SOURCE-PERM-001 | **Guard added:** source files were mode 600 and made the web process fail (observed 502); normalized to 644 and `tests/unit/test_source_permissions.py` now fails if source becomes non-world-readable. | live log `PermissionError .../throttling.py`; new regression test; platform baseline report. |
| P1-ARTIFACTS-001 | Dev-published artifacts are stale relative to source: both published versions are 1.0.0, `whos_undercover` source is 1.0.1, and both `e2e_report.playwright=false` in dev. A production publication gate requires a fresh import/publish and browser-autotest evidence. | QA DB/runtime audit; `games-src/*/manifest.json`; `catalog_game_version` evidence. |
| P1-CI-001 | Current Draft-PR CI is green (run `47353801409` on `601662e`; five jobs; earlier legal runs `47348528816`/`47351144425` also green), but the branch is not merged to `main`; the release staging gate remains unverified. | PR #11 checks; integration report; OD-INFRA-001 |
| P1-LEGAL-OPS-001 | Cookie consent/versioning, legal review, DSA/complaints and content rights remain owner/legal gates. The minimal legal page scope is approved but texts/controller details are not supplied. | `OWNER_DECISIONS` OD-LEGAL-001; `LEGAL_AND_INFRA_OWNER_INPUTS.md`; `RISK_REGISTER` R-094/R-095. |

### 2.3 P2 — important before final acceptance, not launch-blocking

- Formal SEO/structured-data review after legal/static pages; owner SEO
  policies; Google/Bing verification fields.
- Test-database reliability: `make test` (reuse-db) can miss data migrations
  such as `i18n.0021`, producing false card-placeholder/duration failures;
  `make test-fresh` is authoritative. Add a deterministic seed/check so the
  normal gate cannot be mistaken for a product regression.
- Full WCAG audit for play/game screens; motion/flash/contrast audit; 360 px
  regression matrix across all public/account/CRM pages.
- Performance measurement and image/critical-path optimization on a
  production-like staging target; remote cover `storage.exists()` latency.
- Additional game portfolio and leaderboard-enabled games; current party
  games intentionally have no leaderboard, so the platform's record feature is
  not visible in the launch catalogue.
- CRM/analytics completeness: raw event pipeline/partitions, scheduled
  reports, full write-flow E2E for translations/moderation/analytics.
- Live Room UX/polish if included in launch; per-phase timeouts and spectator
  behavior sign-off.

### 2.4 P3 — after the site is accepted

- Ads/ad-slot system (§2.17) while ads remain off.
- Avatars/extended profiles (`ARCADE-PROFILE-AVATAR-001`, deferred).
- Additional content/analytics features and external counter integration.
- AI Headquarters expansion only after Breaktime Arcade owner acceptance.

### 2.5 Independent QA evidence and test gaps

Actual evidence at audit time:

- **Current evidence (2026-12-04, PR #11 head `601662e`):** full fresh-DB
  Python gate **1739 passed, 21 skipped, 0 failed/errors, exit 0**; legal E2E
  **7 passed** including actual cookie inventory; production runtime gate E2E
  **1 passed**; Ruff/mypy/production `manage.py check` clean; GitHub Actions
  run `47353801409` — quality, django-next, frontend, e2e, image all success.
  This is Draft evidence, not a merged release or staging acceptance.
  Historical points: `c9f1b6f` 1675/21/run `47275365334`; `d57a2d2`
  1687/21/run `47325517533`; legal `7385d19` run `47348528816`; docs-only
  `c94d25d` run `47351144425`. None of these historical runs is evidence for
  the current head by itself.
- Latest documented isolated browser suite: **59 passed, 0 failed, 0 skipped**
  (959.51 s) at `37df8d7`, including the real 120-second Live Room host-loss
  scenario in a disposable `ba-e2e` project with real ZIP import/publish.
- Earlier full fresh-DB Python gate: **1487 passed, 21 skipped, 1 warning,
  exit 0, 1228.19 s** (`make test-fresh`, `--create-db`) on the older website
  baseline.
- Dev catalogue has exactly two published games. Their published versions are
  both **1.0.0**; `whos_undercover` source is **1.0.1**. Both published
  versions have `e2e_report.playwright=false` (dev import path); they would
  not pass the production browser-autotest publication gate without a fresh
  isolated import/publish. This is release hygiene, not a public-runtime
  failure.
- Both published games have `leaderboard_enabled=false`; Archer/Neon Snake
  have leaderboards enabled but are unpublished. There is no published
  leaderboard/record journey in the current catalogue.
- Legal/consent browser E2E is now covered (7 passed, including actual cookie
  inventory). Remaining launch-critical browser E2E gaps: full CRM ZIP upload
  → publish → rollback, real published-game score/leaderboard/rating, password
  reset/verification through Mailpit, rating vote UI, mobile/touch Live Room,
  and published-game update (blocked by draft isolation). Existing service,
  integration and unit tests do not replace these journeys.
- `worker` was unhealthy and Beat was absent during the pre-audit state; after
  the worker healthcheck fix and `make up`, both are healthy in dev. Beat
  delivered `crm.backup_status_alert`, `crm.backup_full`, retention, ZIP
  reaper and stale-session tasks; the backup succeeded and `/readyz` moved
  from degraded/stale to ready. At the next 5-minute tick,
  `apps.rooms.tasks.expire_rooms` completed (`expired_count=40`,
  `cleaned_count=54`, 586 ms), proving the third required task. See
  `docs/foundation/ARCADE-LIVE-BEAT-VERIFY-001_REPORT.md`.
- `web` was unavailable during the audit because source files were mode 600;
  normalized to 644 and a regression test now checks source readability
  (`tests/unit/test_source_permissions.py`).
- Current-HEAD `make test` (reuse-db) produced **1484 passed, 2 failed, 21
  skipped**: the two failures are the known stale-reuse-database case
  (`i18n.0021` card strings absent: cover placeholder and duration labels),
  not a code failure. The same card module passes **8/8 with `--create-db`**;
  the full fresh-DB gate is green (**1487 passed, 21 skipped, exit 0**). The
  normal reuse-db gate remains a P2 test-infrastructure reliability item.

## 2.6 P0 execution split (owner directive 2026-11-29)

### Category A — can be implemented without a new owner decision

- **P0-DEV-001** — dev worker/Beat/readiness/static-content/source-permission
  fixes: completed and evidenced.
- **P0 current verification** — Draft-PR fresh Python gate: green
  (1739 passed, 21 skipped; CI `47353801409` on `601662e`);
  snapshot/PB/SEO/staging verification items remain.
  The CRM view journey has independent review/security ACCEPT.
- **P0-BACKUP-001 (code part)** — encryption at rest, upload abstractions,
  fail-closed readiness, restore-check and tests can be implemented with
  environment-provided target/passphrase; the actual target remains B.
- **P0-MON-001 (code part)** — metric/alert templates and fail-open counter
  export can be implemented; the external destination/SLO remains B.
- **P0-PROD-001 (template part)** — parameterized production compose/nginx
  templates and config-validation tests can be prepared; values/topology
  remain B.
- **P0-LEGAL-001 (technical part)** — versioned legal document storage,
  public route/fallback, CRM editing and consent links can be prepared only
  after the owner supplies approved texts; no legal text is invented.

### Category B — blocked on owner/external parameters

| Blocker ID | Exact missing data/decision |
|---|---|
| `ARCADE-LEGAL-TEXTS-001` | Approved minimal Terms & Game Rules and Privacy Notice texts/versions, controller identity/details, legal reviewer and effective date; cookies section included. No invented identity/providers. |
| `ARCADE-PRODUCTION-TOPOLOGY-001` | Portal/game domains, hosting target, TLS/DNS method, trusted-proxy CIDRs, XFF policy, S3/CDN endpoints/region. |
| `ARCADE-BACKUP-TARGET-001` | Real off-site target URI, passphrase custody, restore-drill window; 30-day retention and RPO/RTO <=24 h are already owner-approved targets. |
| `ARCADE-MONITORING-DESTINATION-001` | Sentry DSN or alert destination, on-call owner, SLO/alert routing. |
| `ARCADE-EMAIL-PROVIDER-001` | EU provider, SMTP/API credentials, From domain, SPF/DKIM/DMARC, bounce webhook. |
| `ARCADE-LAUNCH-CATALOG-001` | Four-game target set approved; per-game product acceptance, rights/licenses and readiness evidence remain. |
| `ARCADE-STAGING-TARGET-001` | Staging host/RAM, credentials, mail sandbox and acceptance window. |
| `ARCADE-LIVE-ROOM-SIGNOFF-001` | Rules/rates approved (5-min forfeit/timeout, 120-s claim/transfer); R-074/R-075 measurements and staging/production verification remain. |

Removed from pre-launch blockers: `ARCADE-DRAFT-ISOLATION-DECISION-001`
(Part A implemented on Draft PR #11) and
`ARCADE-SCHEDULED-PUBLISH-DECISION-001` (Part B post-launch deferral).


Category B is not a reason to stop safe A work. Do not bypass any P0 gate to
make the site look complete.

## 3. Launch acceptance gate

The website may be called complete only when all of the following are
evidenced at one release commit:

1. Owner-approved legal texts/versions and consent flow; public legal pages in
   every launched language; legal review recorded.
2. Owner-confirmed launch catalogue, game rights and product acceptance for
   every included game/mode.
3. Published-game update through Part A draft isolation works without bypassing
   `V_PUBLISHED_UPDATE_BLOCKED`; scheduled publish (Part B) is explicitly
   post-launch and is not a pre-launch acceptance item.
4. Production compose/nginx/TLS/domain/proxy configuration rendered and
   verified; no 0-byte production placeholder in the release path.
5. Real EU email provider, verified verification/reset/bounce flows.
6. Encrypted off-site backup, restore-check and documented RPO/RTO; missing or
   stale backup blocks readiness.
7. Monitoring/alert destination and a tested fail-open alert; no silent
   throttle outage.
8. Fresh-DB Python gate, full browser E2E, current CI, security review,
   performance budgets and staging checks green; no open P0/Critical defect
   and no unowned Major release blocker.
9. Current `docs/status` and `docs/handoff/NOW.md` reflect actual evidence;
   owner signs product acceptance.

## 4. Owner decisions — resolved and remaining external gates

Resolved by the dated owner decision pack in `docs/decisions/OWNER_DECISIONS.md`
(A.17 and Section F, 2026-12-04):

1. **Legal scope:** combined concise Terms & Game Rules, separate Privacy
   Notice, cookies inside Privacy, no separate Cookie Policy on launch; no
   invented controller details/providers; approved texts and legal reviewer
   remain owner/legal inputs.
2. **Launch catalogue:** four-game target set approved; per-game quality,
   rights/licenses and product acceptance remain mandatory.
3. **Game updates:** Part A implemented on PR #11; independent review and owner
   acceptance remain. Scheduled publish (Part B) is deferred until after launch
   and is not a launch blocker.
4. **Live Room:** current implementation/rates, 5-minute forfeit/timeout and
   120-second host claim/transfer approved; R-074/R-075 remain open.
5. **Languages:** EN primary/fallback; auto-detection only for ready/enabled
   locales; manual switching; incomplete translations are not presented as
   ready. Verify actual RU readiness.
6. **Production topology:** still owner/external — domains, hosting, TLS,
   trusted proxies, staging allowlist.
7. **Email/Sentry:** still owner/external — provider, From domain, SPF/DKIM/
   DMARC, bounce webhook, Sentry/alert destination, on-call.
8. **PB semantics:** public PB/leaderboard only `is_public=true`; hidden result
   only owner-private with hidden label; implementation verification item
   added (`P1-PB-001`).
9. **SEO:** indexing policy approved; implementation verification remains.
10. **Staging:** real staging host/RAM/mail sandbox and acceptance window remain
    owner/external.
11. **Backup/data:** daily encrypted off-site, 30-day retention and RPO/RTO
    <=24 h approved as targets; real target and restore drill remain absent.
12. **Infrastructure:** domain/server/hosting/TLS/email/monitoring/off-site
    destinations are not selected and are not treated as closed.

## 5. Immediate execution order

1. **Completed technical baseline:** Draft PR #11 runtime gate/Part A and
   snapshot taxonomy protection are locally/CI verified; independent review,
   owner acceptance and production/staging deployment remain open. Do not
   merge or call Production Ready.
2. **`ARCADE-OWNER-DECISIONS-AND-CANDIDATE-RETENTION-001`** — this package:
   owner decisions recorded; terminal candidate retention 7 days implemented
   with explicit `terminal_at`; local tests/regressions and CI required.
3. **`ARCADE-LEGAL-MINIMUM-PAGES-001` — draft implementation complete:** the
   EN draft legal routes, legacy localization, registration/footer links,
   exact acceptance versions and production fail-closed gate are implemented
   on the existing branch. Owner/legal controller identity, contact,
   jurisdiction, effective date, provider/safeguard details, game rights and
   any RU translation remain launch blockers; the draft banner stays visible
   until approval.
4. **`ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001` — closeout:** the
   factual cookie inventory (`django_language` is set by the game play view as
   a session cookie, not by legal pages/URL switcher), owner/legal input
   register and evidence synchronization are implemented; R-094/R-095 remain
   OPEN. No legal approval or deployment.
5. **Then external gates:** production/staging topology, email/Sentry,
   backup target/restore drill, monitoring, and final staging/browser gate.
   P0-SCHEDULE/Part B remains post-launch.
6. Do not start AI HQ feature work while these website tasks are open. Do not
   re-open completed throttle-hardening tasks; their evidence remains valid but
   they do not advance website completion.

## 6. Next bounded task

**Current bounded package: `ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001`.**

- Scope delivered: corrected cookie inventory and actual browser Set-Cookie
  verification, synchronized registries, and `LEGAL_AND_INFRA_OWNER_INPUTS.md`
  with all A–F fields explicitly `NOT PROVIDED`.
- Gate: no legal text, controller identity, provider, game-right or R-095
  decision is supplied or approved. The production gate remains fail-closed;
  the draft banner remains.
- Subsequent safe queue: PB hidden-result verification, SEO implementation
  verification, accessibility/staging evidence, then production/backup/email/
  monitoring gates, only with real owner inputs. Part B scheduled publish
  remains post-launch.
- Do not start AI HQ tasks.
