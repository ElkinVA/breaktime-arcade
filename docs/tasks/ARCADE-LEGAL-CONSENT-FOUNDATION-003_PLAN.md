# ARCADE-LEGAL-CONSENT-FOUNDATION-003 — signed registration legal snapshot

**Дата:** 2026-12-01
**Тип:** P1 / acceptance integrity; remediation of 002
**Статус:** IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready
**Branch:** `fix/ARCADE-LEGAL-CONSENT-FOUNDATION-001`
**Code HEAD:** `7eae488` (implementation; docs-only commit follows)
**Previous:** `701082c6569da4198ed3c7084ef5c6d2f9ade813` (002)
**Base:** `662e5134e0adfa189cf0b261b6521e4b0783a437` (`feature/ARCADE-HOME-DISCOVERY-001`)
**Related PR:** #5 (Draft; no new PR)

## 0. Problem

Registration 002 renders plain hidden `terms_version` / `privacy_version`
fields and POST compares them with the currently published labels. The labels
are public, so after a publication an attacker can replace an old form's v1
labels with the current v2 labels and pass the comparison. The check proves
that the submitted strings are current, not that the pair was issued by the
server for the form the user actually opened.

Required fix: a server-signed, time-limited snapshot of the legal document
entities; client labels are no longer evidence. Do not change CRM 0007/0008,
the base branch, legal texts or owner inputs.

## 1. Snapshot contract

Use Django's `django.core.signing.dumps` / `loads` (`TimestampSigner`):
HMAC over `SECRET_KEY` with a dedicated salt, JSON serializer (never pickle),
built-in `max_age` and `SignatureExpired`.

- Salt: `REGISTRATION_SNAPSHOT_SALT = "ba.registration.legal-snapshot:v1"`.
- Format version: `REGISTRATION_SNAPSHOT_FORMAT_VERSION = 1`, also stored in
  the payload.
- TTL: `REGISTRATION_LEGAL_SNAPSHOT_MAX_AGE_SECONDS`, default **3600 s**,
  env-overridable in `config/settings/base.py` via existing `env_int`.
- Payload (IDs are UUID7 strings; labels are exact published labels):

```json
{
  "v": 1,
  "nonce": "<urlsafe random>",
  "terms": {
    "code": "terms",
    "document_id": "<uuid>",
    "version_id": "<uuid>",
    "label": "v1"
  },
  "privacy": {
    "code": "privacy",
    "document_id": "<uuid>",
    "version_id": "<uuid>",
    "label": "p1"
  }
}
```

- The token is stateless and intentionally reusable within TTL: it proves what
  the server issued, not one-time use. The live lock-protected comparison is
  the freshness/currentness check; no nonce store, DB row, cache dependency or
  replay state is added.
- The nonce only makes separate GETs produce distinct tokens (two-tab
  independence); it is not validated against server state and is not logged.
- Tokens contain only public IDs/labels and a signature; no PII/secrets. The
  signing key is the existing `SECRET_KEY`; no new secret.

### 1.1 Strict payload validation

After `signing.loads` succeeds (defense-in-depth, and required for the
test-only synthetic signer):

- top level is a dict with exactly `{"v", "nonce", "terms", "privacy"}`;
- `v` is exactly `int` (not bool) and equals 1;
- `nonce` is a non-empty string, max 64 chars;
- each of `terms` / `privacy` is a dict with exactly
  `{"code", "document_id", "version_id", "label"}`;
- `terms.code == "terms"`, `privacy.code == "privacy"`;
- `document_id` / `version_id` are non-empty strings (UUID7 string form),
  length-bounded; compared as strings with `str(live.document_id)` /
  `str(live.pk)`;
- `label` is a non-empty string, max 32 chars, compared exactly with the live
  published version label;
- unknown keys, wrong types, bool/integers for IDs, swapped codes and
  malformed structures are rejected as `structure`.

`verify_registration_snapshot()` catches `SignatureExpired`, `BadSignature`,
`ValueError`, `TypeError` and `KeyError` (JSON decode errors are `ValueError`)
and raises the internal `InvalidRegistrationSnapshot(reason)` with bounded
reasons `missing`, `signature`, `expired`, `structure`. It never exposes the
token, labels or exception text to the user.

## 2. GET and POST flow

### 2.1 GET

