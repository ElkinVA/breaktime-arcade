# ARCADE-PUBLIC-CATALOG-VISUAL-ACCEPTANCE-REPORT

**Status: audit only — no redesign applied.**
**Date:** 2026-11-28. **Branch:** `feature/ARCADE-HOME-DISCOVERY-001`.
**Evidence:** real browser screenshots in
`docs/review/ARCADE-CATALOG-RELIABILITY-AND-DISCOVERY-STAGE-001/`.
**Normative basis:** BA-PLAT-4.2 §2.6, §2.8, §2.19 and the owner product vision.

## Existing state

The current public surface is a clean, server-rendered, responsive portal:
home blocks, genre landing pages, catalog filters, game detail, leaderboard
state and the play/runtime shell. The dev catalog contains only the two real
published games after Phase 1 cleanup; the probe and CRM E2E rows are archived
and no longer appear on home.

### Home

- EN and RU hero, three discovery blocks (Popular, Best, New), a genre block
  and a catalog CTA. The hero is readable and the mobile header wraps.
- Cards are text-first: title, short description, genre/duration/mobile and
  localization chips, rating summary, popularity count.
- The genre block appears after the three game blocks; this is a reasonable
  discovery order but is not a strong genre entry point.

### Catalog

- Search, genre, game-language, duration, sort, mobile and tag controls; a
  single Apply/Clear action area on wide screens; stacked controls on mobile.
- Desktop uses a three-column card grid; mobile uses one column with no
  horizontal overflow at 390 px.
- Empty search and filter-empty states have explanatory copy and one reset
  action beside the result state; the duplicate filter-form reset was removed
  in this package so the action survives HTMX replacement.

### Genre / detail / play

- Genre pages show breadcrumb, localized name, description, count, sort,
  cards and pagination; empty genre copy is localized.
- Detail pages show cover, screenshots, description, instructions, metadata,
  credits, rating state, localization badge and Play/Leaderboard actions when
  enabled.
- Play/runtime boots the current live-room source; the test-only probe is now
  seeded and archived only by its E2E module.

## Normative requirements and confirmed gaps

| Priority | Requirement | Observed | Evidence |
|---|---|---|---|
| **P0** | §2.8 card: 16:9 cover | Cards have no cover image or cover placeholder. | `03-genre-en.png`, `05-catalog-filters.png`, `10-mobile-catalog.png` |
| **P0** | §2.8 card: Play button | Cards have no direct Play CTA; only detail has Play. | `01-home-en.png`, `03-genre-en.png`, `10-mobile-catalog.png` |
| **P1** | §2.8 card: description ≤120 chars | Current cards show the imported short description; no visible truncation/line clamp guard for longer imports. | screenshot cards and `_card_grid.html` |
| **P1** | Duration boundaries | Labels render (`~5 min`, `~10 min`, `~20 min`), but the tested buckets 0–5 / 6–15 / 16–30 / 31+ do not exactly express the §2.8 wording `≤5 / 5–15 / 15–30 / 30+` at the overlap points. | catalog filter/duration tests and UI |
| **P2** | Home visual hierarchy | Genre block is below Popular/Best/New; genre discovery is not a primary entry point. | `01-home-en.png`, `02-home-ru.png` |
| **P2** | Empty-state action placement | One reset action is adjacent to the empty message and survives HTMX; the filter form no longer duplicates it. | `06-empty-search.png` |
| **P2** | Rating/popularity presentation | Numeric rating and popularity are present but visually secondary and use internal “credits” terminology in the popularity line. | card screenshots |

No broken layout, overlap, clipped controls, or horizontal overflow was found
at 390 px in the audited home/catalog/detail pages. Mobile and desktop cards
remain consistent in content order.

## Recommendations

### P0 — card completeness (requires owner direction)

1. Add a 16:9 cover slot to every card with a neutral placeholder/fallback for
   games without a cover; never render a broken image.
2. Add a compact Play CTA on the card (direct `/play/` or detail-first, owner
   choice). Keep the existing localization badge and duration/mobile chips.
3. Clamp the description to a documented 120-character/2–3-line presentation
   while preserving the full detail page text.

These are product/UI changes; this audit intentionally did not redesign the
cards.

### P1 — duration and card text

- Confirm the intended boundary semantics for 5/15/30 minutes with the owner
  and align labels, filter predicates and tests in one change.
- Add a deterministic truncation/line-clamp test for imported descriptions.

### P2 — hierarchy and empty-state action

- Evaluate moving the genre block above Popular/Best/New or adding a genre
  entry point near the hero; this changes discovery, not only styling.
- If the reset action should sit beside the empty message, keep exactly one
  action per rendered state and give it one stable `data-testid`.

## Owner choices

1. **Card CTA:** direct play from card vs. card → detail (current) — product
   navigation choice.
2. **Cover policy:** require a cover at import vs. allow generated fallback;
   affects import validation and visual consistency.
3. **Duration boundaries:** exact ownership of 5/15/30-minute edges.
4. **Home hierarchy:** whether genre discovery moves above game blocks.

No visual acceptance or redesign is claimed here; the report records the
current state and decisions needed before a design implementation.
