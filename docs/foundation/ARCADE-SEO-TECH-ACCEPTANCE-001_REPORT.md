# ARCADE-SEO-TECH-ACCEPTANCE-001 — live technical SEO audit

**Status: audit complete; technical PASS with owner-policy observations.**
**Date:** 2026-11-28. **Environment:** local dev-lite `https://portal.test:8443`.
**Normative basis:** BA-PLAT-4.2 §2.19 and the existing sitemap/robots/SEO contracts.
**Method:** real HTTP responses (`urllib`), rendered DOM, JSON-LD parsed as JSON,
sitemap URL crawl, redirect checks and existing integration tests. No production
metadata, robots/indexing policy, canonical policy or sitemap architecture was
changed.

## Live pages checked

| URL | Status | Canonical | hreflang + x-default | JSON-LD |
|---|---|---|---|---|
| `/en/` | 200 | self | 6 languages + x-default | none (recommended, not required) |
| `/ru/` | 200 | self | 6 languages + x-default | none |
| `/en/games/` | 200 | self | 6 + x-default | BreadcrumbList, ItemList |
| `/en/games/?genre=casual&language=en&mobile=1&sort=popular` | 200 | self with query | 6 + x-default with query | BreadcrumbList, ItemList |
| `/en/games/?genre=casual&sort=old&page=1` | 200 | self, `page=1` omitted | 6 + x-default | BreadcrumbList, ItemList |
| `/en/games/?q=zzzzzz&genre=casual` | 200 | self with query | 6 + x-default | BreadcrumbList, ItemList |
| `/en/genres/casual/` | 200 | self | 6 + x-default | BreadcrumbList, CollectionPage |
| `/ru/genres/kazuahnye/` | 200 | self | 6 + x-default | BreadcrumbList, CollectionPage |
| `/en/games/whos-undercover-live/` | 200 | self | 6 + x-default | VideoGame+Game, BreadcrumbList |
| `/ru/games/whos-undercover-live/` | 200 | self | 6 + x-default | VideoGame+Game, BreadcrumbList |
| `/en/games/whos-undercover-live/play/` | 200 | none | none | none; `robots.txt` disallows `/*/games/*/play/` |
| `/xx/games/` | 404 | none | none | custom 404; no `lang-menu` (existing regression test) |

JSON-LD: every emitted block parsed successfully; `@context` is
`https://schema.org`; breadcrumb/item/video types are present and values match
the visible page. The VideoGame payload includes name, description, URL,
language and genre; no AggregateRating is invented.

## Filters, pagination and HTMX

- Filtered catalog canonical and all six hreflang alternates preserve the
  active `genre`, `language`, `mobile`, `sort` and `page` query.
- Page 1 omits `page=1`; page 2/deep-page behavior is covered by the existing
  pagination tests (`NOINDEX_AFTER_PAGE = 5`).
- HTMX request for `/en/games/?q=zzzzzz&genre=casual` returns 200, no
  `<html>` document shell, the empty-search state, and no reset action inside
  the partial (the single reset action lives in the surrounding filter form).
- Normal and HTMX responses use the same filtered query state; browser
  back/forward is covered by `tests/e2e/test_catalog_filters_e2e.py`.
- Cross-language genre URL `/en/genres/kazuahnye/` redirects to
  `/en/genres/casual/`; a trailing slash on a game URL is normalized by the
  normal Django redirect; no redirect chains were observed.

## Robots, sitemap and indexing

`robots.txt` (200) contains:

```text
User-agent: *
Disallow: /account/
Disallow: /*/account/
Disallow: /crm/
Disallow: /*/games/*/play/
Sitemap: https://portal.test:8443/sitemap.xml
```

`sitemap.xml` is a language index for the six active languages. Every
per-language sitemap has 5 URLs (home, catalog, two published real games and
the casual genre); all return 200 and none contain `e2e`, `probe`, `/play/` or
`/account/`. Archived test Game rows are not included. This was rechecked
after the Phase 1 cleanup and again after the final full browser E2E (which
also exercises the fixed CRM fixture cleanup).

## Findings and observations

| ID | Severity | Finding | Action |
|---|---|---|---|
| SEO-01 | Observation / owner policy | Filtered and search URLs preserve query parameters, including `utm_*`, in canonical and hreflang; pages 1–5 are indexable. This matches the current contract but can create many indexable variants. | Do not change canonical/indexing policy in this audit; owner decision required on a filtered/search indexing policy. |
| SEO-02 | Observation / owner policy | The portal play shell is disallowed in `robots.txt` but has no `X-Robots-Tag`/meta `noindex`. It is a service page and not linked for search. | Keep current policy unless owner wants belt-and-braces `noindex`; no change made. |
| SEO-03 | Observation | Home has no JSON-LD. §2.19 says VideoGame/Game + BreadcrumbList are recommended, not mandatory; catalog and detail do emit structured data. | No defect; no content change without owner direction. |
| SEO-04 | Observation / configuration | Both currently published games have `leaderboard_enabled=False`, so `/leaderboard/` returns 404. This is a game configuration state, not an SEO implementation defect. | Do not enable leaderboards in this audit. |
| SEO-05 | Observation | Sitemap entries are plain `<url><loc>`; no `xhtml:link` alternates. The current sitemap contract and tests do not require them. | No change. |
| SEO-06 | Observation | A `410 Gone` template exists, but no public route currently produces it; 404 and custom unknown-language 404 work. | No change; retained as a test-coverage note. |
| SEO-07 | Observation / policy | `/auth/` login/register/reset pages are not in `robots.txt`; only `/account/`, `/crm/` and play URLs are excluded. They are service pages under a broad §2.19 reading. | Do not change robots policy in this audit; owner decision needed if auth pages should be noindexed. |
| SEO-08 | Observation / scale | The sitemap includes every Genre row and all active-language variants, even when a genre has zero published games and a game has no localized translation (English fallback). Current data has one genre and two games, so no low-quality mass exists. The final E2E exposed this through a leaked `e2ecrm` fixture genre; the fixture now cleans it (`705d262`) and the live sitemap is back to 5 URLs per language. | The underlying sitemap policy is unchanged; revisit with catalog growth (empty-genre exclusion or noindex), no sitemap architecture change without owner. |

No broken canonical/hreflang link, invalid JSON-LD block, sitemap 404,
test-content sitemap URL, or accidental duplicate URL was found in the live
sample. Automated SEO coverage remains:
`test_catalog_seo_meta.py`, `test_genre_seo.py`, `test_catalog_structured_data.py`,
`test_seo_sitemap.py`, `test_portal_shell.py`; the final two fresh-DB gates at
`705d262` included them (1424 passed, 20 skipped each, exit 0).

## Scope boundary

This was audit-only. Production metadata, robots/indexing policy, canonical
policy, sitemap architecture, mass metadata and SEO content were not changed.
`SEO-01`/`SEO-02` are owner decisions, not silently implemented policy changes.
