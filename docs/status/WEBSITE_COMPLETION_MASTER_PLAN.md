# BREAKTIME ARCADE — WEBSITE COMPLETION MASTER PLAN

## Краткий вывод для владельца

Сайт технически сильный, но **не завершён для запуска**. Работают каталог,
карточки, аккаунты, рейтинги, лидерборды, ZIP/CRM-пайплайн, две опубликованные
игры и Live Room; изолированный browser E2E ранее прошёл 59/59. Однако
публичный запуск блокируют: отсутствие legal/consent-страниц и утверждённых
текстов, пустые production compose/nginx (0 байт), отсутствие production
backup/DR (код шифрования готов, внешний target отсутствует) и monitoring, реального email-провайдера, незавершённый owner-flow
обновления опубликованной игры и scheduled publish, неутверждённый состав
релизных игр и отсутствие финального staging/current-HEAD gate. AI HQ
заморожен до приёмки сайта. Точные P0/P1, вопросы владельцу и следующий READY
task — ниже.

**Date:** 2026-11-30. **Audited HEAD:** `662e513` (local `main`; timer paused
for this P0 package; no active orchestrator run). **Normative
basis:** BA-PLAT-4.2 (12.11.2026), BA-GAME-2.2, BA-SDK-1.1, BA-ENV-1.1.
**Scope:** the public Breaktime Arcade website and its owner workflow. AI
Headquarters expansion is explicitly out of scope until this plan is accepted
and the site is accepted by the owner.

## 0. Verdict

Breaktime Arcade is a substantial dev/demo product, not yet a launch-complete
website. The public catalogue, two published party games, accounts, ratings,
leaderboards, ZIP/CRM pipeline, Live Room extension and isolated browser E2E
have real technical evidence. Launch is blocked by missing production
infrastructure, legal/email gates, a broken owner update/schedule workflow,
and several infrastructure/QA gaps. Unit tests alone are not acceptance.

**Do not call the site finished or Production Ready.** Current dev site was
also found down during this audit (HTTP 502, `web` PermissionError on source
files); the immediate cause was repaired by restoring source permissions, but
the recurrence needs a guard.

Readiness summary:

