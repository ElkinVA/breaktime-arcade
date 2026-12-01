# BA Development Environment — manual handoff

This directory contains the project-local Claude Code setup for Breaktime
Arcade. It does not change production, the DeepSeek endpoint, or secrets.

## Mandatory entry points

Every new session must read, in this order:

1. `docs/governance/PROJECT_EXECUTION_MANDATE.md` — canonical owner process.
2. `docs/handoff/PROJECT_MEMORY_GUIDE.md` — project memory and recovery protocol.
3. `docs/handoff/ACTIVE_WORK.md` — current PR/HEAD/CI and owner gates.

`NOW.md`, `PROJECT_STATUS.md` and `BACKLOG.md` are historical snapshots and
do not authorize work.

## Boundaries

- Work only inside `/home/elkinva/projects/ba` unless a task explicitly
  permits another path. `ai-dev` is a read-only sibling from here.
- Never modify `CLAUDE.md`, `technical_specification/**`, `.env*`, `certs/**`,
  `creds/**`, or user/global Claude configs without explicit approval.
- Work on a separate branch/PR from the agreed base. Do not push or merge to
  `main` without a separate written owner decision; never force or rewrite.
- One explicitly issued task at a time; after the report, stop and wait for
  ChatGPT/owner review. Do not select READY tasks or start a next package.
- Do not run/start/enable AI HQ autonomy, timer, service, orchestrator or
  background loops without a separate written owner decision.
- Main agent coordinates; subagents must not edit the same files concurrently.
- If a requirement is ambiguous or a protected file must change, stop and ask.

## Verified DeepSeek models and actual routing

Discovery used the configured provider only; no endpoint or keys were changed.
`GET /models` returned two models and the Anthropic-compatible endpoint
accepted both current flash and v4-pro.

| Model ID | Display name | Context | Max output | Notes |
|---|---|---:|---:|---|
| `deepseek-flash` | DeepSeek-V4.1-Flash | 1,048,576 | 393,216 | tools work |
| `deepseek-v4-pro` | DeepSeek-V4-Pro | 1,048,576 | 393,216 | tool updates are `leading-only`; use text-only |

Current environment (verified in `~/.bashrc`, 2026-11-20):

```text
ANTHROPIC_MODEL=deepseek-flash[1m]
ANTHROPIC_DEFAULT_OPUS_MODEL=deepseek-v4-pro
ANTHROPIC_DEFAULT_SONNET_MODEL=deepseek-flash[1m]
ANTHROPIC_DEFAULT_HAIKU_MODEL=deepseek-flash
CLAUDE_CODE_SUBAGENT_MODEL=deepseek-flash
```

- Main session remains Flash by default.
- `/model opus` selects `deepseek-v4-pro`; `/model sonnet`/`haiku` remain Flash.
- Per-agent frontmatter: `architect`, `code-reviewer`, `security-auditor` —
  v4-pro; `developer`, `qa-engineer` — Flash.

### Pro tool use: subagent vs CLI

Real subagent calls show `message.model=deepseek-v4-pro`, but tool use through
the Agent tool is unreliable (`leading-only`): a real architect emitted 11
assistant messages with 0 tool calls and 0 text. The CLI path is different:
`claude -p --model deepseek-v4-pro --agent autonomy-architect --permission-mode
plan --allowedTools Read,Grep,Glob` made real Read calls and returned file
evidence (`modelUsage.deepseek-v4-pro`).

Rules:

1. For Agent-tool Pro reviews/plans, Flash gathers facts and sends a compact
   brief with **"do not use tools; answer text-only"**.
2. For `autonomy/` control-plane calls, use the explicit CLI agents and verify
   `modelUsage`; never infer the model from `meta.model` or
   `pickedEffortModel`.
3. Pro returns a plan or `VERDICT: accept|reject|incomplete` with findings.
4. Flash implements/fixes and records the actual model used.

Do not present a Flash plan or self-review as a Pro plan/review.

## Model policy

Use Flash for file reading/search/inventory, routine edits, tests, docs,
reports and verification. Use Pro (text-only) for architecture, cross-module
design, risky changes, independent code review, security review and task
decomposition. Do not use Pro for routine operations. Do not change the
global endpoint, token or model configuration without owner approval.

## Skills

- `ba-plan` — Pro-led written plan before implementation.
- `ba-development` — Pro plan → Flash implementation → Pro review → tests →
  registers update.
- `ba-debugging` — reproduce, isolate, fix, regress; max 2 fix iterations.
- `ba-testing` — test matrix and truthful result capture.
- `ba-code-review` — Flash prepares evidence; Pro `code-reviewer` verdict.
- `ba-project-audit` — read-only project/requirements audit.
- `ba-release` — readiness checks without push/deploy.
- `ba-create-report` — creates one `reports/BA_AUDIT_*.zip` on explicit
  owner command «Создай отчёт».

