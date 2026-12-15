"""Durable CRM audit trail (§2.16.1, §2.22 ``AdminAuditLog``).

Privileged operations (staff role/status changes, publication and rollback)
are appended here with actor, target, action and timestamp. Rows are
append-only: model-level guards reject mutation and a PostgreSQL trigger
forbids UPDATE/DELETE, except for the ``ON DELETE SET NULL`` action performed
when the actor account itself is deleted.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import models


class AdminAuditLog(models.Model):
    """Append-only record of a privileged CRM action."""

    ACTION_STAFF_ROLE_CHANGED = "staff.role_changed"
    ACTION_STAFF_ACTIVATED = "staff.activated"
    ACTION_STAFF_DEACTIVATED = "staff.deactivated"
    ACTION_GAME_HOST_RESERVED_CHANGED = "game.host_reservation_changed"
    ACTION_GAME_PUBLISHED = "game.published"
    ACTION_GAME_ROLLED_BACK = "game.rolled_back"
    ACTION_GAME_MANUAL_REVIEWED = "game.manual_reviewed"
    ACTION_GAME_EPOCH_DECISION = "game.epoch_decision"
    ACTION_GAME_CANDIDATE_CONFLICT_DECIDED = "game.candidate_conflict_decided"
    ACTION_GAME_CANDIDATE_CANCELLED = "game.candidate_cancelled"
    ACTION_GAME_CANDIDATE_PUBLISHED = "game.candidate_published"
    ACTION_GAME_CANDIDATE_STATE = "game.candidate_state"
    ACTION_GAME_CANDIDATE_CLEANED = "game.candidate_cleaned"
    ACTION_RATING_HIDDEN = "rating.hidden"
    ACTION_RATING_RESTORED = "rating.restored"
    ACTION_COMPLAINT_ASSIGNED = "complaint.assigned"
    ACTION_COMPLAINT_RESOLVED = "complaint.resolved"
    ACTION_COMPLAINT_REJECTED = "complaint.rejected"
    ACTION_TRANSLATION_PUBLISHED = "content.translation_published"
    ACTION_TRANSLATION_DRAFTS_IMPORTED = "content.translation_drafts_imported"
    ACTION_PAGE_PUBLISHED = "content.page_published"
    ACTION_LEGAL_VERSION_PUBLISHED = "content.legal_version_published"
    ACTION_USER_BLOCKED = "user.blocked"
    ACTION_USER_UNBLOCKED = "user.unblocked"
    ACTION_USER_DELETION_REQUESTED = "user.deletion_requested"
    ACTION_USER_DELETED = "user.deleted"
    ACTION_GENRE_CREATED = "genre.created"
    ACTION_GENRE_UPDATED = "genre.updated"
    ACTION_GENRE_DELETED = "genre.deleted"
    ACTION_TAG_CREATED = "tag.created"
    ACTION_TAG_UPDATED = "tag.updated"
    ACTION_TAG_DELETED = "tag.deleted"

    ACTION_SCHEDULE_CREATED = "game.schedule_created"
    ACTION_SCHEDULE_STARTED = "game.schedule_started"
    ACTION_SCHEDULE_CANCELLED = "game.schedule_cancelled"
    ACTION_SCHEDULE_FAILED = "game.schedule_failed"
    ACTION_SCHEDULE_RETRIED = "game.schedule_retried"
    ACTION_SCHEDULE_PUBLISHED = "game.schedule_published"
    ACTION_SCHEDULE_EXPIRED = "game.schedule_expired"
    ACTION_CHOICES = [
        (ACTION_GAME_HOST_RESERVED_CHANGED, "Изменение резерва имени игрового хоста"),
        (ACTION_SCHEDULE_EXPIRED, "Истечение срока публикации по расписанию"),
        (ACTION_SCHEDULE_PUBLISHED, "Выпуск публикации по расписанию"),
        (ACTION_SCHEDULE_RETRIED, "Повтор публикации по расписанию"),
        (ACTION_SCHEDULE_FAILED, "Ошибка публикации по расписанию"),
        (ACTION_SCHEDULE_CANCELLED, "Отмена публикации по расписанию"),
        (ACTION_SCHEDULE_STARTED, "Запуск публикации по расписанию"),
        (ACTION_SCHEDULE_CREATED, "Создание публикации по расписанию"),
        (ACTION_STAFF_ROLE_CHANGED, "Смена роли сотрудника"),
        (ACTION_STAFF_ACTIVATED, "Активация сотрудника"),
        (ACTION_STAFF_DEACTIVATED, "Деактивация сотрудника"),
        (ACTION_GAME_PUBLISHED, "Публикация версии"),
        (ACTION_GAME_ROLLED_BACK, "Откат версии"),
        (ACTION_GAME_MANUAL_REVIEWED, "Ручная проверка первой версии"),
        (ACTION_GAME_EPOCH_DECISION, "Решение об эпохе рекордов"),
        (ACTION_GAME_CANDIDATE_CONFLICT_DECIDED, "Решение по конфликту кандидата"),
        (ACTION_GAME_CANDIDATE_CANCELLED, "Отмена кандидата"),
        (ACTION_GAME_CANDIDATE_PUBLISHED, "Публикация кандидата"),
        (ACTION_GAME_CANDIDATE_STATE, "Смена состояния кандидата"),
        (ACTION_GAME_CANDIDATE_CLEANED, "Очистка кандидата"),
        (ACTION_RATING_HIDDEN, "Скрытие оценки"),
        (ACTION_RATING_RESTORED, "Восстановление оценки"),
        (ACTION_COMPLAINT_ASSIGNED, "Назначение жалобы"),
        (ACTION_COMPLAINT_RESOLVED, "Решение по жалобе"),
        (ACTION_COMPLAINT_REJECTED, "Отклонение жалобы"),
        (ACTION_TRANSLATION_PUBLISHED, "Публикация перевода"),
        (ACTION_TRANSLATION_DRAFTS_IMPORTED, "Импорт черновиков перевода"),
        (ACTION_PAGE_PUBLISHED, "Публикация контентной страницы"),
        (ACTION_LEGAL_VERSION_PUBLISHED, "Публикация версии юридического документа"),
        (ACTION_USER_BLOCKED, "Блокировка аккаунта"),
        (ACTION_USER_UNBLOCKED, "Разблокировка аккаунта"),
        (ACTION_USER_DELETION_REQUESTED, "Запрос удаления аккаунта"),
        (ACTION_USER_DELETED, "Удаление аккаунта"),
        (ACTION_GENRE_CREATED, "Создание жанра"),
        (ACTION_GENRE_UPDATED, "Изменение жанра"),
        (ACTION_GENRE_DELETED, "Удаление жанра"),
        (ACTION_TAG_CREATED, "Создание тега"),
        (ACTION_TAG_UPDATED, "Изменение тега"),
        (ACTION_TAG_DELETED, "Удаление тега"),
    ]

    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="crm_audit_events",
    )
    action = models.CharField(max_length=64, choices=ACTION_CHOICES)
    object_type = models.CharField(max_length=64, blank=True)
    object_id = models.UUIDField(null=True, blank=True)
    before_data = models.JSONField(null=True, blank=True)
    after_data = models.JSONField(null=True, blank=True)
    reason = models.TextField(blank=True)
    ip_hash = models.CharField(max_length=64, blank=True)

    class Meta:
        db_table = "admin_audit_log"
        ordering = ["-created_at", "-id"]
        verbose_name = "Запись аудита CRM"
        verbose_name_plural = "Журнал аудита CRM"
        indexes = [
            models.Index(fields=["action", "created_at"], name="ix_audit_action_created"),
            models.Index(fields=["object_type", "object_id"], name="ix_audit_object"),
        ]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action} {self.object_type}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Only allow inserting a new row."""
        if self.pk is not None and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError("Запись аудита неизменяема.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        raise ValidationError("Запись аудита нельзя удалить.")


__all__ = ["AdminAuditLog"]
