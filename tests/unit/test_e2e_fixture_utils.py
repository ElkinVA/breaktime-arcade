"""Regression tests for local E2E fixture command failures."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

import pytest
from tests.e2e.fixture_utils import FixtureError, compose_exec


@dataclass
class _Result:
    returncode: int
    stdout: str = ""
    stderr: str = ""


def test_missing_docker_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tests.e2e.fixture_utils.shutil.which", lambda _name: None)

    with pytest.raises(FixtureError, match="requires Docker"):
        compose_exec(["manage.py", "check"])


def test_failed_container_command_is_reported() -> None:
    def runner(command, **kwargs):
        return _Result(returncode=2, stdout="out", stderr="boom")

    with pytest.raises(FixtureError, match="failed \\(2\\)") as exc_info:
        compose_exec(["manage.py", "check"], docker_path="/usr/bin/docker", runner=runner)

    assert "stdout: out" in str(exc_info.value)
    assert "stderr: boom" in str(exc_info.value)


def test_timeout_is_reported() -> None:
    def runner(command, **kwargs):
        raise subprocess.TimeoutExpired(command, timeout=120)

    with pytest.raises(FixtureError, match="timed out"):
        compose_exec(["manage.py", "check"], docker_path="/usr/bin/docker", runner=runner)


def test_success_uses_fixed_compose_command_without_shell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("COMPOSE_PROJECT_NAME", raising=False)
    captured: dict[str, object] = {}

    def runner(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return _Result(returncode=0)

    compose_exec(
        ["python", "manage.py", "shell", "-c", "print('ok')"],
        docker_path="/usr/bin/docker",
        env=("BA_RUNTIME_ROOT=/app/runtime",),
        runner=runner,
    )

    command = captured["command"]
    assert command == [
        "/usr/bin/docker",
        "compose",
        "-f",
        "compose.yml",
        "-f",
        "compose.dev-lite.yml",
        "exec",
        "-T",
        "--user",
        "1000:1000",
        "-e",
        "BA_RUNTIME_ROOT=/app/runtime",
        "web",
        "python",
        "manage.py",
        "shell",
        "-c",
        "print('ok')",
    ]
    assert captured["kwargs"]["check"] is False
    assert captured["kwargs"]["timeout"] == 120


def test_isolated_project_loads_e2e_compose_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "ba-e2e")
    captured: dict[str, object] = {}

    def runner(command, **kwargs):
        captured["command"] = command
        return _Result(returncode=0)

    compose_exec(
        ["python", "manage.py", "shell", "-c", "print('ok')"],
        docker_path="/usr/bin/docker",
        env=("BA_RUNTIME_ROOT=/app/runtime",),
        runner=runner,
    )

    assert captured["command"] == [
        "/usr/bin/docker",
        "compose",
        "-p",
        "ba-e2e",
        "-f",
        "compose.yml",
        "-f",
        "compose.dev-lite.yml",
        "-f",
        "compose.e2e.yml",
        "exec",
        "-T",
        "--user",
        "1000:1000",
        "-e",
        "BA_RUNTIME_ROOT=/app/runtime",
        "web",
        "python",
        "manage.py",
        "shell",
        "-c",
        "print('ok')",
    ]


def test_crm_step_up_after_scheduled_release_crosses_interval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import pyotp
    from tests.e2e.fixture_utils import fresh_totp

    secret = pyotp.random_base32()
    monkeypatch.setattr("tests.e2e.fixture_utils.time.time", lambda: 3029.9)
    code, counter = fresh_totp(secret, after=95)
    assert counter == 100
    assert pyotp.TOTP(secret).verify(code, for_time=3030, valid_window=1)
    assert fresh_totp(secret, after=counter)[1] == 101
