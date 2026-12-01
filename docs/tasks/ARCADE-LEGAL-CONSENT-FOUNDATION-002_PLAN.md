# ARCADE-LEGAL-CONSENT-FOUNDATION-002 — acceptance version pin & migration lineage

**Дата:** 2026-12-01
**Тип:** P1 remediation after independent review of ARCADE-LEGAL-CONSENT-FOUNDATION-001
**Статус:** IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready
**Branch:** `fix/ARCADE-LEGAL-CONSENT-FOUNDATION-001`
**Code HEAD:** `5f2986c` (on top of previous 001 head `2ca5b9a048ec491d57f542022fc6d2bedfb8b9fb`)
**Base:** `662e5134e0adfa189cf0b261b6521e4b0783a437` (`feature/ARCADE-HOME-DISCOVERY-001`)

## 0. Scope and constraints

Only two blockers:

1. Registration must record the Terms/Privacy versions that were actually
   shown when the form was opened, and must reject an outdated form.
2. Legal Consent CRM migrations must have a canonical lineage compatible with
   the existing PR #3 migration.

Not in scope: legal texts/entity/dates, Cookie Consent/Policy, permissions/
step-up redesign, other launch blockers, production deployment, AI HQ.
No changes to `main`, base, PR #1–#4, or PR #3 branch
`fix/ARCADE-PUBLISH-GATE-HARDENING-001` (actual HEAD
`e8c88ddcff66d3d8cb9e6b382ff56d65beb216d4`). No merge/rebase/force/reset.
The existing `UserLegalAcceptance` (exact version strings, no FK) is reused;
no new acceptance table.

## 1. P1-A — registration version snapshot

### 1.1 Single resolver contract

`apps/content/services/legal.py`:

- `resolve_registration_versions(*, for_update: bool = False) -> RegistrationLegalVersions`.
- Both GET and POST use this one function; `_resolve_one` remains the single
  validation rule (active document, published status, exact non-empty
  non-`draft` settings label, non-empty translation).
