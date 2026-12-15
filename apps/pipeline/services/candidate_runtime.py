"""Short-lived capability URLs for private candidate runtime preview/autotest."""

from __future__ import annotations

import re
import time
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.core import signing
from django.urls import reverse

from apps.pipeline.models import GameVersionCandidate
from apps.pipeline.services.artifacts import runtime_path

SALT = "arcade.candidate-runtime"
DRAFT_SALT = "arcade.draft-runtime"
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,61}[a-z0-9])?$")


def make_token(candidate: GameVersionCandidate, *, ttl: int | None = None) -> str:
    lifetime = settings.CANDIDATE_PREVIEW_TOKEN_TTL_SECONDS if ttl is None else ttl
    return signing.dumps(
        {
            "candidate": str(candidate.id),
            "runtime_hash": candidate.runtime_hash,
            "exp": time.time() + lifetime,
        },
        salt=SALT,
        compress=True,
    )


def validate_token(token: str, candidate: GameVersionCandidate) -> bool:
    try:
        payload = signing.loads(token, salt=SALT)
    except signing.BadSignature, signing.SignatureExpired, ValueError:
        return False
    return (
        isinstance(payload, dict)
        and payload.get("candidate") == str(candidate.id)
        and payload.get("runtime_hash") == candidate.runtime_hash
        and isinstance(payload.get("exp"), (int, float))
        and payload["exp"] >= time.time()
    )


def runtime_file(candidate: GameVersionCandidate, asset_path: str) -> Path | None:
    root = Path(candidate.private_runtime_path).resolve()
    target = (root / asset_path).resolve()
    if root not in target.parents and target != root:
        return None
    if not target.is_file() or target.is_symlink():
        return None
    return target


def preview_origin() -> str:
    """Cookie-free game-domain origin used for private runtime previews."""
    parsed = urlparse(settings.PORTAL_ORIGIN)
    port = f":{parsed.port}" if parsed.port not in (None, 443) else ""
    return f"https://{settings.CANDIDATE_PREVIEW_HOST}{port}"


def runtime_url(candidate: GameVersionCandidate, asset_path: str = "index.html") -> str:
    token = make_token(candidate)
    path = reverse("candidate_runtime", args=[candidate.id, token, asset_path.lstrip("/")])
    return f"{preview_origin()}{path}"


def make_draft_token(
    runtime_hash: str,
    host_label: str,
    *,
    ttl: int | None = None,
    stored_runtime: bool = False,
) -> str:
    lifetime = settings.CANDIDATE_PREVIEW_TOKEN_TTL_SECONDS if ttl is None else ttl
    return signing.dumps(
        {
            "kind": "draft",
            "stored_runtime": stored_runtime,
            "runtime_hash": runtime_hash,
            "host_label": host_label,
            "exp": time.time() + lifetime,
        },
        salt=DRAFT_SALT,
        compress=True,
    )


def validate_draft_token(token: str) -> dict[str, object] | None:
    try:
        payload = signing.loads(token, salt=DRAFT_SALT)
    except signing.BadSignature, signing.SignatureExpired, ValueError:
        return None
    if not isinstance(payload, dict) or payload.get("kind") != "draft":
        return None
    runtime_hash = payload.get("runtime_hash")
    host_label = payload.get("host_label")
    expires = payload.get("exp")
    if (
        not isinstance(runtime_hash, str)
        or not _HASH_RE.fullmatch(runtime_hash)
        or not isinstance(host_label, str)
        or not _HOST_RE.fullmatch(host_label)
        or ".." in host_label
        or not isinstance(expires, (int, float))
        or expires < time.time()
    ):
        return None
    return payload


def draft_runtime_file(payload: dict[str, object], asset_path: str) -> Path | None:
    runtime_hash = str(payload.get("runtime_hash") or "")
    host_label = str(payload.get("host_label") or "")
    if not _HASH_RE.fullmatch(runtime_hash) or not _HOST_RE.fullmatch(host_label):
        return None
    # A second import for an unpublished card uses the ordinary runtime
    # store, still outside the public current-version gate. Only the signed
    # ticket selects the store. Never search another version for an asset.
    store = Path(
        settings.ZIP_PUBLIC_RUNTIME_ROOT
        if payload.get("stored_runtime") is True
        else settings.ZIP_CANDIDATE_RUNTIME_ROOT
    ).resolve()
    root = runtime_path(store, runtime_hash, host_label)
    if root.resolve() != root:
        return None
    target = root / asset_path
    if target.resolve() != target or root not in target.parents or not target.is_file():
        return None
    return target


def draft_runtime_url(runtime_hash: str, host_label: str, *, stored_runtime: bool = False) -> str:
    token = make_draft_token(runtime_hash, host_label, stored_runtime=stored_runtime)
    path = reverse("draft_runtime", args=[token, "index.html"])
    return f"{preview_origin()}{path}"