| Area | State | Highest priority |
|---|---|---|
| Public portal, catalogue, cards, filters, search, genres, SEO basics | Implemented; technical evidence; card experience owner-accepted | P2 polish |
| Game detail/play/results | Implemented; published games verified in isolated E2E | P1 final staging run |
| Games/portfolio | 2 party games published; Archer/Neon sources not published; rights/product decisions open | P1 owner |
| Accounts/auth/profile | Largely implemented; legal/email gates open | P0 external |
| Ratings/leaderboards | Implemented and tested; current party games have leaderboard disabled | P2 product decision |
| Live Room | Owner extension, technically strong; R-074/R-075 and product sign-off open | P1 owner |
| Economy/progression | **Not in the specification; no work** | n/a |
| CRM/package pipeline | New game import works; published-game update and scheduled publish not complete | P0 owner decision + code |
| i18n | EN/RU complete; DE/NL/FR/ES fallback | P1 product decision |
| Accessibility/responsive | Targeted E2E green; formal WCAG/EN 301 549 audit absent | P1/P2 |
| Security code | Strong deny-by-default/CSRF/CSP/2FA/ZIP isolation at code level | P1 hardening |
| Backup/DR/monitoring | Backup encryption/upload/restore code and fail-closed readiness implemented; no real external target, WAL/PITR or monitoring destination | P0 external |
| Production deployment | `compose.prod.yml` and `infra/nginx/prod.conf.j2` are 0 bytes; no domains/TLS/proxy facts | P0 external |
| Final QA | Latest isolated browser suite 59/59 at an earlier checkpoint; not re-run at current HEAD/staging | P0/1 |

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
  artifacts, quota and retention. New game creation is technically usable.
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
| P0-LEGAL-001 | Legal/static content subsystem is not implemented. `apps/content/models/legal.py`, `services/legal.py`, `apps/content/urls.py`, `views.py` are empty; `/en/legal/terms/` and `/en/legal/privacy/` return 404; registration links point to `/legal/terms/` and `/legal/privacy/` with no language prefix or route; footer deliberately omits legal links. Terms/Privacy versions are settings default `"draft"`. | `apps/content/models/legal.py`, `apps/content/urls.py`, `apps/content/views.py`, `apps/accounts/templates/accounts/register.html:15-16`, `config/settings/base.py:186-189`, live 404 | **Owner/legal text + internal implementation** | Versioned Terms/Privacy/Cookie/Rules pages in all launched languages, CRM-editable, consent versions recorded, legal review recorded. No launch before approved texts. |
| P0-PROD-001 | No production stack/config: `compose.prod.yml` 0 bytes, `infra/nginx/prod.conf.j2` 0 bytes, production portal/game server blocks, TLS, domains, trusted proxy CIDRs and XFF policy absent; `infra/scripts/cron/backup.cron` references the missing compose file. | file sizes; `docs/risks/RISK_REGISTER.md` R-075; security audit | **Owner infrastructure facts + internal config** | Renderable production compose + nginx; TLS/domain/proxy parameters supplied; `nginx -t`/config tests; staged launch verification. Do not invent domains/CIDRs. |
| P0-BACKUP-001 | **Code part implemented 2026-11-30:** full backups encrypt at rest with GnuPG AES-256/MDC (`BACKUP_PASSPHRASE` or a 0600 file), support S3-compatible upload via boto3 with size/optional checksum verification, record encrypted/remote metadata, fail closed when production encryption/upload is required, ignore incomplete artifacts for `/readyz`, and restore encrypted dumps through a non-empty `restore.sh` into `ba_restore_check`. **Not production-ready:** no real external target, passphrase custody, region, immutable storage, WAL/PITR, media sync, remote-download restore, RPO/RTO or restore drill; these remain owner-blocked. | `apps/crm/services/backup.py`, `backup_crypto.py`, `backup_remote.py`, `infra/scripts/restore.sh`, `config/settings/prod.py`, tests; dev live backup/restore evidence | **Internal code done; owner target/passphrase + DR evidence B** | Real `BACKUP_TARGET_URI`, passphrase custody, region, retention/RPO/RTO, immutable storage, successful restore from the external copy; missing/stale/incomplete backup fails readiness; no production data in tests. |
| P0-MON-001 | Monitoring/alerting is absent: `infra/monitoring/prometheus.yml` and `alerts.yml` are 0 bytes; Sentry is optional and DSN empty; throttle fail-open has no external alert. | file sizes; `config/settings/prod.py:39-47`; R-075 | **Owner destination + internal templates** | Metrics/alerts template, real destination configured by owner, fail-open alert tested; no claim before delivery. |
| P0-EMAIL-001 | Transactional email provider is not configured: production settings require `EMAIL_HOST/USER/PASSWORD`/From but no provider/SPF/DKIM/DMARC/bounce webhook exists. Password reset/verification cannot work in production. | `config/settings/prod.py:23-35`; owner action B2 | **Owner provider + internal bounce flow** | Real EU provider, deliverability, bounce handling, staging mail-sandbox E2E for verification/reset. |
| P0-UPDATE-001 | Owner cannot update a published game through the required ZIP flow. `V_PUBLISHED_UPDATE_BLOCKED` intentionally blocks import from mutating published/hidden/archived rows until draft isolation §4.1; the normal §2.14.6 update path is therefore unavailable. | `apps/pipeline/services/importer.py:80,361-370,476-482`; `FIRST_WORKING_VERSION.md` | **Owner schema/design decision + internal implementation** | Version-scoped draft isolation, diff/conflict flow, update E2E preserving records/ratings/storage and rollback. Do not bypass the guard. |
| P0-SCHEDULE-001 | Scheduled publish is dead code: `schedule_publish()` sets `Game.publish_at`, but no Celery Beat task switches the target version at the scheduled time; cancel/race semantics are unproven. | `apps/pipeline/services/publishing.py:132-149`; no `publish_at__lte`/scheduled task in `apps/`; spec §2.14.5/§2.14.9 | **Owner schema decision + internal implementation** | Target-version record, Beat task, cancel, duplicate/race tests, wizard step 5 E2E. |
| P0-DEV-001 | **Fixed in dev 2026-11-29:** `worker` was false-unhealthy because its 5-second `celery inspect ping` deadline was too short; the process was alive and `-t 10` succeeded. A mode-600 source file made `web` return 502. `make up` starts Beat (base `beat` plus dev-lite `manual` compose profiles); the earlier profile-mismatch premise was wrong. Beat/worker are healthy, all three 5-minute tasks were observed, `rooms-expire` completed 40 expired/54 cleaned, and the backup task repaired `/readyz`. | `compose.yml:112-121`; `8fefa24`; `ARCADE-LIVE-BEAT-VERIFY-001_REPORT.md`; live stack | **Completed in dev; staging/production still separate** | Worker healthy after `make up`; Beat schedule/tasks observed; source permissions guarded; `web`/`/en/`/`/readyz` recorded. |
| P0-CATALOG-001 | Launch catalogue and rights are not formally decided. Only `whos_undercover` and `whos_undercover_live` are published; both have leaderboard disabled. `archer`/`neon_snake` exist and were historically tested, but are not in the current dev catalogue; rights/prototype evidence and product acceptance are open. | live catalogue; game manifests; `PRODUCT_ACCEPTANCE_REPORT.md`; owner action B1 | **Owner product/rights decision** | Explicit launch game set, per-game product acceptance, rights/licenses recorded, leaderboard policy for each game. |
| P0-FINAL-QA-001 | No final green gate at current HEAD/staging. Latest isolated browser suite 59/59 was at an earlier checkpoint; full Python gate evidence is historical; no production-like staging run; current worker/beat and page 502 were found during this audit. | latest card report (59/59 at earlier HEAD); live stack audit | **Internal after infrastructure + owner staging** | Fresh-DB Python gate, full isolated E2E, staging browser/API, security, backup/restore and performance evidence at the release commit; no critical/major findings. |

