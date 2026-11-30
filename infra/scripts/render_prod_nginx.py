#!/usr/bin/env python3
"""Render the production nginx configuration from the environment contract.

Only ``${PLACEHOLDER}`` tokens are substituted; native nginx variables such as
``$host`` remain untouched. The games-domain regex is escaped so a dot in the
configured domain cannot match arbitrary characters.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

TOKEN = re.compile(r"\$\{([A-Z0-9_]+)\}")
REQUIRED = (
    "PROD_DOMAIN",
    "GAMES_DOMAIN",
    "PORTAL_ORIGIN",
    "SSL_CERT",
    "SSL_KEY",
    "GAMES_SSL_CERT",
    "GAMES_SSL_KEY",
)


def render(template: str, environ: dict[str, str]) -> str:
    values = dict(environ)
    values["GAMES_DOMAIN_REGEX"] = re.escape(environ.get("GAMES_DOMAIN", "").strip())
    missing = [name for name in REQUIRED if not values.get(name, "").strip()]
    tokens = sorted(set(TOKEN.findall(template)))
    missing.extend(name for name in tokens if not values.get(name, "").strip())
    if missing:
        raise SystemExit(
            "production nginx environment is incomplete: " + ", ".join(sorted(set(missing)))
        )
    rendered = TOKEN.sub(lambda match: values[match.group(1)], template)
    if "${" in rendered:
        raise SystemExit("production nginx template contains an unresolved placeholder")
    return rendered


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", default="infra/nginx/prod.conf.j2", type=Path)
    parser.add_argument("--output", default="infra/nginx/prod.conf", type=Path)
    args = parser.parse_args()
    template = args.template.read_text(encoding="utf-8")
    rendered = render(template, dict(os.environ))
    args.output.write_text(rendered, encoding="utf-8")
    sys.stdout.write(f"rendered: {args.output}\n")


if __name__ == "__main__":
    main()
