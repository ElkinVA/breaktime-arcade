"""Long-lived candidate update record.

Unlike the 7-day ``GameImportDraft`` wizard state, a candidate survives draft
retention and owns the private runtime/asset staging for one GameVersion.
"""

from __future__ import annotations

from typing import Any

from django.db import models
from django.utils import timezone

from apps.core.fields import UUID7
from apps.core.ids import uuid7


class GameVersionCandidate(models.Model):
    STATUS_UPLOADED = "uploaded"
    STATUS_VALIDATED = "validated"
    STATUS_READY = "ready_for_review"
    STATUS_BLOCKED = "blocked"
    STATUS_CANCELLED = "cancelled"
    STATUS_EXPIRED = "expired"
    STATUS_FAILED = "failed"
    STATUS_PUBLISHED = "published"
    STATUS_CHOICES = [
        (STATUS_UPLOADED, "Загружен"),
        (STATUS_VALIDATED, "Проверен"),
        (STATUS_READY, "Готов к проверке"),
        (STATUS_BLOCKED, "Заблокирован"),
        (STATUS_CANCELLED, "Отменён"),
        (STATUS_EXPIRED, "Истёк"),
        (STATUS_FAILED, "Ошибка"),
        (STATUS_PUBLISHED, "Опубликован"),
    ]
    OPEN_STATUSES = (STATUS_UPLOADED, STATUS_VALIDATED, STATUS_READY)
    TERMINAL_STATUSES = (STATUS_CANCELLED, STATUS_EXPIRED, STATUS_FAILED)

    id = models.UUIDField(primary_key=True, default=uuid7, db_default=UUID7(), editable=False)
    game = models.ForeignKey(
        "catalog.Game",
        on_delete=models.CASCADE,
        related_name="version_candidates",
    )
    version = models.OneToOneField(
        "catalog.GameVersion",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="candidate",
    )
    draft = models.ForeignKey(
        "pipeline.GameImportDraft",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="candidates",
    )
    status = models.CharField(
        max_length=24,
        choices=STATUS_CHOICES,
        default=STATUS_UPLOADED,
        db_index=True,
    )
    package_hash = models.CharField(max_length=64, db_index=True)
    runtime_hash = models.CharField(max_length=64, blank=True)
    private_runtime_path = models.CharField(max_length=512, blank=True)
    gate_snapshot = models.JSONField(default=dict, blank=True)
    conflict_decisions = models.JSONField(default=dict, blank=True)
    effective_catalog_hash = models.CharField(max_length=64, blank=True)
    last_error_code = models.CharField(max_length=64, blank=True)
    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="game_version_candidates",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    # The retention clock starts only when the candidate reaches a terminal
    # state. ``updated_at`` is mutable and must not be used for retention.
    terminal_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        db_table = "pipeline_game_version_candidate"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["game"],
                condition=models.Q(status__in=("uploaded", "validated", "ready_for_review")),
                name="uq_open_candidate_per_game",
            )
        ]
        indexes = [
            models.Index(fields=["status", "created_at"], name="pipeline_candidate_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.game_id} {self.status} {str(self.id)[:8]}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Stamp terminal transitions and clear stale stamps on reopen."""
        if self.status in self.TERMINAL_STATUSES and self.terminal_at is None:
            self.terminal_at = timezone.now()
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "terminal_at" not in update_fields:
                kwargs["update_fields"] = [*update_fields, "terminal_at"]
        elif self.status not in self.TERMINAL_STATUSES and self.terminal_at is not None:
            # A reopened candidate must receive a fresh clock if it becomes
            # terminal again; never inherit the previous episode's timestamp.
            self.terminal_at = None
            update_fields = kwargs.get("update_fields")
            if update_fields is not None and "terminal_at" not in update_fields:
                kwargs["update_fields"] = [*update_fields, "terminal_at"]
        super().save(*args, **kwargs)
