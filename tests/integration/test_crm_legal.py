from __future__ import annotations

import pytest
from django.core.cache import caches
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone
from tests.integration.legal_helpers import draft_version

from apps.accounts.models import StaffRole, User
from apps.content.models import (
    LegalDocument,
    LegalDocumentVersion,
    LegalDocumentVersionTranslation,
)
from apps.crm.models import AdminAuditLog
from apps.i18n.models import Language

PASSWORD = "correct horse battery staple"
LOCMEM_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "throttle": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}


@pytest.fixture(autouse=True)
def locmem_cache():
    with override_settings(CACHES=LOCMEM_CACHES):
        caches["default"].clear()
        caches["throttle"].clear()
        yield
        caches["default"].clear()
        caches["throttle"].clear()


def _staff(login: str, role: str) -> User:
    user = User.objects.create_user(
        login=login,
        password=PASSWORD,
        is_staff=True,
        crm_role=role,
    )
    User.objects.filter(pk=user.pk).update(totp_confirmed_at=timezone.now())
    user.refresh_from_db()
    return user


def _client(user: User) -> Client:
    client = Client()
    client.force_login(user)
    session = client.session
    session["ba_2fa_verified"] = True
    session.save()
    return client


def _elevate(client: Client) -> None:
    session = client.session
    session["crm_step_up_at"] = timezone.now().isoformat()
    session.save()


@pytest.mark.django_db
@override_settings(TERMS_VERSION="crm-v1", PRIVACY_VERSION="crm-p1")
def test_owner_publishes_with_step_up_and_audit() -> None:
    document, draft = draft_version("terms", "crm-v1")
    owner = _staff("legal_owner", StaffRole.OWNER)
    client = _client(owner)

    listing = client.get(reverse("crm:legal_documents"))
    detail = client.get(reverse("crm:legal_document", args=[document.id]))
    assert listing.status_code == 200
    assert detail.status_code == 200
    assert 'data-testid="crm-legal-versions-table"' in detail.content.decode()

    no_step_up = client.post(reverse("crm:legal_version_publish", args=[draft.id]))
    assert no_step_up.status_code == 302
    assert no_step_up.url.startswith(reverse("crm:step_up"))
    draft.refresh_from_db()
    assert draft.status == LegalDocumentVersion.STATUS_DRAFT
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_LEGAL_VERSION_PUBLISHED
    ).exists()

    _elevate(client)
    published = client.post(reverse("crm:legal_version_publish", args=[draft.id]))

    assert published.status_code == 302
    draft.refresh_from_db()
    assert draft.status == LegalDocumentVersion.STATUS_PUBLISHED
    audit = AdminAuditLog.objects.get(action=AdminAuditLog.ACTION_LEGAL_VERSION_PUBLISHED)
    assert audit.actor_id == owner.id
    assert audit.object_id == draft.id
    assert audit.after_data["version"] == "crm-v1"


@pytest.mark.django_db
@override_settings(TERMS_VERSION="crm-v1", PRIVACY_VERSION="crm-p1")
def test_editor_can_draft_but_cannot_publish() -> None:
    document, draft = draft_version("terms", "editor-v1")
    editor = _staff("legal_editor", StaffRole.EDITOR)
    client = _client(editor)
    _elevate(client)

    assert client.get(reverse("crm:legal_document", args=[document.id])).status_code == 200
    version_page = client.get(reverse("crm:legal_version", args=[draft.id]))
    assert version_page.status_code == 200
    version_body = version_page.content.decode()
    assert 'data-testid="crm-legal-preview"' in version_body
    assert 'data-testid="crm-legal-coverage-row"' in version_body

    denied = client.post(reverse("crm:legal_version_publish", args=[draft.id]))

    assert denied.status_code == 403
    draft.refresh_from_db()
    assert draft.status == LegalDocumentVersion.STATUS_DRAFT
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_LEGAL_VERSION_PUBLISHED
    ).exists()

    en = Language.objects.get(code="en")
    saved = client.post(
        reverse("crm:legal_version", args=[draft.id]),
        {"language": str(en.id), "title": "Edited", "body": "<p>Edited body</p>"},
    )
    assert saved.status_code == 302
    translation = draft.translations.get(language=en)
    assert translation.title == "Edited"
    assert translation.body == "<p>Edited body</p>"


@pytest.mark.django_db
@override_settings(TERMS_VERSION="crm-v1", PRIVACY_VERSION="crm-p1")
def test_draft_creation_requires_step_up() -> None:
    document, _ = LegalDocument.objects.get_or_create(code="terms", defaults={"is_active": True})
    editor = _staff("legal_draft_editor", StaffRole.EDITOR)
    client = _client(editor)

    blocked = client.post(
        reverse("crm:legal_document", args=[document.id]),
        {"version": "draft-ui-v1"},
    )
    assert blocked.status_code == 302
    assert blocked.url.startswith(reverse("crm:step_up"))
    assert not LegalDocumentVersion.objects.filter(version="draft-ui-v1").exists()

    _elevate(client)
    created = client.post(
        reverse("crm:legal_document", args=[document.id]),
        {"version": "draft-ui-v1"},
    )
    assert created.status_code == 302
    assert LegalDocumentVersion.objects.filter(
        document=document,
        version="draft-ui-v1",
        status=LegalDocumentVersion.STATUS_DRAFT,
    ).exists()


