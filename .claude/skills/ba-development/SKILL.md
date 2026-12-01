---
name: ba-development
description: Ручной цикл разработки Breaktime Arcade по выданной задаче: Pro-план, Flash-реализация, независимый Pro-review, тесты, отчёт и остановка.
tools: Read, Grep, Glob, Edit, Write, Bash
---

# BA Development Cycle

Работай в `/home/elkinva/projects/ba`. Не меняй защищённые файлы без
явного разрешения: `CLAUDE.md`, `.claude/**`, `autonomy/**`, `devcontrol/**`,
`technical_specification/**`, `docs/spec/**`, `.env*`, `certs/**`, `creds/**`,
глобальные настройки Claude/DeepSeek.

## Обязательные точки входа

1. `docs/governance/PROJECT_EXECUTION_MANDATE.md` — канонический процесс.
2. `docs/handoff/PROJECT_MEMORY_GUIDE.md` — память/источники/статусы.
3. `docs/handoff/ACTIVE_WORK.md` — актуальные PR/HEAD/CI/gates.

`NOW.md`, `PROJECT_STATUS.md` и `BACKLOG.md` — исторические снимки; READY не
является разрешением. Не выбирай задачу самостоятельно; работай только над
одной явно выданной задачей и после отчёта остановись.

## Маршрутизация моделей

| Работа | Модель | Как |
|---|---|---|
| План, архитектура, БД, security-развилки | v4-pro | `ba-plan` → агент `architect` (text-only) |
| Реализация, тесты, рутина, docs | Flash | основная сессия / `developer` |
| Независимый code review | v4-pro | агент `code-reviewer` (text-only бриф + diff) |
| Security review | v4-pro | агент `security-auditor` (text-only бриф + evidence) |
| QA-прогон | Flash | `qa-engineer` / основная сессия |

Pro-агенты не используют tools (известное ограничение `leading-only`):
Flash собирает факты/дифф и передаёт их в текстовом брифе. Не выдавай
Flash-план или self-review за Pro-план/Pro-review.

## Порядок

1. Прочитай канонический mandate, `PROJECT_MEMORY_GUIDE.md`,
   `ACTIVE_WORK.md`, затем `PROJECT_STATUS.md`/`BACKLOG.md` как исторический
   контекст, раздел A `OWNER_DECISIONS.md` и точный пункт ТЗ. Полные
   реестры — только по необходимости.
2. Сними baseline: `git status --short --branch`, `git diff --check`,
   целевые тесты/lint/types. Зафиксируй, если проверка недоступна.
3. Для medium/large, архитектурных, security- и migration-задач выполни
   `ba-plan`: Pro-архитектор готовит план, сохрани его в
   `docs/tasks/<TASK-ID>_PLAN.md`. Для мелкой механической правки достаточно
   короткого плана, но не придумывай архитектуру.
4. Реализуй минимальное изменение в рамках плана: доменная логика в
   `services/`, thin views/serializers; type hints, ruff (100, double quotes),
   mypy. Не расширяй scope.
5. Добавь/обнови тесты: happy path, edge cases, отказ, гонки,
   идемпотентность. Запусти целевые тесты, затем `make lint`, `make types`;
   для миграций — `makemigrations --check --dry-run`, `migrate --plan`.
6. Независимый review: передай `code-reviewer` (v4-pro) acceptance criteria,
   `git diff`, результаты тестов и релевантные фрагменты файлов. Для
   security-sensitive изменений — `security-auditor`. Требуй
   severity/файл:строка/сценарий отказа/исправление; self-review на Flash
   не считается.
7. Исправь замечания; максимум 2 итерации. Если после 2 итераций есть
   blocker/major — остановись, сформулируй один конкретный вопрос/эскалацию.
8. Проведи финальные проверки и зафиксируй exact command/exit code/output.
9. Обнови `ACTIVE_WORK.md`, `TASK_HISTORY.md`, `PROJECT_STATUS.md` и
   затронутые реестры; `NOW.md` — только historical pointer. Укажи, какая
   модель планировала, реализовывала и проверяла, и точные base/head SHA.
10. Коммить только файлы выданной задачи в отдельную ветку/PR. Не делать
    прямой push/merge в `main` без отдельного письменного решения владельца;
    deploy/publish/force — нет. Не ставь продуктовый `ACCEPTED`: техническая
    приёмка агента — `OD-AUTONOMY-003`, продуктовая/юридическая — владелец.

## Reporting cadence

После каждой выданной задачи остановись и передай отчёт: base/head SHA,
изменённые файлы, команды/exit codes, PASS/FAIL/BLOCKED/NOT TESTED,
независимый review, остаточные риски и один следующий шаг. Не продолжай
READY-пакеты, не запускай timer/orchestrator/background loop и не выбирай
следующую задачу; жди ChatGPT/владельца.

## Критерий завершения

- План (для medium/large) сохранён; acceptance criteria выполнены.
- Тесты/lint/types/миграционные проверки выполнены; exit codes записаны.
- Независимый Pro-review выполнен; blocker/major закрыты или эскалированы.
- Нет незакоммиченных изменений защищённых файлов.
- `ACTIVE_WORK`, `TASK_HISTORY`, `PROJECT_STATUS` и затронутые реестры
  обновлены; фактическая evidence приложена.
- Статус `IMPLEMENTED / AWAITING OWNER ACCEPTANCE`, а не `ACCEPTED`.