### 2.2 P1 — required product quality and owner decisions

| ID | Gap | Evidence / decision |
|---|---|---|
| P1-I18N-001 | DE/NL/FR/ES interface strings are not complete; those locales fall back to EN. The spec requires 100% UI strings in each active language and a test 7th language without deploy. | `apps/i18n` data and card report; owner decision whether launch is EN/RU-only with explicit fallback or six complete languages. |
| P1-LIVE-001 | Live Room is an owner extension, not BA-PLAT. 5-minute forfeit, 120-second host claim, bets/UX and per-phase timeout still need owner sign-off; R-074 false 429s at 4+ full rooms per NAT; R-075 fail-open/proxy/alerting open. | `ADR-LIVE-ROOM-001`, `RISK_REGISTER` R-074/R-075. No rate change without owner evidence. |
| P1-PROXY-001 | Default trusted-proxy networks include all RFC1918; a LAN/VPC peer could spoof XFF and evade IP buckets. Production must require explicit trusted proxies; prod topology remains blocked. | `config/settings/base.py:235-241`; security audit. |
| P1-READYZ-001 | **Done for readiness semantics:** missing/stale backup now returns 503 when backup checking is enabled; the actual dev backup ran successfully and live `/readyz` is ready. Production off-site/encrypted backup remains P0. | `apps/core/health.py`; `tests/unit/test_quality_002.py`; live `/readyz`. |
| P1-PAGES-001 | **Public route + sitemap implemented:** `ContentPage` has `/<lang>/pages/<slug>/` view, template, language fallback, canonical/hreflang and integration tests; published pages translated into a language are included in that language's sitemap (untranslated fallbacks are not indexed). Content itself (about/help) still needs owner/CRM data; legal versioning/pages remain P0. | `apps/content/views.py`, `urls.py`, `page.html`; `apps/core/sitemap.py`; `tests/integration/test_content_pages.py`, `test_seo_sitemap.py`. |
| P1-ANALYTICS-001 | CRM analytics aggregates existing records, but the spec's `AnalyticsEvent` raw event/partition/90-day retention pipeline is absent (`apps/analytics/models` empty, no migrations). Decide if internal analytics is launch-required and implement it safely. | §2.18; `apps/analytics`; CRM template exists. |
| P1-CRM-BROWSER-001 | The real-view CRM publish/rollback integration test is completed, but it is **not browser E2E**: it does not drive the wizard upload UI, step-up form, recovery/rollback UI, or browser navigation. `ARCADE-E2E-CRM-PUBLISH-BROWSER-001` was attempted and blocked after a pytest failure; it is not done. | `tests/integration/test_crm_wizard.py`; `ARCADE-E2E-CRM-PUBLISH-BROWSER-001` state; master plan §2.5 | **Internal (P1, after P0 A)** | Playwright scenario with real staff login/step-up, ZIP upload through the browser, publish, public runtime check, rollback/recovery, and teardown; no view-level-only claim. |
| P1-A11Y-001 | Targeted accessibility E2E exists, not a formal WCAG 2.2 AA / EN 301 549 audit of public, account, CRM and game screens. | Spec §2.7; card report. |
| P1-PERF-001 | Spec performance budgets (TTFB/LCP/INP/CLS, catalog HTML, S1–S4 on staging) were not measured on staging; only local/isolated evidence. | §2.7; staging absent. |
| P1-STAGING-001 | No live staging run; `.env.staging` presence is contradictory in docs; browser autotest gate disabled in staging; insufficient RAM historically. | `config/settings/staging.py`; `FIRST_WORKING_VERSION.md`. |
| P1-SEO-001 | Owner policies open: filtered/search indexing, play-shell noindex, empty-genre sitemap; legal/static pages missing. | `ARCADE-SEO-TECH-ACCEPTANCE-001_REPORT.md`. |
| P1-ACCOUNT-001 | Owner decisions pending: device cookie + cookie-policy consent, PoW/progressive challenge after IP thresholds, hard-limit semantics, account-lockout DoS policy. | `ARCADE-OWNER-THROTTLE-DIVERGENCE-001`; spec Appendix E. |
| P1-SOURCE-PERM-001 | **Guard added:** source files were mode 600 and made the web process fail (observed 502); normalized to 644 and `tests/unit/test_source_permissions.py` now fails if source becomes non-world-readable. | live log `PermissionError .../throttling.py`; new regression test; platform baseline report. |
| P1-ARTIFACTS-001 | Dev-published artifacts are stale relative to source: both published versions are 1.0.0, `whos_undercover` source is 1.0.1, and both `e2e_report.playwright=false` in dev. A production publication gate requires a fresh import/publish and browser-autotest evidence. | QA DB/runtime audit; `games-src/*/manifest.json`; `catalog_game_version` evidence. |
| P1-CI-001 | Current feature HEAD has no fresh hosted CI run; historical CI #174 is at an older commit. Required checks/PR status must be verified before release. | `PLATFORM_INTEGRATION_BASELINE...`; current HEAD not pushed to main. |
| P1-LEGAL-OPS-001 | Cookie consent/versioning, retention confirmations, DSA/complaints legal review and content rights remain owner/legal gates. | `OWNER_DECISIONS`, `RISK_REGISTER`. |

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