- `for_update=True`:
  - requires an active transaction (called only inside
    `register_user`'s `@transaction.atomic`);
  - locks each existing `LegalDocument` row with a separate
    `select_for_update()` statement in `sorted(LEGAL_CODES)` order
    (deterministic `privacy`, then `terms`, independent of the query plan);
  - holds the document locks through the entire registration transaction.
- `for_update=False` (GET): identical validation, no locks/no transaction.
- Document loading happens once; `_resolve_one(code, document)` accepts the
  already-loaded row, avoiding duplicated queries/rules.
- Existing `LegalConfigurationError` remains the safe unavailable error and
  is raised for every missing/doc/draft/mismatch/empty condition.
- No version-row locks are needed: `publish_legal_version()` always locks the
  document first and then its version; the document row is the shared
  serialization point.

### 1.2 Registration form

`apps/accounts/forms.py::RegistrationForm`:

- add hidden `terms_version` and `privacy_version` fields (`HiddenInput`,
  `max_length=32`, `required=False` for the field itself);
- `clean()` adds a non-field `STALE_REGISTRATION_FORM_MESSAGE` when either
  token is missing/blank;
- `save()` passes `shown_terms_version`/`shown_privacy_version` from
  `cleaned_data`;
- existing login/nickname/password/email/age/marketing fields and validators
  are unchanged.
- `STALE_REGISTRATION_FORM_MESSAGE` is a single constant shared with the
  service/view.

`apps/accounts/templates/accounts/_form.html` renders hidden fields once via
`{{ form.hidden_fields }}` and iterates `form.visible_fields` for visible
controls, so hidden inputs do not get labels/containers. No hidden fields are
added to other account forms.

### 1.3 GET registration

`apps/accounts/views.py::register`:

- GET calls `resolve_registration_versions(for_update=False)`.
- On success: `RegistrationForm(initial={"terms_version": ..., "privacy_version": ...})`;
  hidden fields carry exactly the labels returned by the resolver.
- On `LegalConfigurationError`: render the registration page with
  `legal_docs_available=False` and a safe unavailable message; do not render a
  form or claim readiness. Terms/Privacy links remain outside the conditional
  and always point to `content:legal` pages for the current language.
- POST keeps `RegistrationForm(request.POST)`; no live resolver on GET-style
  availability check is needed in the POST branch.

### 1.4 POST registration and service

`apps/accounts/services/registration.py::register_user`:

- new **required** keyword args `shown_terms_version: str` and
  `shown_privacy_version: str`;
- order remains: age check → both consent booleans → legal resolution →
  nickname/email checks → writes. Age and marketing behavior unchanged.
- calls `resolve_registration_versions(for_update=True)` inside the existing
  `@transaction.atomic`;
- compares submitted tokens (strip only surrounding whitespace) exactly with
  the live labels; any missing/mismatch raises `RegistrationStaleFormError`
  before any write;
- stores the live/resolved labels (equal to the shown tokens) in
  `UserLegalAcceptance`; no partial User/Profile/NicknameHistory/EmailAddress/
  acceptance rows on failure.
- `RegistrationStaleFormError` is a `ValidationError` with safe message
  "Страница регистрации устарела: условия изменились. Обновите страницу,
  ознакомьтесь с актуальными документами и отправьте форму ещё раз." and a
  safe `__str__` (no bracket list).
- The view catches stale separately, releases the registration slot and adds
  a non-field error; the old hidden tokens remain in the re-rendered form, so
  the user must reload to obtain the new labels. It does not silently rewrite
  the tokens and complete registration without a refresh.
- `LegalConfigurationError` still produces the existing safe unavailable
  message; no rows.

Direct/internal callers must now pass the two tokens; browser calls always do
through `RegistrationForm.save()`.

### 1.5 Locking and race behavior

- Registration transaction locks both `LegalDocument` rows in `code` order
  before reading published versions and holds them until acceptance commit.
- Publish locks one document then its version; it never locks the second
  document, so no lock cycle exists. Two registrations use the same order.
- If publish committed before registration resolves, registration sees the
  new published version; old form tokens fail stale.
- If registration acquires the document locks first, it may complete with the
  version the user saw; publish waits, then archives/publishes.
- No acceptance can reference a version not current at the registration
  commit; stale rejection creates zero related rows.

### 1.6 P1-A tests

Existing registration tests/fixtures are updated for the required tokens:
`test_accounts.py::payload`, `test_accounts_legal_gate.py::_payload`, both
email race test helpers, and the E2E staff shell call. Existing legal-gate
fail-closed cases receive tokens equal to settings so they still exercise the
live resolver.

New/extended tests on real PostgreSQL:

1. GET exposes exact hidden Terms/Privacy labels from the resolver.
2. Successful POST with those labels stores exactly those labels.
3. Missing one/both tokens is rejected; zero User/Profile/NicknameHistory/
   EmailAddress/Acceptance rows.
4. Forged tokens cannot bypass live DB/settings check; zero rows.
5. Stale form: GET at v1, publish v2 and update settings, POST old tokens is
   rejected; error is stale, not a new acceptance.
6. Stale failure creates zero User/Profile/NicknameHistory/EmailAddress/
   Acceptance rows.
7. Refresh GET after v2 yields v2 tokens and POST succeeds with v2.
8. Concurrent registration/publish (TransactionTestCase, separate
   connections, events/barriers, real PostgreSQL):
   - publish holds the document lock first → registration waits, then stale
     rejection with zero rows;
   - registration holds document locks first → publish waits; registration's
     acceptance uses the shown version and commits before publication.
   Assert no acceptance of a version the form never showed.
9. Existing missing document/draft/mismatch/empty-body cases remain
   fail-closed.
10. Marketing consent remains optional/independent; age gate still first.
11. Browser E2E registration still opens documents and completes with the
    hidden version fields; no invented legal text.

## 2. P1-B — canonical CRM migration lineage

### 2.1 Canonical 0007

- Replace `apps/crm/migrations/0007_alter_adminauditlog_action.py` with the
  **exact bytes** of PR #3 at `e8c88ddcff66d3d8cb9e6b382ff56d65beb216d4`
  (blob `4fbd33994be6f6ba22f21fd842852d3de8bb976a`), from
  `git show e8c88ddc:apps/crm/migrations/0007_alter_adminauditlog_action.py`.
  It depends on `crm.0006` and adds `game.manual_reviewed` and
  `game.epoch_decision`.
- `git hash-object` must equal `4fbd33994be6f6ba22f21fd842852d3de8bb976a`.
  PR #3 branch and its migration are not modified.

### 2.2 Legal 0008 and model

- Add `apps/crm/migrations/0008_alter_adminauditlog_action.py` depending on
  `("crm", "0007_alter_adminauditlog_action")`, adding
  `content.legal_version_published` to the full choices list (PR #3 choices
  plus the legal action). Generate via Django after syncing the model, then
  inspect the file.
- `apps/crm/models/audit.py` gains `ACTION_GAME_MANUAL_REVIEWED` and
  `ACTION_GAME_EPOCH_DECISION` in PR #3 order/labels, keeps
  `ACTION_LEGAL_VERSION_PUBLISHED`, and `ACTION_CHOICES` contains all three
  with the same order as 0008.
- No data migration or rename; AlterField choices is Python/migration-state
  only. Applied migrations ≤0006 are untouched. If the old legal 0007
  (`fa650872...`) was applied to a dev/test DB, `migrate` applies 0008
  normally; no `--fake` or `django_migrations` edits.
- Main at `265fdd97` has CRM migrations only through 0006; no competing
  `crm.0007` exists there.

### 2.3 Integration simulation

Temporary detached worktrees only; no PR #3/base changes:

1. Verify `git hash-object` of 0007 equals the PR #3 blob and cross-check
   `git rev-parse e8c88ddc:...`.
2. On the branch: `makemigrations --check --dry-run`, `showmigrations crm
   --plan`, `migrate --plan`.
3. In a detached worktree at PR #3 HEAD, overlay only the canonical CRM
   model/migrations (0007, 0008) and run `makemigrations --check --dry-run`
   and `showmigrations crm --plan`; verify leaf `crm.0008`, no
   `NodeNotFoundError`, no duplicate leaves.
4. Run `git merge-tree --write-tree` for both merge orders and verify no
   conflicts under `apps/crm/migrations/`; compare resulting migration blobs.
5. Verify PR #3 HEAD remains `e8c88dd...` and its migration blob unchanged.

## 3. Files and commits

**P1-A:** `apps/accounts/forms.py`, `views.py`,
`templates/accounts/_form.html`, `templates/accounts/register.html`,
`apps/content/services/legal.py`, `apps/accounts/services/registration.py`,
tests/fixtures (`test_accounts.py`, `test_accounts_legal_gate.py`, both email
race modules, E2E staff shell), new/updated registration version-pin tests.

**P1-B:** `apps/crm/migrations/0007...`, new
`apps/crm/migrations/0008...`, `apps/crm/models/audit.py`.

**Docs:** this plan; final result/status updates at closeout.

Actual commits:

1. `f718721 docs(tasks): plan legal remediation 002` — this plan, committed
   before implementation.
2. `29376b7 fix(crm): align CRM 0007 with PR #3 and add legal 0008` — canonical
   0007, new 0008, model choices.
3. `8b508d0 fix(accounts): pin shown legal versions in registration` — P1-A
   implementation and its tests in one commit so every commit is testable.
4. `5f2986c fix(accounts): render fail-closed legal state after POST` — review
   follow-up: POST re-render uses the unavailable panel; race workers signal
   events in `finally`.
5. `docs(tasks): record remediation result` — this plan and the status
   registries at closeout.

No merge/rebase/force; PR remains Draft.

## 4. QA

- Targeted registration/legal/CRM tests and migration-lineage checks.
- Full fresh-DB pytest `--create-db` on PostgreSQL.
- Ruff check/format, mypy, Django check.
- `makemigrations --check --dry-run`, `showmigrations --plan`,
  `migrate --plan`.
- Migration checks in detached PR #3 integration worktree; `git merge-tree`
  both orders.
- Browser E2E registration and public documents.
- `git diff --check`, scope/secrets scan.
- Independent `code-reviewer` and `security-auditor` after fixes.
- Push branch; if `gh`/token available, open Draft PR and run CI on exact
  final SHA. If unavailable, report the exact blocker and stop; do not present
  a compare URL as an existing PR.

## 5. Acceptance criteria

- GET registration hidden tokens exactly match resolver; POST requires them;
  stale/missing/forged tokens fail before writes; acceptance stores exact
  shown-and-live labels; no partial rows.
- Concurrent registration/publish serialized by LegalDocument locks; no
  acceptance of an unseen version.
- Existing fail-closed, age, marketing and public-document behavior remains.
- Canonical `crm.0007` == PR #3 blob; `crm.0008` adds legal action; model has
  all three choices; `makemigrations --check` clean; combined graphs in both
  orders have no conflicts/NodeNotFound/duplicate leaves; PR #3 untouched.
- Full checks and independent reviews completed; no Production Ready claim;
  no merge; stop after final report.

## 6. Risks and stop conditions

- Locks could deadlock if any future bulk publication locks both documents in
  a different order; current service locks one document then version only.
- `settings` changes between GET and POST deliberately produce stale failure;
  documented fail-closed behavior.
- Old legal 0007 may exist in scratch DB migration history; 0008 applies on
  top without schema change; no fake migrations.
- Stop on inability to reproduce PR #3 blob, migration check differences,
  merge conflicts under crm migrations, deadlocks/timeouts in races, or any
  need to modify PR #3/main/base or weaken permissions/CSRF/step-up.

## 7. Результат реализации (2026-12-01)

**Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**

- **P1-A.** GET resolves the exact settings-pinned published versions through
  the shared resolver and renders them as hidden `terms_version` /
  `privacy_version` inputs. POST requires both tokens and re-resolves them
  live under deterministic per-row `LegalDocument` locks (`privacy` then
  `terms`) inside `register_user`'s transaction; missing, forged and stale
  tokens fail before any write, while success stores exactly the shown and
  live-validated labels in `UserLegalAcceptance`. If the gate is closed, GET
  and a fail-closed POST both render the safe unavailable panel; document
  links remain visible. Marketing consent and the age gate are unchanged.
- **P1-B.** `apps/crm/migrations/0007_alter_adminauditlog_action.py` is
  byte-identical to PR #3 (`git hash-object` =
  `4fbd33994be6f6ba22f21fd842852d3de8bb976a`); `crm.0008_legal_audit_action`
  depends on it and adds only `content.legal_version_published`.
  `apps/crm/models/audit.py` contains all three choices in migration order.
  PR #3 remains at `e8c88ddcff66d3d8cb9e6b382ff56d65beb216d4` with no changes.
