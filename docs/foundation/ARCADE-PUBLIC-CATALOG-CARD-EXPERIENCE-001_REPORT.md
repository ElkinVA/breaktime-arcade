# ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001 — owner report

**Status: ACCEPTED (owner product acceptance 2026-11-29); technical evidence:
independent code review and security audit ACCEPT.**
**Models:** implementation `deepseek-flash[1m]`; independent code review and
security audit `deepseek-v4-pro` (text-only inputs).
**Date:** 2026-11-29. **Branch:** `feature/ARCADE-HOME-DISCOVERY-001`.
**Recovery checkpoint:** `3dbca57` (recovered from `f067f44`, equal to
`origin/feature/ARCADE-HOME-DISCOVERY-001`). **Final code HEAD:** `37df8d7`
(docs closeout follows).

## 1. Recovery after the host crash

- The WSL host shut down while the card-experience work was uncommitted. Git
  root, branch, HEAD and origin were checked first; the feature branch was
  exactly level with its upstream (`+0 -0`) at `f067f44`.
- The recovered working tree contained seven modified files (Makefile,
  catalog service, three catalog templates, two integration tests) and six
  untracked files (data migration, isolated E2E compose/nginx/script, card
  integration and browser tests). The last write was the browser test at
  03:15; no test result after that write existed.
- The useful state was preserved unchanged in checkpoint commit `3dbca57`
  before any further work. No reset, clean, rebase, force push, worktree
  removal or file deletion was performed. The pre-existing untracked file
  `": refresh Claude project guidance\""` was left untouched.
- The autonomy state had no active task (`current: null`); the two recent
  orchestrator runs were blocked because the orchestrator only runs on
  `main` (`feature/ARCADE-HOME-DISCOVERY-001`). The timer is off and was not
  enabled. No PR #1, `main` or review-branch change was made.

## 2. Owner-approved scope delivered

| Requirement | Delivered |
|---|---|
| 16:9 cover + placeholder | Every card renders an `aspect-video` cover or a neutral placeholder; missing/unreadable files never render a broken image |
| Play CTA | Card has a direct `Play` link when the game has a published `current_version`; no CTA otherwise |
| Description ≤120 characters | Card description is truncated to 120 characters (ellipsis included), clamped to two lines, with `overflow-wrap:anywhere`; detail keeps the full text |
| Duration boundaries | `≤5`, `>5–15`, `>15–30`, `>30` minutes; integer boundary cases 5/6/15/16/30/31 have no gap or overlap in labels, chips and filters |
| Genres immediately after hero | Home order is hero → genres → Popular → Top rated → New → catalog CTA |
| EN/RU | New strings seeded for both languages; card, duration, placeholder, Play and popularity labels localized |
| Responsive + real screenshots | Browser checks at 360/390/768/1280/1440; six real-browser screenshots in `docs/review/ARCADE-PUBLIC-CATALOG-CARD-EXPERIENCE-001/` |
| LR-3 E2E option B | Fresh isolated `ba-e2e` compose project (separate DB, Redis, volumes, ports 8543/8001); real ZIP import + canonical publish of both current-source games; the unchanged host-loss test runs against it |

## 3. Implementation

- `apps/catalog/services/catalog.py`
  - `duration_bucket()` maps integer minutes to the four approved buckets;
    `DURATION_BUCKETS` filter ranges stay inclusive and aligned.
  - `_card_cover()` resolves the lowest-`sort_order` cover, checks that the
    stored file exists, localizes `alt` (language → `en` → game name) and
    returns width/height defaults 640×360. Missing files return `None`, so the
    template shows the placeholder.
  - `card_items()` performs one batched `GameAsset` cover lookup for the whole
    list (no per-card query) and adds `cover` and `duration_bucket` to each
    card.
- `apps/catalog/templates/catalog/_card_grid.html`
  - 16:9 cover link with lazy image, localized alt, width/height and a
    placeholder with `role="img"` and an accessible label.
  - 120-character description with `line-clamp-2` and `overflow-wrap:anywhere`.
  - Genre, duration, mobile, localization chips; rating and popularity rows.
  - Full-width `Play` CTA only when `current_version` exists.
- `apps/catalog/templates/catalog/home.html` — genre block moved directly
  after the hero; catalog CTA got a stable test id.
- `apps/catalog/templates/catalog/game_detail.html` — popularity line no
  longer exposes the internal “credits” term.
- `apps/i18n/migrations/0021_card_experience_strings.py` — data-only EN/RU
  strings for duration labels and the cover placeholder; reversible.
