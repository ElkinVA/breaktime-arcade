"""Version-scoped snapshot creation, conflict resolution and materialization."""

from __future__ import annotations

import functools
import hashlib
import json
import logging
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, cast

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import (
    Game,
    GameAsset,
    GameGenre,
    GameTag,
    GameTranslation,
    GameVersion,
    GameVersionAsset,
    GameVersionCatalog,
    GameVersionGenre,
    GameVersionTag,
    GameVersionTranslation,
    Genre,
    Tag,
)
from apps.core.storage import CandidateAssetStorage
from apps.pipeline.models import GameVersionCandidate
from apps.pipeline.services.diff import (
    game_manifest_values,
    split_updates,
    translation_values,
)
from apps.pipeline.validation.score import normalize_score_schema_version

CANDIDATE_STORAGE = CandidateAssetStorage()
logger = logging.getLogger(__name__)

GAME_OVERRIDE_FIELDS = frozenset(
    {
        "mobile_support",
        "orientation",
        "estimated_play_minutes",
        "accent_color",
        "leaderboard_enabled",
        "credits",
        "primary_genre",
        "tags",
        "assets",
    }
)
# Appendix J P fields: never overridable, always materialized from snapshot.
GAME_METADATA_FIELDS = (
    "mobile_support",
    "orientation",
    "estimated_play_minutes",
    "min_session_seconds",
    "max_session_seconds",
    "pause_on_blur",
    "default_language",
    "accent_color",
    "capabilities",
    "verification_profile",
    "leaderboard_enabled",
    "score_type",
    "score_unit",
    "score_direction",
    "score_min_value",
    "score_max_value",
    "score_schema_version",
    "credits",
)


class SnapshotError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code


class MaterializationError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code


