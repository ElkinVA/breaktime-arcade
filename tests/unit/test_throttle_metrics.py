"""Regression tests for throttle metrics, endpoint isolation and Prometheus."""

# ruff: noqa: S603, S607

from __future__ import annotations

import http.client
import os
import runpy
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from django.test import Client
from django.urls import resolve
from prometheus_client.parser import text_string_to_metric_families
from redis.exceptions import RedisError

from apps.core import metrics
from apps.gameplay.api import throttling
from apps.rooms.api.throttling import RoomReadIpRateThrottle

ROOT = Path(__file__).resolve().parents[2]
PROM_IMAGE = os.environ.get(
    "BA_TEST_PROM",
    "prom/prometheus:v3.5.0@sha256:63805ebb8d2b3920190daf1cb14a60871b16fd38bed42b857a3182bc621f4996",
)
SECRET_IP = "198.51.100.77"
SECRET_TEXT = "secret-backend-detail"


def _metric_value(
    payload: bytes,
    *,
    scope: str,
    exception_type: str,
    fail_closed: str,
) -> float:
    for family in text_string_to_metric_families(payload.decode("utf-8")):
        for sample in family.samples:
            if sample.name != "ba_throttle_cache_failures_total":
                continue
            if (
                sample.labels.get("scope") == scope
                and sample.labels.get("exception_type") == exception_type
                and sample.labels.get("fail_closed") == fail_closed
            ):
                return float(sample.value)
    return 0.0


def _set_metrics_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BA_METRICS_ENABLED", "1")
    monkeypatch.setenv("BA_METRICS_ALLOWED_CIDRS", "127.0.0.1/32")


def _child_pids(parent: int) -> list[int]:
    try:
        raw = Path(f"/proc/{parent}/task/{parent}/children").read_text(encoding="utf-8")
    except OSError:
        return []
    return [int(pid) for pid in raw.split() if pid.isdigit()]


def _install_failing_cache(monkeypatch: pytest.MonkeyPatch, exc: BaseException) -> None:
    def failing_cache(self: object) -> object:
        raise exc

    monkeypatch.setattr(throttling.ThrottleCacheMixin, "cache", property(failing_cache))


def test_redis_error_and_os_error_increment_prometheus_counter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scope = "metrics_redis_scope"
    before = _metric_value(
        metrics.render_metrics(),
        scope=scope,
        exception_type="RedisError",
        fail_closed="false",
    )
    metrics.record_throttle_cache_failure(scope, RedisError(SECRET_TEXT), fail_closed=False)
    metrics.record_throttle_cache_failure(scope, OSError(SECRET_TEXT), fail_closed=False)
    payload = metrics.render_metrics()
    assert (
        _metric_value(payload, scope=scope, exception_type="RedisError", fail_closed="false")
        - before
        == 1
    )
    assert _metric_value(payload, scope=scope, exception_type="OSError", fail_closed="false") == 1


