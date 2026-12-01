# ACTIVE_WORK — Breaktime Arcade

**Назначение:** волатильная точка восстановления: открытые PR, ветки, HEAD,
CI и owner gates. Обновляется после каждой задачи. Не заменяет
[PROJECT_MEMORY_GUIDE](PROJECT_MEMORY_GUIDE.md), mandate или GitHub.

**Последняя сверка:** 2026-12-01 (UTC+3), GitHub API.
**Проверенный PR #2 HEAD:** `576f838061ff25d2418fb781eff6fafbe823d2e0`
(7 commits / 14 files vs base; this ACTIVE_WORK revision is a subsequent
documentation commit, exact final head — в финальном отчёте).
**Canonical published base:** `origin/main` @
`b59cc120dc6abb8978a478535362571d502773f6`.
**Правило:** перед работой перечитать этот файл и сверить с GitHub API;
если данные расходятся — действует GitHub/commit, а этот файл помечается
устаревшим и обновляется.

---

## 1. Открытые PR (по состоянию последней сверки)

| PR | Назначение | Base | Head branch / SHA | State | Последнее evidence |
|---|---|---|---|---|---|
| #1 | Platform Integration Baseline follow-up | `main` @ `b59cc12` | `review/platform-integration-baseline-20261128` @ `fb2b45fd` | OPEN / DRAFT | PR body содержит более старый head; локальные проверки в описании, remote CI требует повторной сверки |
| #2 | Manual handoff governance + project memory | `main` @ `b59cc12` | `docs/BA-GOVERNANCE-CLEAN-PORT-001` @ `576f838061ff25d2418fb781eff6fafbe823d2e0` (verified via GitHub API 2026-12-01) | OPEN / DRAFT | 7 commits, 14 changed files vs base. Latest run `46608018910`: e2e success, quality **failure**, frontend success, image success, django-next success. Quality failure is exactly `ruff format --check` on pre-existing `autonomy/orchestrator.py:593` (SHA `f16590c…f907`, unchanged in PR); protected path, no owner fix applied. PR description still describes 8 files/1 commit and needs owner update |
| #4 | Encrypted backup / off-site readiness | `main` @ `b59cc12` | `infra/ARCADE-BACKUP-OFFSITE-001-main` @ `1d304acc9ca1d0e697705848425fa4b4c5aad307` | OPEN / DRAFT | Verified implementation closeout head `1993b1d` run `46604334113`: quality/frontend/e2e/image/django-next **5/5 success**. New docs-only report commit `1d304ac`; its CI run `46609963697` is in progress/see final report. Prior run `46601149621` on `7f3b512` also 5/5 success |
| — | `main` | — | `b59cc12` | unchanged | Не merged ни один из перечисленных PR |

**Нельзя** считать PR merged/принятым по этому файлу. Merge — только явное
решение владельца.

## 2. Локальные worktrees/branches (для агента)

- `/home/elkinva/projects/ba` — рабочий checkout; текущая ветка может быть
  `docs/BA-GOVERNANCE-RESET-001`, не `main`.
- `/tmp/ba-governance-clean-port-001` — worktree PR #2.
- `/tmp/ba-backup-offsite-clean-001` — worktree PR #4.
- `/tmp/ba-backup-offsite-001` — старая continuation-ветка backup (история).
- `/tmp/ba-prod-comp-001`, `/tmp/ba-publish-gate-fix-001` — отдельные
  задачи/PR.
- Локальный `main` (`265fdd9`) на 86 коммитов впереди `origin/main`; это
  **не** опубликованное состояние и не база для PR без явного решения.

Не удалять worktrees/ветки и не делать reset/clean/stash без owner action.

## 3. Текущий фокус владельца

1. Завершить Breaktime Arcade как публичный продукт.
2. Подготовить production deploy.
3. Запустить платформу.
4. AI HQ expansion отложен; автономный timer/orchestrator не запускать.
5. Ручной цикл: владелец → ChatGPT → агент → независимая проверка → стоп.

Следующую задачу выбирает владелец/ChatGPT, не агент.

## 4. Owner gates / blockers

- Merge любых PR, production deploy, домены/DNS/TLS, хостинг, секреты.
- Legal/Privacy/Terms/cookies, DSA/EN 301 549, GDPR; email/S3/CDN/Sentry/
  платные провайдеры.
