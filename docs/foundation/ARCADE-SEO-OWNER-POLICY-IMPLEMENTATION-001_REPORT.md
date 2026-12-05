# ARCADE-SEO-OWNER-POLICY-IMPLEMENTATION-001 — report

**Date:** 2026-12-05
**Status:** IMPLEMENTED — OWNER-APPROVED SEO INDEX POLICY; INDEPENDENT CODE
AND SECURITY REVIEWS ACCEPT; CI GREEN; OWNER ACCEPTANCE PENDING; **NOT
PRODUCTION READY**.

## 1. Scope and provenance

- Start SHA: `bfc026f5be1922b90eb57292352f0bb55f07aac7`.
- Implementation SHA: `5207dbbcdc040b86ad1db83f5ab955e077abe228`.
- Docs/final SHA: recorded in the final handoff.
- Branch: `integration/ARCADE-PRODUCTION-RUNTIME-GATE-001`, PR #11
  Draft/open/unmerged on base `infra/ARCADE-PRODUCTION-RUNTIME-001`.
- OD-SEO-001 and OD-LANG-001 were not reopened. No content, translations,
  publication statuses, ranking, legal gates or private routes were opened.
- `main`, PR #6/#9/#10, production and staging were not changed. No merge,
  force-push, rebase, retarget or deployment was performed.
- No migration was added: `ui_ready_at` and the active-language registry
  already exist.

## 2. Index / noindex matrix

| URL family | Indexing | Canonical / hreflang |
|---|---|---|
| Ready-locale home `/en/` | indexable | self; ready locales only + x-default |
| Clean ready-locale catalog `/en/games/` | indexable | self; ready locales only |
| `?q=`, genre/language/tag/mobile/duration filters, `sort`, unknown/tracking params | `noindex,follow` | self; no hreflang alternates |
| `/games/?page=1..5` | indexable | page-specific clean canonical; ready alternates |
| `/games/?page=6+`, invalid/repeated page | `noindex,follow` | self; no alternates |
| Genre with published games, clean URL, shallow page | indexable | self; ready locales |
| Empty genre or filtered/genre query | `noindex,follow` | self; no alternates |
| Published game detail in ready locale | indexable | self; ready locales |
| Any page in a non-ready locale | `noindex,follow` | canonical to ready fallback; no non-ready hreflang |
| Published ContentPage with a real, non-empty ready-locale translation | indexable | ready translation URLs + x-default |
| ContentPage fallback/non-ready translation | `noindex,follow` | canonical to ready fallback |
| `/games/<slug>/play/` | `noindex,follow` via `X-Robots-Tag` | none |
| `/<lang>/account/`, `/account/`, `/<lang>/auth/`, `/auth/` | `noindex,nofollow` via `X-Robots-Tag` | none |
| `/crm/` and candidate/draft private routes | unchanged access controls; staff noindex/disallow | unchanged |

## 3. Ready locales

`apps/i18n/services/language_registry.py` now exposes the existing
locale-readiness rule to SEO consumers: active `en` (mandatory primary/
fallback) plus active languages with the pre-existing `Language.ui_ready_at`
marker. It does not set, infer or promote readiness. The seeded languages
without `ui_ready_at` are therefore not advertised by sitemap, canonical or
hreflang; EN remains the ready fallback. No translation or readiness status
was changed.

## 4. Sitemap and robots

- Sitemap index and per-language sitemaps are limited to ready locales.
- Per-language sitemap contains home, catalog, published games, genres with at
  least one published primary/additional game, and published ContentPages with
  a real non-empty title/body translation in that locale.
- Draft, hidden, archived, review/candidate and unpublished rows are excluded.
- Legal entries remain limited by the separate legal-document ready gate.
- `robots.txt` keeps `Disallow: /crm/`; account/auth/play are no longer
  disallowed so a crawler can read their explicit noindex headers. Private
  account views remain authentication-protected.

## 5. Changed files

- `apps/i18n/services/language_registry.py`
- `apps/catalog/services/pagination.py`
- `apps/catalog/services/seo.py`
- `apps/catalog/views.py`
- `apps/content/views.py`
- `apps/core/sitemap.py`
- `apps/core/middleware.py`
- `tests/integration/test_catalog_genre_pagination.py`
- `tests/integration/test_catalog_seo_meta.py`
- `tests/integration/test_catalog_structured_data.py`
- `tests/integration/test_genre_seo.py`
- `tests/integration/test_seo_sitemap.py`
- `tests/integration/test_seo_index_policy.py` (new)
- `tests/e2e/test_seo_index_e2e.py` (new)

## 6. Tests and evidence

- Focused SEO/index/sitemap regression: **58 passed**.
- Broader catalog/genre/content/portal/home regression: **191 passed**.
- Account/core/legal regression: **64 passed**.
- Full fresh-database CI suite: **1777 collected / 1755 passed / 22
  skipped / 0 failed/errors** in CI `quality` job `47506017229` on a fresh
  database.
- New policy browser E2E: **PASS** in CI `e2e` job `47506017229`.
- Ruff: **All checks passed**; format: **588 files already formatted**.
- mypy: **Success: no issues found in 425 source files**.
- `makemigrations --check --dry-run`: **No changes detected**.
- CI: implementation run `47506017229` on `5207dbb` — all five jobs
  (`quality`, `django-next`, `frontend`, `e2e`, `image`) succeeded.
- Code review: **ACCEPT**; security review: **ACCEPT**. Residuals: the
  leaderboard page has no explicit policy decision, ready-locale games without
  a localized game translation use the English fallback (coverage badge), and
  legal readiness and UI readiness are distinct registries.

## 7. Residual risks / limitations

- `ui_ready_at` has no production management flow yet; until owner marks a
  locale ready, only EN is advertised.
- Game/genre fallback content in a ready locale is localized by UI and clearly
  coverage-badged, not fabricated; if owner wants ContentPage-level strictness
  for games, that is a separate policy decision.
- Sitemap "useful content" uses existing publication flags plus a non-empty
  translation; no new arbitrary text-length threshold was introduced.
- No owner acceptance, staging/production deployment or Production Ready claim.