def test_throttle_failure_recording_path_updates_metric(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(throttling, "_last_failure_log", -1e9)
    before = _metric_value(
        metrics.render_metrics(),
        scope="metrics_throttle_path",
        exception_type="RedisError",
        fail_closed="false",
    )
    throttling._record_throttle_failure(
        "metrics_throttle_path", RedisError(SECRET_TEXT), fail_closed=False
    )
    after = _metric_value(
        metrics.render_metrics(),
        scope="metrics_throttle_path",
        exception_type="RedisError",
        fail_closed="false",
    )
    assert after - before == 1


def test_fail_open_and_fail_closed_labels_are_distinct(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scope = "metrics_policy_scope"
    metrics.record_throttle_cache_failure(scope, RedisError(SECRET_TEXT), fail_closed=False)
    metrics.record_throttle_cache_failure(scope, RedisError(SECRET_TEXT), fail_closed=True)
    payload = metrics.render_metrics()
    assert (
        _metric_value(payload, scope=scope, exception_type="RedisError", fail_closed="false") == 1
    )
    assert _metric_value(payload, scope=scope, exception_type="RedisError", fail_closed="true") == 1


def test_labels_never_contain_identity_or_exception_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    metrics.record_throttle_cache_failure(
        SECRET_IP,
        RuntimeError(SECRET_TEXT),
        fail_closed=False,
    )
    payload = metrics.render_metrics().decode("utf-8")
    assert "ba_throttle_cache_failures_total" in payload
    assert SECRET_IP not in payload
    assert SECRET_TEXT not in payload
    assert 'scope="unknown"' in payload
    assert 'exception_type="other"' in payload
    assert 'fail_closed="false"' in payload


def test_metrics_failure_does_not_change_fail_open_or_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BrokenMetric:
        def labels(self, **kwargs: str):
            raise RuntimeError("metrics backend unavailable")

    monkeypatch.setattr(metrics, "_throttle_cache_failures", BrokenMetric())
    _install_failing_cache(monkeypatch, RedisError(SECRET_TEXT))
    request = SimpleNamespace(
        user=SimpleNamespace(is_authenticated=False),
        META={"REMOTE_ADDR": SECRET_IP},
        session={"id": "secret-session"},
        guest_id="secret-guest",
    )
    view = SimpleNamespace()
    assert RoomReadIpRateThrottle().allow_request(request, view) is True
    assert throttling.ReportsIpRateThrottle().allow_request(request, view) is False


def test_metrics_endpoint_enabled_only_for_monitoring_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = Client()
    _set_metrics_env(monkeypatch)
    assert resolve("/internal/metrics").func is metrics.metrics_view
    response = client.get("/internal/metrics", REMOTE_ADDR="203.0.113.10")
    assert response.status_code == 403
    response = client.get(
        "/internal/metrics",
        REMOTE_ADDR="203.0.113.10",
        HTTP_X_FORWARDED_FOR="127.0.0.1",
    )
    assert response.status_code == 403
    response = client.get(
        "/internal/metrics",
        REMOTE_ADDR="172.16.0.5",
        HTTP_X_FORWARDED_FOR="127.0.0.1",
    )
    assert response.status_code == 403
    response = client.get(
        "/internal/metrics",
        REMOTE_ADDR="127.0.0.1",
        HTTP_X_FORWARDED_FOR="",
    )
    assert response.status_code == 403
    response = client.get(
        "/internal/metrics",
        REMOTE_ADDR="127.0.0.1",
        HTTP_FORWARDED="for=127.0.0.1",
    )
    assert response.status_code == 403
    ok = client.get("/internal/metrics", REMOTE_ADDR="127.0.0.1")
    assert ok.status_code == 200
    assert ok["Content-Type"].startswith("text/plain")
    assert ok["Cache-Control"] == "no-store"
    assert b"ba_throttle_cache_failures_total" in ok.content
    response = client.post("/internal/metrics", REMOTE_ADDR="127.0.0.1")
    assert response.status_code == 405
    assert response["Allow"] == "GET, HEAD"


def test_metrics_endpoint_is_404_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BA_METRICS_ENABLED", raising=False)
    response = Client().get("/internal/metrics", REMOTE_ADDR="127.0.0.1")
    assert response.status_code == 404
    assert b"ba_throttle_cache_failures_total" not in response.content


def test_multiprocess_worker_aggregation_and_restart_are_cumulative(
    tmp_path: Path,
) -> None:
    multiproc = tmp_path / "multiproc"
    multiproc.mkdir()
    worker = """
import os
from apps.core.metrics import record_throttle_cache_failure
from redis.exceptions import RedisError
for _ in range(int(os.environ["WORKER_INC"])):
    record_throttle_cache_failure("multiproc_scope", RedisError("synthetic"), fail_closed=False)
"""
    render = """
from apps.core.metrics import render_metrics
print(render_metrics().decode("utf-8"))
"""
    env = dict(os.environ)
    env.update(
        {
            "PROMETHEUS_MULTIPROC_DIR": str(multiproc),
            "PYTHONPATH": os.pathsep.join(
                item for item in (os.environ.get("PYTHONPATH", ""), str(ROOT)) if item
            ),
        }
    )
    for count in ("2", "3"):
        child_env = dict(env)
        child_env["WORKER_INC"] = count
        subprocess.run([sys.executable, "-c", worker], cwd=ROOT, env=child_env, check=True)
    result = subprocess.run(
        [sys.executable, "-c", render],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert (
        _metric_value(
            result.stdout.encode(),
            scope="multiproc_scope",
            exception_type="RedisError",
            fail_closed="false",
        )
        == 5
    )


def test_real_gunicorn_workers_aggregate_metrics(
    tmp_path: Path,
) -> None:
    gunicorn = str(Path(sys.executable).with_name("gunicorn"))
    if not Path(gunicorn).exists():
        gunicorn = shutil.which("gunicorn")
    if gunicorn is None:
        pytest.skip("gunicorn is not installed")
    multiproc = tmp_path / "multiproc"
    app_file = tmp_path / "metrics_app.py"
    app_file.write_text(
        """\
from apps.core.metrics import record_throttle_cache_failure, render_metrics
from redis.exceptions import RedisError


def application(environ, start_response):
    if environ.get("PATH_INFO") == "/metrics":
        body = render_metrics()
        start_response("200 OK", [("Content-Type", "text/plain; version=0.0.4")])
        return [body]
    record_throttle_cache_failure("gunicorn_scope", RedisError("synthetic"), fail_closed=False)
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"ok"]
""",
        encoding="utf-8",
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    env = dict(os.environ)
    env.update(
        {
            "PROMETHEUS_MULTIPROC_DIR": str(multiproc),
            "PYTHONPATH": os.pathsep.join(
                item
                for item in (os.environ.get("PYTHONPATH", ""), str(ROOT), str(tmp_path))
                if item
            ),
        }
    )
    process = subprocess.Popen(
        [
            gunicorn,
            "--workers",
            "2",
            "--bind",
            f"127.0.0.1:{port}",
            "--config",
            str(ROOT / "gunicorn.conf.py"),
            "metrics_app:application",
        ],
        cwd=tmp_path,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        for _ in range(50):
            try:
                probe = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                probe.request("GET", "/metrics")
                probe_response = probe.getresponse()
                probe_response.read()
                probe.close()
                if probe_response.status == 200:
                    break
            except OSError:
                time.sleep(0.2)
        else:
            pytest.fail("gunicorn did not become ready")
        for _ in range(10):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            conn.request("GET", "/hit")
            response = conn.getresponse()
            response.read()
            assert response.status == 200
            conn.close()

        children = _child_pids(process.pid)
        assert children, "gunicorn did not expose worker pids via /proc"
        os.kill(children[0], signal.SIGTERM)
        for _ in range(100):
            current = _child_pids(process.pid)
            if len(current) >= 2 and children[0] not in current:
                break
            time.sleep(0.1)
        else:
            pytest.fail("gunicorn did not replace the terminated worker")
        # A replacement worker must add to, not reset, the cumulative value.
        for _ in range(2):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            conn.request("GET", "/hit")
            response = conn.getresponse()
            response.read()
            assert response.status == 200
            conn.close()
        expected = 12
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        conn.request("GET", "/metrics")
        response = conn.getresponse()
        payload = response.read()
        conn.close()
        assert response.status == 200
        assert (
            _metric_value(
                payload,
                scope="gunicorn_scope",
                exception_type="RedisError",
                fail_closed="false",
            )
            == expected
        )
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def test_gunicorn_master_start_clears_only_prometheus_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    multiproc = tmp_path / "multiproc"
    multiproc.mkdir()
    stale = [
        multiproc / "counter_111.db",
        multiproc / "gauge_222.db",
        multiproc / "histogram_333.db",
        multiproc / "summary_444.db",
    ]
    for path in stale:
        path.write_text("stale", encoding="utf-8")
    keep = multiproc / "worker_note.txt"
    keep.write_text("keep", encoding="utf-8")
    directory = multiproc / "counter_555.db"
    directory.mkdir()
    symlink = multiproc / "counter_666.db"
    symlink.symlink_to(keep)
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(multiproc))

    config = runpy.run_path(str(ROOT / "gunicorn.conf.py"))
    config["on_starting"](None)

    assert not any(path.exists() for path in stale)
    assert keep.exists()
    assert directory.is_dir()
    assert symlink.is_symlink()


def test_monitoring_overlay_has_no_public_ports_and_internal_network() -> None:
    overlay = yaml.safe_load((ROOT / "compose.monitoring.yml").read_text(encoding="utf-8"))
    prometheus = overlay["services"]["prometheus"]
    assert "ports" not in prometheus
    assert prometheus["networks"] == ["monitoring"]
    assert overlay["networks"]["monitoring"]["internal"] is True
    web = overlay["services"]["web"]
    assert web["environment"]["BA_METRICS_ENABLED"] == "1"
    assert "monitoring" in web["networks"]
    for name in ("dev.conf", "e2e.conf", "staging.conf.j2"):
        config = (ROOT / "infra/nginx" / name).read_text(encoding="utf-8")
        assert "location = /internal/metrics { return 404; }" in config


def test_promtool_validates_config_rules_and_firing_scenarios(tmp_path: Path) -> None:
    if shutil.which("docker") is None:
        pytest.skip("docker is required")
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        pytest.skip("docker daemon is unavailable")
    monitoring = str(ROOT / "infra/monitoring")
    base = ["docker", "run", "--rm", "--entrypoint", "promtool"]
    mount = ["-v", f"{monitoring}:/etc/prometheus:ro", PROM_IMAGE]
    check = subprocess.run(
        base + mount + ["check", "config", "/etc/prometheus/prometheus.yml"],
        capture_output=True,
        text=True,
    )
    assert check.returncode == 0, check.stderr
    rules = subprocess.run(
        base + mount + ["test", "rules", "/etc/prometheus/alerts.test.yml"],
        capture_output=True,
        text=True,
    )
    assert rules.returncode == 0, rules.stderr
    assert "SUCCESS" in rules.stdout


def test_metrics_import_before_gunicorn_start(tmp_path: Path) -> None:
    # The web entrypoint runs migrations before Gunicorn creates this directory.
    directory = tmp_path / "before-gunicorn"
    subprocess.run(
        [sys.executable, "-c", "import apps.core.metrics"],
        cwd=ROOT,
        env={**os.environ, "BA_METRICS_ENABLED": "1", "PROMETHEUS_MULTIPROC_DIR": str(directory)},
        check=True,
    )
    assert not directory.exists()


def test_delivery_drill_keeps_synthetic_mail_isolated() -> None:
    directory = ROOT / "infra/monitoring/drill"
    stack = yaml.safe_load((directory / "compose.yml").read_text())
    assert stack["networks"] == {"default": {"internal": True}}
    for service in stack["services"].values():
        assert not ({"ports", "network_mode", "networks", "env_file"} & service.keys())
        assert "@sha256:" in service["image"]
    assert (
        "../alerts.yml:/etc/prometheus/alerts.yml:ro" in stack["services"]["prometheus"]["volumes"]
    )
    router = yaml.safe_load((directory / "alertmanager.yml").read_text())
    assert router["global"]["smtp_smarthost"] == "mail:1025"
    (email,) = router["receivers"][0]["email_configs"]
    assert email["to"] == "operator@example.invalid"
    assert email["send_resolved"] is True
