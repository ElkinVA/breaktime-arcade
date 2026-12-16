"""Drive the private load fixture from a separate host via a Unix socket forwarded by SSH."""

import argparse
import base64
import gzip
import json
import os
import re
import secrets
import shlex
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from http.client import HTTPSConnection
from pathlib import Path
from threading import Lock

from .cpu_monitor import observe
from .cpu_probe import raw_clock
from .fixture import TAG_NAMES
from .metrics import (
    Sample,
    WsgiTiming,
    burst_summary,
    meets_thresholds,
    proxy_timing,
    quantiles,
    report,
    summary,
    upstream_timing,
)


class Tunnel(HTTPSConnection):
    def __init__(self, path, tls, clock):
        self.clock = clock
        super().__init__("127.0.0.1", timeout=15, context=tls)
        self.path = path
        self.opens = 0

    def connect(self):
        started = self.clock()
        self.opens += 1
        sock = socket.socket(socket.AF_UNIX)
        sock.settimeout(self.timeout)
        try:
            sock.connect(self.path)
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
            self.connect_ms = (self.clock() - started) * 1000
        except BaseException:
            sock.close()
            raise


def decode_body(raw, encoding, gzip_enabled):
    coding = (encoding or "identity").strip().lower()
    if coding == "identity":
        return raw, False
    if coding != "gzip" or not gzip_enabled:
        raise RuntimeError("Unexpected content encoding")
    try:
        if raw:
            return gzip.decompress(raw), True
    except gzip.BadGzipFile, EOFError, zlib.error:
        pass
    raise RuntimeError("Invalid gzip response")


# Match the simple HTML controls emitted by the catalog template. Verify
# code/label pairs, including duplicates, without logging response contents.
EXPECTED_TAGS = sorted((code.encode(), name.encode()) for code, name in TAG_NAMES.items())
EXPECTED_GENRES = [
    (b"genre_different_users", b"Genre 0"),
    (b"genre_second", b"Genre 1"),
    (b"genre_third", b"Genre 2"),
]
TAG_CONTROL = re.compile(rb'<input\b[^>]*\bname="tag"\s+value="([^"]*)"\s*>\s*([^<]*?)\s*</label>')
GENRE_OPTION = re.compile(rb'<option\s+value="(genre_[^"]*)"\s*>([^<]*)</option>')


def check_catalog_terms(raw):
    if (
        raw.count(b'name="tag"') != len(EXPECTED_TAGS)
        or sorted(TAG_CONTROL.findall(raw)) != EXPECTED_TAGS
        or sorted(GENRE_OPTION.findall(raw)) != EXPECTED_GENRES
    ):
        raise RuntimeError("Unexpected catalog filters")


