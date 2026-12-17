from __future__ import annotations

import re
from uuid import UUID

from rest_framework.authentication import SessionAuthentication  # type: ignore[import-untyped]
from rest_framework.permissions import AllowAny  # type: ignore[import-untyped]
from rest_framework.response import Response  # type: ignore[import-untyped]
from rest_framework.views import APIView  # type: ignore[import-untyped]

from apps.gameplay.api.serializers import (
    SessionActivateSerializer,
    SessionCreateSerializer,
    SessionResultSerializer,
)
from apps.gameplay.api.throttling import (
    GuestIpRateThrottle,
    HeartbeatIpPreflightRateThrottle,
    HeartbeatSubjectPreflightRateThrottle,
    ResultsIpRateThrottle,
    SessionScopedRateThrottle,
    SubjectScopedRateThrottle,
)
from apps.gameplay.services.results import submit_result
from apps.gameplay.services.sessions import (
    SessionError,
    activate_session,
    close_session,
    create_session,
    heartbeat,
)


class CsrfEnforcedSessionAuthentication(SessionAuthentication):
    """Session auth that also enforces CSRF for anonymous guest requests."""

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            self.enforce_csrf(request)
        return result


def _fail(response: Response, exc: SessionError) -> Response:
    """Fill an existing response so cookies set on it survive the error path."""
    response.status_code = exc.status
    response.data = {"code": exc.code, "message": exc.message}
    return response


def _error(exc: SessionError) -> Response:
    return _fail(Response(), exc)


def _invalid_request() -> SessionError:
    return SessionError("E_INVALID_REQUEST", "Invalid request", 400)


class SessionCreateView(APIView):
    authentication_classes = [CsrfEnforcedSessionAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [SubjectScopedRateThrottle, GuestIpRateThrottle]
    throttle_scope = "sessions"

    def post(self, request):
        response = Response(status=201)
        serializer = SessionCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return _fail(response, _invalid_request())
        try:
            session, ticket, expires_at = create_session(
                request,
                response,
                game_id=serializer.validated_data["game_id"],
                runtime_hash=serializer.validated_data.get("runtime_hash"),
            )
        except SessionError as exc:
            return _fail(response, exc)
        response.data = {
            "sessionId": str(session.id),
            "ticket": ticket,
            "expires_at": expires_at.isoformat(),
        }
        return response


class SessionActivateView(APIView):
    authentication_classes = [CsrfEnforcedSessionAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [SubjectScopedRateThrottle]
    throttle_scope = "sessions_activate"

    def post(self, request, session_id: UUID):
        serializer = SessionActivateSerializer(data=request.data)
        if not serializer.is_valid():
            return _error(_invalid_request())
        try:
            context = activate_session(
                request,
                session_id,
                ticket=serializer.validated_data["ticket"],
                binding_nonce=serializer.validated_data["binding_nonce"],
            )
        except SessionError as exc:
            return _error(exc)
        return Response({"context": context})


class SessionHeartbeatView(APIView):
    authentication_classes = [CsrfEnforcedSessionAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [
        HeartbeatSubjectPreflightRateThrottle,
        HeartbeatIpPreflightRateThrottle,
        SessionScopedRateThrottle,
    ]
    throttle_scope = "heartbeat"

    def post(self, request, session_id: UUID):
        sample = request.headers.get("X-BA-Activity")
        sequence = paused_ms = 0
        if sample is not None:
            match = re.fullmatch(r"([1-9][0-9]{0,9}):([0-9]{1,7})", sample)
            if not match:
                return _error(_invalid_request())
            sequence, paused_ms = map(int, match.groups())
        try:
            heartbeat(request, session_id, sequence=sequence, paused_ms=paused_ms)
        except SessionError as exc:
            return _error(exc)
        return Response(status=204)


MAX_RESULT_BODY_BYTES = 2 * 1024 * 1024 + 64 * 1024


def _content_length(request) -> int | None:
    """Parse Content-Length defensively; None means an invalid header."""
    raw = request.META.get("CONTENT_LENGTH")
    if raw in (None, ""):
        return 0
    try:
        value = int(raw)
    except (TypeError, ValueError):  # fmt: skip
        return None
    return value if value >= 0 else None


class SessionCloseView(APIView):
    authentication_classes = [CsrfEnforcedSessionAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [SubjectScopedRateThrottle]
    throttle_scope = "sessions_close"

    def post(self, request, session_id: UUID):
        try:
            close_session(request, session_id)
        except SessionError as exc:
            return _error(exc)
        return Response(status=204)


class SessionResultView(APIView):
    authentication_classes = [CsrfEnforcedSessionAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [SubjectScopedRateThrottle, ResultsIpRateThrottle]
    throttle_scope = "results"

    def post(self, request, session_id: UUID):
        content_length = _content_length(request)
        if content_length is None:
            return _error(_invalid_request())
        if content_length > MAX_RESULT_BODY_BYTES:
            return _error(SessionError("E_PAYLOAD_TOO_LARGE", "Payload is too large", 413))
        serializer = SessionResultSerializer(data=request.data)
        if not serializer.is_valid():
            return _error(_invalid_request())
        idempotency_key = request.headers.get("Idempotency-Key", "")
        if not idempotency_key:
            return _error(_invalid_request())
        try:
            response = submit_result(
                request,
                session_id,
                idempotency_key=idempotency_key,
                value=serializer.validated_data["value"],
                duration_ms=serializer.validated_data["durationMs"],
                seed=serializer.validated_data.get("seed"),
                event_log=serializer.validated_data.get("eventLog"),
            )
        except SessionError as exc:
            return _error(exc)
        return Response(response)
