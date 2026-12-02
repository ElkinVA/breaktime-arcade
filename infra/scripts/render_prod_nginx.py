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


def render(template: str, environ: dict[str, str]) -> str:
    values = {key: str(value) for key, value in environ.items()}
    raw_domain = values.get("GAMES_DOMAIN", "").strip()
    if raw_domain:
        values["GAMES_DOMAIN_REGEX"] = re.escape(raw_domain)

    missing = [name for name in REQUIRED if not values.get(name, "").strip()]
    unknown = sorted(set(TOKEN.findall(template)) - ALLOWED)
    if missing:
        raise SystemExit(
            "production nginx environment is incomplete: "
            + ", ".join(sorted(set(missing)))
        )
    if unknown:
        raise SystemExit(
            "production nginx template contains unallowed placeholders: "
            + ", ".join(unknown)
        )
    for name in ALLOWED:
        value = values.get(name, "")
        if any(character in value for character in "\n\r\x00"):
            raise SystemExit(f"production nginx value {name} contains a control character")
        if name != "GAMES_DOMAIN_REGEX" and any(
            character in value for character in " \t;{}\"'\\$"
        ):
            raise SystemExit(f"production nginx value {name} contains an unsafe character")

    rendered = TOKEN.sub(lambda match: values[match.group(1)], template)
    if "${" in rendered:
        raise SystemExit("production nginx template contains an unresolved placeholder")
    return rendered


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", default="infra/nginx/prod.conf.j2", type=Path)
    parser.add_argument("--output", default="infra/nginx/prod.conf", type=Path)
    args = parser.parse_args()

    rendered = render(args.template.read_text(encoding="utf-8"), dict(os.environ))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    args.output.chmod(0o644)
    sys.stdout.write(f"rendered: {args.output}\n")


if __name__ == "__main__":
    main()
