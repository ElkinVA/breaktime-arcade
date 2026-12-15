from __future__ import annotations

from django.conf import settings
from django.http import HttpRequest


def platform(request: HttpRequest) -> dict[str, object]:
    view = request.resolver_match.view_name if request.resolver_match else ""
    auth_next = ""
    if view in {"catalog:game_detail", "catalog:game_leaderboard"}:
        auth_next = request.get_full_path()
    elif view in {"accounts:login", "accounts:register"}:
        auth_next = request.GET.get("next", "")
    return {
        "auth_next": auth_next,
        "csp_nonce": getattr(request, "csp_nonce", ""),
        "request_id": getattr(request, "request_id", ""),
        "portal_origin": settings.PORTAL_ORIGIN,
        "games_domain": settings.GAMES_DOMAIN,
    }
