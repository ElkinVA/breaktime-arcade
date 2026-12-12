"""Internal nginx auth_request gate for public game runtimes.

Nginx must never serve a ``/v/<runtime_hash>/...`` tree merely because the
files exist in the public runtime volume. The gate proves that the requested
hash belongs to the game's current published version.
"""

from __future__ import annotations

import re

from django.conf import settings
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.views.decorators.http import require_GET

from apps.catalog.models import Game

_RUNTIME_HASH_RE = re.compile(r"^/v/([0-9a-f]{64})(?:/|$)")
_INTERNAL_HEADER = "X-Internal-Runtime-Gate"
_TRAVERSAL_MARKERS = ("%00", "%2e", "%2f", "%5c")


def _raw_path_is_safe(path: str) -> bool:
    """Reject raw paths nginx would normalize into a different runtime hash.

    nginx matches the location and builds ``try_files`` from the normalized
    URI, while an ``auth_request`` subrequest carries the raw ``$request_uri``.
    A path such as ``/v/<current>/../<other>/index.html`` would otherwise pass
    the gate for ``<current>`` and then serve ``<other>``. The gate is
    fail-closed for any dot-segment, encoded separator or backslash.
    """
    if "\\" in path or "//" in path:
        return False
    lowered = path.lower()
    if any(marker in lowered for marker in _TRAVERSAL_MARKERS):
        return False
    return not any(segment in {".", ".."} for segment in path.split("/"))


def _game_label(original_host: str) -> str | None:
    """Return the single-label game origin, or ``None`` for a foreign host.

    Nginx only routes ``<label>.<GAMES_DOMAIN>`` to the game server, but the
    internal gate must not trust that routing alone. Requiring the exact games
    domain suffix and exactly one non-empty label prevents a forged
    ``X-Original-Host`` from borrowing a published game's hash on another
    origin. A host_label stored as the full domain is still resolved by the
    caller's exact-host lookup.
    """
    games_domain = str(getattr(settings, "GAMES_DOMAIN", "") or "").strip().lower().lstrip(".")
    host = original_host.strip().lower().rstrip(".")
    if not games_domain:
        # Fail closed: production preflight requires GAMES_DOMAIN, and a
        # missing value must not silently disable the origin boundary.
        return None
    suffix = f".{games_domain}"
    if not host.endswith(suffix):
        return None
    label = host[: -len(suffix)]
    if not label or "." in label:
        return None
    return label


@require_GET
def runtime_gate(request: HttpRequest) -> HttpResponse:
    if request.headers.get(_INTERNAL_HEADER) != "1":
        return HttpResponseForbidden()
    original_host = str(request.headers.get("X-Original-Host") or "").strip().lower().rstrip(".")
    original_uri = str(request.headers.get("X-Original-URI") or "")
    raw_path = original_uri.split("?", 1)[0]
    if not _raw_path_is_safe(raw_path):
        return HttpResponseForbidden()
    match = _RUNTIME_HASH_RE.match(raw_path)
    if not match:
        return HttpResponse(status=404)
    label = _game_label(original_host)
    if label is None:
        return HttpResponseForbidden()
    candidates = list(
        Game.objects.select_related("current_version")
        .filter(Q(host_label=label) | Q(host_label=original_host))
        .only("id", "host_label", "status", "current_version__runtime_hash")
        .order_by("id")[:2]
    )
    if not candidates:
        return HttpResponseForbidden()
    if len(candidates) == 1:
        game = candidates[0]
    else:
        # A simple host_label and a full-domain host_label can both match the
        # same origin. Prefer the exact host; never let .first() choose an
        # arbitrary game for the request.
        exact = [item for item in candidates if str(item.host_label).lower() == original_host]
        if len(exact) != 1:
            return HttpResponseForbidden()
        game = exact[0]
    if game.status != Game.STATUS_PUBLISHED:
        return HttpResponseForbidden()
    current = game.current_version
    if current is None or current.runtime_hash != match.group(1):
        return HttpResponseForbidden()
    return HttpResponse(status=204)
