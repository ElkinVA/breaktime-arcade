# ARCADE-WEBSITE-CRM-PUBLISH-INTEGRATION-001 — report

**Date:** 2026-11-29. **Status:** COMPLETED (technical) — targeted fresh module
green, full fresh-DB gate green, independent reviewer and security audits
**ACCEPT**; not owner-accepted. **Scope:** tests/docs only. No production code,
settings, rates, schema, permission, CSRF, CSP or publication-policy change.

## 1. What this proves

A new pytest integration test in `tests/integration/test_crm_wizard.py`
(`test_owner_full_wizard_publish_public_runtime_and_rollback`) drives the real
CRM views and services for a disposable game:

1. Creates a staff user and performs a **real step-up** through `crm:step_up`
   with password and TOTP (not just a session flag).
2. Uploads a valid v1 ZIP through `crm:wizard_upload`; the real importer and
   inline ZIP test fixture create the draft, game and immutable version.
3. Uploads v2 for the same draft game before first publication, exercising the
   real diff/import path without re-entering manifest fields.
4. Publishes v1 through `crm:wizard_publish`; asserts the draft/version state,
   `Game.current_version`, published status, public detail page and public
   play/runtime URL.
5. Publishes v2 through the real `crm:game_publish` game-card view; asserts
   the public runtime hash changes.
6. Rolls back to v1 through the real `crm:game_rollback` view; asserts the
   current version and public runtime hash are restored.
7. After publication, uploads a v1.2.0 ZIP and proves the real importer rejects
   it with `V_PUBLISHED_UPDATE_BLOCKED`, with no new version and no change to
   the current version.
8. Uploads a malformed ZIP and proves rejection with `V_ARCHIVE_BAD`.

The test uses disposable `test_game` data and tmp storage roots. It does not
mutate the canonical `LIVE_ROOM_GAMES` games, does not publish outside the
test database and does not bypass `V_PUBLISHED_UPDATE_BLOCKED`.

## 2. Authorization, CSRF and publication gates

- Existing passing tests in the same module cover staff-only access,
  non-staff redirect/denial, step-up requirements, and CSRF rejection for ZIP
  upload and publish (`test_publish_and_upload_are_csrf_protected`,
  `test_report_and_wizard_require_staff`,
  `test_publish_and_rollback_require_step_up_on_game_card`).
- The new test performs step-up through the real view, then exercises the
  publish/rollback views under the resulting real session.
- Publication validation/autotest and `V_PUBLISHED_UPDATE_BLOCKED` remain in
  force; the test asserts the guard instead of bypassing it.
- Rollback is through `crm:game_rollback` and requires the target to be in the
  publication history; v1 is published before it becomes the rollback target.

## 3. Verification

- `pytest tests/integration/test_crm_wizard.py -q --create-db`:
  **13 passed, exit 0**.
- Full fresh-DB gate at the final tree: **1487 passed, 21 skipped, 1 warning,
  exit 0, 1228.19 s** (`make test-fresh`, `--create-db`).
- `make lint`: ruff check + `ruff format --check` clean, 560 files formatted.
- `make types`: **no issues in 414 source files**.
- `make js-test`: **47/47 pass**.
- `makemigrations --check --dry-run`: **No changes detected**.
- Independent reviewer: **ACCEPT**, two minor findings — docstring overstated
  CSRF (fixed: CSRF is explicitly delegated to the sibling test) and public
  detail/play used the authenticated staff client (fixed: an anonymous
  `Client()` is used); intermediate analysis/card/check GETs were added.
- Independent security audit: **ACCEPT**, two minor/informational findings —
  the same docstring wording (fixed) and the untracked junk file (preserved
  per the owner’s explicit instruction; not committed). No security bypass:
  real step-up, role middleware, publication/rollback services and
  `V_PUBLISHED_UPDATE_BLOCKED` were verified in code.
- No browser/Playwright test is claimed. The ZIP extraction uses the existing
  inline worker fixture; it is not a Docker-isolated-worker or browser E2E
  proof.

## 4. Limitations

- The test is HTTP/view-level Django integration, not Playwright browser
  coverage.
- `force_login` + the test session's verified-2FA flag are used for the staff
  session, matching the existing CRM test fixture; the real step-up POST is
  still exercised.
- ZIP extraction is inline in the test fixture, not the production zip-worker
  container.
- No production/staging deployment, real provider, or live target is used.

## 5. Files

- `tests/integration/test_crm_wizard.py`
- this report and status/registry updates in the closeout commit.
