"""Result submission and leaderboard maintenance (§2.11–§2.13, §2.22).

The result is stored only for authenticated users; guests receive
``E_GUEST_FORBIDDEN`` and nothing is written (§2.12.5). Session completion,
result insert and leaderboard upsert happen in one transaction, guarded by an
advisory lock per (game, epoch) for public ranking.
"""

from __future__ import annotations

import hashlib
import json
from copy import copy
from datetime import datetime
from typing import Any
from uuid import UUID

from django.db import connection, transaction
from django.db.models import Model

from apps.accounts.models import AnonymousIdentity, User
from apps.catalog.models import Game, GameVersion
from apps.core.contracts import validate_eventlog_semantics
from apps.gameplay.models import GameResult, GameSession, LeaderboardEntry
from apps.gameplay.services.popularity import MIN_CREDIT_DURATION_MS
from apps.gameplay.services.sessions import (
    SessionError,
    _expire_locked,
    _is_stale,
    _now,
    score_rules_snapshot,
)
from apps.gameplay.services.verifier import verify

MAX_IDEMPOTENCY_KEY_LENGTH = 128
DURATION_TOLERANCE_MS = 5000


def _advisory_key(game_id: UUID, epoch: int) -> int:
    raw = f"leaderboard:{game_id}:{epoch}".encode()
    return int.from_bytes(hashlib.blake2b(raw, digest_size=8).digest(), "big", signed=True)


def _subject(request, session: GameSession) -> tuple[str, User | None, AnonymousIdentity | None]:
    user = getattr(request, "user", None)
    if (
        user is not None
        and user.is_authenticated
        and session.subject_type == GameSession.SUBJECT_USER
    ):
        if session.subject_id == user.id:
            return GameResult.SUBJECT_USER, user, None
        raise SessionError("E_OWNERSHIP", "Session does not belong to this subject", 403)

    identity = None
    if session.subject_type == GameSession.SUBJECT_ANON:
        from apps.accounts.services.anonymous import get_anonymous_identity

        identity = get_anonymous_identity(request)
        if identity is None or identity.id != session.subject_id:
            raise SessionError("E_OWNERSHIP", "Session does not belong to this subject", 403)
        return GameResult.SUBJECT_ANON, None, identity

    raise SessionError("E_OWNERSHIP", "Session does not belong to this subject", 403)


def _partial_model[T: Model](model: type[T], fields: dict[str, Any]) -> T:
    # Django consumes partial values in field declaration order, not SQL order.
    names = [f.attname for f in model._meta.concrete_fields if f.attname in fields]
    return model.from_db(connection.alias, names, [fields[name] for name in names])


