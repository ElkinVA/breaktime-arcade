# Breaktime Arcade

Портал коротких браузерных мини-игр с независимыми таблицами рекордов,
оценками, мультиязычным интерфейсом и CRM.

Нормативная база: `technical_specification/` — BA-PLAT-4.2, BA-GAME-2.2.
Оригиналы `BA-SDK-1.1`/`BA-ENV-1.1` отсутствуют; внутренние контракты
v1.1.0 — в `docs/contracts/` (не внешнее/юридическое утверждение).
Provenance и SHA-256: `../ai-dev/docs/project-reference/README.md` (read-only).

Точка восстановления: `docs/handoff/PROJECT_MEMORY_GUIDE.md` и
`docs/handoff/ACTIVE_WORK.md`; действующий режим —
`docs/governance/PROJECT_EXECUTION_MANDATE.md`. `NOW.md`/`PROJECT_STATUS.md`
историчны; навигация — `docs/handoff/`.

## Быстрый старт

```bash
make env       # только если .env ещё нет
make certs
make assets
make up
make check     # pytest + ruff/format + mypy
./verify_stack.sh
```

Dev: https://portal.test:8443. Остановка — `make down` (volumes не удаляются).
Подробно — `docs/runbook/install.md`; E2E — `tests/e2e` из host `.venv`
(см. `.claude/skills/ba-testing/SKILL.md`).

- Архитектура: `docs/handoff/PROJECT_MEMORY_GUIDE.md` (исторический
  фундамент — `docs/architecture.md`)
- Эксплуатация: `docs/runbook/`
- Автономный запуск: **отключён** owner mandate; статус —
  `docs/runbook/autonomy.md`
- Снимок кода для анализа: `bash scripts/collect_project.sh`
- Roadmap/этапы: `docs/status/PRODUCT_MASTER_ROADMAP.md` (исторический
  контекст; текущие приоритеты — в guide/mandate)
