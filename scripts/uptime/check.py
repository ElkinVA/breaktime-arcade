"""Synthetic TLS checks against loopback only. Run with Python 3.11+ and OpenSSL."""

from __future__ import annotations

import argparse
import http.server
import shutil
import ssl
import subprocess  # noqa: S404 - generate disposable self-signed test certificate
import tempfile
import threading
import time
import unittest
from pathlib import Path

import probe


class Handler(http.server.BaseHTTPRequestHandler):
    response = (200, "application/json", b'{"status":"ready","checks":{"db":"ok","cache":"ok"}}')

    def handle(self) -> None:
        # The TLS-only client deliberately closes before sending an HTTP request.
        try:
            super().handle()
        except ConnectionError:
            if getattr(self, "requestline", ""):
                raise

    def do_GET(self) -> None:
        code, mime, body = self.response
        if self.path == "/healthz":
            code, mime, body = 200, "application/json", b'{"status":"ok"}'
        elif self.path != "/readyz":
            raise AssertionError(self.path)
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: object) -> None:
        pass


class ProbeTest(unittest.TestCase):
    def test_host_validation(self):
        for address in ("https://demo.invalid", "a:b@b.invalid", "x.invalid/a", "a.invalid:443"):
            with self.assertRaises(argparse.ArgumentTypeError):
                probe.hostname(address)
        self.assertEqual(probe.hostname("Portal.test"), "portal.test")

    def test_verified_tls_failures_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            key, cert = root / "key", root / "cert"
            openssl = shutil.which("openssl")
            assert openssl
            subprocess.run(  # noqa: S603 - fixed test inputs
                [
                    openssl,
                    "req",
                    "-x509",
                    "-newkey",
                    "rsa:2048",
                    "-nodes",
                    "-keyout",
                    key,
                    "-out",
                    cert,
                    "-days",
                    "10",
                    "-subj",
                    "/CN=localhost",
                    "-addext",
                    "subjectAltName=DNS:localhost",
                ],
                check=True,
                capture_output=True,
            )
            server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server_ctx.load_cert_chain(cert, key)
            trust = ssl.create_default_context(cafile=str(cert))
            with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                port = server.server_port
                server.socket = server_ctx.wrap_socket(server.socket, server_side=True)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                healthy = Handler.response
                try:

                    def sample():
                        metrics = probe.observe("localhost", "localhost", trust, port)
                        probe.publish(root, metrics)
                        self.assertEqual(metrics, (root / "skipster.prom").read_text())
                        return {row.split()[0]: int(row.split()[1]) for row in metrics.splitlines()}

                    first = sample()
                    self.assertEqual(first["ba_external_alive"], 1)
                    self.assertEqual(first["ba_external_ready"], 1)
                    self.assertEqual(first["ba_external_game_tls"], 1)
                    for site in ("portal", "game"):
                        remaining = (
                            first[f'ba_external_cert_expiry_seconds{{site="{site}"}}'] - time.time()
                        )
                        self.assertTrue(9 * 86400 < remaining < 14 * 86400)
                    cases = [
                        (503, "application/json", healthy[2]),
                        (302, "application/json", healthy[2]),
                        (200, "text/html", healthy[2]),
                        (200, "application/json", b'{"status":"ready"}'),
                        (
                            200,
                            "application/json",
                            b'{"status":"ready","checks":{"db":"fail","cache":"ok"}}',
                        ),
                        (200, "application/json", healthy[2] + b" " * probe.LIMIT),
                        (200, "application/json", b"{"),
                    ]
                    for response in cases:
                        Handler.response = response
                        metrics = sample()
                        self.assertEqual(metrics["ba_external_alive"], 1)
                        self.assertEqual(metrics["ba_external_ready"], 0)
                    Handler.response = healthy
                    self.assertEqual(sample()["ba_external_ready"], 1)
                    self.assertEqual(probe._check("127.0.0.1", trust, "", port), (False, 0))
                    self.assertEqual(
                        probe._check("localhost", ssl.create_default_context(), "", port),
                        (False, 0),
                    )
                finally:
                    Handler.response = healthy
                    server.shutdown()
                    thread.join()
            self.assertEqual(probe._check("localhost", trust, "/healthz", port), (False, 0))


if __name__ == "__main__":
    unittest.main()
