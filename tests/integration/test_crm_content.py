"""CRM localization/content editing, sanitisation and cache invalidation."""

from __future__ import annotations

import pytest
from django.core.cache import cache, caches
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import StaffRole, User
from apps.content.models import ContentPage
from apps.content.services.pages import get_cached_page, page_cache_key
from apps.i18n.models import Language, TranslationEntry
from apps.i18n.services.dictionary import CACHE_KEY as DICTIONARY_KEY
from apps.i18n.services.dictionary import get_dictionary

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


def _source(namespace: str, key: str, value: str) -> TranslationEntry:
    return TranslationEntry.objects.create(
        namespace=namespace,
        key=key,
        language=Language.objects.get(code="en"),
        value=value,
        status=TranslationEntry.STATUS_PUBLISHED,
    )


@pytest.mark.django_db
def test_translation_publish_requires_step_up_and_invalidates_cache(
    django_capture_on_commit_callbacks,
) -> None:
    ru = Language.objects.get(code="ru")
    _source("catalog", "greeting", "Hello {name}")
    # Warm the published dictionary cache before the edit.
    assert "greeting" not in get_dictionary(ru).get("catalog", {})
    assert cache.get(DICTIONARY_KEY.format(code="ru")) is not None

    editor = _staff("content_editor", StaffRole.EDITOR)
    client = _client(editor)

    blocked = client.post(
        reverse("crm:content_translation_new"),
        {
            "namespace": "catalog",
            "key": "greeting",
            "language": str(ru.id),
            "value": "Привет {name}",
            "status": TranslationEntry.STATUS_PUBLISHED,
        },
    )
    assert blocked.status_code == 302
    assert blocked.url.startswith(reverse("crm:step_up"))
    assert not TranslationEntry.objects.filter(
        language=ru, namespace="catalog", key="greeting"
    ).exists()

    _elevate(client)
    with django_capture_on_commit_callbacks(execute=True):
        created = client.post(
            reverse("crm:content_translation_new"),
            {
                "namespace": "catalog",
                "key": "greeting",
                "language": str(ru.id),
                "value": "Привет {name}",
                "status": TranslationEntry.STATUS_PUBLISHED,
            },
        )
    assert created.status_code == 302
    entry = TranslationEntry.objects.get(language=ru, namespace="catalog", key="greeting")
    assert entry.status == TranslationEntry.STATUS_PUBLISHED
    assert entry.updated_by_id == editor.id
    assert cache.get(DICTIONARY_KEY.format(code="ru")) is None
    assert get_dictionary(ru)["catalog"]["greeting"] == "Привет {name}"

    # A placeholder mismatch must never replace the published copy.
    invalid = client.post(
        reverse("crm:content_translation", args=[entry.id]),
        {
            "value": "Привет {other}",
            "status": TranslationEntry.STATUS_PUBLISHED,
        },
    )
    assert invalid.status_code == 200
    entry.refresh_from_db()
    assert entry.value == "Привет {name}"
    assert entry.status == TranslationEntry.STATUS_PUBLISHED

    # HTML in interface strings is rejected for the same reason.
    html_attempt = client.post(
        reverse("crm:content_translation", args=[entry.id]),
        {
            "value": "<script>alert(1)</script>",
            "status": TranslationEntry.STATUS_PUBLISHED,
        },
    )
    assert html_attempt.status_code == 200
    entry.refresh_from_db()
    assert entry.value == "Привет {name}"

    with django_capture_on_commit_callbacks(execute=True):
        updated = client.post(
            reverse("crm:content_translation", args=[entry.id]),
            {
                "value": "Здравствуй {name}",
                "status": TranslationEntry.STATUS_PUBLISHED,
            },
        )
    assert updated.status_code == 302
    assert cache.get(DICTIONARY_KEY.format(code="ru")) is None
    assert get_dictionary(ru)["catalog"]["greeting"] == "Здравствуй {name}"