@pytest.mark.django_db
@override_settings(TERMS_VERSION="crm-v1", PRIVACY_VERSION="crm-p1")
def test_published_version_cannot_be_edited_through_crm() -> None:
    document, draft = draft_version("terms", "locked-v1")
    owner = _staff("legal_lock_owner", StaffRole.OWNER)
    client = _client(owner)
    _elevate(client)
    assert client.post(reverse("crm:legal_version_publish", args=[draft.id])).status_code == 302
    draft.refresh_from_db()
    assert draft.status == LegalDocumentVersion.STATUS_PUBLISHED
    en = Language.objects.get(code="en")
    before = draft.translations.get(language=en).body

    response = client.post(
        reverse("crm:legal_version", args=[draft.id]),
        {"language": str(en.id), "title": "Changed", "body": "<p>Changed</p>"},
    )

    assert response.status_code == 302
    draft.refresh_from_db()
    translation = draft.translations.get(language=en)
    assert translation.body == before
    assert translation.title != "Changed"


@pytest.mark.django_db
@override_settings(TERMS_VERSION="crm-v1", PRIVACY_VERSION="crm-p1")
def test_publish_requires_full_language_coverage() -> None:
    document = draft_version("terms", "coverage-v1")[0]
    draft = LegalDocumentVersion.objects.create(
        document=document,
        version="coverage-draft",
        status=LegalDocumentVersion.STATUS_DRAFT,
    )
    en = Language.objects.get(code="en")
    LegalDocumentVersionTranslation.objects.create(
        version=draft,
        language=en,
        title="Only English",
        body="<p>Only English</p>",
    )
    owner = _staff("legal_coverage_owner", StaffRole.OWNER)
    client = _client(owner)
    _elevate(client)

    response = client.post(reverse("crm:legal_version_publish", args=[draft.id]))

    assert response.status_code == 302
    draft.refresh_from_db()
    assert draft.status == LegalDocumentVersion.STATUS_DRAFT
    assert not AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_LEGAL_VERSION_PUBLISHED
    ).exists()


@pytest.mark.django_db
@override_settings(TERMS_VERSION="crm-v1", PRIVACY_VERSION="crm-p1")
def test_publish_requires_csrf() -> None:
    _document, draft = draft_version("terms", "csrf-v1")
    owner = _staff("legal_csrf_owner", StaffRole.OWNER)
    client = Client(enforce_csrf_checks=True)
    client.force_login(owner)
    session = client.session
    session["ba_2fa_verified"] = True
    session["crm_step_up_at"] = timezone.now().isoformat()
    session.save()

    response = client.post(reverse("crm:legal_version_publish", args=[draft.id]))

    assert response.status_code == 403
    draft.refresh_from_db()
    assert draft.status == LegalDocumentVersion.STATUS_DRAFT


@pytest.mark.django_db
@override_settings(TERMS_VERSION="settings-v1", PRIVACY_VERSION="settings-p1")
def test_settings_mismatch_is_visible_in_crm() -> None:
    draft_version("terms", "actual-v1")
    owner = _staff("legal_settings_owner", StaffRole.OWNER)
    client = _client(owner)

    response = client.get(reverse("crm:legal_documents"))

    assert response.status_code == 200
    body = response.content.decode()
    assert "не совпадает" in body
    assert "settings-v1" in body


@pytest.mark.django_db
def test_non_content_roles_cannot_reach_legal_overview() -> None:
    observer = _staff("legal_observer", StaffRole.OBSERVER)
    moderator = _staff("legal_moderator", StaffRole.MODERATOR)

    assert _client(observer).get(reverse("crm:legal_documents")).status_code == 403
    assert _client(moderator).get(reverse("crm:legal_documents")).status_code == 403


@pytest.mark.django_db
def test_selecting_missing_language_opens_empty_translation() -> None:
    en = Language.objects.get(code="en")
    ru = Language.objects.get(code="ru")
    _, draft = draft_version("terms", "translation-v1", languages=[en])
    client = _client(_staff("translation_editor", StaffRole.EDITOR))
    _elevate(client)
    url = reverse("crm:legal_version", args=[draft.id])
    page = client.get(url, {"language": "ru"})
    assert page.context["translation"] is None
    assert page.context["form"].initial["language"] == ru.pk
    assert page.context["form"].initial["body"] == ""
    saved = client.post(url, {"language": str(ru.pk), "title": "Условия", "body": "Условия игры"})
    assert saved.status_code == 302
    assert draft.translations.get(language=ru).body == "Условия игры"
    assert draft.translations.get(language=en).title == "Test terms (en)"


@pytest.mark.django_db
def test_publication_rolls_back_if_audit_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from django.db import DatabaseError
    from tests.integration.legal_helpers import publish_version

    def fail_audit(**kwargs: object) -> None:
        raise DatabaseError("audit unavailable")

    _, live = publish_version("terms", "live-v1")
    _, draft = draft_version("terms", "draft-v2")
    client = _client(_staff("audit_owner", StaffRole.OWNER))
    _elevate(client)
    monkeypatch.setattr("apps.crm.views.record_audit", fail_audit)
    response = client.post(reverse("crm:legal_version_publish", args=[draft.pk]))
    assert response.status_code == 302
    live.refresh_from_db()
    draft.refresh_from_db()
    assert live.status == LegalDocumentVersion.STATUS_PUBLISHED
    assert draft.status == LegalDocumentVersion.STATUS_DRAFT
    assert draft.published_at is None