- `tests/integration/test_catalog_cards.py` — cover metadata/Play, placeholder,
  no-version, clamp/detail, boundary buckets, home hierarchy.
- `tests/e2e/test_catalog_cards_e2e.py` — real-browser cover/placeholder,
  Play/runtime, clamp, duration, EN/RU labels, home hierarchy, keyboard focus,
  responsive columns/overflow, and review screenshots. The fixture cleans up
  by its per-run suffix, so a failure in the middle of seeding also removes
  every row it could have created; a leaked published fixture found during
  this package was cleaned from the isolated DB and the leak path is closed.
- Isolated E2E: `compose.e2e.yml`, `infra/nginx/e2e.conf`,
  `scripts/e2e_isolated.sh`, Makefile targets. The script only ever creates or
  removes the dedicated `ba-e2e` project; the helper loads `compose.e2e.yml`
  only for that project; probe assertions derive the portal/game port from
  `BA_E2E_BASE_URL`.

## 4. Verification

| Check | Result |
|---|---|
| Targeted catalog/home/genre/ratings integration | 103 passed before the final test additions; after the final code edits the card/i18n/popularity set reran **19/19**, including exact-120/exact-121 clamp and non-string-alt cases |
| Stale test-DB cases | 2/2 pass on a fresh `--create-db` database (previous failures were a reused test database without the new i18n data) |
| Card browser E2E (isolated `ba-e2e`) | **15/15 passed in 189 s** on the final card code |
| Probe runtime E2E (isolated) | **6/6 passed** after widening the clock-sensitive wait to 13 s; server rule and assertions unchanged |
| Full isolated browser E2E (final code) | **59 passed, 0 failed, 0 errors, 0 skipped, exit 0, 959.51 s** (JUnit; loopback bind, final alt guard and 13 s probe margin) |
| LR-3 host-loss in isolation | **passed** inside the 59-test isolated run (canonical `whos_undercover_live`, real import/publish) |
| `ruff check` / `ruff format --check` (repo scope used by `make lint`) | clean; 553 files already formatted |
| `mypy` | 413 source files, no issues |
| `makemigrations --check --dry-run` | no changes |
| Fresh-DB Python gate | **1454 passed, 21 skipped, 0 failed, 0 errors, exit 0, 990.25 s** (fresh `--create-db`, JUnit; 1 warning from the pre-existing duplicate ZIP-name test) |
| Independent code review | **ACCEPT**: the reviewer's mechanical rule is satisfied (full E2E green, gate failures/errors 0) |
| Independent security audit | **ACCEPT**: no blocker/major; XSS, settings, traversal, migration and isolation facts confirmed |

## 5. Residuals and risks

- The cover availability check calls `storage.exists()` once per rendered
  cover. On local storage it is a cheap `stat`; on remote storage it is one
  HEAD request per card (up to 24 on a catalog page). It prevents broken
  images but should be revisited if remote-storage latency becomes visible.
- The isolated E2E stack is a dev-only compose project. It requires host
  Docker and the mkcert certificates; it is not a staging or production
  deployment. Its `down -v` is scoped to `ba-e2e` by a hardcoded project guard
  and separate volumes; the dev-lite project is never touched.
- The browser suite runs against a disposable database. No staging or
  production runtime claim is made. The pre-existing dev `worker` unhealthy
  state and stale `/readyz` backup check remain outside this package.
- Screenshots use a synthetic solid-colour cover fixture so the 16:9 slot is
  visibly loaded; real published covers are visible in the home screenshots.
- `data-technical-id` exposes the immutable technical id in public card
  markup. The same id is already present in the public detail rating-vote
  action and is not a new class of disclosure.
- The i18n data migration rewrites the four duration labels and inserts the
  placeholder string for EN/RU. This is the approved label change; the
  game-import diff/conflict flow for owner content overrides is unchanged.
- One pre-existing probe timing assertion (`test_authenticated_player_submits_
  leaderboard_and_returns`) waited 11 s against a 10 s server minimum. Under
  load, with the documented WSL backward clock step (R-063), it produced
  `E_DURATION_INVALID` in one full run. The wait was widened to 13 s; the
  server rule and every assertion are unchanged. The probe module then passed
  6/6, and the final full run was repeated on the final code.

## 6. Next step

Owner product acceptance of the visual/P0 choices (cover policy, direct Play
CTA, 120-character clamp, duration labels and home hierarchy). Optional
follow-up: run the isolated browser suite on staging-like infrastructure and
measure cover `exists()` latency on remote storage. No production deploy,
push to `main`, PR #1 change or timer activation is part of this package.
