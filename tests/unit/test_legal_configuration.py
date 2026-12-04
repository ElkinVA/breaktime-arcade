"""Production legal-version gates and locale-readiness rules."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import override_settings

from apps.core import legal
from apps.core.checks import legal_versions_check
from apps.core.legal import (
    LEGAL_DOCUMENTS,
    is_document_draft,
    legal_body_template,
    legal_configuration_errors,
    legal_path,
    ready_language_codes,
    validate_production_legal_versions,
)
from apps.i18n.services.language_registry import invalidate_language_cache


@pytest.fixture(autouse=True)
def _fresh_language_cache() -> Iterator[None]:
    invalidate_language_cache()
    yield
    invalidate_language_cache()


def test_development_draft_versions_are_allowed() -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=False,
        TERMS_VERSION="draft",
        PRIVACY_VERSION="draft",
    ):
        assert legal_configuration_errors() == []
        validate_production_legal_versions()


@pytest.mark.parametrize(
    "version",
    ["", "draft", " DRAFT ", "unapproved", "pending", "tbd", "todo"],
)
def test_production_rejects_every_draft_marker(version: str) -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=True,
        TERMS_VERSION=version,
        PRIVACY_VERSION="privacy-v1",
    ):
        errors = legal_configuration_errors()

    assert len(errors) == 1
    assert "TERMS_VERSION" in errors[0]


def test_production_rejects_both_draft_documents() -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=True,
        TERMS_VERSION="draft",
        PRIVACY_VERSION="unapproved",
    ):
        errors = legal_configuration_errors()
        with pytest.raises(ImproperlyConfigured):
            validate_production_legal_versions()

    assert len(errors) == 2
    assert {message.split(" ")[0] for message in errors} == {
        "TERMS_VERSION",
        "PRIVACY_VERSION",
    }


def test_production_accepts_approved_version_pair() -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=True,
        TERMS_VERSION="terms-2026-12-04",
        PRIVACY_VERSION="privacy-2026-12-04",
    ):
        assert legal_configuration_errors() == []
        validate_production_legal_versions()


def test_production_rejects_overlong_version_label() -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=True,
        TERMS_VERSION="t" * 65,
        PRIVACY_VERSION="privacy-v1",
    ):
        errors = legal_configuration_errors()

    assert len(errors) == 1
    assert "invalid production label" in errors[0]


def test_invalid_label_is_treated_as_draft_in_preview() -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=False,
        TERMS_VERSION="<published-terms-version>",
        PRIVACY_VERSION="privacy-v1",
    ):
        assert is_document_draft(LEGAL_DOCUMENTS["terms"]) is True
        assert is_document_draft(LEGAL_DOCUMENTS["privacy"]) is False


def test_production_rejects_env_template_placeholder_label() -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=True,
        TERMS_VERSION="<published-terms-version>",
        PRIVACY_VERSION="privacy-v1",
    ):
        errors = legal_configuration_errors()

    assert len(errors) == 1
    assert "TERMS_VERSION" in errors[0]
    assert "placeholder brackets" in errors[0]


@pytest.mark.parametrize(
    "version",
    ["v1", "2026-12-04", "terms_2026-12-04", "release.1", "A" * 32],
)
def test_production_accepts_label_shape(version: str) -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=True,
        TERMS_VERSION=version,
        PRIVACY_VERSION="privacy-v1",
    ):
        assert legal_configuration_errors() == []


def test_system_check_returns_production_blockers() -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=True,
        TERMS_VERSION="draft",
        PRIVACY_VERSION="draft",
    ):
        errors = legal_versions_check()

    assert [error.id for error in errors] == ["core.E001", "core.E002"]


def test_system_check_ids_are_document_specific() -> None:
    with override_settings(
        LEGAL_ENFORCE_APPROVED_VERSIONS=True,
        TERMS_VERSION="terms-v1",
        PRIVACY_VERSION="draft",
    ):
        errors = legal_versions_check()

    assert [error.id for error in errors] == ["core.E002"]


def test_manage_check_command_fails_on_draft_versions() -> None:
    with (
        override_settings(
            LEGAL_ENFORCE_APPROVED_VERSIONS=True,
            TERMS_VERSION="draft",
            PRIVACY_VERSION="draft",
        ),
        pytest.raises(SystemCheckError),
    ):
        call_command("check", "core")


@pytest.mark.django_db
def test_ru_is_not_advertised_without_complete_templates() -> None:
    with override_settings(LEGAL_READY_LANGUAGES=("en", "ru")):
        assert ready_language_codes() == ("en",)
        assert legal_path("terms", "ru") == "/en/legal/terms/"


@pytest.mark.django_db
def test_ru_is_advertised_only_when_both_bodies_exist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(legal, "_template_exists", lambda document, code: True)

    with override_settings(LEGAL_READY_LANGUAGES=("en", "ru")):
        assert ready_language_codes() == ("en", "ru")
        assert legal_path("terms", "ru") == "/ru/legal/terms/"
        assert legal_body_template(LEGAL_DOCUMENTS["privacy"], "ru") == "legal/privacy_ru.html"


@pytest.mark.django_db
def test_invalid_configured_language_is_ignored() -> None:
    with override_settings(LEGAL_READY_LANGUAGES=("en", "../../etc/passwd", "de")):
        assert ready_language_codes() == ("en",)


@pytest.mark.django_db
def test_legal_path_rejects_unknown_document() -> None:
    with pytest.raises(KeyError):
        legal_path("cookies", "en")