- **Tests.** Targeted registration/legal/CRM modules: **44 passed, exit 0**.
  Mandatory scenarios are covered: GET exact hidden labels (including rendered
  HTML), success exact storage, missing/forged tokens, stale v1→v2 with zero
  rows in all five tables and refresh-v2 success, both concurrent
  registration/publish orders on real PostgreSQL, and the pre-existing
  missing/draft/mismatch/empty-body plus marketing/age cases. Browser E2E on
  the isolated `ba-e2e` stack: **5 passed, exit 0** (EN/RU legal pages,
  registration links, real registration with the hidden tokens).
- **Static/migration checks.** `ruff check` and `ruff format --check` pass;
  `mypy` 417 files; `manage.py check` 0 issues; `makemigrations --check
  --dry-run` no changes; `migrate --plan` only `crm.0008`; in a detached
  PR #3 worktree with only the canonical CRM files overlaid,
  `makemigrations --check` is clean and the CRM leaf is
  `0008_legal_audit_action` with no duplicate leaves. `git merge-tree` in
  both orders shows no `apps/crm/migrations` changes in conflict.
- **Full fresh-DB gate.** **1555 collected / 1544 passed / 11 skipped /
  0 failed / exit 0**, run duration ~18m36s (container, `--create-db`).
- **Independent reviews.** First round: `code-reviewer` **accept** with two
  minor findings (fail-closed POST re-render and race-test event robustness),
  both fixed in `5f2986c`; `security-auditor` returned **incomplete** with one
  false syntax-error claim (the `except A, B:` clauses are valid Python 3.14
  PEP 758 syntax and the module parses; `manage.py check` and E2E import it),
  an unverifiable-without-shell lineage claim (resolved by the git hash/blob
  evidence above), and the same POST-gate minor. Re-review: `code-reviewer`
  **accept** with no remaining findings; `security-auditor` **accept** with
  the blocker retracted and only non-blocking residuals (rate-limit release on
  validation failures, scratch-DB migration name, cosmetic 0008 filename).
- **Draft PR/CI blocker.** `gh` and a GitHub token are absent in this
  environment. The branch is pushed without force; no Draft PR was created and
  no CI ran on the final SHA. The compare URL is a compare URL, not a PR.
- **Residual risks.** The document-row locks serialize registration against
  publication (and briefly against each other) by design; stale forms require
  a reload; forged/stale validation failures release the registration rate
  slot before the limiter counts them (pre-existing release-on-validation-
  failure pattern, no write bypass); the dev scratch DB may retain the old
  legal 0007 migration name, with 0008 applied on top and no fake migration.
  Owner legal texts/versions/entity/effective dates remain mandatory.
