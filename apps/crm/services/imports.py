"""CRM glue for the game import wizard (§2.14.4–§2.14.7).

The existing pipeline service owns intake, validation, diff computation and
idempotent import. This module only adapts its persisted draft for the wizard:
the upload entry point, the diff projection and the publish-readiness view.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from apps.accounts.models import User
from apps.catalog.models import Game, GameVersion
from apps.pipeline.models import GameImportDraft, GameVersionCandidate
from apps.pipeline.services.importer import ImportResult, import_package
from apps.pipeline.services.publishing import (
    autotest_passed,
    current_score_rules,
    score_rules,
    score_rules_changed,
)
from apps.pipeline.services.review import (
    ManualReviewEvidence,
    inspect_manual_review,
)
from apps.pipeline.services.snapshot import unresolved_conflicts


def upload_package(
    data: bytes,
    *,
    original_filename: str = "",
    created_by: User | None = None,
    target_game: Game | None = None,
) -> ImportResult:
    """Run the shared ZIP pipeline exactly as the public entry point does."""
    return import_package(
        data,
        original_filename=original_filename[:255],
        created_by=created_by,
        target_game=target_game,
    )


def get_draft(draft_id: UUID) -> GameImportDraft | None:
    return GameImportDraft.objects.select_related("game", "version").filter(pk=draft_id).first()


def _display(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    except TypeError, ValueError:
        return str(value)


def _conflict_items(draft: GameImportDraft) -> list[Any]:
    conflicts = draft.conflicts
    if isinstance(conflicts, list) and conflicts:
        return conflicts
    report = draft.import_report
    if isinstance(report, dict):
        stored = report.get("conflicts")
        if isinstance(stored, list):
            return stored
    return []


def build_diff(draft: GameImportDraft) -> list[dict[str, str]]:
    """Project persisted import conflicts into table rows.

    Overridden CRM fields keep their value; the package value is shown as the
    incoming side together with the resolution recorded by the importer.
    """
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in _conflict_items(draft):
        if not isinstance(item, dict):
            continue
        scope = str(item.get("scope") or "")
        field = str(item.get("field") or "")
        key = (scope, field)
        if key in seen:
            continue
        seen.add(key)
        rows.append(
            {
                "scope": scope,
                "field": field,
                "key": f"{scope}:{field}" if field else f"{scope}:",
                "current": _display(item.get("current")),
                "incoming": _display(item.get("incoming")),
                "resolution": str(item.get("resolution") or "keep"),
            }
        )
    return rows


def updated_fields(draft: GameImportDraft) -> list[str]:
    report = draft.import_report
    if not isinstance(report, dict):
        return []
    fields = report.get("updated_fields")
    if not isinstance(fields, list):
        return []
    return [str(field) for field in fields]


def _version_blockers(version: GameVersion) -> int:
    report = version.validation_report or {}
    summary = report.get("summary") if isinstance(report, dict) else None
    if isinstance(summary, dict):
        value = summary.get("blocker", 0)
        if isinstance(value, int):
            return value
    return 0 if report.get("ok", True) else 1


def _autotest_passed(version: GameVersion) -> bool:
    return autotest_passed(version)


@dataclass(frozen=True, slots=True)
class PublishReadiness:
    """Everything steps 4–5 need to decide whether publishing is offered."""

    ready: bool
    reasons: tuple[str, ...]
    blockers: int
    autotest_passed: bool
    is_current: bool
    version: GameVersion | None
    manual_review: ManualReviewEvidence | None
    manual_review_required: bool
    manual_review_invalid: bool
    epoch_decision_required: bool
    score_rules_before: tuple[str, int] | None
    score_rules_after: tuple[str, int] | None
    # Snapshot for the publish form's expected-state token. The service always
    # re-reads the locked Game row; these values are not trusted by themselves.
    current_version_id: str | None
    leaderboard_epoch: int
    candidate_status: str = ""
    unresolved_conflicts: tuple[str, ...] = ()

    @property
    def manual_review_complete(self) -> bool:
        return self.manual_review is not None


def publish_readiness(draft: GameImportDraft) -> PublishReadiness:
    version = draft.version
    game = draft.game
    if version is None or game is None:
        return PublishReadiness(
            ready=False,
            reasons=("Версия ещё не импортирована.",),
            blockers=0,
            autotest_passed=False,
            is_current=False,
            version=None,
            manual_review=None,
            manual_review_required=False,
            manual_review_invalid=False,
            epoch_decision_required=False,
            score_rules_before=None,
            score_rules_after=None,
            current_version_id=None,
            leaderboard_epoch=0,
        )
    blockers = _version_blockers(version)
    autotest_passed = _autotest_passed(version)
    is_current = game.current_version_id == version.id
    inspection = inspect_manual_review(version)
    first_publication = game.current_version_id is None
    manual_review_invalid = first_publication and inspection.invalid
    manual_review_required = (
        first_publication and inspection.evidence is None and not manual_review_invalid
    )
    candidate = GameVersionCandidate.objects.filter(version=version).first()
    candidate_status = candidate.status if candidate is not None else ""
    pending_conflicts = tuple(sorted(unresolved_conflicts(candidate))) if candidate else ()
    rules_before = current_score_rules(game) if game.current_version_id is not None else None
    rules_after = score_rules(version)
    epoch_required = score_rules_changed(game, version)
    reasons: list[str] = []
    if blockers:
        reasons.append(f"Валидация содержит блокирующие ошибки: {blockers}.")
    if not autotest_passed:
        reasons.append("Автотест версии не пройден.")
    if manual_review_invalid:
        reasons.append(
            "Историческое подтверждение ручной проверки некорректно; публикация заблокирована."
        )
    elif manual_review_required:
        reasons.append("Первая версия не прошла обязательную ручную проверку.")
    if is_current:
        reasons.append("Эта версия уже опубликована.")
    if candidate is not None and candidate.status != GameVersionCandidate.STATUS_READY:
        reasons.append("Кандидат не готов: разрешите конфликты и проверьте статус.")
    if pending_conflicts:
        reasons.append("Есть неразрешённые конфликты кандидата.")
    return PublishReadiness(
        ready=not reasons,
        reasons=tuple(reasons),
        blockers=blockers,
        autotest_passed=autotest_passed,
        is_current=is_current,
        version=version,
        manual_review=inspection.evidence,
        manual_review_required=manual_review_required,
        manual_review_invalid=manual_review_invalid,
        epoch_decision_required=epoch_required,
        score_rules_before=rules_before,
        score_rules_after=rules_after,
        current_version_id=(str(game.current_version_id) if game.current_version_id else None),
        leaderboard_epoch=game.leaderboard_epoch,
        candidate_status=candidate_status,
        unresolved_conflicts=pending_conflicts,
    )
