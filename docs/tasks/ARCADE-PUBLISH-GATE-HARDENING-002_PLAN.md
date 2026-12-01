# ARCADE-PUBLISH-GATE-HARDENING-002 — remediation plan

**Дата:** 2026-12-01  
**Статус:** IMPLEMENTED / AWAITING INDEPENDENT REVIEW.
**Основание:** owner task ARCADE-PUBLISH-GATE-HARDENING-002; независимый
review PR #3 (F-1…F-7); BA-PLAT-4.2 §2.11.4/§2.14.2/§2.14.5;
BA-GAME-2.2 §4; append-only `AdminAuditLog` (§2.16.1).  
**Plan prepared with:** `architect` (Pro, text-only); факты сверены по коду
worktree.

## 1. Baseline

- Repository/worktree: `/tmp/ba-publish-gate-fix-001`.
- Branch: `fix/ARCADE-PUBLISH-GATE-HARDENING-001` (PR #3).
- Base: `662e5134e0adfa189cf0b261b6521e4b0783a437`
  (`feature/ARCADE-HOME-DISCOVERY-001`).
- Baseline HEAD: `db6d3a51cbd144ab2eec828e6a284a1e1883de05`.
- Worktree clean; CI run #178 — 5/5 success.
- Baseline targeted run: `tests/integration/test_publish_gate_hardening.py`
  — 26 passed (`pytest --create-db`, exit 0).
- Existing PR remains Draft; base/main/other PRs не меняются.

## 2. Scope

Входит:

- F-1/F-2: audit-backed evidence обязательной ручной проверки; удаление/
  деактивация reviewer; защита от полей без audit; UI; тесты.
- F-3: wizard target строго `draft.version`.
- F-4: target version в `ExpectedPublishState` для publish/wizard/rollback.
- F-5: `score.schemaVersion` integer 1..32767; schema + importer + tests.
- F-7: регрессионные тесты по всем пунктам.
- Plan doc.

Не входит:

- F-6 (повторный password/TOTP при активном step-up) — **DEFERRED**, не
  менять.
- Scheduled publishing, production/deploy, main, другие PR, security/
  CSRF/permissions/step-up, AI HQ.
- Новые миграции (не требуются).

## 3. F-1/F-2 — audit-backed manual review evidence

`AdminAuditLog` уже append-only; `record_manual_review()` пишет
`game.manual_reviewed` в той же транзакции, что и `GameVersion`:
`after_data` содержит `version_id`, `manual_review_by_id`,
`manual_review_at`, `checklist`; actor FK может стать NULL при удалении
пользователя, after_data сохраняется. Это безопасный источник evidence:
HTTP-путь не позволяет выбрать action; другие writers пишут только свои
actions.

### 3.1 Evidence

В `apps/pipeline/services/review.py` добавить:

- `ManualReviewEvidence` (version/game/reviewer ID, parsed timestamp,
  checklist, reviewer display label, audit row id).
- `ManualReviewInspection` (`evidence`, `has_events`, `fields_present`,
  `invalid`).
- `_review_events(game_id)` — один запрос по
  `action=game.manual_reviewed`, `object_type="game"`, `object_id`.
- `inspect_manual_review(version, *, events=None)`.
- `manual_review_inspection_map(game_id, versions)` — один bulk-запрос для
  карточки, без N+1.
- `manual_review_evidence(version)` — convenience.

Evidence валидна только при одновременном выполнении:

1. `after_data` — dict; `version_id` равен `str(version.id)`.
2. `manual_review_by_id` — непустой UUID (User может быть удалён).
3. `manual_review_at` парсится как aware datetime (naive → UTC), совпадает
   с `version.manual_review_at` с точностью datetime.
4. `checklist` — ровно `MANUAL_REVIEW_KEYS`, все значения `True`.
5. `before_data` соответствует writer’у: оба поля null.
6. `version.manual_review_by_id` либо NULL (reviewer удалён), либо равен
   reviewer ID evidence; `audit.actor_id` либо NULL (actor удалён), либо
   равен reviewer ID; при NULL reviewer actor также NULL.
7. `event` action/object type/object ID совпадают с game/version.
8. Ровно одно ассоциированное событие; 0 → нет evidence, >1 или
   невалидное → `invalid`, fail-closed.

`record_manual_review()`: под `select_for_update` вычислить inspection;
valid evidence → `V_MANUAL_REVIEW_ALREADY_COMPLETE`; любые events/поля без
valid evidence → `V_MANUAL_REVIEW_STATE_INVALID`; только оба поля NULL и
events=0 → обычная запись (поля + audit атомарно). Вторая успешная запись
невозможна. Прямой ORM update без audit не разрешает ни review, ни publish.

### 3.2 Gate/UI

- `publishing._mandatory_gates` / `manual_review_complete` используют
  evidence, а не поля. Первая публикация: нет evidence → существующий
  `V_MANUAL_REVIEW_REQUIRED`; evidence некорректна/ambiguous или поля без
  evidence → новый `V_MANUAL_REVIEW_EVIDENCE_INVALID`.
- `force` не обходит review.
- `crm/services/games.py` и `crm/services/imports.py` проецируют evidence:
  `reviewer_display`, `reviewed_at`, `manual_review_state`
  (`none|required|complete|inconsistent`). Timestamp и reviewer label
  сохраняются при удалённом User; для удалённого показывать метку
  «сотрудник удалён» + исторический ID/login из evidence.
- Шаблоны `versions.html` и `step4_check.html` показывают complete/
  required/inconsistent, без `None`.
- `load_game_card` — один bulk audit-запрос; query-count тест обновить.

### 3.3 Atomicity/races

- Evidence читается после `select_for_update` GameVersion; write-путь
  использует тот же lock. Review и publish сериализуются.
- `record_audit` остаётся в той же транзакции; ошибка audit откатывает
  поля версии.
- Старые audit rows не удаляются/не переписываются; immutable trigger не
  обходится.

## 4. F-3 — wizard target

`crm/views.py::_draft_version()`:

- без POST `version_id` → `draft.version`;
- с POST `version_id` → разрешить только точное совпадение с
  `draft.version_id`; иначе `None` → structured error до вызова сервиса;
- `draft.version is None` → `VERSION_NOT_FOUND`.

`wizard_publish()` помечает draft PUBLISHED только после успешного
результата для собственной версии draft; `ALREADY_CURRENT` допустим только
когда current — `draft.version`. Decisions ссылаются на эту версию.

## 5. F-4 — target-bound expected state

- `ExpectedPublishState` + `target_version_id: str | None` (default None
  для совместимости; при наличии expected target обязателен).
- `expected_state_matches(game, expected, target_version)` проверяет
  target ID, current ID и epoch; missing/mismatch → False.
- `publish_version`/`rollback_version` проверяют expected **до**
  `ALREADY_CURRENT`, чтобы stale/forged target не давал success no-op.
- `crm/views.py::_expected_publish_state` требует
  `expected_target_version_id`; missing → error, без service.
- Hidden-поле добавляется в `step5_publish.html`, обе формы
  `versions.html`; target = `readiness.version.id` / `row.version.id`.
- `V_PUBLISH_STATE_CHANGED` уже существует; новый код не нужен.
- Отказ не создаёт audit/не меняет Game ни в publish, ни в wizard, ни в
  rollback.

## 6. F-5 — score.schemaVersion range

- `schemas/manifest.json`: `maximum: 32767` (minimum 1 уже есть).
- Shared helper: integer (не bool), 1..32767; integral float допускается
  только если schema integer его принимает; нецелые/строки/None → invalid.
- `validation/manifest.py::_semantic_checks`: structured
  `V_SCORE_SCHEMA_VERSION` (belt-and-braces).
- `importer.py`: defensive validator до записи в `Game.score_schema_version`;
  при invalid — controlled rejection `V_SCORE_SCHEMA_VERSION`, не DB
  exception/500; обычный invalid archive отсекается schema/semantic до
  `_persist`.
- `publishing.score_rules` использует ту же строгую нормализацию для
  schemaVersion, без молчаливой float-коэрсии.
- Tests: 1, 32767 accepted; 0, 32768, negative, 1.5, string, bool rejected;
  upload invalid ZIP возвращает structured rejection, no 500; existing
  valid cartridges pass.

## 7. Files

- `apps/pipeline/services/review.py` — evidence/inspection, write guard.
- `apps/pipeline/services/publishing.py` — evidence gate, expected target,
  score normalization.
- `apps/pipeline/services/rollback.py` — target check.
- `apps/pipeline/validation/codes.py` — evidence-invalid code, schema bounds.
- `apps/pipeline/validation/manifest.py` — semantic range check.
- `apps/pipeline/services/importer.py` — defensive schemaVersion check.
- `schemas/manifest.json` — maximum.
- `apps/crm/views.py` — F-3, F-4 parser, error codes.
- `apps/crm/services/games.py`, `apps/crm/services/imports.py` — evidence UI.
- `apps/crm/templates/crm/games/versions.html`,
  `.../wizard/step4_check.html`, `.../wizard/step5_publish.html`.
- `apps/catalog/management/commands/seed_dev_game.py`,
  `tests/e2e/seed_live_room.py` — evidence-based completion.
- Tests/fixtures: `tests/integration/publish_fixtures.py`,
  `test_pipeline.py`, `test_crm_games.py`, `test_crm_wizard.py`,
  `test_publication_gate_hardening.py`, `test_crm_roles.py`,
  `tests/unit/test_seed_dev_game.py`, new score-schema tests,
  `tests/e2e/test_publication_gates_e2e.py`.
- Plan doc (this file).

Реализация **не добавляет новых миграций относительно baseline HEAD
`db6d3a5`**. В cumulative PR #3 уже входят `catalog.0012`,
`crm.0007` и `pipeline.0003`; они не изменялись. Проверка
`makemigrations --check --dry-run` должна остаться чистой.

## 8. Test matrix

F-1/F-2:

1. Fields set by direct ORM update without audit → publish
   `V_MANUAL_REVIEW_EVIDENCE_INVALID`; record `STATE_INVALID`; no audit.
2. Valid evidence → publish; `force` cannot bypass.
3. Forged version/reviewer/timestamp/checklist/action/object → fail closed.
4. Duplicate evidence → fail closed.
5. Reviewer deleted → publish succeeds, UI displays historical review.
6. Reviewer deactivated → publish succeeds.
7. Repeated review → exactly one successful record; one audit row.
8. Legacy inconsistent fields without evidence → fail closed.
9. Audit write failure → GameVersion fields rollback.
10. Concurrent review/publish → serialized via row lock; one publication.
11. CRM card/step4 display after deletion; direct publication blocked.
12. `load_game_card` bounded audit queries.

F-3:

13. Foreign version of same game → rejected; draft/game/audit unchanged.
14. No version_id → draft.version published.
15. draft.version None → VERSION_NOT_FOUND.
16. ALREADY_CURRENT for draft.version → draft PUBLISHED, no second audit.

F-4:

17. Missing target in service token → V_PUBLISH_STATE_CHANGED.
18. Mismatched target → stale; no Game/audit changes, publish and rollback.
19. Missing/mismatched target in CRM POST → error; wizard draft stays
    IMPORTED.
20. Correct target → success; repeat → ALREADY_CURRENT.
21. Templates/E2E render hidden `expected_target_version_id`.

F-5:

22. Schema boundaries 1/32767 accepted; 0/-1/32768/1.5/string/bool rejected.
23. Invalid ZIP upload → rejected with `V_SCORE_SCHEMA_VERSION`/manifest
    diagnostic, no 500/DB exception.
24. Defensive helper boundaries; `score_rules` normalization.
25. Existing publication E2E 4 scenarios green.

F-7: all above are real PostgreSQL tests; concurrency uses
`django_db(transaction=True)`, ThreadPoolExecutor, Barrier, connection close.

## 9. Validation commands

- Targeted: `python -m pytest --create-db` for the affected integration/unit
  modules.
- Full fresh DB: `python -m pytest --create-db` (one-off branch container).
- `python -m ruff check ...`; `python -m ruff format --check ...`;
  `python -m mypy`.
- `manage.py makemigrations --check --dry-run`;
  `manage.py showmigrations --plan`; `manage.py migrate --plan`.
- JS: `npm run check:js`; `npm run test:js`.
- E2E publication gates: CI run on final SHA; local browser run if stack is
  available.
- `git diff --check`; scope and secrets scan.
- Independent Pro `code-reviewer` and `security-auditor`; no self-acceptance.

## 10. Risks / stop conditions

- Legacy versions with fields but no audit become non-publishable; this is
  intentional fail-closed. No automatic repair in this package; owner
  diagnostics/policy remains.
- Audit INSERT itself is not protected by the append-only trigger; DB/ORM
  write is privileged. Evidence consistency and service-only write path
  are the application controls. Optional INSERT trigger is out of scope.
- Ambiguous/multiple evidence and malformed timestamps/checklists fail
  closed.
- Query-count/UI changes; no N+1.
- Test fixture refactor touches several files; no mocks where PostgreSQL
  semantics matter.
- F-6 remains deferred; step-up behavior unchanged.
- Stop on new migration need, protected-file change, main/base change,
  failed full tests/lint/types/migrations, or scope expansion.

## 11. Commit split

1. `docs(tasks)`: this plan.
2. `fix(publish)`: audit-backed review evidence + gate + UI + core tests.
3. `fix(crm)`: wizard draft.version pin + tests.
4. `fix(publish)`: target-bound expected state (publish/rollback/wizard) +
   tests.
5. `fix(validation)`: score schemaVersion bounds + tests.
6. `test`: remaining regression fixtures/tests and E2E assertions.

Each commit builds; no force/rebase; PR stays Draft.

## 12. Acceptance

- All F-1…F-5 requirements implemented; F-6 documented deferred.
- Full fresh DB pytest, lint, types, migration checks, JS, E2E green or
  explicitly reported.
- Independent code/security review completed with no unremediated blocker/
  critical findings.
- Final report with base/HEAD, commits/files, tests/exit codes, CI, risks.

## 13. Implementation result (2026-12-01)

- Plan commit: `32431d0`; implementation commit: `e22f60b`.
- Actual implementation: one cohesive commit because the F-1…F-5 changes
  share `review.py`, `publishing.py`, views/services and the same test modules;
  the planned F-area commit split was not used. 23 files changed; no new
  migrations relative to baseline HEAD (cumulative PR already has
  `catalog.0012`, `crm.0007`, `pipeline.0003`).
- Full fresh-DB pytest on a clean detached worktree at `e22f60b`:
  **1565 collected, 1554 passed, 11 skipped, 0 failed, exit 0**. The clean
  worktree was used because the local author worktree has a `.env` symlink and
  a root-owned `.autonomy` directory, which only affect environment-specific
  hook/autonomy tests.
- Targeted remediation modules: 159 tests passed before the two extra
  duplicate/concurrent review tests; final targeted gate run 45 passed.
- `ruff check` and `ruff format --check`: pass (567 files); `mypy
  --no-incremental`: pass (417 files); `makemigrations --check --dry-run`:
  no changes; `migrate --plan`: no operations; JS `check:js`/`test:js`:
  47 passed.
- Independent Pro reviews: `code-reviewer` — **ACCEPT WITH RESERVATIONS**;
  `security-auditor` — **ACCEPT WITH RESERVATIONS**; no blocker/critical/
  major findings. Duplicate/concurrent review tests and the stale pipeline
  comment were added after the review; no production code changed.
- Remaining reservations: service-level `expected_state=None` is an explicit
  internal opt-out (HTTP views reject missing tokens); `score_rules()` keeps a
  defensive fallback for directly-created legacy versions while the importer
  rejects invalid archives; step5 UI cannot mark a draft whose version became
  current outside the wizard; self-review is not forbidden by the current
  spec; raw audit INSERT remains privileged. F-6 (step-up re-prompt) remains
  DEFERRED and unchanged.
- CI/browser E2E on the exact final SHA are reported in the final hand-off.