@pytest.mark.django_db
def test_translation_values_are_escaped_in_the_crm() -> None:
    ru = Language.objects.get(code="ru")
    TranslationEntry.objects.create(
        namespace="catalog",
        key="unsafe_value",
        language=ru,
        value="<b>bold</b>",
        status=TranslationEntry.STATUS_PUBLISHED,
    )
    editor = _staff("escaping_editor", StaffRole.EDITOR)
    client = _client(editor)

    response = client.get(reverse("crm:content_translations"), {"q": "unsafe_value"})

    assert response.status_code == 200
    body = response.content.decode()
    assert "&lt;b&gt;bold&lt;/b&gt;" in body
    assert "<b>bold</b>" not in body


@pytest.mark.django_db
def test_content_page_sanitises_publishes_and_invalidates_cache(
    django_capture_on_commit_callbacks,
) -> None:
    en = Language.objects.get(code="en")
    editor = _staff("page_editor", StaffRole.EDITOR)
    client = _client(editor)

    blocked = client.post(reverse("crm:content_page_new"), {"slug": "about"})
    assert blocked.status_code == 302
    assert blocked.url.startswith(reverse("crm:step_up"))
    assert ContentPage.objects.count() == 0

    _elevate(client)
    with django_capture_on_commit_callbacks(execute=True):
        created = client.post(reverse("crm:content_page_new"), {"slug": "about"})
    assert created.status_code == 302
    page = ContentPage.objects.get(slug="about")

    unsafe_body = (
        '<p onclick="evil()">Hello</p>'
        "<script>alert(1)</script>"
        '<a href="javascript:alert(1)">link</a>'
        "<strong>ok</strong>"
    )
    with django_capture_on_commit_callbacks(execute=True):
        saved = client.post(
            reverse("crm:content_page", args=[page.id]),
            {
                "action": "save_translation",
                "language": str(en.id),
                "title": "About",
                "body": unsafe_body,
                "seo_title": "About",
                "seo_description": "About page",
            },
        )
    assert saved.status_code == 302
    translation = page.translations.get(language=en)
    assert translation.body == '<p>Hello</p><a rel="nofollow noopener">link</a><strong>ok</strong>'
    assert "<script" not in translation.body
    assert "onclick" not in translation.body
    assert "javascript:" not in translation.body

    with django_capture_on_commit_callbacks(execute=True):
        published = client.post(
            reverse("crm:content_page", args=[page.id]),
            {"action": "publish"},
        )
    assert published.status_code == 302
    page.refresh_from_db()
    assert page.is_published is True
    cached = get_cached_page("about")
    assert cached is not None
    assert cached["translations"]["en"]["title"] == "About"

    # Published copy survives an invalid (empty body) update.
    invalid = client.post(
        reverse("crm:content_page", args=[page.id]),
        {
            "action": "save_translation",
            "language": str(en.id),
            "title": "About",
            "body": "",
        },
    )
    assert invalid.status_code == 200
    translation.refresh_from_db()
    assert translation.body == '<p>Hello</p><a rel="nofollow noopener">link</a><strong>ok</strong>'

    # Explicit invalidation happens for any accepted translation write.
    assert cache.get(page_cache_key("about")) is not None
    with django_capture_on_commit_callbacks(execute=True):
        client.post(
            reverse("crm:content_page", args=[page.id]),
            {
                "action": "save_translation",
                "language": str(en.id),
                "title": "About",
                "body": "<p>Updated</p>",
            },
        )
    assert cache.get(page_cache_key("about")) is None

    preview = client.get(reverse("crm:content_page", args=[page.id]) + "?language=en")
    assert preview.status_code == 200
    preview_body = preview.content.decode()
    assert "&lt;p&gt;Updated&lt;/p&gt;" in preview_body
    assert "><p>Updated</p>" not in preview_body

    # Page-level publish audit entry is appended.
    from apps.crm.models import AdminAuditLog

    assert AdminAuditLog.objects.filter(
        action=AdminAuditLog.ACTION_PAGE_PUBLISHED,
        object_id=page.id,
        actor_id=editor.id,
    ).exists()


