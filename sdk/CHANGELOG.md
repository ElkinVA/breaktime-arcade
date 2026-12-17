# BA SDK changelog

## 1.3.0 — 2026-12-17

- Added `setPaused(boolean)` for games whose simulation clock stops during a
  pause. Call it with `false` on starting a round, then on transitions into
  and out of pause. The game sends only `ba:activity` with `{ paused }`.
  Resume only when all reasons for the pause are cleared. `newSession()`
  starts with no activity samples.
- The host measures pause intervals on its monotonic clock, including hidden
  time while the game participates. When the game announces round start
  before the first heartbeat, the host also excludes the interval from the
  activation response to that announcement, including iframe loading.
  It sends `X-BA-Activity` on heartbeats
  as a positive sequence number, a colon and cumulative paused milliseconds.
  Retries reuse both numbers. Old games continue to omit the header.
- The server deducts newly reported pause time from elapsed server time before
  applying the 45-second per-interval cap. Duplicate or stale samples cannot
  move the clock forward. Pauses never extend session deadlines. Minimum
  duration, result validation and heartbeat rate limits are unchanged.

## 1.2.0 — 2026-11-26

- Additive Live Room protocol: `ba:room` (game → host) and
  `ba:room:data` (host → game).
- `ba.room.create/join/state/command/leave` methods.
- `room.create` accepts an optional client `requestId`; safe create retries
  are idempotent per subject and payload.
- Room messages use a separate 120/min limiter; existing SDK 1.1 limits are
  unchanged.
- SDK 1.1 games and the Pass & Play cartridge are unchanged.

## 1.1.0 — baseline

- Initial public SDK slice: context, submit, leaderboard, storage,
  newSession, exit, error.
