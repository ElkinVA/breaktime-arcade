"""Version-bound publication requests, independent of the short-lived wizard."""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.fields import UUID7
from apps.core.ids import uuid7


class GameScheduledPublication(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Запланирована"
        RUNNING = "running", "Выполняется"
        PUBLISHED = "published", "Опубликована"
        CANCELLED = "cancelled", "Отменена"
        FAILED = "failed", "Ошибка"
        EXPIRED = "expired", "Срок истёк"

    id = models.UUIDField(primary_key=True, default=uuid7, db_default=UUID7(), editable=False)
    game = models.ForeignKey(
        "catalog.Game", on_delete=models.PROTECT, related_name="publication_schedules"
    )
    # Cancelled candidates are removed by the existing seven-day retention job.
    # Preserve the original ID in gate_snapshot and never substitute another version.
    target_version = models.ForeignKey(
        "catalog.GameVersion", null=True, on_delete=models.SET_NULL, related_name="+"
    )
    expected_current_version_id = models.UUIDField(null=True)
    expected_game_status = models.CharField(max_length=16)
    expected_leaderboard_epoch = models.PositiveIntegerField()
    epoch_decision = models.CharField(max_length=16, blank=True)
    gate_snapshot = models.JSONField()
    publish_at = models.DateTimeField()
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    idempotency_key = models.UUIDField(unique=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    claim_id = models.UUIDField(null=True)
    claim_expires_at = models.DateTimeField(null=True)
    next_attempt_at = models.DateTimeField(null=True)
    result_reason = models.CharField(max_length=96, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["finished_at"],
                condition=Q(status__in=["failed", "expired"]),
                name="ix_schedule_recent_failure",
            ),
            models.Index(fields=["status", "publish_at"], name="ix_game_publish_due"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["game"],
                condition=Q(status__in=["pending", "running"]),
                name="uq_game_open_schedule",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="running", claim_id__isnull=False, claim_expires_at__isnull=False)
                    | Q(
                        status__in=["pending", "published", "cancelled", "failed", "expired"],
                        claim_id__isnull=True,
                        claim_expires_at__isnull=True,
                    )
                ),
                name="ck_game_schedule_claim",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.game_id} · {self.publish_at.isoformat()} · {self.status}"