- Latest documented isolated browser suite: **59 passed, 0 failed, 0 skipped**
  (959.51 s) at `37df8d7`, including the real 120-second Live Room host-loss
  scenario in a disposable `ba-e2e` project with real ZIP import/publish.
- **Current-HEAD full fresh-DB Python gate:** **1487 passed, 21 skipped, 1
  warning, exit 0, 1228.19 s** (`make test-fresh`, `--create-db`) on the
  current website baseline. Earlier gates: **1454 passed, 21 skipped** at
  `37df8d7`; **1441 passed, 21 skipped** in a 1462-test gate after `fc2397d`.
- Dev catalogue has exactly two published games. Their published versions are
  both **1.0.0**; `whos_undercover` source is **1.0.1**. Both published
  versions have `e2e_report.playwright=false` (dev import path); they would
  not pass the production browser-autotest publication gate without a fresh
  isolated import/publish. This is release hygiene, not a public-runtime
  failure.
- Both published games have `leaderboard_enabled=false`; Archer/Neon Snake
  have leaderboards enabled but are unpublished. There is no published
  leaderboard/record journey in the current catalogue.
- Missing launch-critical browser E2E: legal/consent, full CRM ZIP upload →
  publish → rollback, real published-game score/leaderboard/rating, password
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
- **P0 current verification** — current-HEAD fresh Python gate: green
  (1487 passed, 21 skipped); the CRM view journey is completed with independent
  review/security ACCEPT.