`issue_registration_snapshot()` calls the shared
`resolve_registration_versions()`, builds the payload from the exact published
entities (`str(pk)`, `str(document_id)`, `version`), signs it and returns the
token. The registration view keeps its existing try/except:
`LegalConfigurationError` → safe unavailable panel; success →
`RegistrationForm(initial={"legal_snapshot": token})`. No plain version labels
are placed in the form or HTML. Document links remain.

### 2.2 POST and registration service

`register_user` replaces `shown_terms_version` / `shown_privacy_version` with
the required `legal_snapshot: str` and keeps `@transaction.atomic`:

1. age check, then both consent booleans (unchanged, first);
2. `verify_registration_snapshot(legal_snapshot)` — pure CPU, no DB/locks;
   any invalid/expired/malformed result is logged by bounded reason and
   converted to `RegistrationStaleFormError`;
3. `resolve_registration_versions(for_update=True)` — locks both
   `LegalDocument` rows in the existing deterministic `privacy → terms` order
   and holds them through the acceptance write;
4. compare the signed snapshot `document_id`, `version_id` and `label` for both
   documents with the live resolved entities; any mismatch is stale and fails
   before any write;
5. nickname/email checks and existing writes; `UserLegalAcceptance` stores the
   live labels, which equal the verified snapshot labels.

The 002 locking/serialization contract is unchanged: publication still locks
document then version; registration locks both documents before the
authoritative read. Signature verification before locks adds no lock-hold time
and rejects junk without touching the DB.

### 2.3 Form and view

- One hidden `legal_snapshot = forms.CharField(required=False,
  max_length=1024, widget=forms.HiddenInput)`; the two plain label fields are
  removed.
- `clean()` adds the existing safe non-field stale message when the token is
  missing/blank (including when max_length excludes it from `cleaned_data`).
- `save()` passes `legal_snapshot`.
- The view POST keeps the existing `RegistrationStaleFormError` handling
  (release rate slot, non-field error) and `LegalConfigurationError` handling
  (unavailable panel); no new permissions/CSRF/throttle changes.
- Templates need no change: `_form.html` renders `form.hidden_fields`.

### 2.4 Failure matrix

| Condition | Detected at | User-facing | Rows |
|---|---|---|---|
| missing/blank token | form clean / verify missing | generic stale message | 0 |
| random/forged/wrong salt/tampered | signature | generic stale message | 0 |
| expired | signature timestamp | generic stale message | 0 |
| valid signature, bad structure/type/code | structure validation | generic stale message | 0 |
| valid snapshot, live mismatch/stale | live comparison under locks | generic stale message | 0 |
| gate closed (missing/draft/mismatch/empty) | resolver | safe unavailable panel | 0 |
| valid + matching | — | 302 + account | normal rows |

Logs carry only `accounts.registration.snapshot_invalid` with a bounded
reason, or `accounts.registration.stale_form`; never the token, labels, PII or
exception text.

## 3. Tests (mandatory 1–13)

New `tests/integration/test_registration_legal_snapshot.py`; shared test-only
helpers in `tests/integration/legal_snapshot_helpers.py` (real issue wrapper,
synthetic signer for doc-gate/structure tests, token tamper). Real PostgreSQL.

1. GET returns a valid signed snapshot for current Terms/Privacy: decode via
   `verify_registration_snapshot`; exact document/version IDs and labels; `v=1`;
   nonce present; rendered HTML has `legal_snapshot`, no plain labels.
2. Successful POST with the original signed snapshot stores exactly the
   published labels.
3. Missing token blocks; zero rows.
4. Random/forged and wrong-salt tokens block; zero rows.
5. Modified/tampered token blocks; zero rows.
6. Expired token blocks (time-patch `django.core.signing.time.time`); zero rows.
7. Stale v1 token after v2 publication/settings blocks; zero rows.
8. **Key test:** GET v1, publish v2 + settings v2, submit the old token with
   attacker-supplied `terms_version=v2` / `privacy_version=p1` fields; the old
   signed snapshot is rejected; zero rows.
9. Direct POST with current public labels but no signed snapshot blocks; zero
   rows.
10. Fresh GET after v2 issues a new valid snapshot; registration stores v2.
11. Every failure path asserts zero User/UserProfile/NicknameHistory/
    EmailAddress/UserLegalAcceptance rows.
12. Existing PostgreSQL registration/publish concurrency tests continue to
    pass with a real v1 snapshot issued before the race, both orders.