@pytest.mark.django_db
def test_content_and_analytics_role_boundaries() -> None:
    observer = _staff("content_observer", StaffRole.OBSERVER)
    observer_client = _client(observer)
    assert observer_client.get(reverse("crm:content")).status_code == 403
    assert observer_client.get(reverse("crm:content_translations")).status_code == 403
    assert observer_client.get(reverse("crm:content_pages")).status_code == 403
    assert observer_client.get(reverse("crm:analytics")).status_code == 200

    moderator = _staff("content_moderator", StaffRole.MODERATOR)
    moderator_client = _client(moderator)
    assert moderator_client.get(reverse("crm:analytics")).status_code == 403
    assert moderator_client.get(reverse("crm:analytics_export")).status_code == 403

    editor = _staff("content_editor_role", StaffRole.EDITOR)
    editor_client = _client(editor)
    assert editor_client.get(reverse("crm:content")).status_code == 200
    assert editor_client.get(reverse("crm:analytics")).status_code == 403

    anonymous = Client()
    response = anonymous.get(reverse("crm:content_translations"))
    assert response.status_code == 302
    assert response.url == reverse("crm:login")


def _draft(key="welcome", value="Hallo {name}"):
    return {
        "namespace": "batch",
        "key": key,
        "language": "de",
        "value": value,
        "is_machine_translated": True,
        "status": "draft",
    }


def _upload(client, rows):
    import json

    from django.core.files.uploadedfile import SimpleUploadedFile

    upload = SimpleUploadedFile("drafts.json", json.dumps(rows).encode())
    return client.post(reverse("crm:content_translations"), {"translations": upload})


@pytest.mark.django_db
def test_draft_import_requires_elevation_and_is_atomic():
    from apps.crm.models import AdminAuditLog

    editor = _staff("batch_editor", StaffRole.EDITOR)
    client = _client(editor)
    _source("batch", "welcome", "Welcome {name}")
    _source("batch", "farewell", "Bye {name}")
    drafts = TranslationEntry.objects.filter(namespace="batch", language__code="de")
    events = AdminAuditLog.objects.filter(action=AdminAuditLog.ACTION_TRANSLATION_DRAFTS_IMPORTED)
    assert _upload(client, [_draft()]).url.startswith(reverse("crm:step_up"))
    assert not drafts.exists()
    _elevate(client)
    for invalid in [
        _draft(),
        _draft("farewell", "Bye {other}"),
        _draft("farewell", "<b>{name}</b>"),
        _draft("missing"),
        {**_draft("farewell"), "language": "en"},
        {**_draft("farewell"), "status": "published"},
        {**_draft("farewell"), "is_machine_translated": "false"},
    ]:
        assert _upload(client, [_draft(), invalid]).url == reverse("crm:content_translations")
        assert not drafts.exists()
        assert not events.exists()
    assert _upload(client, [_draft()]).url.endswith("?status=draft")
    entry = drafts.get()
    assert entry.status == "draft" and entry.updated_by == editor and entry.is_machine_translated
    assert events.get().after_data == {"count": 1, "languages": ["de"]}
    assert "batch" not in get_dictionary(entry.language)
    _upload(client, [_draft("farewell"), _draft(value="Hi {name}")])
    assert drafts.get().value == "Hallo {name}"
    assert events.count() == 1


@pytest.mark.django_db
def test_translation_download_uses_all_filtered_pages_and_escapes_csv():
    import json

    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.crm.services.translation_files import read_rows

    editor = _staff("file_editor", StaffRole.EDITOR)
    client = _client(editor)
    en = Language.objects.get(code="en")
    TranslationEntry.objects.bulk_create(
        [
            TranslationEntry(namespace="many", key=f"string{i:03}", language=en, value="=1+2")
            for i in range(205)
        ]
    )
    params = {"q": "many", "language": "en", "status": "draft", "page": 3}
    path = reverse("crm:content_translations")
    page = client.get(path, params)
    assert page.status_code == 200
    assert b"many.string204" in page.content and b"many.string000" not in page.content
    assert b"status=draft" in page.content
    data = client.get(path, {**params, "export": "json"})
    assert data["Cache-Control"] == "private, no-store"
    rows = json.loads(data.content)
    assert len(rows) == 205
    assert rows[0]["value"] == "=1+2"
    csv = client.get(path, {**params, "export": "csv"})
    assert b'"\'=1+2"' in csv.content
    assert read_rows(SimpleUploadedFile("list.csv", csv.content)) == rows
    assert Client().get(path, {**params, "export": "json"}).status_code != 200