- `ARCADE-BACKUP-TARGET-001`: реальный target/credentials/workload identity,
  custody/rotation, immutable retention, RPO/RTO, restore-drill window.
- Draft isolation §4.1, PB `is_public`, retention/сроки, спорные контракты.
- Продуктовая приёмка игр/App F; production off-site readiness.

## 4.1. Owner decision needed: canonical mandate

Проверено 2026-12-01; ни одну редакцию нельзя объявлять канонической без
решения владельца.

| Редакция | SHA-256 | Commit/ветка | Структура | Особенности |
|---|---|---|---|---|
| `docs/governance/PROJECT_EXECUTION_MANDATE.md` (port, PR #2) | `993683faeb14aec00e601a18c6ab2112fe29f1f3fd6975f4decb4b4bd8877464` | `b212b94`, branch `docs/BA-GOVERNANCE-CLEAN-PORT-001` | 112 строк, A–F | base `b59cc12`; явный ручной цикл, evidence format, owner gates, broad protected list (`.claude/**`, devcontrol, autonomy), нет каталога proposed patches |
| `docs/working-agreement/PROJECT_EXECUTION_MANDATE.md` (local main tree) | `71ba1879eeaae459faa62e60995459c64b6ff5a28d2c9d624313c58271ad4722` | `e078607`, branch `docs/BA-GOVERNANCE-RESET-001` | 107 строк, 1–7 | manual handoff; уже указывает `docs/working-agreement/proposed-instruction-patches/`; protected list уже; нет base SHA в шапке |

Обе редакции требуют manual handoff и запрещают autonomous timer/orchestrator.
Различия — структура, provenance/base, широта protected list и путь
proposed-patch workflow. Выбор canonical влияет на:
- какой файл читает новый агент/ChatGPT;
- где хранить owner-approved patches для `CLAUDE.md`/`.claude/**`;
- какой перечень protected-файлов считается действующим.

До решения: агент использует mandate с проверяемой ветки и указывает путь/SHA
в отчёте; cross-reference между редакциями не создавать самовольно.

## 4.2. Protected instructions: минимальный owner-approval set

Чтобы новая сессия гарантированно получала mandate/guide/ACTIVE_WORK:

1. `CLAUDE.md` — добавить mandate + guide + ACTIVE_WORK в первый экран,
   manual handoff, branch/PR вместо «push only main».
2. `.claude/README.md` — убрать present-tense autonomy/push-main, добавить
   guide/ACTIVE_WORK, пометить autonomy DISABLED.
3. `.claude/skills/ba-development` — одна выданная задача, branch/PR, stop
   после отчёта; не auto-next/READY/main push.
4. При необходимости — `ba-plan`/`ba-testing` stale text и
   `create_report.py`; `autonomy-*` agents пометить INACTIVE/архивировать.
5. `.claude/settings.json`/hooks — только fail-closed/защита, без ослабления.

Полный список — guide §11. Никакие protected-файлы в этом пакете не
изменены; требуется отдельное письменное разрешение владельца.

## 5. Известные operational residuals

- CI может транзиентно падать на Docker build (`make build`/image); повторный
  run может быть зелёным. Не менять код без реального failure log.
- Локальный full E2E может быть red из-за stale published Live Room runtime
  (`R-059`); не маскировать skip.
- `.autonomy/evidence/` — локальная/историческая, не GitHub-доступная.
- GitHub PR descriptions могут отставать от head; источник — commit/CI.

## 6. Как обновлять

После задачи:

1. Обновить таблицу PR (head SHA, CI run, state) по GitHub API.
2. Добавить/обновить запись в `TASK_HISTORY.md`.
3. Обновить `PROJECT_STATUS.md`, `BACKLOG.md`, `RISK_REGISTER.md`,
   `AUDIT_REGISTER.md`, `OWNER_DECISIONS.md` — если задача их меняет.
4. Указать дату сверки и точный commit, на котором сделаны выводы.
5. Не удалять исторические строки; заменённое помечать `SUPERSEDED`.

## 7. Команды сверки

```bash
git fetch origin
git ls-remote origin refs/heads/main
git status --short --branch
git rev-parse HEAD
curl -s 'https://api.github.com/repos/ElkinVA/breaktime-arcade/pulls?state=open'
curl -s 'https://api.github.com/repos/ElkinVA/breaktime-arcade/actions/runs?head_sha=<SHA>'
```