13. Two tabs/two GETs produce distinct snapshots; both remain valid while the
    version is current; both can register independently.

Additional structure tests: signed payloads with `v=2`, `v=True`, swapped
codes, extra keys, wrong ID/label types are rejected despite a valid
signature.

Existing 001/002 tests are updated mechanically: `test_accounts.py::payload`,
`test_accounts_legal_gate.py` (doc-gate cases may use the synthetic signer;
gate-open/success/stale use real tokens), both email-race helpers, the E2E
staff shell, and `test_registration_legal_race.py`.

## 4. Files and commits

1. `docs(tasks): plan legal consent 003` — this plan, committed before code.
2. `feat(content): issue and verify signed registration legal snapshots` —
   `apps/content/services/legal.py`, `config/settings/base.py`,
   `tests/integration/legal_snapshot_helpers.py`,
   `tests/integration/test_registration_legal_snapshot.py` (issue, verify,
   structure, expiry).
3. `fix(accounts): require signed legal snapshot in registration` —
   `apps/accounts/{forms.py,views.py,services/registration.py}` and all test
   updates from §3, including races and gate tests.
4. `docs(tasks): record legal consent 003 result` — plan result and status
   registries at closeout.

No model or migration changes; `apps/crm/migrations/0007*` / `0008*`, PR #3,
base, `main`, PRs #1–#4 and PR #5's base remain untouched. No new PR, merge,
rebase, force push, reset or history rewrite.

## 5. QA, PR and reviews

- Targeted: new snapshot module, `test_accounts_legal_gate.py`,
  `test_registration_legal_race.py`, `test_accounts.py`, both email-race
  modules, `test_legal_services.py` on real PostgreSQL.
- Full fresh-DB pytest `--create-db`; PostgreSQL concurrency tests included.
- Ruff check/format, mypy, Django check, `makemigrations --check --dry-run`,
  `showmigrations`/`migrate --plan`.
- Browser E2E registration/documents in an isolated stack.
- `git diff --check`; scope/secret scan.
- Push to the existing branch; PR #5 must show the new head. Try to update the
  PR #5 description with the 003 remediation and exact final SHA; if no
  authenticated GitHub tooling is available, record the exact blocker and do
  not claim the description was changed. Observe CI runs/jobs for the exact
  final SHA through the public API and record every conclusion.
- Independent `code-reviewer` and `security-auditor` after fixes; remediate
  valid findings or report them.

## 6. Risks, defaults and stop conditions

- Stateless token reuse within TTL is accepted by design; a leaked
  `SECRET_KEY` would allow minting, but live comparison still requires the
  claimed IDs/labels to be currently published, so it adds no capability over
  public data. `SECRET_KEY` compromise remains an emergency.
- Clock step-back can transiently expire in-flight tokens; fail-closed and a
  page refresh recover.
- Deploying 003 invalidates 002-era forms immediately; no grace period (a
  grace period would reopen the attack). This is a deliberate decision.
- Snapshot/stale failures keep the existing release-rate-slot behavior
  (consistent with other form-validation failures); they cannot create rows.
- Owner questions from architect review are resolved for implementation with
  safe defaults: TTL 3600 s; no backward-compat grace; one generic stale
  message (anti-oracle); keep slot release. No legal text/entity/date is
  invented; owner inputs remain mandatory.
- Stop on any required migration/model change, CRM/base/PR changes, lost
  concurrency serialization, failing full gate/lint/types/migrations, or any
  need to weaken CSRF/permissions/throttle/origin validation.

## 7. Acceptance criteria

1. GET issues a server-signed v1 snapshot with exact document/version IDs and
   labels in one hidden field; no plain labels in HTML.
2. POST requires the token; missing/forged/modified/expired/malformed/stale
   fail with one safe message, bounded logs, zero rows.
3. Valid token is compared to live versions under the existing
   `privacy → terms` `LegalDocument` locks; success stores exactly the live
   (and snapshot) labels.
4. All 002 behavior, CRM lineage, base/PR constraints and security controls
   remain intact; no new migrations.
5. All mandatory tests and QA checks pass; CI for the exact final SHA is
   recorded if tooling allows; independent reviews completed; status remains
   IMPLEMENTED / AWAITING OWNER ACCEPTANCE, not Production Ready.

## 8. Результат реализации (2026-12-01)

**Status: IMPLEMENTED / AWAITING OWNER ACCEPTANCE; not Production Ready.**

