"""Drive the private S4 fixture from a separate host via a Unix socket forwarded by SSH."""

import argparse
import base64
import json
import os
import secrets
import shlex
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPSConnection
from pathlib import Path
from threading import Lock

from .metrics import Sample, report, upstream_timing

clock = time.perf_counter


class Tunnel(HTTPSConnection):
    def __init__(self, path, tls):
        super().__init__("127.0.0.1", timeout=15, context=tls)
        self.path = path
        self.opens = 0

    def connect(self):
        self.opens += 1
        sock = socket.socket(socket.AF_UNIX)
        sock.settimeout(self.timeout)
        try:
            sock.connect(self.path)
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


def exercise(config, path, minutes):
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    tls.load_verify_locations(cadata=base64.b64decode(config["cert"]).decode())
    clients = [Tunnel(path, tls) for _ in range(300)]
    probe = Tunnel(path, tls)
    locks = [Lock() for _ in clients]
    ids = config["ids"]
    assert len(ids) == len(config["headers"]) == 300
    rows = []
    pings = []
    api = "/api/v1/sessions"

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
            headers["Host"] = "portal.test:8443"
            headers["X-Drill-IP"] = f"127.0.{2 + i // 250}.{1 + i % 250}"
            payload = json.dumps(body) if body is not None else None
            sent = clock()
            c.request("GET" if body is None else "POST", route, payload, headers)
            response = c.getresponse()
            received = clock()
            raw = response.read()
            done = clock()
        if response.status != expected:
            raise RuntimeError(f"{kind} HTTP {response.status} at tick {tick}")
        assert response.getheader("X-Drill-Secure") in ("TLSv1.2", "TLSv1.3")
        upstream, retries = upstream_timing(response.getheader("X-Upstream-Headers"))
        rows.append(Sample(kind, tick, due, dispatched, sent, received, done, upstream, retries))
        if kind == "catalog":
            assert b"Drill 0" in raw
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
        created = send(i, "create", api, 201, tick, clock(), {"game_id": "different_users"})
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

    def board(i, tick, due):
        reply = send(i, "api", "/api/v1/games/different_users/leaderboard", 200, tick, due)
        assert "entries" in reply

    try:
        ping()
        cpu = time.process_time()
        begin = clock()
        started = [begin - 60 + i / 5 for i in range(300)]
        jobs = []
        with ThreadPoolExecutor(max_workers=64) as pool:
            for tick in range(minutes * 3600):
                due = begin + tick / 60
                time.sleep(max(0, due - clock()))
                jobs.append(pool.submit(send, tick % 300, "catalog", "/en/games/", 200, tick, due))
                if tick % 6 == 0:
                    jobs.append(pool.submit(board, tick // 6 % 300, tick, due))
                if tick % 12 == 0:
                    jobs.append(pool.submit(finish, tick // 12 % 300, tick, due))
                if tick % 12 == 6:
                    jobs.append(pool.submit(beat, (tick // 12 + 150) % 300, tick, due))
                if tick % 600 == 599:
                    jobs = [j for j in jobs if not j.done() or j.exception() is not None]
                    for job in jobs:
                        if job.done():
                            job.result()
                    if len(jobs) >= 100:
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
        result = report(rows, minutes)
        result.update(
            elapsed_s=elapsed,
            client_cpu_s=used,
            connections=sum(c.opens for c in clients),
            ping_ms=pings,
        )
        return result
    finally:
        probe.close()
        for c in clients:
            c.close()


def main():
    if not __debug__:
        raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("--minutes", type=int, choices=range(1, 31), default=1)
    args = parser.parse_args()
    folder = Path(__file__).parent
    remote = "/tmp/ba-s4-" + secrets.token_hex(12)
    variables = {
        "SOCKET_DIR": remote,
        "MINUTES": str(args.minutes),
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
            result = exercise(json.loads(line), path, args.minutes)
            proc.stdin.write("DONE\n")
            proc.stdin.flush()
            checks = [json.loads(line) for line in proc.stdout]
            if (
                proc.wait() != 0
                or len(checks) < args.minutes + 1
                or not checks[-1].get("verified")
                or any(check.get("queue") != 0 for check in checks[:-1])
            ):
                raise RuntimeError("Incomplete server verification")
            result["checks"] = checks
            json.dump(result, sys.stdout, indent=2)
            sys.stdout.write("\n")
            if result["overall"]["total_ms"][1] > 500:
                raise SystemExit(1)


if __name__ == "__main__":
    main()
