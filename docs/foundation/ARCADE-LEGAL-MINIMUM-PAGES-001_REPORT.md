# ARCADE-LEGAL-MINIMUM-PAGES-001 — report

**Date:** 2026-12-04
**Status:** IMPLEMENTED — DRAFT LEGAL TEXTS AND OWNER/LEGAL APPROVAL PENDING;
LOCAL AND CI VERIFICATION GREEN; **NOT PRODUCTION READY**.

## 1. Scope and provenance

- Start SHA: `cce1c5263d962dfc9187d984374d98277edfa822`.
- Branch: `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`.
- Draft PR #11: https://github.com/ElkinVA/breaktime-arcade/pull/11 — Draft,
  open, unmerged, base `infra/ARCADE-PRODUCTION-RUNTIME-001`.
- `main`, PR #6, PR #9 and PR #10 were not changed. No merge, rebase,
  force-push, retarget or production deployment was performed.
- Part B scheduled publishing, AI HQ, paid services, ads and behavioural
  tracking are out of scope.

## 2. Previous package closure and evidence sync

The previous package's final head is `cce1c52` (the start of this package).
Its retention policy is now exactly seven days from `terminal_at` and cannot
be changed by an env/settings override:

- `apps/pipeline/services/retention.py` uses the module policy constant and
  ignores missing, zero, invalid, shorter and longer configured values;
- `config/settings/base.py` no longer reads `CANDIDATE_RETENTION_DAYS` from
  the environment;
- `terminal_at` remains the sole retention clock; `expires_at` and
  `updated_at` are not used;
- `GameImportDraft` keeps its independent seven-day retention;
- tests cover missing, zero, invalid, `1`, `6`, `8`, `30`, `None` and `"7"`
  configuration values, plus the exact 7-day boundary.

Evidence sync, with the previous test and CI SHAs kept distinct:

- Previous local full suite: **1687 passed, 21 skipped, 0 failed/errors,
  exit 0** on the tested tree.
- Previous CI run `47325517533` on docs tree `d57a2d2`: all five jobs
  successful.
- Previous final CI run `47327529310` on final head `cce1c52`: all five jobs
  successful.
- The 1687/21/0 local count is not attributed to `d57a2d2` or `cce1c52` as a
  per-SHA test claim; CI is the per-SHA evidence.

## 3. Existing legal/consent inventory

Before implementing, the repository already had:

- `UserLegalAcceptance` (`user`, `terms_version`, `privacy_version`,
  `accepted_at`, `ip_hash`) and registration persistence of
  `settings.TERMS_VERSION` / `settings.PRIVACY_VERSION`;
- mandatory `terms_accepted` and `privacy_accepted` form fields and a separate
  optional `marketing_consent`;
- working CRM-managed `ContentPage`/`ContentPageTranslation` and
  `/<lang>/pages/<slug>/`;
- empty `apps/content` legal model/service/template/context-processor files;
- legacy `LEGAL_TERMS_URL` / `LEGAL_PRIVACY_URL` settings with no routes;
- no legal routes, draft banner, production version gate, footer links or
  locale readiness.

The minimum implementation reuses the existing consent record and adds a
small static document registry; it does not create a parallel legal CMS.

## 4. Implementation

### 4.1 Legal registry and locale readiness

`apps/core/legal.py` defines the two documents, version settings, draft
markers, safe locale paths and readiness. Only EN is marked ready. A locale is
advertised only when both complete body templates exist and the locale is
active; `LEGAL_READY_LANGUAGES` currently contains only `en`, so RU and other
incomplete locales are redirected to EN rather than presented as ready.

### 4.2 Routes and legacy URLs

- `/<lang>/legal/terms/` and `/<lang>/legal/privacy/` render the documents.
- Legacy `/legal/terms/` and `/legal/privacy/` return a 302 to the ready
  localized URL using the language cookie/Accept-Language; they do not 404.
- Unknown legal slugs return 404; there is no separate cookie-policy page.
- Canonical and hreflang metadata list only ready locales plus `x-default`;
  draft legal pages are omitted from every sitemap.

### 4.3 Draft and production gate

- A visible “Draft — pending owner/legal approval” banner and document version
  are shown while the version is `draft`/`unapproved`/`pending`/`tbd`/`todo`/
  empty.
- `apps/core/checks.py` registers `core.E001`/`core.E002`; production
  `manage.py check` fails with draft versions.
- Approved labels must match the same conservative shape as the release
  preflight: `^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$`. This rejects the
  `.env.production.example` placeholder `<published-terms-version>` and other
  angle-bracket/whitespace labels, not only the explicit draft markers.
- `LEGAL_ENFORCE_APPROVED_VERSIONS=True` in `config/settings/prod.py`;
  `config/wsgi.py` and `config/asgi.py` raise `ImproperlyConfigured` at
  startup with draft/placeholder versions. Staging disables the gate so it
  can preview drafts with `BA_NOINDEX`. Celery worker/beat do not validate
  this setting; they do not serve legal pages and the release `check`
  gate blocks the deployment before services start.
