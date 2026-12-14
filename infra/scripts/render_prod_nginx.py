#!/usr/bin/env python3
"""Render the production Nginx template with an explicit variable allowlist.

Only ``${ALLOWED_NAME}`` tokens are substituted. Native Nginx variables such as
``$host``, ``$request_id`` and ``$remote_addr`` are left untouched. The games
domain regex is derived from ``GAMES_DOMAIN`` with its dots escaped.

This is the allowlist equivalent of ``envsubst`` with an explicit variable
list; unlike bare envsubst it refuses unknown placeholders.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import re
import sys
from pathlib import Path

TOKEN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
ALLOWED = frozenset(
    {
        "PROD_DOMAIN",
        "GAMES_DOMAIN_REGEX",
        "PORTAL_ORIGIN",
        "PROD_HTTPS_PORT",
        "SSL_CERT",
        "SSL_KEY",
        "GAMES_SSL_CERT",
        "GAMES_SSL_KEY",
    }
)
REQUIRED = (
    "PROD_DOMAIN",
    "GAMES_DOMAIN",
    "PORTAL_ORIGIN",
    "PROD_HTTPS_PORT",
    "SSL_CERT",
    "SSL_KEY",
    "GAMES_SSL_CERT",
    "GAMES_SSL_KEY",
)


def validate_domains(portal: str, games: str) -> None:
    """Check site isolation offline using the host's Public Suffix List."""
    label = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
    for name, value in (("PROD_DOMAIN", portal), ("GAMES_DOMAIN", games)):
        parts = value.split(".")
        if (
            len(value) > 253
            or len(parts) < 2
            or parts[-1].isdigit()
            or not all(label.fullmatch(part) for part in parts)
        ):
            raise SystemExit(f"Invalid DNS name for {name}")

    try:
        library = ctypes.CDLL("libpsl.so.5")
        builtin = library.psl_builtin
        builtin.argtypes = []
        builtin.restype = ctypes.c_void_p
        registrable = library.psl_registrable_domain
        registrable.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        registrable.restype = ctypes.c_char_p
    except (OSError, AttributeError) as exc:
        raise SystemExit("Domain validation requires libpsl.so.5") from exc
    context = builtin()
    if not context:
        raise SystemExit("Public Suffix List unavailable")
    portal_site = registrable(context, portal.encode("ascii"))
    games_site = registrable(context, games.encode("ascii"))
    if not portal_site or not games_site:
        raise SystemExit("PROD_DOMAIN and GAMES_DOMAIN must not be public suffixes")
    if portal_site == games_site:
        raise SystemExit("PROD_DOMAIN and GAMES_DOMAIN must use separate registrable domains")
    if games_site != games.encode("ascii"):
        raise SystemExit("GAMES_DOMAIN must be the registrable domain for wildcard game hosts")


def render(template: str, environ: dict[str, str]) -> str:
    values = {key: str(value) for key, value in environ.items()}
    raw_domain = values.get("GAMES_DOMAIN", "").strip()
    if raw_domain:
        values["GAMES_DOMAIN_REGEX"] = re.escape(raw_domain)

    missing = [name for name in REQUIRED if not values.get(name, "").strip()]
    unknown = sorted(set(TOKEN.findall(template)) - ALLOWED)
    if missing:
        raise SystemExit(
            "production nginx environment is incomplete: " + ", ".join(sorted(set(missing)))
        )
    if unknown:
        raise SystemExit(
            "production nginx template contains unallowed placeholders: " + ", ".join(unknown)
        )
    for name in ALLOWED:
        value = values.get(name, "")
        if any(character in value for character in "\n\r\x00"):
            raise SystemExit(f"production nginx value {name} contains a control character")
        if name != "GAMES_DOMAIN_REGEX" and any(character in value for character in " \t;{}\"'\\$"):
            raise SystemExit(f"production nginx value {name} contains an unsafe character")

    validate_domains(values["PROD_DOMAIN"], values["GAMES_DOMAIN"])
    rendered = TOKEN.sub(lambda match: values[match.group(1)], template)
    if "${" in rendered:
        raise SystemExit("production nginx template contains an unresolved placeholder")
    return rendered


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-domains", nargs=2, metavar=("PORTAL", "GAMES"))
    parser.add_argument("--template", default="infra/nginx/prod.conf.j2", type=Path)
    parser.add_argument("--output", default="infra/nginx/prod.conf", type=Path)
    args = parser.parse_args()

    if args.check_domains:
        validate_domains(*args.check_domains)
        sys.stdout.write("Domain separation OK\n")
        return

    rendered = render(args.template.read_text(encoding="utf-8"), dict(os.environ))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    args.output.chmod(0o644)
    sys.stdout.write(f"rendered: {args.output}\n")


if __name__ == "__main__":
    main()
