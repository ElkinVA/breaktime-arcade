# ACTIVE_WORK — Breaktime Arcade

**Назначение:** волатильная точка восстановления: открытые PR, ветки, HEAD,
CI и owner gates. Обновляется после каждой задачи. Не заменяет
[PROJECT_MEMORY_GUIDE](PROJECT_MEMORY_GUIDE.md), mandate или GitHub.

**Последняя сверка:** 2026-12-01 (UTC+3), GitHub API.
**Проверенный PR #2 HEAD:** `cdf353dbb6610166ee8e10383663107103ab6d77`
(12 commits / 17 files vs base; this ACTIVE_WORK revision is the next
documentation commit — exact final head в финальном отчёте).
**Canonical published base:** `origin/main` @
`b59cc120dc6abb8978a478535362571d502773f6`.
**Правило:** перед работой перечитать этот файл и сверить с GitHub API;
если данные расходятся — действует GitHub/commit, а этот файл помечается
устаревшим и обновляется.

---

## 1. Открытые PR (по состоянию последней сверки)

| PR | Назначение | Base | Head branch / SHA | State | Последнее evidence |
|---|---|---|---|---|---|
| #1 | Platform Integration Baseline follow-up | `main` @ `b59cc12` | `review/platform-integration-baseline-20261128` @ `fb2b45fd` | OPEN / DRAFT | 24 commits, 34 changed files vs base. Latest run `46128171207` (#175) on `fb2b45fd`: **success**. PR body может описывать более старый head; источник — commit/CI |
| #2 | Manual handoff governance + project memory | `main` @ `b59cc12` | `docs/BA-GOVERNANCE-CLEAN-PORT-001` @ `cdf353db` | OPEN / DRAFT | 12 commits, 17 changed files vs base. Run `46629324827` (#194) on `cdf353db`: quality **failure** — `ruff format --check` on pre-existing `autonomy/orchestrator.py:593` (blob `f16590c2592eb9f7c74cd9265abd29473112f907`, unchanged in PR); frontend/e2e/image/django-next **success**. PR description устарел (1 commit/8 files); нужна owner-редакция |
| #3 | Publish gate hardening (`ARCADE-PUBLISH-GATE-HARDENING-001`) | `feature/ARCADE-HOME-DISCOVERY-001` @ `662e5134` | `fix/ARCADE-PUBLISH-GATE-HARDENING-001` @ `db6d3a51` | OPEN / DRAFT | 4 commits, 32 changed files vs base. Latest run `46447655058` (#178) on `db6d3a51`: **success**. PR не от `main`; merge/rebase — owner gate |
| #4 | Encrypted backup / off-site readiness | `main` @ `b59cc12` | `infra/ARCADE-BACKUP-OFFSITE-001-main` @ `1d304acc9ca1d0e697705848425fa4b4c5aad307` | OPEN / DRAFT | 11 commits, 34 changed files vs base. Latest run `46609963697` (#189) on `1d304ac`: quality/frontend/e2e/image/django-next **5/5 success**. Prior `46604334113` on `1993b1d` also 5/5; `46601149621` on `7f3b512` also 5/5 |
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

## 4.1. Canonical mandate — resolved 2026-12-01

Owner decision `OD-GOV-001` (2026-12-01): canonical process is
`docs/governance/PROJECT_EXECUTION_MANDATE.md`. The alternate
`docs/working-agreement/PROJECT_EXECUTION_MANDATE.md` is historical/superseded,
preserved in local history and not active in parallel.

| Редакция | SHA-256 | Commit/ветка | Статус |
|---|---|---|---|
| `docs/governance/PROJECT_EXECUTION_MANDATE.md` | `98bd5d320c9539c1601e23cf9586f2955e1bd880b0f1402d8ab653a6f2d50f5d` | `b212b94` + owner-gates edits, PR #2 branch | **CANONICAL / ACTIVE** |
| `docs/working-agreement/PROJECT_EXECUTION_MANDATE.md` | `71ba1879eeaae459faa62e60995459c64b6ff5a28d2c9d624313c58271ad4722` | `e078607`, local `docs/BA-GOVERNANCE-RESET-001` | **HISTORICAL / SUPERSEDED**; not deleted |

Both require manual handoff and prohibit autonomous timer/orchestrator. The
canonical edition is the one new sessions and ChatGPT must cite. Owner-approved
patches for protected instructions belong under the canonical governance
process; no parallel workflow is active.

## 4.2. Protected instructions: authorized minimal set

Owner authorization `ARCADE-OWNER-GATES-EXECUTION-001` allowed only:

1. `CLAUDE.md` — links to mandate/guide/ACTIVE_WORK, one-task manual flow,
   branch/PR, no main push/merge, stop after report, no AI HQ/timer.
2. `.claude/README.md` — same mandatory entry points; autonomy section marked
   DISABLED; context recovery points to guide/ACTIVE_WORK.
3. `.claude/skills/ba-development/SKILL.md` — one issued task, branch/PR,
   stop after report, no auto-next/READY/main push.

No other protected files were changed. All three authorized files are
committed in PR #2 HEAD `cdf353db`; the worktree has no extra uncommitted
`CLAUDE.md` diff. The local bash-guard still blocks agent git operations on
protected paths, so any further protected change requires explicit owner
action. Remaining conflicts (not authorized in this package) are
listed in `PROJECT_MEMORY_GUIDE.md` §11: `ba-plan`, `ba-testing`,
`create_report.py`, `autonomy-*` agents, `devcontrol` prompt/README/settings/
install, hooks/settings fallback. They require separate owner approval and are
not active authorization.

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
