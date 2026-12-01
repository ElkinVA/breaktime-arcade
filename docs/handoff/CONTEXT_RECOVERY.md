# CONTEXT_RECOVERY — Breaktime Arcade

**Дата:** 2026-12-01. Операционная инструкция восстановления контекста.
Она не заменяет задание владельца/ChatGPT и не даёт разрешения начинать
работу.

## 0. Источники

1. [PROJECT_MEMORY_GUIDE](PROJECT_MEMORY_GUIDE.md) — карта знаний и протокол.
2. [ACTIVE_WORK](ACTIVE_WORK.md) — PR/HEAD/CI/owner gates на дату сверки.
3. [owner mandate](../governance/PROJECT_EXECUTION_MANDATE.md).
4. Только затем — `NOW.md`, `PROJECT_STATUS.md`, `BACKLOG.md`,
   `TASK_HISTORY.md`, реестры; это исторические снимки, а не разрешение.

## 1. Новая сессия агента

1. Прочитать mandate, guide, ACTIVE_WORK.
2. Выполнить:

   ```bash
   git fetch origin
   git status --short --branch
   git rev-parse HEAD
   git log -5 --oneline
   git ls-remote origin refs/heads/main
   git merge-base --is-ancestor HEAD origin/main && echo "based-on-main" || echo "diverged"
   ```

3. Сверить GitHub: открытые PR, их base/head, Actions runs для HEAD.
4. Проверить runtime-факты только read-only командами:
   `systemctl --user is-active ba-autonomy-orchestrator.timer` (ожидается
   `inactive`/`unknown`; включать нельзя) и `ls .autonomy` (в чистом
   worktree каталог отсутствует; evidence недоступна).
5. Зафиксировать task ID, base, scope, acceptance criteria, запреты.
6. Только после этого читать технические документы/код/тесты.
7. Не выбирать READY-задачу, не продолжать «следующий пакет», не включать
   timer/service/orchestrator/loop.
8. При любом расхождении источников остановиться и задать один конкретный
   вопрос; не «исправлять» состояние догадкой.

## 2. После `/compact` или потери истории диалога

1. Не доверять памяти прошлого диалога; перечитать guide/ACTIVE_WORK.
2. Найти последний отчёт агента и PR; сверить head SHA с GitHub.
3. Проверить, не осталось ли незакоммиченных изменений:
   `git status --short`; сохранить их, не делать reset/clean/stash.
4. Продолжать только в рамках уже выданного задания; если задание
   потеряно — остановиться и запросить его.

## 3. Аварийное завершение Claude Code / WSL

1. Открыть worktree, проверить `git status` и незакоммиченные файлы.
2. Найти task/PR по ID/SHA в `ACTIVE_WORK`/GitHub.
3. Не удалять worktree и не переписывать историю.
4. Проверить, что фоновые процессы/контейнеры не оставили lock/тестовую БД;
   устранять только безопасно, без `down -v`/удаления volumes.
5. Перезапустить проверки с baseline; не считать старые результаты
   актуальными.

## 4. Смена компьютера / новый clone

1. `git clone git@github.com:ElkinVA/breaktime-arcade.git`.
2. Прочитать guide/ACTIVE_WORK с нужного branch/SHA (не только `main`).
3. Проверить open PRs и CI; локальные `.autonomy`, worktrees, `.env`,
   `certs/`, `creds/` не переносятся автоматически.
4. Секреты получить только по owner-процессу; не выводить в чат/логи.
5. Собрать окружение по `docs/runbook/install.md`/`make env`, если задача
   требует; иначе ограничиться docs/read-only проверками.

## 5. Переключение ветки / откат commit

1. Зафиксировать текущий HEAD и worktree status.
2. Не смешивать изменения разных задач; не делать reset/clean/stash без
   owner action.
3. Если HEAD изменился/откатан, найти отчёт/CI для старого SHA; не
   переписывать историю.
4. Обновить `ACTIVE_WORK`/`TASK_HISTORY` с указанием supersession.

## 6. ChatGPT без локального доступа

1. Читать GitHub с точного SHA: guide, ACTIVE_WORK, mandate, PR, CI.
2. Не предполагать наличие `.env`, `.autonomy`, worktrees или
   незакоммиченных файлов.
3. Сверять отчёт агента (base/head/CI) с GitHub; при расхождении — один
   вопрос, не начинать следующую задачу.
4. PR description не считать источником истины; источник — commit/CI.

## 7. Запреты

Не изменять защищённые `CLAUDE.md`, `.claude/**`, `devcontrol/**`,
`autonomy/**`, hooks, permissions, sandbox, `.env*`, `certs/`, `creds/` или
production-конфигурацию без отдельного owner action. Не ослаблять
security-инварианты и не выдавать отчёт агента за независимую приёмку.
