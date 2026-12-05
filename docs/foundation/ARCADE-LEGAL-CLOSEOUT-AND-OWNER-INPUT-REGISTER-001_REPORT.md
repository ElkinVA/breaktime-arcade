# ARCADE-LEGAL-CLOSEOUT-AND-OWNER-INPUT-REGISTER-001 — report

**Date:** 2026-12-04
**Status:** IMPLEMENTED — COOKIE INVENTORY CORRECTED; OWNER/LEGAL INPUTS NOT
PROVIDED; LOCAL AND GITHUB ACTIONS VERIFICATION GREEN; **NOT PRODUCTION
READY**.

## 1. Scope and provenance

- Original closeout start SHA: `601662e9f9711f20ba50cf719a620a9a6b99ccf7`
  (final legal package head).
- Metadata reconciliation start: `a592229a3dd9aa642b4463f845faab65c33af8bc`
  (previous final docs-only closeout head).
- Record-finalization start / final metadata baseline:
  `46b766e2fc0461a98c9be37bb8dcca9b6f9cf484` (current final docs-only head
  before this record-finalization task). This task changes documentation only
  and does not change application, template, test, runtime or migration code.
- Branch: `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`.
- Draft PR #11: https://github.com/ElkinVA/breaktime-arcade/pull/11 — Draft,
  open, unmerged, base `infra/ARCADE-PRODUCTION-RUNTIME-001`.
- `main`, PR #6/#9/#10 and production were not changed. No merge, rebase,
  force-push, retarget or deployment was performed.
- Previous legal package evidence is kept as a separate historical point:
  start `cce1c5263d962dfc9187d984374d98277edfa822`, implementation
  `15fd3224742aca2d96aa482768e81bb3bac03b35`, docs
  `7385d19d4455157a7b93d47636de6e576f495027`, final legal head `601662e`,
  full suite 1739/21/0, legal E2E 5, runtime gate E2E 1, CI `47353801409`
  on `601662e` all five jobs.

## 2. Cookie inventory correction

The independent closeout check was correct that the Privacy Notice had not
identified a concrete setter for `django_language`, but the cookie **is** real:
`apps/catalog/views.py:283-291` (`game_play`) sets
`settings.LANGUAGE_COOKIE_NAME` (Django default `django_language`) with:

- value = current page language (for `/en/games/<slug>/play/`, `en`);
- `max_age=settings.LANGUAGE_COOKIE_AGE`, which is unset (`None`) in this
  project → a session cookie with no `Max-Age`;
- `Path=/`, `Secure` on HTTPS, `SameSite=Lax`;
- purpose = the unprefixed game session API must use the same language as the
  `/<lang>/` page.

The legal pages and the URL language switcher do not set this cookie. No
language endpoint or new cookie setter was added merely to preserve the name.
`templates/legal/privacy_en.html` now states the exact behavior and scope.

Actual inventory after verification:

| Cookie | Setter / mechanism | Actual behavior |
|---|---|---|
| `sessionid` | Django session middleware | Signed-in/session state; up to 2 weeks; HttpOnly; Secure; SameSite=Lax |
| `csrftoken` | Django CSRF middleware / forms / play page | CSRF protection; up to 1 year; Secure; SameSite=Lax |
| `django_language` | `game_play()` only | Session cookie (no Max-Age), Path=/, Secure on HTTPS, SameSite=Lax; not set by legal pages/URL switcher |
| `ba_theme` | `static/src/js/main.js` theme toggle | 1 year, Path=/, SameSite=Lax |
| `ba_anon` | `apps/accounts/services/anonymous.py` | Signed guest identity; 90 days, renewed on activity; HttpOnly; Secure outside DEBUG; SameSite=Lax |

E2E now verifies browser cookies and actual response behavior:
`tests/e2e/test_legal_e2e.py::test_cookie_inventory_matches_browser` checks
that legal pages do not set `django_language`, the play page sets it as an
`en` session cookie, `csrftoken` is non-session, and the context is within the
allowlist. `test_theme_toggle_sets_only_the_theme_cookie` checks the actual
`ba_theme` cookie; registration checks `sessionid`/`csrftoken`; the existing
service test covers `ba_anon`. No external tracking/advertising requests or
cookies were found.

## 3. Owner/legal input register

Created `docs/decisions/LEGAL_AND_INFRA_OWNER_INPUTS.md` — an input register,
not a legal document. It contains groups A–F (controller identity, legal
documents/versions, providers/processors, game rights, R-095 retention,
infrastructure) with every field `NOT PROVIDED` and the dependent
function/gate. No value was copied from `.env.example` or invented.

## 4. R-094 and R-095

- **R-094 remains OPEN.** The production gate rejects explicit draft markers
  and invalid/placeholder label shapes, but a syntactically valid label is not
  proof of owner/legal approval. Production must only be enabled after real
  owner/legal approval; all A–F inputs remain blockers.
- **R-095 remains OPEN.** `anonymize_user()` still deletes
  `UserLegalAcceptance`; whether a non-identifying acceptance proof must
  survive anonymisation, which fields and for how long is owner/legal input
  E1–E4. This package does not change `anonymize_user()` or acceptance rows.

## 5. Documentation synchronization

Updated `WEBSITE_COMPLETION_MASTER_PLAN.md`, `PROJECT_STATUS.md`,
`BACKLOG.md`, `NOW.md`, `RISK_REGISTER.md`, `AUDIT_REGISTER.md` and
`TASK_HISTORY.md`; historical 1675/21, 1687/21 and old CI run IDs remain
historical points, not current evidence. Current closeout evidence is targeted
legal/retention **69 passed**, legal browser E2E **7 passed** (previously 5),
full fresh-DB **1739 passed/21 skipped/0 failed/exit 0**, and Ruff/mypy clean.
The previous legal package evidence remains 1739/21/0, legal E2E 5, runtime
gate E2E 1, final legal head `601662e` and CI `47353801409`; the closeout CI
result and the later docs-only CI points are recorded in §9.

