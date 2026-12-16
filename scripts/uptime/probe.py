"""Single external HTTPS observation for a Prometheus textfile collector."""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import ssl
import tempfile
import time
from contextlib import closing
from pathlib import Path

LIMIT = 8192
PROBE_ERRORS = (OSError, http.client.HTTPException, ValueError, KeyError, RecursionError)


def hostname(value: str) -> str:
    if (
        len(value) > 253
        or "." not in value
        or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
            for part in value.lower().split(".")
        )
    ):
        raise argparse.ArgumentTypeError(
            "Expected a DNS host name without URL, port or credentials"
        )
    return value.lower()


def _check(host: str, context: ssl.SSLContext, path: str, port: int) -> tuple[bool, int]:
    expiry = 0
    try:
        with closing(http.client.HTTPSConnection(host, port, context=context, timeout=5)) as conn:
            conn.connect()
            cert = conn.sock.getpeercert()
            end = cert.get("notAfter") if cert else None
            if not isinstance(end, str):
                return False, 0
            expiry = int(ssl.cert_time_to_seconds(end))
            if not path:
                return True, expiry
            conn.request(
                "GET", path, headers={"Accept": "application/json", "Cache-Control": "no-cache"}
            )
            with conn.getresponse() as response:
                if (
                    response.status != 200
                    or response.headers.get_content_type() != "application/json"
                ):
                    return False, expiry
                raw = response.read(LIMIT + 1)
                if len(raw) > LIMIT:
                    return False, expiry
                data = json.loads(raw)
                if not isinstance(data, dict):
                    return False, expiry
                if path == "/healthz":
                    return data.get("status") == "ok", expiry
                checks = data.get("checks")
                return (
                    data.get("status") == "ready"
                    and isinstance(checks, dict)
                    and {"db", "cache"} <= checks.keys()
                    and all(v == "ok" for v in checks.values()),
                    expiry,
                )
    except PROBE_ERRORS:
        return False, expiry


def observe(portal: str, game: str, context: ssl.SSLContext, port: int = 443) -> str:
    started = int(time.time())
    alive, expires = _check(portal, context, "/healthz", port)
    ready, _ = _check(portal, context, "/readyz", port)
    tls, game_expires = _check(game, context, "", port)
    return (
        f"ba_external_checked_seconds {started}\n"
        f"ba_external_alive {int(alive)}\n"
        f"ba_external_ready {int(ready)}\n"
        f"ba_external_game_tls {int(tls)}\n"
        f'ba_external_cert_expiry_seconds{{site="portal"}} {expires}\n'
        f'ba_external_cert_expiry_seconds{{site="game"}} {game_expires}\n'
    )


def publish(directory: Path, metrics: str) -> None:
    with tempfile.NamedTemporaryFile(dir=directory, mode="w", delete=False) as output:
        tmp = Path(output.name)
        try:
            output.write(metrics)
            output.flush()
            os.fchmod(output.fileno(), 0o644)
            tmp.replace(directory / "skipster.prom")
        finally:
            tmp.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("portal", type=hostname)
    parser.add_argument("game", type=hostname)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.game == args.portal or args.game.endswith("." + args.portal):
        parser.error("Expected an independent game host")
    publish(args.directory, observe(args.portal, args.game, ssl.create_default_context()))


if __name__ == "__main__":
    main()