def exercise(
    config,
    path,
    minutes,
    scenario="s4",
    trigger=None,
    *,
    preconnect=False,
    gzip_enabled=False,
    catalog_terms=False,
    server_timing=False,
    cpu_probe=None,
):
    if preconnect and scenario not in {"s2", "s3"}:
        raise ValueError("Only S2 and S3 have a preconnected diagnostic run")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(cadata=base64.b64decode(config["cert"]).decode())
    clock = time.perf_counter if cpu_probe is None else raw_clock
    clients = [Tunnel(path, tls, clock) for _ in range(300)]
    probe = Tunnel(path, tls, clock)

    def wait_until(due):
        time.sleep(max(0, due - clock()))
        # Linux sleep and the raw diagnostic clock can advance at different rates.
        if cpu_probe is not None:
            while (remaining := due - clock()) > 0:
                time.sleep(remaining)

    locks = [Lock() for _ in clients]
    # Each client updates its totals under its existing connection lock.
    empty = {"gzip_count": 0, "encoded_bytes": 0, "decoded_bytes": 0}
    bodies = [empty.copy() for _ in clients]
    catalog_bodies = [empty.copy() for _ in clients]

    def totals(items):
        return {key: sum(item[key] for item in items) for key in empty}

    ids = config["ids"]
    assert len(ids) == len(config["headers"]) == 300
    rows = []
    pings = []
    api = "/api/v1/sessions"

    def prepare(client):
        client.request("GET", "/ping")
        response = client.getresponse()
        response.read()
        if response.status != 204 or client.sock is None or client.opens != 1:
            raise RuntimeError("Expected one reusable TLS connection per visitor")

    def ping():
        now = clock()
        probe.request("GET", "/ping")
        response = probe.getresponse()
        response.read()
        assert response.status == 204
        pings.append(round((clock() - now) * 1000, 3))

    def send(i, kind, route, expected, tick, due, body=None):
        dispatched = clock()
        with locks[i]:
            c = clients[i]
            headers = {} if kind == "catalog" else config["headers"][i].copy()
            headers["Accept-Encoding"] = "gzip" if gzip_enabled else "identity"
            headers["Host"] = "portal.test:8443"
            headers["X-Drill-IP"] = f"127.0.{2 + i // 250}.{1 + i % 250}"
            payload = json.dumps(body) if body is not None else None
            previous_opens = c.opens
            sent = clock()
            c.request("GET" if body is None else "POST", route, payload, headers)
            response = c.getresponse()
            received = clock()
            connect_ms = c.connect_ms if c.opens != previous_opens else 0.0
            encoded = response.read()
            raw, compressed = decode_body(
                encoded, response.getheader("Content-Encoding"), gzip_enabled
            )
            done = clock()
            groups = (bodies[i], catalog_bodies[i]) if kind == "catalog" else (bodies[i],)
            for counts in groups:
                counts["gzip_count"] += int(compressed)
                counts["encoded_bytes"] += len(encoded)
                counts["decoded_bytes"] += len(raw)
        if response.status != expected:
            raise RuntimeError(f"{kind} HTTP {response.status} at tick {tick}")
        assert response.getheader("X-Drill-Secure") in ("TLSv1.2", "TLSv1.3")
        proxy = proxy_timing(response.getheader("X-Drill-Proxy"))
        upstream, retries = upstream_timing(response.getheader("X-Upstream-Headers"))
        rows.append(
            Sample(
                kind,
                tick,
                due,
                dispatched,
                sent,
                received,
                done,
                upstream,
                proxy,
                retries,
                connect_ms,
                WsgiTiming.parse(response.getheader("X-Drill-WSGI")) if server_timing else None,
            )
        )
        if kind == "catalog":
            assert b"Drill 0" in raw
            if catalog_terms:
                check_catalog_terms(raw)
            return None
        return json.loads(raw) if raw else None

    def beat(i, tick, due):
        send(i, "heartbeat", f"{api}/{ids[i]}/heartbeat", 204, tick, due, {})

    def finish(i, tick, due):
        beat(i, tick, due)
        reply = send(
            i,
            "result",
            f"{api}/{ids[i]}/result",
            200,
            tick,
            clock(),
            {"value": tick // 12 + 1, "durationMs": round((clock() - started[i]) * 1000)},
        )
        assert reply["status"] == "saved" and reply["is_personal_best"]
        start(i, tick, clock())

    def start(i, tick, due):
        created = send(i, "create", api, 201, tick, due, {"game_id": "different_users"})
        sid = created["sessionId"]
        send(
            i,
            "activate",
            f"{api}/{sid}/activate",
            200,
            tick,
            clock(),
            {"ticket": created["ticket"], "binding_nonce": "u" * 32},
        )
        ids[i] = sid
        started[i] = clock()

    def save(i, due):
        reply = send(
            i,
            "result",
            f"{api}/{ids[i]}/result",
            200,
            i,
            due,
            {"value": i + 1, "durationMs": 30000},
        )
        assert reply["status"] == "saved" and reply["is_personal_best"]

    def board(i, tick, due):
        reply = send(i, "api", "/api/v1/games/different_users/leaderboard", 200, tick, due)
        assert "entries" in reply

    with ExitStack() as stack:
        stack.callback(probe.close)
        for client in clients:
            stack.callback(client.close)
        ping()
        setup_start = clock()
        if preconnect:
            with ThreadPoolExecutor(max_workers=16) as warmers:
                pending = []
                for index, client in enumerate(clients):
                    time.sleep(max(0, setup_start + index / 60 - clock()))
                    pending.append(warmers.submit(prepare, client))
                for future in pending:
                    future.result()
        setup_seconds = clock() - setup_start if preconnect else 0
        scheduled = timeline = None
        if cpu_probe is not None:
            scheduled, timeline = stack.enter_context(cpu_probe)
            wait_until(scheduled)
        cpu = time.process_time()
        begin = clock() if scheduled is None else scheduled
        started = [begin - 60 + i / 5 for i in range(300)]
        jobs = []
        wake_ms = []
        with ThreadPoolExecutor(max_workers=64) as pool:
            if scenario == "s2":
                for action, rate in [(start, 30), (beat, 10)]:
                    phase_start = clock()
                    tasks = []
                    for i in range(300):
                        due = phase_start + i / rate
                        wait_until(due)
                        tasks.append(pool.submit(action, i, i, due))
                    for task in tasks:
                        task.result()
                    ping()
            if scenario == "s3":
                for i in range(300):
                    due = begin + i / 60
                    wait_until(due)
                    jobs.append(pool.submit(save, i, due))
                    if i == 120:
                        trigger()
            for tick in range(0 if scenario in {"s2", "s3"} else minutes * 3600):
                due = begin + tick / 60
                wait_until(due)
                # Measure the scheduler before submitting work to the thread pool.
                wake_ms.append((clock() - due) * 1000)
                jobs.append(pool.submit(send, tick % 300, "catalog", "/en/games/", 200, tick, due))
                if scenario == "s4" and tick % 6 == 0:
                    jobs.append(pool.submit(board, tick // 6 % 300, tick, due))
                if scenario == "s4" and tick % 12 == 0:
                    jobs.append(pool.submit(finish, tick // 12 % 300, tick, due))
                if scenario == "s4" and tick % 12 == 6:
                    jobs.append(pool.submit(beat, (tick // 12 + 150) % 300, tick, due))
                if tick % 600 == 599:
                    jobs = [j for j in jobs if not j.done() or j.exception() is not None]
                    for job in jobs:
                        if job.done():
                            job.result()
                    if len(jobs) >= 100:
                        # Snapshot only timing data. No request arguments, headers,
                        # exceptions or absolute clock values belong in this log.
                        observed = clock()
                        completed = rows.copy()
                        recent = [row for row in completed if tick - 600 < row.tick <= tick]
                        record = {
                            "scenario": scenario,
                            "tick": tick,
                            "jobs_at_check": len(jobs),
                            "completed_http": len(completed),
                            "scheduler_lag_ms": round((observed - due) * 1000, 3),
                            "last_ping_ms": pings[-1],
                            "recent_completed_http": summary(recent) if recent else None,
                        }
                        sys.stderr.write("Generator backlog " + json.dumps(record) + "\n")
                        raise RuntimeError("Generator backlog")
                    jobs.append(pool.submit(ping))
                    if tick % 3600 == 3599:
                        sys.stderr.write(
                            f"Minute {tick // 3600 + 1}: {len(rows)} responses so far\n"
                        )
            for job in jobs:
                job.result()
        elapsed = clock() - begin
        used = time.process_time() - cpu
        stack.close()
        if preconnect and any(c.opens != 1 for c in clients):
            raise RuntimeError("Connection reopened during preconnected run")
        result = report(rows, minutes, scenario)
        if timeline is not None:
            result["cpu_timeline"] = timeline
        if scenario in {"s1", "s4"}:
            if len(wake_ms) != minutes * 3600:
                raise RuntimeError("Incomplete scheduler timeline")
            result["scheduler_wake_ms"] = [
                quantiles(wake_ms[i : i + 60]) for i in range(0, len(wake_ms), 60)
            ]
        result.update(
            elapsed_s=elapsed,
            connection_mode="preconnected" if preconnect else "fresh",
            connection_setup_s=setup_seconds,
            client_cpu_s=used,
            catalog_terms=catalog_terms,
            server_timing=server_timing,
            accept_encoding="gzip" if gzip_enabled else "identity",
            response_bodies=totals(bodies),
            catalog_bodies=totals(catalog_bodies),
            connections=sum(c.opens for c in clients),
            ping_ms=pings,
        )
        if scenario == "s3":
            result["http_samples"] = [(r.finished - r.due) * 1000 for r in rows]
        return result


def check_pool(check, expected, scenario):
    """Reject measurements made with a different pool or incomplete burst."""
    if check.get("db_pool_max") != expected:
        raise RuntimeError("Unexpected database pool limit")
    if scenario != "s3":
        return
    stats = check.get("service_pool")
    if (
        not isinstance(stats, dict)
        or stats.get("pool_min") != 2
        or stats.get("pool_max") != expected
        or stats.get("requests_num") != 100
        or stats.get("requests_errors") != 0
        or type(stats.get("requests_queued")) is not int
        or not 0 <= stats["requests_queued"] <= 100
        or type(stats.get("requests_wait_ms")) is not int
        or stats["requests_wait_ms"] < 0
    ):
        raise RuntimeError("Invalid service pool counters")


def main():
    if not __debug__:
        raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument(
        "--catalog-terms",
        action="store_true",
        help="Seed and verify ten tags and three genres in S1/S4",
    )
    parser.add_argument("--gzip", action="store_true", help="Negotiate gzip and time decompression")
    parser.add_argument(
        "--server-timing",
        action="store_true",
        help="Measure WSGI, thread CPU and SQL during diagnostics",
    )
    parser.add_argument(
        "--cpu-samples",
        action="store_true",
        help="Collect per-second cgroup v2 CPU counters for disposable S1/S4 app and database",
    )
    parser.add_argument("--pool-max", type=int, choices=(2, 3, 4), default=4)
    parser.add_argument("--minutes", type=int, choices=range(1, 31), default=1)
    parser.add_argument("--scenario", choices=("s1", "s2", "s3", "s4"), default="s4")
    parser.add_argument(
        "--preconnect",
        action="store_true",
        help="Diagnostic S2/S3 run using existing TLS connections",
    )
    args = parser.parse_args()
    if args.cpu_samples and not hasattr(time, "CLOCK_MONOTONIC_RAW"):
        parser.error("--cpu-samples needs CLOCK_MONOTONIC_RAW")
    if args.cpu_samples and args.scenario not in {"s1", "s4"}:
        parser.error("--cpu-samples requires --scenario s1 or --scenario s4")
    if args.catalog_terms and args.scenario not in {"s1", "s4"}:
        parser.error("--catalog-terms requires --scenario s1 or --scenario s4")
    if args.preconnect and args.scenario not in {"s2", "s3"}:
        parser.error("--preconnect requires --scenario s2 or --scenario s3")
    if args.scenario in {"s2", "s3"} and args.minutes != 1:
        parser.error("S2 and S3 use fixed schedules. Omit --minutes.")
    folder = Path(__file__).parent
    remote = "/tmp/ba-s4-" + secrets.token_hex(12)
    variables = {
        "SOCKET_DIR": remote,
        "MINUTES": str(args.minutes),
        "SCENARIO": args.scenario,
        "CATALOG_TERMS": "1" if args.catalog_terms else "0",
        "POOL_MAX": str(args.pool_max),
        "DRILL_WSGI": (folder / "timed_wsgi.py").read_text() if args.server_timing else "",
        "FIXTURE": (folder / "fixture.py").read_text(),
    }
    for key in ("APP_IMAGE", "DB_IMAGE", "CACHE_IMAGE", "PROXY_IMAGE"):
        variables[key] = os.environ[key]
    command = shlex.join(
        [
            "bash",
            "-c",
            "\n".join(k + "=" + shlex.quote(v) for k, v in variables.items())
            + "\n"
            + (folder / "server.sh").read_text(),
        ]
    )
    with tempfile.TemporaryDirectory() as folder_name:
        path = folder_name + "/edge"
        ssh = [
            "ssh",
            "-T",
            "-oBatchMode=yes",
            "-oStrictHostKeyChecking=yes",
            "-oExitOnForwardFailure=yes",
            "-oServerAliveInterval=15",
            "-L",
            path + ":" + remote + "/edge/s4.sock",
            "--",
            args.host,
            command,
        ]
        with subprocess.Popen(  # noqa: S603 - fixed SSH command and quoted remote arguments
            ssh, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
        ) as proc:
            line = proc.stdout.readline()
            if not line:
                raise RuntimeError("Fixture failed to start")

            def trigger():
                proc.stdin.write("BURST\n")
                proc.stdin.flush()

            result = exercise(
                json.loads(line),
                path,
                args.minutes,
                args.scenario,
                trigger,
                preconnect=args.preconnect,
                gzip_enabled=args.gzip,
                catalog_terms=args.catalog_terms,
                server_timing=args.server_timing,
                cpu_probe=observe(args.host, Path(remote).name, variables["DB_IMAGE"], args.minutes)
                if args.cpu_samples
                else None,
            )
            proc.stdin.write("DONE\n")
            proc.stdin.flush()
            checks = [json.loads(line) for line in proc.stdout]
            if (
                proc.wait() != 0
                or len(checks) < (1 if args.scenario in {"s2", "s3"} else args.minutes + 1)
                or not checks[-1].get("verified")
                or any(check.get("queue") != 0 for check in checks[:-1])
            ):
                raise RuntimeError("Incomplete server verification")
            check_pool(checks[-1], args.pool_max, args.scenario)
            if args.scenario == "s3":
                result.update(
                    burst_summary(result.pop("http_samples"), checks[-1].pop("service_samples"))
                )
            result["checks"] = checks
            result["app_image"] = variables["APP_IMAGE"]
            json.dump(result, sys.stdout, indent=2)
            sys.stdout.write("\n")
            if not meets_thresholds(result):
                raise SystemExit(1)


if __name__ == "__main__":
    main()