## 6. Tests and evidence

- Targeted legal/configuration/retention tests: **69 passed**
  (`test_legal_pages.py`, `test_legal_configuration.py`,
  `test_candidate_retention.py`).
- Legal browser E2E: **7 passed**, including the actual cookie inventory
  (`test_cookie_inventory_matches_browser`, theme, registration session/CSRF).
- Candidate retention regression: included in the 69 targeted tests and the
  full suite below.
- Production runtime gate E2E: **1 passed** in the previous legal package;
  its production stack code was not changed by this docs/cookie closeout.
- Full fresh-DB suite on the frozen closeout tree: **1739 passed, 21 skipped,
  0 failed/errors, exit 0** (1760 collected).
- Ruff/format: **All checks passed** / **553 files already formatted**.
- mypy: **Success: no issues found in 425 source files**.
- Production `manage.py check`: **no issues**; `makemigrations --check
  --dry-run`: **No changes detected**; `migrate --plan`: **No planned
  migration operations**.
- Production `check --deploy`: draft → `core.E001`/`E002`, exit 1; approved
  labels → **no issues**, exit 0.
- WSGI/ASGI startup: draft → `ImproperlyConfigured`, exit 1; approved
  labels → `WSGI OK` / `ASGI OK`, exit 0.
- JS: **47 passed, 0 failed** (`npm run test:js`; `check:js` clean).
- GitHub Actions: run `47375676794` on code/docs SHA `b13e39b` — all five
  jobs successful; a docs-only addendum does not change the tested code.

## 7. Independent reviews

- **Security review:** **ACCEPT**, no blockers/majors. Verified the single
  `django_language` setter/lifetime, no new cookie setter/endpoint/tracking,
  E2E actual-cookie assertions, owner register with no invented values,
  unchanged retention/anonymisation and unchanged fail-closed gate. Minors:
  shared static E2E password (BA_E2E-only), `ignore_https_errors` for the
  self-signed dev origin (never staging/production), and pending report
  evidence (filled in this package).
- **Code review:** initial **REJECT** for docs-only contradictions (current
  legal E2E 5 vs 7 and report `[TO FILL]`); code/security substance passed.
  Fixed the counts, filled the available evidence and separated previous/current
  E2E counts; delta re-review **ACCEPT** with no remaining blockers/majors.
- These are technical verdicts, not owner/legal acceptance.

## 8. Remaining blockers

- A–F owner/legal/infrastructure inputs are not provided; no legal approval.
- R-094/R-095 remain open.
- Production/staging topology, providers, game rights and retention decisions
  remain external gates.
- No merge or deployment; PR #11 remains Draft/open.

## 9. SHA and final status

- Start SHA: `601662e9f9711f20ba50cf719a620a9a6b99ccf7`.
- Implementation SHA: `191bc6b75514526f04f94a2feb3d77ef21c20ee1`.
- Main docs SHA: `b13e39b8a412a041c18bb8baf2e07fb3c23dccc3`.
- Code/tests were verified on the tree ending at `b13e39b`; CI run
  `47375676794` on that SHA completed **quality, django-next, frontend, e2e
  and image** successfully
  (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/47375676794`).
- Final docs-only closeout SHA: `a592229a3dd9aa642b4463f845faab65c33af8bc`;
  CI run `47378902530` on that SHA completed all five jobs successfully
  (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/47378902530`).
- The full fresh-DB result **1739 passed / 21 skipped / 0 failed/errors**
  belongs to the tested code tree ending at `b13e39b`. It was not re-run
  after the docs-only `a592229` commit and is not presented as a new local
  run for that commit.
- Metadata-reconciliation docs SHA: `136ee1791e3df2e7b596f1f4313f78a773785b4c`;
  CI run `47383578633` on that SHA completed all five jobs successfully
  (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/47383578633`).
  This commit changed documentation only; it did not re-run the full suite.
- Final metadata baseline (record-finalization start):
  `46b766e2fc0461a98c9be37bb8dcca9b6f9cf484`; CI run `47386124716` on that
  SHA completed all five jobs successfully
  (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/47386124716`).
  This commit is docs-only and did not re-run the full suite.
- The sequence after `b13e39b` — `a592229`, `136ee17`, `46b766e` and the
  record-finalization changes — contains no application, template, test,
  migration or runtime changes. The full fresh-DB suite was not re-run after
  `b13e39b`; its 1739/21/0 result belongs only to that tested tree. The
  record-finalization commit SHA and CI are stated in the final handoff, not
  pre-claimed here.
- Historical runs remain separately labelled: `47325517533` on `d57a2d2`,
  `47327529310` on `cce1c52`, `47348528816` on `7385d19`, `47351144425` on
  `c94d25d`; none is current evidence for a later SHA.
- PR #11 remains Draft/open/unmerged on base
  `infra/ARCADE-PRODUCTION-RUNTIME-001`; no merge, force-push, retarget,
  deployment or legal approval.

## 10. PR description status

The PR #11 description was updated by the owner through GitHub. It now
correctly states that `game_play()` in `apps/catalog/views.py:283-291` sets
`settings.LANGUAGE_COOKIE_NAME` (currently `django_language`) as a session
cookie (`max_age=None`), with `Path=/`, `Secure` on HTTPS and `SameSite=Lax`,
and that legal pages and the URL language switcher do not set it; the browser
E2E verifies the real cookie behavior and no new setter/endpoint was added.
The description also records the implementation/docs/docs-only/metadata SHA
chain and the four five-job CI runs. No further description edit is required
from this task.
