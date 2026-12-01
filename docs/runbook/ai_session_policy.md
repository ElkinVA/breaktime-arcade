# AI session policy — manual handoff

**Дата:** 2026-11-30. Операционная практика для интерактивных сессий; не
изменение модели, маршрутизации или permission policy.

## Обязательный режим

1. Одна сессия — одна явно выданная задача. Перед работой прочитать
   [owner mandate](../governance/PROJECT_EXECUTION_MANDATE.md),
   [PROJECT_MEMORY_GUIDE](../handoff/PROJECT_MEMORY_GUIDE.md) и
   [ACTIVE_WORK](../handoff/ACTIVE_WORK.md), затем зафиксировать task ID,
   base, границы и acceptance criteria.
2. Не выбирать READY-задачи из `BACKLOG.md`, не продолжать «следующий
   пакет» и не запускать работу по старым автономным инструкциям.
3. После завершения задачи вернуть отчёт: base/HEAD, commit SHA, файлы,
   команды, exit codes, PASS/FAIL/BLOCKED/NOT TESTED, риски и следующий шаг.
4. Не перечитывать полностью `NOW.md`, `PROJECT_STATUS.md`, `BACKLOG.md`,
   `OWNER_DECISIONS.md` на каждом шаге; открывать только нужный раздел/ID.
5. Не держать несколько параллельных интерактивных сессий по одному
   проекту: это дублирует чтение и повышает риск конфликтов.

## Фоновые и автономные сессии

- Не запускать `/loop`, `claude --bg`, Dev Control или orchestrator для
  самостоятельного выбора и выполнения задач.
- Не использовать `.autonomy` queue/state как источник заданий.
- Timer/service/orchestrator не включать без отдельного решения владельца.
- При будущем перевключении сохраняются независимый review, sandbox,
  run lock, STOP/owner gate, budget limits и проверка candidate SHA.

## Ограничения

- Не сокращать обязательные проверки, независимый review или security-
  анализ ради экономии.
- Не менять модели/маршрутизацию и число агентов без решения владельца.
- Не выдавать `IMPLEMENTED` за `ACCEPTED`; QA агента не заменяет
  независимую проверку ChatGPT и приёмку владельца.
