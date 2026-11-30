# CONTEXT_RECOVERY — manual handoff

**Дата:** 2026-11-30. Это точка восстановления для новой сессии; она не
заменяет задание владельца.

## Порядок

1. Прочитать [owner mandate](../governance/PROJECT_EXECUTION_MANDATE.md),
   затем `docs/handoff/NOW.md`, `docs/status/PROJECT_STATUS.md`,
   `docs/status/BACKLOG.md` и `docs/decisions/OWNER_DECISIONS.md`.
2. Проверить фактическое состояние: `git status --short --branch`,
   `git rev-parse HEAD`, `git log -5 --oneline`. Не считать handoff или
   старый отчёт доказательством текущего состояния.
3. Дождаться явно выданной задачи с base, scope и acceptance criteria.
   Не выбирать READY-задачу и не начинать «следующий пакет».
4. Не запускать timer/service/orchestrator; не включать фоновые сессии.
5. Сохранить untracked-артефакты и не удалять worktrees/evidence без
   отдельного решения.

`NOW.md` и `PROJECT_STATUS.md` в этой базе являются историческим снимком до
введения manual handoff. Если их данные расходятся с mandate, действует
mandate и текущее задание; статус не является разрешением на работу.

## Запреты

Не изменять защищённые `CLAUDE.md`, `.claude/**`, `devcontrol/**`,
`autonomy/**`, hooks, permissions, sandbox, `.env*`, `certs/`, `creds/` или
production-конфигурацию без отдельного owner action. Не ослаблять
security-инварианты и не выдавать отчёт агента за независимую приёмку.