def canonical_hash(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _string_list(value: object) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def _dict(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def catalog_values_from_manifest(manifest: dict[str, Any], genre: Genre) -> dict[str, Any]:
    limits = _dict(manifest.get("limits"))
    score = _dict(manifest.get("score"))
    theme = _dict(manifest.get("theme"))
    leaderboard = _dict(manifest.get("leaderboard"))
    capabilities = manifest.get("capabilities")
    verification = manifest.get("verification")
    profile = verification.get("profile") if isinstance(verification, dict) else None
    return {
        "primary_genre": genre,
        "mobile_support": bool(game_manifest_values(manifest).get("mobile_support", True)),
        "orientation": str(manifest.get("orientation", "any")),
        "estimated_play_minutes": max(1, int(manifest.get("estimatedPlayMinutes", 5))),
        "min_session_seconds": int(limits.get("minPlaytimeSeconds", 15)),
        "max_session_seconds": int(limits.get("maxSessionSeconds", 1800)),
        "pause_on_blur": bool(limits.get("pauseOnBlur", True)),
        "default_language": str(manifest.get("defaultLanguage", "en")),
        "accent_color": str(theme.get("accent", "#39ff88")),
        "capabilities": capabilities if isinstance(capabilities, dict) else {},
        "verification_profile": profile if isinstance(profile, dict) else {},
        "leaderboard_enabled": bool(leaderboard.get("enabled", True)),
        "score_type": str(score.get("type", "integer")),
        "score_unit": str(score.get("unit", "points")),
        "score_direction": str(score.get("direction", "higher_is_better")),
        "score_min_value": int(score.get("minValue", 0)),
        "score_max_value": int(score.get("maxValue", 100000)),
        "score_schema_version": normalize_score_schema_version(score.get("schemaVersion")) or 1,
        "credits": manifest.get("credits") if isinstance(manifest.get("credits"), list) else [],
    }


def _relation_payload(version: GameVersion) -> dict[str, Any]:
    genres = [
        {"id": str(item.genre_id), "code": item.genre.code}
        for item in version.catalog_genres.select_related("genre")
    ]
    tags = [
        {"id": str(item.tag_id), "code": item.tag.code}
        for item in version.catalog_tags.select_related("tag")
    ]
    assets = [_snapshot_asset_payload(item) for item in version.catalog_assets.all()]
    return {
        "genres": sorted(genres, key=lambda item: (item["code"], item["id"])),
        "tags": sorted(tags, key=lambda item: (item["code"], item["id"])),
        "assets": sorted(
            assets,
            key=lambda item: (item["type"], item["sort_order"], item["id"]),
        ),
    }


def _snapshot_asset_payload(asset: GameVersionAsset) -> dict[str, Any]:
    return {
        "id": str(asset.id),
        "type": asset.type,
        "sort_order": asset.sort_order,
        "alt": asset.alt or {},
        "width": asset.width,
        "height": asset.height,
        "bytes": asset.bytes,
        "sha256": asset.sha256,
        "file": str(asset.file.name or ""),
    }


def _active_tag_payload(game: Game) -> list[dict[str, Any]]:
    return sorted(
        [
            {"id": str(link.tag_id), "code": link.tag.code}
            for link in game.tag_links.select_related("tag")
        ],
        key=lambda item: (item["code"], item["id"]),
    )


def _active_genre_payload(game: Game) -> list[dict[str, Any]]:
    return sorted(
        [
            {"id": str(link.genre_id), "code": link.genre.code}
            for link in game.genre_links.select_related("genre")
        ],
        key=lambda item: (item["code"], item["id"]),
    )


def _file_sha256(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return hashlib.sha256(data).hexdigest()


def _active_asset_payload(asset: GameAsset) -> dict[str, Any]:
    return {
        "id": str(asset.id),
        "type": asset.type,
        "sort_order": asset.sort_order,
        "alt": asset.alt or {},
        "width": asset.width,
        "height": asset.height,
        "bytes": asset.bytes,
        "sha256": _file_sha256(Path(asset.file.path)) if asset.file else None,
        "file": str(asset.file.name or ""),
    }


def _active_asset_payloads(game: Game) -> list[dict[str, Any]]:
    return sorted(
        [_active_asset_payload(item) for item in game.assets.all()],
        key=lambda item: (item["type"], item["sort_order"], item["id"]),
    )


def _catalog_payload(
    catalog: GameVersionCatalog, translations: list[GameVersionTranslation]
) -> dict[str, Any]:
    values = {
        field: getattr(catalog, field)
        for field in GAME_METADATA_FIELDS
        if field not in {"primary_genre", "capabilities", "verification_profile", "credits"}
    }
    values.update(
        {
            "primary_genre": str(catalog.primary_genre_id),
            "capabilities": catalog.capabilities,
            "verification_profile": catalog.verification_profile,
            "credits": catalog.credits,
        }
    )
    relations = _relation_payload(catalog.version)
    return {
        "catalog": values,
        "translations": [
            {
                "language": str(item.language_id),
                "name": item.name,
                "slug": item.slug,
                "short_description": item.short_description,
                "description": item.description,
                "instructions": item.instructions,
                "controls": item.controls,
                "seo_title": item.seo_title,
                "seo_description": item.seo_description,
            }
            for item in sorted(translations, key=lambda row: str(row.language_id))
        ],
        "genres": relations["genres"],
        "tags": relations["tags"],
        "assets": relations["assets"],
    }


def _save_catalog_hash(catalog: GameVersionCatalog) -> str:
    translations = list(catalog.version.catalog_translations.all())
    digest = canonical_hash(_catalog_payload(catalog, translations))
    GameVersionCatalog.objects.filter(pk=catalog.pk).update(catalog_hash=digest)
    catalog.catalog_hash = digest
    return digest


def _copy_candidate_asset(
    *,
    version: GameVersion,
    type: str,
    source: Path,
    alt: dict[str, str],
    sort_order: int,
    width: int | None,
    height: int | None,
    size: int | None,
) -> GameVersionAsset:
    data = source.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    asset = GameVersionAsset(
        version=version,
        type=type,
        alt=alt,
        sort_order=sort_order,
        width=width,
        height=height,
        bytes=size,
        sha256=digest,
    )
    suffix = source.suffix.lower() or ".bin"
    asset.file.save(f"{version.id}-{type}-{sort_order}{suffix}", ContentFile(data), save=False)
    asset.save()
    return asset


def create_version_snapshot(
    *,
    version: GameVersion,
    game: Game,
    manifest: dict[str, Any],
    genre: Genre,
    languages: dict[str, Any],
    package_root: Path,
    assets_result: Any,
    created_by: Any | None = None,
) -> tuple[GameVersionCatalog, list[dict[str, Any]]]:
    """Create immutable snapshot + candidate conflicts without touching active rows."""
    conflicts: list[dict[str, Any]] = []
    catalog_values = catalog_values_from_manifest(manifest, genre)
    catalog = GameVersionCatalog.objects.create(version=version, **catalog_values)
    for genre_link in game.genre_links.all():
        GameVersionGenre.objects.get_or_create(
            version=version,
            genre_id=genre_link.genre_id,
        )

    active_slugs = {str(item.language.code).lower(): item.slug for item in game.translations.all()}
    for code, language in languages.items():
        path = package_root / "catalog" / f"{code}.json"
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue
        values = translation_values(data)
        if not values:
            continue
        slug = active_slugs.get(code.lower()) or game.slug
        GameVersionTranslation.objects.create(
            version=version,
            language=language,
            slug=slug,
            **values,
        )
        active = GameTranslation.objects.filter(game=game, language=language).first()
        if active is not None:
            overridden = {str(item) for item in (active.overridden_fields or [])}
            _, field_conflicts = split_updates(
                scope=f"translation:{code}",
                current={field: getattr(active, field) for field in values},
                incoming=values,
                overridden=overridden,
            )
            conflicts.extend(field_conflicts)

    for code in _string_list(manifest.get("tags")):
        tag, _ = Tag.objects.get_or_create(code=code)
        GameVersionTag.objects.create(version=version, tag=tag)
    if "tags" in {str(item) for item in (game.overridden_fields or [])}:
        current_tags = set(game.tags.values_list("code", flat=True))
        incoming_tags = set(_string_list(manifest.get("tags")))
        if current_tags != incoming_tags:
            conflicts.append(
                {
                    "scope": "game",
                    "field": "tags",
                    "current": sorted(current_tags),
                    "incoming": sorted(incoming_tags),
                    "resolution": "keep",
                }
            )

    from apps.pipeline.services.importer import _alt_at, _catalog_alts

    catalog_alts = _catalog_alts(package_root, languages)
    if assets_result.cover is not None:
        cover_alt = {code: alts.get("coverAlt", "") for code, alts in catalog_alts.items()}
        _copy_candidate_asset(
            version=version,
            type=GameVersionAsset.TYPE_COVER,
            source=package_root / assets_result.cover.path,
            alt=cover_alt,
            sort_order=0,
            width=assets_result.cover.width,
            height=assets_result.cover.height,
            size=assets_result.cover.bytes,
        )
    for index, screenshot in enumerate(assets_result.screenshots, start=1):
        alt = {
            code: _alt_at(alts.get("screenshotAlts"), index - 1)
            for code, alts in catalog_alts.items()
        }
        _copy_candidate_asset(
            version=version,
            type=GameVersionAsset.TYPE_SCREENSHOT,
            source=package_root / screenshot.path,
            alt=alt,
            sort_order=index,
            width=screenshot.width,
            height=screenshot.height,
            size=screenshot.bytes,
        )
    if "assets" in {str(item) for item in (game.overridden_fields or [])}:
        conflicts.append({"scope": "game", "field": "assets", "resolution": "keep"})

    # Game-level override conflicts use the current active values. Only the
    # importable fields from Appendix J are eligible.
    overridden = {str(item) for item in (game.overridden_fields or [])}
    incoming = {
        key: catalog_values[key]
        for key in game_manifest_values(manifest)
        if key in GAME_METADATA_FIELDS
    }
    if "primary_genre" in overridden and game.primary_genre_id != genre.id:
        conflicts.append(
            {
                "scope": "game",
                "field": "primary_genre",
                "current": game.primary_genre.code,
                "incoming": genre.code,
                "resolution": "keep",
            }
        )
    _, game_conflicts = split_updates(
        scope="game",
        current={key: getattr(game, key) for key in incoming},
        incoming=incoming,
        overridden=overridden,
    )
    conflicts.extend(game_conflicts)

    _save_catalog_hash(catalog)
    return catalog, conflicts


def candidate_decision_key(scope: str, field: str) -> str:
    return f"{scope}:{field}"


def conflict_keys(conflicts: list[dict[str, Any]]) -> set[str]:
    return {
        candidate_decision_key(str(item.get("scope", "game")), str(item["field"]))
        for item in conflicts
        if item.get("field")
    }


def unresolved_conflicts(candidate: GameVersionCandidate) -> set[str]:
    conflicts = candidate.gate_snapshot.get("conflicts", []) if candidate.gate_snapshot else []
    decisions = (
        candidate.conflict_decisions if isinstance(candidate.conflict_decisions, dict) else {}
    )
    return {
        key
        for key in conflict_keys(conflicts)
        if decisions.get(key) not in {"keep", "accept_package"}
    }


def effective_values(
    game: Game,
    version: GameVersion,
    candidate: GameVersionCandidate | None = None,
) -> dict[str, Any]:
    catalog = version.catalog
    decisions = (
        candidate.conflict_decisions
        if candidate and isinstance(candidate.conflict_decisions, dict)
        else {}
    )
    overridden = {str(item) for item in (game.overridden_fields or [])}
    values: dict[str, Any] = {}
    for field in GAME_METADATA_FIELDS:
        if field in {"primary_genre"}:
            continue
        value = getattr(catalog, field)
        decision = decisions.get(candidate_decision_key("game", field))
        if field in GAME_OVERRIDE_FIELDS and field in overridden and decision != "accept_package":
            value = getattr(game, field)
        values[field] = value
    values["primary_genre"] = catalog.primary_genre
    if (
        "primary_genre" in overridden
        and decisions.get(candidate_decision_key("game", "primary_genre")) != "accept_package"
    ):
        values["primary_genre"] = game.primary_genre
    return values


def effective_translation_values(
    game: Game,
    snapshot: GameVersionTranslation,
    candidate: GameVersionCandidate | None = None,
) -> dict[str, Any]:
    decisions = (
        candidate.conflict_decisions
        if candidate and isinstance(candidate.conflict_decisions, dict)
        else {}
    )
    active = GameTranslation.objects.filter(game=game, language_id=snapshot.language_id).first()
    fields = (
        "name",
        "slug",
        "short_description",
        "description",
        "instructions",
        "controls",
        "seo_title",
        "seo_description",
    )
    values = {field: getattr(snapshot, field) for field in fields}
    if active is None:
        return values
    overridden = {str(item) for item in (active.overridden_fields or [])}
    code = str(snapshot.language.code).lower()
    for field in fields:
        decision = decisions.get(candidate_decision_key(f"translation:{code}", field))
        if field in overridden and decision != "accept_package":
            values[field] = getattr(active, field)
    return values


def _verified_asset_bytes(asset: GameVersionAsset) -> bytes:
    if not re.fullmatch(r"[0-9a-f]{64}", asset.sha256 or ""):
        raise MaterializationError("V_ASSET_HASH_MISSING")
    try:
        data = Path(asset.file.path).read_bytes()
    except OSError:
        raise MaterializationError("V_ASSET_UNAVAILABLE") from None
    if hashlib.sha256(data).hexdigest() != asset.sha256:
        raise MaterializationError("V_ASSET_HASH_MISMATCH")
    if asset.bytes is not None and len(data) != asset.bytes:
        raise MaterializationError("V_ASSET_SIZE_MISMATCH")
    return data


def verify_snapshot_assets(version: GameVersion) -> None:
    """Verify every candidate asset against its frozen SHA-256 and size."""
    for asset in version.catalog_assets.all():
        _verified_asset_bytes(asset)


def _effective_tags_payload(
    game: Game,
    version: GameVersion,
    candidate: GameVersionCandidate | None,
    decisions: dict[str, Any],
    overridden: set[str],
) -> list[dict[str, Any]]:
    keep_active = (
        "tags" in overridden
        and decisions.get(candidate_decision_key("game", "tags")) != "accept_package"
    )
    if keep_active:
        return _active_tag_payload(game)
    return cast(list[dict[str, Any]], _relation_payload(version)["tags"])


def _effective_assets_payload(
    game: Game,
    version: GameVersion,
    decisions: dict[str, Any],
    overridden: set[str],
) -> list[dict[str, Any]]:
    keep_active = (
        "assets" in overridden
        and decisions.get(candidate_decision_key("game", "assets")) != "accept_package"
    )
    if keep_active:
        return _active_asset_payloads(game)
    return cast(list[dict[str, Any]], _relation_payload(version)["assets"])


def effective_catalog_hash(
    game: Game,
    version: GameVersion,
    candidate: GameVersionCandidate | None = None,
) -> str:
    catalog = version.catalog
    decisions = (
        candidate.conflict_decisions
        if candidate and isinstance(candidate.conflict_decisions, dict)
        else {}
    )
    overridden = {str(item) for item in (game.overridden_fields or [])}
    payload = _catalog_payload(catalog, list(version.catalog_translations.all()))
    payload["effective_game"] = {
        field: str(value.pk) if field == "primary_genre" else value
        for field, value in effective_values(game, version, candidate).items()
        if field not in {"capabilities", "verification_profile", "credits"}
    }
    payload["effective_translations"] = [
        effective_translation_values(game, item, candidate)
        for item in version.catalog_translations.all()
    ]
    payload["effective_tags"] = _effective_tags_payload(
        game, version, candidate, decisions, overridden
    )
    payload["effective_assets"] = _effective_assets_payload(game, version, decisions, overridden)
    payload["active_additional_genres"] = _active_genre_payload(game)
    payload["override_flags"] = {
        "game": sorted(overridden),
        "translations": {
            str(item.language.code).lower(): sorted(
                str(flag) for flag in (item.overridden_fields or [])
            )
            for item in game.translations.select_related("language")
            if item.overridden_fields
        },
    }
    payload["conflict_decisions"] = (
        sorted((str(key), str(value)) for key, value in decisions.items())
        if isinstance(decisions, dict)
        else []
    )
    return canonical_hash(payload)


def _materialize_translations(
    game: Game, version: GameVersion, candidate: GameVersionCandidate | None
) -> None:
    snapshots = list(version.catalog_translations.select_related("language"))
    wanted_languages = {item.language_id for item in snapshots}
    for active in list(game.translations.select_related("language")):
        if active.language_id not in wanted_languages:
            from apps.catalog.services.slugs import record_translation_slug

            record_translation_slug(active, active.slug)
            active.delete()
    for snapshot in snapshots:
        values = effective_translation_values(game, snapshot, candidate)
        existing = GameTranslation.objects.filter(
            game=game,
            language_id=snapshot.language_id,
        ).first()
        if existing is None:
            GameTranslation.objects.create(game=game, language=snapshot.language, **values)
            continue
        changed = []
        for field, value in values.items():
            if getattr(existing, field) != value:
                setattr(existing, field, value)
                changed.append(field)
        if changed:
            existing.save(update_fields=[*changed, "updated_at"])


def _delete_media_files(names: list[str]) -> None:
    for name in names:
        if not name:
            continue
        try:
            default_storage.delete(name)
        except Exception:  # noqa: BLE001 - cleanup must not break publication
            logger.warning("candidate_asset_cleanup_failed", extra={"name": name}, exc_info=True)


def _materialize_assets(game: Game, version: GameVersion) -> None:
    snapshots = list(version.catalog_assets.all())
    old_assets = list(game.assets.all())
    created: list[GameAsset] = []
    try:
        for snapshot in snapshots:
            data = _verified_asset_bytes(snapshot)
            suffix = Path(snapshot.file.name or "").suffix
            asset = GameAsset.objects.create(
                game=game,
                version=version,
                type=snapshot.type,
                file=ContentFile(
                    data,
                    name=f"{game.technical_id}-{snapshot.id}-{snapshot.type}{suffix}",
                ),
                alt=snapshot.alt,
                sort_order=snapshot.sort_order,
                width=snapshot.width,
                height=snapshot.height,
                bytes=snapshot.bytes,
            )
            created.append(asset)
            try:
                from apps.pipeline.services.importer import _make_public_media

                _make_public_media(asset)
            except Exception:
                logger.warning("candidate_asset_publicize_failed", exc_info=True)
    except Exception:
        # The database transaction will roll back; remove files written for the
        # rows that will not exist after rollback.
        for asset in created:
            if asset.file:
                asset.file.delete(save=False)
        raise
    old_ids = [asset.pk for asset in old_assets]
    old_files = [str(asset.file.name) for asset in old_assets if asset.file and asset.file.name]
    if old_ids:
        GameAsset.objects.filter(pk__in=old_ids).delete()
    if old_files:
        # Never delete the old public tree before the new one is committed.
        transaction.on_commit(functools.partial(_delete_media_files, old_files))


def materialize_version(
    game: Game,
    version: GameVersion,
    candidate: GameVersionCandidate | None,
    *,
    publish_publicly: bool = False,
) -> None:
    """Materialize active rows from a complete snapshot; caller holds locks."""
    catalog = getattr(version, "catalog", None)
    if catalog is None:
        raise MaterializationError("V_SNAPSHOT_MISSING")
    if catalog.legacy_snapshot:
        raise MaterializationError("V_LEGACY_SNAPSHOT_INCOMPLETE")

    values = effective_values(game, version, candidate)
    for field, value in values.items():
        if field != "primary_genre":
            setattr(game, field, value)
    game.primary_genre = values["primary_genre"]

    _materialize_translations(game, version, candidate)

    game.genre_links.all().delete()
    GameGenre.objects.bulk_create(
        [
            GameGenre(game=game, genre=item.genre)
            for item in version.catalog_genres.select_related("genre")
        ],
        ignore_conflicts=True,
    )

    overridden = {str(item) for item in (game.overridden_fields or [])}
    decisions = (
        candidate.conflict_decisions
        if candidate and isinstance(candidate.conflict_decisions, dict)
        else {}
    )
    if (
        "tags" not in overridden
        or decisions.get(candidate_decision_key("game", "tags")) == "accept_package"
    ):
        game.tag_links.all().delete()
        GameTag.objects.bulk_create(
            [GameTag(game=game, tag=item.tag) for item in version.catalog_tags.all()],
            ignore_conflicts=True,
        )
    if (
        "assets" not in overridden
        or decisions.get(candidate_decision_key("game", "assets")) == "accept_package"
    ):
        _materialize_assets(game, version)

    now = timezone.now()
    if game.current_version_id is None:
        game.status = Game.STATUS_PUBLISHED
        if game.published_at is None:
            game.published_at = now
    elif game.status == Game.STATUS_PUBLISHED:
        game.status = Game.STATUS_PUBLISHED
    elif game.status in {Game.STATUS_HIDDEN, Game.STATUS_ARCHIVED} and not publish_publicly:
        pass
    else:
        game.status = Game.STATUS_PUBLISHED
    game.current_version = version
    update_fields = [
        "primary_genre",
        "current_version",
        "status",
        "published_at",
        *GAME_METADATA_FIELDS,
        "updated_at",
    ]
    game.save(update_fields=list(dict.fromkeys(update_fields)))


def record_candidate_state(
    candidate: GameVersionCandidate,
    *,
    before: str,
    after: str,
    actor: Any | None = None,
    ip: str | None = None,
) -> None:
    """Append one candidate state-machine transition to the audit journal."""
    if before == after:
        return
    from apps.crm.models import AdminAuditLog
    from apps.crm.services.audit import record_audit

    record_audit(
        actor=actor,
        action=AdminAuditLog.ACTION_GAME_CANDIDATE_STATE,
        object_type="game",
        object_id=candidate.game_id,
        before={
            "candidate_id": str(candidate.pk),
            "version_id": str(candidate.version_id) if candidate.version_id else None,
            "status": before,
        },
        after={
            "candidate_id": str(candidate.pk),
            "version_id": str(candidate.version_id) if candidate.version_id else None,
            "status": after,
        },
        ip=ip,
    )


def decide_conflict(
    candidate: GameVersionCandidate,
    *,
    key: str,
    decision: str,
    actor: Any | None = None,
    ip: str | None = None,
) -> GameVersionCandidate:
    """Record one CRM conflict decision; re-freeze effective hash."""
    if decision not in {"keep", "accept_package"}:
        raise SnapshotError("V_CANDIDATE_CONFLICT_DECISION_INVALID")
    with transaction.atomic():
        locked = GameVersionCandidate.objects.select_for_update().get(pk=candidate.pk)
        previous_status = locked.status
        if previous_status not in GameVersionCandidate.OPEN_STATUSES:
            raise SnapshotError("V_CANDIDATE_NOT_OPEN")
        conflicts = locked.gate_snapshot.get("conflicts", []) if locked.gate_snapshot else []
        if key not in conflict_keys(conflicts):
            raise SnapshotError("V_CANDIDATE_CONFLICT_UNKNOWN")
        decisions = (
            dict(locked.conflict_decisions) if isinstance(locked.conflict_decisions, dict) else {}
        )
        decisions[key] = decision
        locked.conflict_decisions = decisions
        locked.effective_catalog_hash = (
            effective_catalog_hash(locked.game, locked.version, locked) if locked.version else ""
        )
        if not unresolved_conflicts(locked):
            locked.status = GameVersionCandidate.STATUS_READY
        locked.save(
            update_fields=["conflict_decisions", "effective_catalog_hash", "status", "updated_at"]
        )
        record_candidate_state(
            locked,
            before=previous_status,
            after=locked.status,
            actor=actor,
            ip=ip,
        )
        from apps.crm.models import AdminAuditLog
        from apps.crm.services.audit import record_audit

        record_audit(
            actor=actor,
            action=AdminAuditLog.ACTION_GAME_CANDIDATE_CONFLICT_DECIDED,
            object_type="game",
            object_id=locked.game_id,
            before={"candidate_id": str(locked.id), "decision": None},
            after={
                "candidate_id": str(locked.id),
                "version_id": str(locked.version_id) if locked.version_id else None,
                "key": key,
                "decision": decision,
                "status": locked.status,
            },
            ip=ip,
        )
    return locked


def cancel_candidate(
    candidate: GameVersionCandidate,
    *,
    actor: Any | None = None,
    ip: str | None = None,
) -> GameVersionCandidate:
    with transaction.atomic():
        locked = GameVersionCandidate.objects.select_for_update().get(pk=candidate.pk)
        if locked.status not in GameVersionCandidate.OPEN_STATUSES:
            raise SnapshotError("V_CANDIDATE_NOT_OPEN")
        previous = locked.status
        locked.status = GameVersionCandidate.STATUS_CANCELLED
        locked.terminal_at = timezone.now()
        locked.save(update_fields=["status", "terminal_at", "updated_at"])
        from apps.crm.models import AdminAuditLog
        from apps.crm.services.audit import record_audit

        record_audit(
            actor=actor,
            action=AdminAuditLog.ACTION_GAME_CANDIDATE_CANCELLED,
            object_type="game",
            object_id=locked.game_id,
            before={"candidate_id": str(locked.id), "status": previous},
            after={"candidate_id": str(locked.id), "status": locked.status},
            ip=ip,
        )
    return locked


def promote_candidate_runtime(
    candidate: GameVersionCandidate, version: GameVersion, game: Game
) -> Path:
    """Copy a private candidate runtime into the public store before commit."""
    source = Path(candidate.private_runtime_path) if candidate.private_runtime_path else None
    if source is None or not source.is_dir():
        raise MaterializationError("V_RUNTIME_UNAVAILABLE")
    from django.conf import settings

    from apps.pipeline.services.artifacts import ArtifactError, copy_tree, store_runtime

    work = Path(tempfile.mkdtemp(prefix=".ba-promote-", dir=settings.ZIP_PIPELINE_STORAGE_ROOT))
    staging = work / "package"
    try:
        try:
            copy_tree(source, staging)
        except ArtifactError:
            raise MaterializationError("V_RUNTIME_UNAVAILABLE") from None
        try:
            return store_runtime(
                Path(settings.ZIP_PUBLIC_RUNTIME_ROOT),
                version.runtime_hash,
                staging,
                host_label=game.host_label,
            )
        except ArtifactError:
            raise MaterializationError("V_RUNTIME_UNAVAILABLE") from None
    finally:
        shutil.rmtree(work, ignore_errors=True)


__all__ = [
    "MaterializationError",
    "SnapshotError",
    "candidate_decision_key",
    "catalog_values_from_manifest",
    "conflict_keys",
    "cancel_candidate",
    "create_version_snapshot",
    "decide_conflict",
    "effective_catalog_hash",
    "effective_translation_values",
    "effective_values",
    "materialize_version",
    "promote_candidate_runtime",
    "unresolved_conflicts",
    "verify_snapshot_assets",
]
