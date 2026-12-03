"""Internal nginx auth_request gate for public game runtimes.

Nginx must never serve a ``/v/<runtime_hash>/...`` tree merely because the
files exist in the public runtime volume. The gate proves that the requested
hash belongs to the game's current published version.
"""

from __future__ import annotations

import re

from django.db.models import Q
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.views.decorators.http import require_GET

from apps.catalog.models import Game

_RUNTIME_HASH_RE = re.compile(r"^/v/([0-9a-f]{64})(?:/|$)")
_INTERNAL_HEADER = "X-Internal-Runtime-Gate"
_TRAVERSAL_MARKERS = ("%2e", "%2f", "%5c")


def _raw_path_is_safe(path: str) -> bool:
    """Reject raw paths nginx would normalize into a different runtime hash.

    nginx matches the location and builds ``try_files`` from the normalized
    URI, while an ``auth_request`` subrequest carries the raw ``$request_uri``.
    A path such as ``/v/<current>/../<other>/index.html`` would otherwise pass
    the gate for ``<current>`` and then serve ``<other>``. The gate is
    fail-closed for any dot-segment, encoded separator or backslash.
    """
    if "\\" in path:
        return False
    lowered = path.lower()
    if any(marker in lowered for marker in _TRAVERSAL_MARKERS):
        return False
    return not any(segment in {".", ".."} for segment in path.split("/"))


@require_GET
def runtime_gate(request: HttpRequest) -> HttpResponse:
    if request.headers.get(_INTERNAL_HEADER) != "1":
        return HttpResponseForbidden()
    original_host = str(request.headers.get("X-Original-Host") or "").lower()
    original_uri = str(request.headers.get("X-Original-URI") or "")
    raw_path = original_uri.split("?", 1)[0]
    if not _raw_path_is_safe(raw_path):
        return HttpResponseForbidden()
    match = _RUNTIME_HASH_RE.match(raw_path)
    if not match:
        return HttpResponse(status=404)
    label = original_host.split(".", 1)[0]
    game = (
        Game.objects.select_related("current_version")
        .filter(Q(host_label=label) | Q(host_label=original_host))
        .only("id", "status", "current_version__runtime_hash")
        .first()
    )
    if game is None or game.status != Game.STATUS_PUBLISHED:
        return HttpResponseForbidden()
    current = game.current_version
    if current is None or current.runtime_hash != match.group(1):
        return HttpResponseForbidden()
    return HttpResponse(status=204)