## Subagents

- `architect` — read-only, v4-pro, text-only plan/architecture.
- `code-reviewer` — v4-pro, text-only independent diff review.
- `security-auditor` — v4-pro, text-only security review.
- `qa-engineer` — Flash, read-only tests/regression.
- `developer` — Flash, implementation only in assigned files.

## Hooks and permissions

- `guard_protected_paths.py` — PreToolUse for Edit/Write/MultiEdit/
  NotebookEdit; blocks protected project/user paths and writes outside the
  project (except `/tmp`); fail-closed.
- `bash_guard.py` — PreToolUse for Bash; blocks `docker compose down -v`,
  volume removal, `git reset --hard`, `git clean`, history rewrite,
  `push --force`, `rm -rf` outside `/tmp`, `DROP DATABASE/TABLE` outside a
  test DB, and write-like commands touching `.env`, `certs`, `creds`, `.git`,
  `technical_specification`, `CLAUDE.md`, user config, or the sibling
  repository. It is defense-in-depth, not a sandbox.
- No duplicate syntax/lint/test hook; `make precommit-install` installs the
  existing pre-commit checks; CI covers the same commands.
- `ai-dev` has its own `.claude` guard; it blocks writes to `ba`, secrets and
  user config, and allows output only under `~/ai-handoff` and `/tmp`.

## Long-run autonomy — DISABLED

> **Owner mandate 2026-11-30 / OD-GOV-001:** autonomous execution, timer,
> service, orchestrator and background loops are disabled. The commands below
> are retained only as historical technical reference and must not be run
> until a separate written owner decision.

### Durable control plane (`autonomy/`)

Historically, the queue was the source of truth for autonomous work;
NOW/BACKLOG remain human-readable context. State lives in
`.autonomy/state.json` (local, ignored) with statuses, attempts, dependencies,
fingerprints and recovery. Historical commands:

```bash
python3 -m autonomy.orchestrator status
python3 -m autonomy.orchestrator propose
python3 -m autonomy.orchestrator enqueue --id AUTONOMY-X --title "..." \
  --priority Major --acceptance "criterion"
python3 -m autonomy.orchestrator run --max-tasks 1
python3 -m autonomy.orchestrator recover
```

The run is Pro Architect → Flash Developer → Flash QA → Pro Reviewer; the
runner checks actual `modelUsage` and records evidence under
`.autonomy/evidence/`. A rejected review retries at most twice, then BLOCKED.
Create `.autonomy/STOP` to stop at the task boundary.

- Do not treat READY packages, `BACKLOG`, `.autonomy` state or old
  `OD-AUTONOMY-004` as authorization; only an explicitly issued owner/ChatGPT
  task is allowed.
- Do not batch packages or continue after a report. Stop after the issued
  task and wait for independent review.
- Keep `ACTIVE_WORK.md`, `TASK_HISTORY.md` and affected registers current;
  an intermediate status is not product acceptance.
- Do not use background sessions, Dev Control, `/loop` or auto-approve for
  unattended continuation. An interactive turn ends after its report.

## Context recovery

- First read the canonical mandate, `PROJECT_MEMORY_GUIDE.md` and
  `ACTIVE_WORK.md`; then treat `NOW.md`, `PROJECT_STATUS.md` and
  `BACKLOG.md` as historical snapshots, not authorization.
- After each task update `ACTIVE_WORK`, `TASK_HISTORY`, `PROJECT_STATUS.md`
  and affected registers; record which model planned, implemented and reviewed.
- `CLAUDE.md` is auto-loaded; keep its factual state and pointers current.

## Test environment

Verified 2026-11-21 inside the dev-lite web container:

```text
make test        -> 403 passed, 3 skipped
make lint        -> ruff check passed; 371 files formatted
make types       -> Success: no issues found in 338 source files
./verify_stack.sh -> СТЕК ЗДОРОВ
```

E2E is run from the host `.venv` because the dev container lacks
`libatomic.so.1`; host E2E: 13 passed. The host `.venv` is not the primary
project QA environment; the dev container is.

## Report command

Only on explicit owner request:

```bash
cd /home/elkinva/projects/ba
python3 .claude/skills/ba-create-report/create_report.py --task-id CURRENT
```

The generator creates one archive at `reports/BA_AUDIT_YYYYMMDD_HHMMSS.zip`,
excludes secrets and heavy artifacts, scans for secrets, verifies the ZIP and
MANIFEST, and refuses to overwrite. It does not send the archive anywhere.
