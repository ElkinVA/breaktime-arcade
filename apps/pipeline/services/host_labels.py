"""Reserved game origins (§2.4.1). All comparisons use DNS labels, never slugs."""

from __future__ import annotations

import hashlib

from django.conf import settings
from django.db import connection

from apps.theme.models import SiteSettings

RESERVED_HOSTS = frozenset(
    [
        "www",
        "mail",
        "smtp",
        "imap",
        "pop",
        "ftp",
        "ns1",
        "ns2",
        "dns",
        "api",
        "cdn",
        "assets",
        "static",
        "media",
        "admin",
        "crm",
        "portal",
        "games",
        "game",
        "staging",
        "stage",
        "dev",
        "test",
        "demo",
        "preview",
        "sandbox",
        "vpn",
        "proxy",
        "auth",
        "login",
        "account",
        "support",
        "help",
        "blog",
        "shop",
        "status",
        "metrics",
        "grafana",
        "sentry",
        "backup",
        "s3",
        "_dmarc",
        "autodiscover",
        "autoconfig",
    ]
)


def system_hosts() -> frozenset[str]:
    preview = settings.CANDIDATE_PREVIEW_HOST.partition(".")[0].lower()
    return RESERVED_HOSTS | {preview}


def additional_hosts() -> set[str]:
    rows = SiteSettings.objects.values_list("reserved_host_labels", flat=True)
    return {
        label.strip().lower()
        for labels in rows
        if isinstance(labels, list)
        for label in labels
        if isinstance(label, str)
    }


def is_reserved(label: str) -> bool:
    return label in system_hosts() or label in additional_hosts()


def lock_game_id(technical_id: str) -> None:
    """Use the same transaction lock for an import and a CRM reservation."""
    raw = f"import:{technical_id}".encode()
    key = int.from_bytes(hashlib.blake2b(raw, digest_size=8).digest(), "big", signed=True)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [key])