@pytest.mark.django_db
def test_csv_import_keeps_existing_published_translations_and_handles_quotes():
    from django.core.files.uploadedfile import SimpleUploadedFile

    _source("batch", "welcome", "Welcome {name}")
    client = _client(_staff("csv_editor", StaffRole.EDITOR))
    _elevate(client)
    path = reverse("crm:content_translations")
    header = "namespace,key,language,value,status,is_machine_translated\r\n"
    text = 'batch,welcome,de,"Hallo, {name}!",draft,false\r\n'
    for contents in (header + text + "batch,welcome,en,Hello,draft,false", header + text + text):
        assert (
            client.post(path, {"translations": SimpleUploadedFile("a.csv", contents.encode())}).url
            == path
        )
        assert not TranslationEntry.objects.filter(namespace="batch", language__code="de").exists()
    upload = SimpleUploadedFile("a.csv", (header + text).encode("utf-8-sig"))
    assert client.post(path, {"translations": upload}).url.endswith("?status=draft")
    entry = TranslationEntry.objects.get(namespace="batch", language__code="de")
    assert entry.value == "Hallo, {name}!" and not entry.is_machine_translated


@pytest.mark.django_db
def test_missing_export_only_targets_absent_keys_and_drafts_do_not_count_as_published():
    _source("batch", "welcome", "Welcome {name}")
    _source("batch", "farewell", "Farewell {name}")
    client = _client(_staff("absent_editor", StaffRole.EDITOR))
    _elevate(client)
    path = reverse("crm:content_translations")
    params = {"language": "de", "status": "missing", "q": "batch"}
    before = client.get(path, params).context["coverage"]
    assert _upload(client, [_draft()]).url.endswith("?status=draft")
    page = client.get(path, params)
    assert page.context["coverage"] == before
    assert b"batch.farewell" in page.content and b"batch.welcome" not in page.content
    rows = client.get(path, {**params, "export": "json"}).json()
    assert rows == [{**_draft("farewell", "Farewell {name}"), "is_machine_translated": False}]
    assert not client.get(path, {**params, "language": "en", "export": "json"}).json()


@pytest.mark.django_db
def test_extra_plural_forms_preserve_count_on_edit_and_import():
    client = _client(_staff("plural_editor", StaffRole.EDITOR))
    _elevate(client)
    ru = Language.objects.get(code="ru")
    entry = TranslationEntry.objects.get(language=ru, namespace="catalog", key="genre_games_few")
    path = reverse("crm:content_translation", args=[entry.id])
    original = entry.value
    response = client.post(path, {"value": "игры", "status": "published"})
    entry.refresh_from_db()
    assert entry.value == original and response.status_code == 200

    _source("batch", "players_one", "{count} player")
    _source("batch", "players_other", "{count} players")
    draft = {**_draft("players_many", "игроков"), "language": "ru"}
    assert _upload(client, [draft]).url == reverse("crm:content_translations")
    draft["value"] = "{count} игроков"
    assert _upload(client, [draft]).url.endswith("?status=draft")
    assert TranslationEntry.objects.get(
        language=ru, namespace="batch", key="players_many"
    ).value == ("{count} игроков")
    assert _upload(client, [{**draft, "language": "de"}]).url == reverse("crm:content_translations")


@pytest.mark.django_db
def test_dictionary_and_coverage_ignore_whitespace_and_foreign_plural_forms():
    from apps.i18n.services.coverage import language_coverage
    from apps.i18n.services.dictionary import translate

    en = Language.objects.get(code="en")
    ru = Language.objects.get(code="ru")
    published, total = language_coverage(en)
    _source("batch", "players_one", "{count} player")
    _source("batch", "players_other", "{count} players")
    TranslationEntry.objects.create(
        language=ru,
        namespace="batch",
        key="players_few",
        value="{count} игрока",
        status="published",
    )
    assert language_coverage(en) == (published + 2, total + 2)
    client = _client(_staff("empty_editor", StaffRole.EDITOR))
    path = reverse("crm:content_translations")
    params = {"language": "ru"}
    before = client.get(path, params).context["coverage"]
    TranslationEntry.objects.create(
        language=ru, namespace="batch", key="players_one", value=" \t\n", status="published"
    )
    assert client.get(path, params).context["coverage"] == before
    assert translate("batch", "players_one", ru, {"count": 1}, fallback=en) == "1 player"