def _lock_run(session_id: UUID) -> tuple[GameSession, str | None, str | None]:
    """Serialize only the session, sharing the rule locks with other players.

    A concurrent publication still waits for the game and version locks.
    The joined response is a fast path for retries committed before this SELECT.
    """
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT s.id, s.game_id, s.game_version_id, s.subject_type, s.subject_id,
                   s.mode, s.state, s.seed, s.credited_ms, s.max_session_seconds,
                   s.created_at, s.activated_at, s.last_heartbeat_at, s.score_rules::text,
                   g.leaderboard_epoch, g.score_unit, g.score_direction,
                   g.score_min_value, g.score_max_value, g.min_session_seconds,
                   g.leaderboard_enabled, g.leaderboard_only_verified, g.trust_level_max,
                   g.verification_profile::text,
                   (v.manifest->'verification')::text AS verification,
                   r.idempotency_key, r.response::text
            FROM gameplay_session s
            JOIN catalog_game g ON g.id=s.game_id
            JOIN catalog_game_version v ON v.id=s.game_version_id
            LEFT JOIN gameplay_result r ON r.session_id=s.id
            WHERE s.id=%s
            FOR UPDATE OF s FOR SHARE OF g,v
            """,
            [session_id],
        )
        row = cursor.fetchone()
        if row is None:
            raise SessionError("E_SESSION_INVALID", "Session not found", 404)
        data = dict(zip((col[0] for col in cursor.description), row, strict=True))

    rules = data["score_rules"]
    data["score_rules"] = json.loads(rules) if rules is not None else None
    data["verification_profile"] = json.loads(data["verification_profile"])
    manifest = {"verification": json.loads(data.pop("verification") or "{}")}
    key = data.pop("idempotency_key")
    response = data.pop("response")
    game_fields = {"id": data["game_id"]}
    for field in (
        "leaderboard_epoch",
        "score_unit",
        "score_direction",
        "score_min_value",
        "score_max_value",
        "min_session_seconds",
        "leaderboard_enabled",
        "leaderboard_only_verified",
        "trust_level_max",
        "verification_profile",
    ):
        game_fields[field] = data.pop(field)
    session = _partial_model(GameSession, data)
    session.game = _partial_model(Game, game_fields)
    session.game_version = _partial_model(
        GameVersion, {"id": session.game_version_id, "manifest": manifest}
    )
    return session, key, response


def submit_result(
    request,
    session_id: UUID,
    *,
    idempotency_key: str,
    value: int,
    duration_ms: int,
    seed: str | None = None,
    event_log: object | None = None,
    now: datetime | None = None,
) -> dict[str, object]:
    current = _now(now)
    if not idempotency_key or len(idempotency_key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise SessionError("E_INVALID_REQUEST", "Invalid request", 400)

    with transaction.atomic():
        # R-051: take the account row lock before the session row. Anonymous
        # users have no account lock. The result insert below needs
        # ``FOR KEY SHARE`` on the User row; acquiring it after the session
        # lock would deadlock with anonymise/block (User -> sessions).
        account_active = False
        request_user = getattr(request, "user", None)
        if request_user is not None and request_user.is_authenticated:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT is_active FROM accounts_user WHERE id = %s FOR SHARE",
                    [request_user.id],
                )
                account = cursor.fetchone()
                account_active = account is not None and account[0]
        session, existing_key, existing_response = _lock_run(session_id)

        if session.subject_type == GameSession.SUBJECT_ANON:
            # §2.12.5: guest result is never stored; SDK normalises this answer.
            raise SessionError("E_GUEST_FORBIDDEN", "Guest results are not stored", 403)

        subject_type, user, _identity = _subject(request, session)
        if subject_type != GameResult.SUBJECT_USER or user is None:
            raise SessionError("E_GUEST_FORBIDDEN", "Guest results are not stored", 403)

        if session.state == GameSession.STATE_FINISHED and existing_key is None:
            # READ COMMITTED may return the updated session after waiting on its
            # row lock while the joined insert was invisible at statement start.
            # Read again under the session lock, only for this ambiguous case.
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT idempotency_key,response::text FROM gameplay_result "
                    "WHERE session_id=%s",
                    [session.pk],
                )
                previous = cursor.fetchone()
                if previous is not None:
                    existing_key, existing_response = previous

        if existing_key is not None:
            if existing_key == idempotency_key and existing_response is not None:
                return dict(json.loads(existing_response))
            raise SessionError("E_SESSION_FINISHED", "Session is finished", 410)

        if session.state != GameSession.STATE_ACTIVE:
            if session.state in {GameSession.STATE_EXPIRED, GameSession.STATE_ABORTED}:
                raise SessionError("E_SESSION_EXPIRED", "Session is expired", 410)
            raise SessionError("E_SESSION_INVALID", "Session is not active", 400)

        # The account lock is now held, so ``is_active`` cannot change until
        # this transaction ends: a result is never stored for an account that
        # was blocked/anonymised while the submission waited.
        if not account_active:
            raise SessionError("E_SESSION_INVALID", "Account is not available", 403)

        # A blank seed reaches verifier quarantine (missing_seed) instead of
        # being rejected as a mismatch; both outcomes are fail-closed.
        if seed and seed != session.seed:
            raise SessionError("E_MESSAGE_INVALID", "Seed does not match the session", 400)
        if event_log is not None:
            if not isinstance(event_log, dict):
                raise SessionError("E_MESSAGE_INVALID", "Invalid eventLog", 400)
            if event_log.get("seed") != session.seed:
                raise SessionError("E_MESSAGE_INVALID", "eventLog seed does not match", 400)
            verification = (session.game_version.manifest or {}).get("verification", {})
            event_kinds = (
                verification.get("eventKinds", []) if isinstance(verification, dict) else []
            )
            errors = validate_eventlog_semantics(
                event_log,
                event_kinds if isinstance(event_kinds, list) else [],
                duration_ms,
            )
            if errors:
                raise SessionError("E_MESSAGE_INVALID", "Invalid eventLog", 400)

        game = session.game
        if session.score_rules is not None and session.score_rules != score_rules_snapshot(game):
            # A finished run belongs to the board and score range the player
            # started with, including after a rollback to the same version.
            # Keep current account and trust restrictions in force.
            rules = session.score_rules
            game = copy(game)
            game.leaderboard_epoch = rules["epoch"]
            game.score_unit = rules["unit"]
            game.score_direction = rules["direction"]
            game.score_min_value = rules["minimum"]
            game.score_max_value = rules["maximum"]
            game.min_session_seconds = rules["min_seconds"]
            game.leaderboard_enabled = game.leaderboard_enabled and rules["leaderboard"]
        if session.activated_at is None or _is_stale(session, current):
            _expire_locked(session, current)
        else:
            return _write_active_result(
                session,
                game,
                user,
                current,
                idempotency_key=idempotency_key,
                value=value,
                duration_ms=duration_ms,
                seed=seed,
                event_log=event_log,
            )

    # Raising inside atomic() would undo expiration and the play credit.
    raise SessionError("E_SESSION_EXPIRED", "Session is expired", 410)


def _write_active_result(
    session: GameSession,
    game: Game,
    user: User,
    current: datetime,
    *,
    idempotency_key: str,
    value: int,
    duration_ms: int,
    seed: str | None,
    event_log: object | None,
) -> dict[str, object]:
    """Verify and write while the caller holds the session and account locks."""
    # §2.14.5: preview/autotest are excluded from records and aggregates.
    is_test = session.mode != GameSession.MODE_USER

    if not (game.score_min_value <= value <= game.score_max_value):
        raise SessionError("E_SCORE_RANGE", "Score is out of range", 400)
    if duration_ms < 0 or duration_ms > session.max_session_seconds * 1000:
        raise SessionError("E_DURATION_INVALID", "Duration is invalid", 400)
    if not is_test and duration_ms < game.min_session_seconds * 1000:
        raise SessionError("E_DURATION_INVALID", "Duration is invalid", 400)
    if session.mode == GameSession.MODE_AUTOTEST and duration_ms > 60_000:
        raise SessionError("E_DURATION_INVALID", "Duration is invalid", 400)
    if abs(duration_ms - session.credited_ms) > DURATION_TOLERANCE_MS:
        raise SessionError("E_DURATION_INVALID", "Duration is invalid", 400)

    verdict = verify(
        game=game,
        version=session.game_version,
        event_log=event_log,
        value=value,
        duration_ms=duration_ms,
        is_test=is_test,
        seed=seed,
    )
    epoch = game.leaderboard_epoch
    leaderboard_allowed = (
        game.leaderboard_enabled
        and not is_test
        and not verdict.quarantined
        and (
            not game.leaderboard_only_verified
            or verdict.level
            in {
                GameResult.TRUST_HEURISTIC_VALIDATED,
                GameResult.TRUST_REPLAY_VERIFIED,
                GameResult.TRUST_SERVER_AUTHORITATIVE,
            }
        )
    )
    # One round trip for the verified result, conditional best score,
    # exact idempotency response and daily counters. Never release the
    # account/session locks between validation and these writes.
    # Different players can verify in parallel. Serialize just the SQL
    # leaderboard update and rank calculation for the same game and epoch.
    board_key = _advisory_key(game.id, epoch) if leaderboard_allowed else None
    flags = {"verifier": "heuristic_v1", "flags": list(verdict.flags)}
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT gameplay_write_result(
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s
            )::text
            """,
            [
                session.id,
                user.id,
                current,
                idempotency_key,
                value,
                duration_ms,
                game.score_unit,
                epoch,
                game.score_direction == "lower_is_better",
                verdict.level,
                json.dumps(flags),
                verdict.quarantined,
                board_key,
                MIN_CREDIT_DURATION_MS,
            ],
        )
        return dict(json.loads(cursor.fetchone()[0]))


def anonymize_user_results(user) -> None:
    """DB-001: results keep anonymised values; leaderboard rows are removed."""
    with transaction.atomic():
        LeaderboardEntry.objects.filter(user=user).delete()
        GameResult.objects.filter(user=user).update(
            subject_type=GameResult.SUBJECT_DELETED,
            user=None,
            anon=None,
        )