- **Snapshot contract.** GET calls the shared `resolve_registration_versions()`
  through `issue_registration_snapshot()`, builds payload format v1 with both
  codes, document UUIDs, published version UUIDs, exact labels and a random
  nonce, then signs it with Django `TimestampSigner`
  (`signing.dumps`, salt `ba.registration.legal-snapshot:v1`, `SECRET_KEY`,
  compressed) and renders only the token in hidden `legal_snapshot`. TTL is
  `REGISTRATION_LEGAL_SNAPSHOT_MAX_AGE_SECONDS`, default **3600 s**,
  env-overridable. No plain version labels are rendered. The token is
  stateless and reusable within TTL by design; the lock-protected live
  comparison is the currentness check.
- **POST.** `register_user` requires `legal_snapshot`, verifies signature,
  expiry and strict structure (exact key sets, exact `int` format version
  rejecting bool, exact codes, string UUIDs, 1..32-char labels) before any
  lock, maps every invalid reason to the generic stale message, then locks the
  two `LegalDocument` rows in the existing `privacy → terms` order inside
  `@transaction.atomic`, re-resolves live versions + settings, compares signed
  document IDs, version IDs and labels, and only then writes. Success stores
  exactly the verified live labels in `UserLegalAcceptance`. Missing, forged,
  modified, expired, malformed and stale snapshots create zero
  User/UserProfile/NicknameHistory/EmailAddress/UserLegalAcceptance rows; a
  closed document gate still renders the safe unavailable panel.
- **Key/stale evidence.** `test_old_snapshot_rejects_forged_current_labels`:
  GET v1, publish v2 + settings v2, POST the old token with attacker-supplied
  `terms_version=pin-v2` / `privacy_version=pin-p1` fields → rejected with zero
  rows. `test_stale_snapshot_after_publication_is_rejected` and
  `test_fresh_get_after_publication_issues_valid_snapshot` cover reject and
  refresh; `test_direct_current_labels_without_snapshot_are_rejected` proves
  labels alone are not evidence.
- **Concurrency.** Both real-PostgreSQL registration/publish race tests pass
  with a v1 snapshot issued before the race: publish-wins → stale, zero rows;
  registration-wins → acceptance of the shown v1, publisher then publishes v2.
- **QA.** New snapshot module 17 cases plus updated legal-gate, race, account
  and email-race tests: targeted **88 passed, exit 0**. Full fresh-DB gate on
  `7eae488`: **1572 collected / 1561 passed / 11 skipped / 0 failed /
  exit 0**, ~20m40s. Isolated browser E2E accounts module: **6 passed**
  (registration/legal + staff 2FA shell path). Ruff check/format **573 files**,
  mypy **417 files**, `manage.py check` 0 issues, `makemigrations --check`
  no changes; no model/migration changes (`migrate --plan` remains
  `crm.0008_legal_audit_action`).
- **Scope.** CRM 0007/0008, base, `main`, PRs #1–#4 and PR #3 were not changed;
  no new PR, merge, rebase, force push, reset or history rewrite; no new
  dependency or secret; the synthetic signer exists only in tests.
- **Reviews.** `code-reviewer` **accept** (one minor: the unparenthesized
  PEP 758 `except TypeError, ValueError` at `legal.py:268`; it is valid under
  the pinned Python 3.14 and is what `ruff format` enforces, so it was left
  consistent with the codebase). `security-auditor` **accept**: no
  blocker/major; informational minors only (PEP 758 style, test-only
  synthetic signer, TTL misconfiguration fail-closed, autoescaped token echo).
- **PR #5 / CI.** Commits `1089119`, `f29caae`, `7eae488` and this docs commit
  are pushed to the existing branch; PR #5 head moves automatically. The PR
  description update could not be performed: `gh` is absent, no
  `GH_TOKEN`/`GITHUB_TOKEN` and no `~/.config/gh`. CI runs/jobs for the exact
  final SHA are observed through the public GitHub API and recorded in the
  final report.
- **Residuals.** Stateless reuse within TTL is accepted by design; a leaked
  `SECRET_KEY` can mint snapshots but still cannot pass the live ID/label
  comparison beyond public data; clock step-back can transiently expire
  in-flight forms; 002-era forms fail immediately after deploy (no grace by
  design); snapshot/stale failures keep the pre-existing rate-slot release;
  the synthetic signer is test-only.