- **P0-BACKUP-001 (code part)** — **implemented 2026-11-30:** encryption at
  rest, S3 upload abstraction, fail-closed readiness, encrypted restore-check
  and `restore.sh`, plus roundtrip tests. The real target/passphrase custody,
  immutable storage, WAL/PITR, remote-download restore and RPO/RTO remain
  owner-blocked (`ARCADE-BACKUP-TARGET-001`); production off-site backup is not
  claimed.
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
| `ARCADE-LEGAL-TEXTS-001` | Approved Terms/Privacy/Cookie/Platform Rules texts, versions, launch languages, legal reviewer and effective date. |
| `ARCADE-PRODUCTION-TOPOLOGY-001` | Portal/game domains, hosting target, TLS/DNS method, trusted-proxy CIDRs, XFF policy, S3/CDN endpoints/region. |
| `ARCADE-BACKUP-TARGET-001` | Off-site target URI, passphrase custody, retention/RPO/RTO, restore-drill window. |
| `ARCADE-MONITORING-DESTINATION-001` | Sentry DSN or alert destination, on-call owner, SLO/alert routing. |
| `ARCADE-EMAIL-PROVIDER-001` | EU provider, SMTP/API credentials, From domain, SPF/DKIM/DMARC, bounce webhook. |
| `ARCADE-DRAFT-ISOLATION-DECISION-001` | Approved schema/design for version-scoped draft isolation of published games. |
| `ARCADE-SCHEDULED-PUBLISH-DECISION-001` | Approved target-version schema and scheduling/cancel semantics. |
| `ARCADE-LAUNCH-CATALOG-001` | Final launch game set, per-game product acceptance, rights/licenses. |
| `ARCADE-STAGING-TARGET-001` | Staging host/RAM, credentials, mail sandbox and acceptance window. |
| `ARCADE-LIVE-ROOM-SIGNOFF-001` | Product sign-off for 5-min forfeit/120-s claim/bets and rate policy after CGNAT sample. |

Category B is not a reason to stop safe A work. Do not bypass any P0 gate to
make the site look complete.

## 3. Launch acceptance gate

The website may be called complete only when all of the following are
evidenced at one release commit:

1. Owner-approved legal texts/versions and consent flow; public legal pages in
   every launched language; legal review recorded.
2. Owner-confirmed launch catalogue, game rights and product acceptance for
   every included game/mode.
3. Published-game update and scheduled publish work through the real ZIP
   pipeline without bypassing `V_PUBLISHED_UPDATE_BLOCKED`.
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

## 4. Owner questions (exact)

1. **Legal:** provide approved Terms/Privacy/Cookie/Platform Rules texts and
   versions for all launch languages; who is the legal reviewer and what is
   the effective date?
2. **Launch catalogue:** which games/modes are in the launch release? Is it
   only the two `whos_undercover*` games, or are `archer`/`neon_snake` also
   launch content? Are rights/licenses confirmed for each?
3. **Game updates:** approve a draft-isolation design for editing published
   games (version-scoped metadata/diff storage) and scheduled-publish target
   version schema, or explicitly defer updates before launch.
4. **Live Room:** approve 5-minute forfeit, 120-second host claim and whether
   Live Room is in the public launch; approve or reject the recommended
   `rooms_read_ip`/`rooms_command_ip` rates after a CGNAT sample. No rate
   change without this.
5. **Languages:** require complete DE/NL/FR/ES UI before launch, or launch
   EN/RU with an explicit fallback badge and record the limitation?
6. **Production topology:** portal domain, games domain strategy, hosting,
   TLS issuance, trusted-proxy CIDRs, staging allowlist and monitoring/backup
   destinations.
7. **Email/Sentry:** EU provider, From domain, SPF/DKIM/DMARC, bounce webhook;
   Sentry/alert destination and on-call owner.
8. **PB semantics:** should personal-best lookup filter `is_public` rows, and
   what should a hidden PB show?
9. **SEO:** index filtered/search URLs? noindex the play shell? include empty
   genres in sitemaps?
10. **Staging:** can a real staging host with sufficient RAM and mail sandbox
    be provided for final acceptance?

## 5. Immediate execution order

1. **P0-DEV-001** — finish the current `ARCADE-DEV-WORKER-HEALTH-001` scope:
   fixed the worker healthcheck (`-t 10`, 25 s timeout), verified worker
   health and web/portal recovery; no rate, schema, product or production
   change. This unblocks QA.