- `legal_document` returns 503 as defence in depth if an enforced production
  process ever reaches a draft document.

### 4.4 Registration and footer

Registration links are generated from the legal route helper and fall back to
EN for non-ready locales. The form requires both consent checkboxes; the
service also rejects missing consent. The page displays the Terms and Privacy
versions, and `register_user()` stores those same settings values with
`accepted_at`. Marketing consent remains optional and independent. The footer
has Terms & Game Rules and Privacy Notice links with target-language `lang`/
`hreflang` attributes, responsive wrapping and no cookie toggle or extra legal
page.

### 4.5 Privacy inventory and cookies

The draft Privacy Notice describes account/authentication data, optional
email, profile/theme/language, gameplay sessions/results/leaderboards,
ratings/moderation, security/login events, recovery/deletion tokens, legal
acceptance records, IP-derived hashes, rate-limit counters and encrypted
backups, with per-category purposes and retention. It does not claim a blanket
retention period or “no third parties”; provider and safeguard details are
explicit placeholders.

The cookies table lists the actual first-party cookies:
`sessionid`, `csrftoken`, `django_language`, `ba_theme`, `ba_anon`. A later
closeout corrected the exact `django_language` behavior: it is set only by
`game_play()` as a session cookie, not by legal pages or the URL switcher.
No advertising, tracking-technology or third-party behavioural-tracking
cookies or scripts were added.

### 4.6 Files and migrations

Code: `apps/core/legal.py`, `apps/core/checks.py`, `apps/core/apps.py`,
`apps/core/sitemap.py`, `apps/content/legal_views.py`,
`apps/content/urls.py`, `apps/content/context_processors.py`,
`apps/accounts/services/registration.py`, `apps/accounts/views.py`,
`apps/accounts/templates/accounts/register.html`,
`apps/pipeline/services/retention.py`, `config/urls.py`,
`config/settings/{base,prod,staging}.py`, `config/wsgi.py`,
`config/asgi.py`, `templates/legal/*`, `templates/partials/footer.html`.
Tests: `tests/integration/test_legal_pages.py`,
`tests/unit/test_legal_configuration.py`,
`tests/integration/test_candidate_retention.py`,
`tests/e2e/test_legal_e2e.py`,
`tests/e2e/test_production_runtime_gate_e2e.py`.
Documentation: this report, `NOW`, `PROJECT_STATUS`, `BACKLOG`,
`TASK_HISTORY`, `RISK_REGISTER`, `AUDIT_REGISTER`,
`WEBSITE_COMPLETION_MASTER_PLAN`, `runbook/publish_version.md` and the
previous package report evidence addendum.

No database migration was added. `makemigrations --check --dry-run` reports
no changes; `UserLegalAcceptance` keeps its existing `max_length=64` fields and
historical rows are untouched. Models touched at runtime: `GameVersionCandidate`
(terminal retention only), `UserLegalAcceptance` (existing fields) and
`GameImportDraft` (unchanged seven-day retention). No new legal model was
created.

## 5. Owner/legal inputs still missing

The following are deliberately blank/gated and are **not invented**:

- controller/legal entity, registered address, legal/privacy contact and EU
  representative;
- jurisdiction, dispute terms, effective date and final version labels;
- liability/consumer-rights wording, legal bases and transfer safeguards;
- hosting, email, error-monitoring and off-site backup processors and
  regions;
- game rights holders and licence terms;
- moderation/audit/acceptance retention decisions;
- RU legal translation completeness and sign-off.

Until these are supplied and the texts are approved, production remains
blocked by the fail-closed gate and the site must not be called Production
Ready.

## 6. Tests and evidence

- Targeted legal/retention tests:
  `tests/integration/test_legal_pages.py`,
  `tests/unit/test_legal_configuration.py` and
  `tests/integration/test_candidate_retention.py` — **69 passed**.
- Legal browser E2E against the live dev stack:
  `tests/e2e/test_legal_e2e.py` — **5 passed** (guest Terms/Privacy, draft
  banner, incomplete/legacy redirects, mobile footer, registration consent and
  exact acceptance versions, cookie/request allowlist, canonical/hreflang/
  sitemap).
- Production runtime gate E2E after adding an approved synthetic legal pair to
  its production environment: `tests/e2e/test_production_runtime_gate_e2e.py`
  — **1 passed**, exit 0.
- Ruff: **All checks passed**; `ruff format --check` clean on 553 files.
- mypy: **Success: no issues found in 425 source files**.
- JS: `npm run check:js` clean; `npm run test:js` **47 passed, 0 failed**.
- Django `manage.py check`: **no issues**; `makemigrations --check --dry-run`:
  **No changes detected**; `migrate --plan`: **No planned migration
  operations**.
