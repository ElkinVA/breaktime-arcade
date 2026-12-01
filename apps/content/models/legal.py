"""Versioned legal documents edited by the owner through the CRM (§2.21).

A document is language-neutral and identified by a stable code (``terms`` or
``privacy``). Each version has its own status and its published text is kept
in per-language translations. Publication is the only transition that creates
public content; drafts and archived versions are never served.

The database constraints and triggers are a second line of defence behind the
service layer: a published version may only become archived when a newer
version is published, and its text can no longer be changed or deleted.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.content.services.sanitize import sanitize_html
from apps.core.fields import UUID7, CitextField
from apps.core.ids import uuid7


class LegalDocument(models.Model):
    """Language-neutral legal document identity (Terms, Privacy, ...)."""

    CODE_TERMS = "terms"
    CODE_PRIVACY = "privacy"
    CODE_CHOICES = [
        (CODE_TERMS, "Terms of Use"),
        (CODE_PRIVACY, "Privacy Policy"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid7, db_default=UUID7(), editable=False)
    code = CitextField(max_length=32, unique=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "content_legal_document"
        ordering = ["code"]
        verbose_name = "Юридический документ"
        verbose_name_plural = "Юридические документы"

    def __str__(self) -> str:
        return str(self.code)


class LegalDocumentVersion(models.Model):
    """One immutable-after-publication version of a legal document."""

    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_ARCHIVED = "archived"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Черновик"),
        (STATUS_PUBLISHED, "Опубликована"),
        (STATUS_ARCHIVED, "Архив"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid7, db_default=UUID7(), editable=False)
    document = models.ForeignKey(
        LegalDocument,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    version = models.CharField(max_length=32)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_DRAFT,
        db_index=True,
    )
    effective_date = models.DateField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "content_legal_document_version"
        ordering = ["document", "-created_at", "version"]
        verbose_name = "Версия юридического документа"
        verbose_name_plural = "Версии юридических документов"
        constraints = [
            models.UniqueConstraint(
                fields=["document", "version"],
                name="uq_legal_document_version",
            ),
            models.UniqueConstraint(
                fields=["document"],
                condition=Q(status="published"),
                name="uq_legal_one_published_version",
            ),
            models.CheckConstraint(
                condition=Q(version__regex=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
                & ~Q(version__iexact="draft"),
                name="ck_legal_version_label",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="draft", published_at__isnull=True)
                    | (Q(status__in=["published", "archived"]) & Q(published_at__isnull=False))
                ),
                name="ck_legal_version_publication_state",
            ),
        ]
        indexes = [
            models.Index(fields=["document", "status"], name="ix_legal_version_status"),
            models.Index(fields=["version"], name="ix_legal_version_label"),
        ]

    def __str__(self) -> str:
        return f"{self.document_id}:{self.version}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Keep published/archived versions immutable at the model layer."""
        if self.pk is not None:
            previous = (
                type(self)
                .objects.filter(pk=self.pk)
                .only(
                    "status",
                    "document_id",
                    "version",
                    "effective_date",
                    "published_at",
                    "published_by_id",
                    "created_by_id",
                )
                .first()
            )
            if previous is not None and previous.status != self.STATUS_DRAFT:
                changed = (
                    previous.document_id != self.document_id
                    or previous.version != self.version
                    or previous.effective_date != self.effective_date
                    or previous.published_at != self.published_at
                    or previous.published_by_id != self.published_by_id
                    or previous.created_by_id != self.created_by_id
                )
                archive_transition = (
                    previous.status == self.STATUS_PUBLISHED and self.status == self.STATUS_ARCHIVED
                )
                unchanged_status = self.status == previous.status
                if changed or not (archive_transition or unchanged_status):
                    raise ValidationError(
                        "Опубликованная версия юридического документа неизменяема."
                    )
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        if self.status != self.STATUS_DRAFT:
            raise ValidationError("Опубликованную версию юридического документа нельзя удалить.")
        return super().delete(*args, **kwargs)


class LegalDocumentVersionTranslation(models.Model):
    """Localized title and sanitized body of one legal document version."""

    id = models.UUIDField(primary_key=True, default=uuid7, db_default=UUID7(), editable=False)
    version = models.ForeignKey(
        LegalDocumentVersion,
        on_delete=models.CASCADE,
        related_name="translations",
    )
    language = models.ForeignKey(
        "i18n.Language",
        on_delete=models.CASCADE,
        related_name="content_legal_translations",
    )
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "content_legal_document_version_translation"
        ordering = ["version", "language__sort_order", "language__code"]
        verbose_name = "Перевод версии юридического документа"
        verbose_name_plural = "Переводы версий юридических документов"
        constraints = [
            models.UniqueConstraint(
                fields=["version", "language"],
                name="uq_legal_version_translation",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.version_id} [{self.language_id}]"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Only draft versions are editable; bodies are always sanitized."""
        if self.version_id and self._parent_status() != LegalDocumentVersion.STATUS_DRAFT:
            raise ValidationError(
                "Перевод опубликованной версии юридического документа неизменяем."
            )
        self.body = sanitize_html(self.body)
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        if self.version_id and self._parent_status() != LegalDocumentVersion.STATUS_DRAFT:
            raise ValidationError(
                "Перевод опубликованной версии юридического документа нельзя удалить."
            )
        return super().delete(*args, **kwargs)

    def _parent_status(self) -> str | None:
        if not self.version_id:
            return None
        return (
            LegalDocumentVersion.objects.filter(pk=self.version_id)
            .values_list("status", flat=True)
            .first()
        )


__all__ = [
    "LegalDocument",
    "LegalDocumentVersion",
    "LegalDocumentVersionTranslation",
]