2. **P0-DEV-002** — completed: Beat starts via `make up`; all three 5-minute
   tasks were observed, `rooms-expire` completed with 40 expired/54 cleaned,
   and the backup task repaired `/readyz`. No schedule/cadence change.
   Report: `docs/foundation/ARCADE-LIVE-BEAT-VERIFY-001_REPORT.md`.
3. **P1-READYZ-001 / P1-SOURCE-PERM-001** — done: missing/stale backup now
   fails readiness, the actual dev backup ran, and the source-permission
   regression test is in place. Production off-site/encrypted backup remains
   a P0 owner-parameter task.
4. **P1-PAGES-001** — public `/<lang>/pages/<slug>/` route/view/template with
   tests is implemented; legal versioning and actual page/legal content remain
   owner/CRM work.
5. **Owner decision pack** — send the ten questions above; do not invent
   legal/infra answers.
6. After owner answers: implement legal/static pages, draft isolation,
   scheduled publish, production config/backup/monitoring/email, then run the
   full staging acceptance gate.

Do not start AI HQ feature work while these website tasks are open. Do not
re-open completed throttle-hardening tasks; their evidence remains valid but
they do not advance website completion.

## 6. Completed website package and next READY task

**`ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001` — COMPLETED (technical).**
The real-view test covers upload → analysis/card/check → wizard publish → public
detail/play → game-card publish → rollback → public detail/play, then proves
`V_PUBLISHED_UPDATE_BLOCKED` and `V_ARCHIVE_BAD`. Targeted module **13/13**;
full fresh-DB gate **1487 passed, 21 skipped, exit 0, 1228.19 s**; reviewer and
security **ACCEPT** (minor wording/public-client notes fixed). No browser E2E
is claimed. Report:
`docs/foundation/ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001_REPORT.md`.

**`ARCADE-BACKUP-OFFSITE-001` — code portion COMPLETED 2026-11-30.**
Encrypted-at-rest full backups, safe passphrase handling (env or 0600 file,
stdin only), S3-compatible upload abstraction via boto3, size/checksum verification, fail-closed required encryption/upload, encrypted
restore-check through a non-empty `restore.sh`, and roundtrip/corruption/
no-secret tests are implemented. Live dev evidence: encrypted artifact
`364706` bytes, `restore_check` success, `restore.sh` success, `/readyz`
ready. Report:
`docs/foundation/ARCADE-BACKUP-OFFSITE-001_REPORT.md`.
Production off-site delivery is **not** claimed: the owner target,
passphrase custody, region, immutable storage, WAL/PITR, remote-download
restore, RPO/RTO and restore drill remain blocked in
`ARCADE-BACKUP-TARGET-001`.

**Next safe P0 category A (after this package):**
`ARCADE-MONITORING-TEMPLATES-001` and `ARCADE-PROD-CONFIG-TEMPLATES-001` —
internal, parameterized templates and validation tests without inventing
domains, IPs, credentials or alert destinations.

- `ARCADE-MONITORING-TEMPLATES-001` acceptance: non-empty valid YAML
  `prometheus.yml`/`alerts.yml` with no external destination/DSN/on-call
  value; a deny-by-default (staff or internal-token) no-store metrics view
  exposing the existing `throttle_failure_counts()` with only
  `scope,error,fail_closed`; a fail-open alert rule referencing that metric
  with a documented SLO placeholder; tests for anonymous/regular-user denial,
  exact serialization, YAML parse and required jobs/labels. External alert
  delivery remains `ARCADE-MONITORING-DESTINATION-001` (BLOCKED).
- `ARCADE-PROD-CONFIG-TEMPLATES-001` acceptance: non-empty parameterized
  `compose.prod.yml` and `infra/nginx/prod.conf.j2` modeled on staging;
  placeholders for domains/TLS/proxy CIDRs/credentials and no invented
  values; tests render from a minimal env fixture, parse compose YAML, assert
  portal/game/trusted-proxy blocks and guard against 0-byte release
  placeholders. Real topology remains `ARCADE-PRODUCTION-TOPOLOGY-001`
  (BLOCKED).
- Browser CRM publish/recovery `ARCADE-E2E-CRM-PUBLISH-BROWSER-001` is P1 and
  remains BLOCKED; do not substitute the completed view-level test.
- `ARCADE-TESTDB-REUSE-SEED-RELIABILITY-001` is P2/Minor and must not run
  before the P0 A items above.