- Production `manage.py check --deploy` with draft versions: **fail-closed**
  with `core.E001`/`core.E002`, exit 1. With approved labels: **no issues**,
  exit 0.
- `python -c "import config.wsgi"` and `import config.asgi` with production
  settings and draft versions: `ImproperlyConfigured`, exit 1; with approved
  labels: `WSGI OK` / `ASGI OK`, exit 0.
- Full fresh-DB suite on the frozen implementation tree: **1739 passed, 21
  skipped, 0 failed/errors, exit 0** (1760 collected).
- GitHub Actions: **[TO FILL AFTER PUSH]**.

## 7. Independent reviews

- **Security review:** **ACCEPT**, with documented residuals. The reviewer
  independently checked routing/open redirects/traversal, the production
  fail-closed gate, CSRF/rate-limit/registration integrity, XSS/static
  templates, cookie/privacy inventory and retention. It identified a major
  placeholder-label gap: the `.env.production.example` value
  `<published-terms-version>` was not a draft marker and could have started
  production. Fixed by requiring
  `^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$`; the reviewer's delta verdict confirms
  the concrete exploit is closed. Remaining residuals: label-based approval is
  not an external signature (R-094); acceptance records are deleted during
  account anonymisation (R-095); settings-module selection and registry-outage
  metadata are low-risk operational edges.
- **Code review:** initial **REJECT** with two majors and six minors. Majors:
  the Privacy Notice overstated the `django_language` lifetime (actual
  `LANGUAGE_COOKIE_AGE=None` is a session cookie), and the committed
  production-runtime-gate E2E booted `settings.prod` without approved legal
  versions, so the new fail-closed gate would break it. Fixes: corrected the
  cookie row to “Session cookie (until you close your browser)”; added a
  synthetic approved pair to the runtime-gate E2E environment; normalized
  stored versions; stable per-setting check IDs; dynamic footer language;
  deprecated-settings comment; duplicate decorator removed; draft responses
  use `Cache-Control: no-store`. The reviewer re-checked the actual tree and
  returned **ACCEPT** with no blockers/majors, conditional on the full
  fresh-DB suite and final CI going green.
- These are technical verdicts, not owner or legal acceptance.

## 8. Residual risks

- R-094: draft legal texts/placeholders and version-label-based approval;
  production fail-closed against draft/placeholder labels, but an
  operator-supplied valid label is not an external signature. Owner/legal
  approval required; a CRM approval record is a recommended follow-up.
- R-095: `UserLegalAcceptance` is deleted during account anonymisation; a
  longer non-identifying proof retention is an owner/legal decision.
- Settings-module selection remains a deployment boundary: staging
  intentionally disables enforcement for draft preview and must never be used
  as a production settings module; `compose.prod.yml` pins `config.settings.prod`.
- If the language registry is unavailable, readiness uses the configured
  static list; requests normally fail earlier with 503, so this is a low-risk
  metadata edge. The empty legacy `apps/content` legal placeholder files are
  unused; removing/replacing them is optional cleanup.
- Only EN legal content is ready; other locales redirect to EN. Adding RU
  requires complete reviewed bodies for both documents.
- Draft legal pages are `noindex`; approved pages are included in sitemaps only
  for ready locales.

## 9. SHA and final status

- Implementation SHA: `15fd3224742aca2d96aa482768e81bb3bac03b35`.
- Docs SHA: `7385d19d4455157a7b93d47636de6e576f495027`.
- CI run `47348528816` on code/docs SHA `7385d19`: conclusion **success**;
  jobs **quality**, **django-next**, **frontend**, **e2e** and **image** all
  completed successfully
  (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/47348528816`).
- CI-evidence docs head `c94d25de000bd1c7084af851fab44df2116e793e`: CI run
  `47351144425` completed all five jobs successfully
  (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/47351144425`).
  The code tested by both runs is identical; the later commit changes only
  this report and the status/handoff evidence.
- Subsequent closeout chain: implementation
  `191bc6b75514526f04f94a2feb3d77ef21c20ee1`, main docs
  `b13e39b8a412a041c18bb8baf2e07fb3c23dccc3` with CI `47375676794`,
  docs-only closeout head `a592229a3dd9aa642b4463f845faab65c33af8bc` with CI
  `47378902530`, metadata reconciliation
  `136ee1791e3df2e7b596f1f4313f78a773785b4c` with CI `47383578633`, and
  final metadata baseline `46b766e2fc0461a98c9be37bb8dcca9b6f9cf484` with CI
  `47386124716`; all five jobs succeeded on every SHA. The commits after
  `b13e39b` are docs-only; the full suite was not re-run after that tested
  tree.
- PR #11 remains Draft/open/unmerged on base
  `infra/ARCADE-PRODUCTION-RUNTIME-001`; `main`, PR #6/#9/#10 and production
  were not changed.
