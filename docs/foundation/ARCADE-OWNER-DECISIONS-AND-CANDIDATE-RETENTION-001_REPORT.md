# ARCADE-OWNER-DECISIONS-AND-CANDIDATE-RETENTION-001 — report

**Date:** 2026-12-04
**Status:** IMPLEMENTED — LOCAL TECHNICAL VERIFICATION COMPLETE AND GITHUB
ACTIONS GREEN; INDEPENDENT CODE/SECURITY REVIEWS ACCEPT (delta); OWNER
ACCEPTANCE PENDING; **NOT PRODUCTION READY**.

## 1. Scope and provenance

- Start SHA: `c9f1b6fc627f73b0977be8146fd63501f5fd7af5`
- Branch: `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`
- Draft PR #11: https://github.com/ElkinVA/breaktime-arcade/pull/11
- PR #11 remains Draft/open/unmerged on base
  `infra/ARCADE-PRODUCTION-RUNTIME-001`; `main` unchanged; PR #6/#9/#10
  unchanged.
- Part B scheduled publishing, AI HQ and production deployment were not
  implemented or performed.

## 2. Owner decisions

The dated decision pack is recorded in `docs/decisions/OWNER_DECISIONS.md`
A.17 and Section F (2026-12-04): four-game launch target, EN/fallback
language policy, current Live Room rates/5-minute forfeit/120-second claim,
Part B post-launch deferral, public-only PB with owner-private hidden result,
SEO index/noindex policy, minimum legal documents, backup targets (daily
encrypted off-site, 30 days, RPO/RTO <=24 h), and infrastructure values still
unselected. Decision records are not production evidence.

## 3. Retention defect and fix

Before this package, `CANDIDATE_RETENTION_DAYS` defaulted to 0 and the purge
could use `expires_at` or mutable `updated_at`; a terminal candidate with a
past `expires_at` could be deleted before seven days after its actual terminal
transition.

Implemented:

- explicit `GameVersionCandidate.terminal_at`;
- terminal states are `cancelled`, `expired`, `failed`; `blocked` and open
  candidates are excluded;
- candidate save stamps `terminal_at` on entering a terminal state and clears
  stale stamps on reopen; `cancel_candidate()` stamps under row lock;
- retention uses only `terminal_at + 7 days`; `expires_at` is ignored for
  retention;
- missing/legacy terminal timestamps are not deleted early; migration
  `pipeline.0005_candidate_terminal_at` gives legacy terminal rows a
  conservative migration-time stamp;
- published/current/rollback/audit versions remain protected; unpublished
  candidate snapshots/runtime/assets are removed transactionally/after commit;
- per-candidate `ProtectedError` isolation prevents one protected legacy
  version from wedging later cleanup;
- `GameImportDraft` keeps its separate 7-day retention.

## 4. Migration

`pipeline.0005_candidate_terminal_at` adds a nullable indexed `terminal_at`
and conservatively stamps existing terminal rows with migration time. The
backfill cannot delete early: it can only delay retention. Reverse drops the
field; the data backfill is `noop` on reverse. Migration was applied and the
plan is clean on the integration database.

## 5. Tests

- New mandatory retention module: **17 passed**.
- Retention/snapshot subset: **25 passed**.
- Earlier pipeline/retention/snapshot/runtime/draft regression subset:
  **95 passed**.
- Full fresh-DB suite: **1687 passed, 21 skipped, 0 failed/errors, exit 0**
  (1708 collected).
- Ruff: **All checks passed**, 580 files formatted.
- mypy: **Success, 422 source files**.
- Production runtime module: **86 passed**.
- Production `manage.py check`: no issues.
- `makemigrations --check --dry-run`: no changes; `migrate --plan`: no
  operations.
- Targeted tests cover past `expires_at`, 6d23h retention, 7-day deletion,
  old `updated_at` not overriding terminal time, legacy missing timestamp,
  blocked/open exclusion, idempotent snapshot/asset/runtime cleanup,
  published/current/published-audit/rollback-audit protection, terminal
  stamping, reopen clearing, conflict rejection and protected-version
  liveness.

## 6. Independent reviews

- **Code review:** initial reject based on a Python ≤3.13 interpretation of
  the project's Python 3.14 PEP 758 syntax and an earlier snapshot; delta
  **ACCEPT** after portability and liveness fixes. Remaining minor findings:
  concurrency/file-guard edge tests not added; rollback-audit case added after
  the delta.
- **Security review:** initial reject; delta **ACCEPT** after M1/M2 fixes.
  Accepted residual M3: post-commit file cleanup failure is not retried; no DB
  resurrection, containment checks remain.
- These are technical verdicts, not owner acceptance.

## 7. SHA and final status

- Implementation SHA: `645217cdb4420552b01ea921dc79c828a7c5a850`.
- Docs SHA: `d57a2d2ccbd0e4cbf44c864308800569e0e7ef0d`.
- Final package head: `cce1c5263d962dfc9187d984374d98277edfa822` (the start of
  `ARCADE-LEGAL-MINIMUM-PAGES-001`).
- GitHub Actions run `47325517533` on `d57a2d2` and run `47327529310` on
  `cce1c52`: **quality, django-next, frontend, e2e and image all completed
  successfully** for each
  (`https://github.com/ElkinVA/breaktime-arcade/actions/runs/47325517533`,
  `https://github.com/ElkinVA/breaktime-arcade/actions/runs/47327529310`).
- The local full-suite figure **1687 passed / 21 skipped / 0 failed, exit 0**
  belongs to the tested implementation/docs tree. It is not a claim that the
  docs-only or final SHA executed 1687 tests; CI is the per-SHA evidence.
- No merge, force-push, retarget, deployment or `main` change was performed.
- R-087 policy closed for retention; R-092 legacy timestamp and R-093 orphan
  cleanup are documented residuals. R-074/R-075, R-083 and external production
  gates remain open.
- Next READY launch block: `ARCADE-LEGAL-MINIMUM-PAGES-001`; legal texts and
  controller details remain owner/legal inputs.
