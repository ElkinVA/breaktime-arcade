"""Small, testable helpers for the local browser-E2E fixtures."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pyotp

ROOT = Path(__file__).resolve().parents[2]
BASE_COMPOSE_FILES = ("compose.yml", "compose.dev-lite.yml")
ISOLATED_PROJECT = "ba-e2e"


def compose_args() -> tuple[str, ...]:
    """Return the compose invocation for the stack under test.

    The isolated LR-3 option B project (``ba-e2e``) must also load
    ``compose.e2e.yml`` so its overrides match the running containers. Every
    other invocation keeps the original dev-lite command unchanged.
    """
    project = os.environ.get("COMPOSE_PROJECT_NAME", "")
    args = ["compose"]
    files = BASE_COMPOSE_FILES
    if project == ISOLATED_PROJECT:
        args.extend(["-p", project])
        files = (*BASE_COMPOSE_FILES, "compose.e2e.yml")
    for compose_file in files:
        args.extend(["-f", compose_file])
    return tuple(args)


class FixtureError(RuntimeError):
    """An E2E fixture command could not run or did not succeed."""


def compose_exec(
    args: Sequence[str],
    *,
    user: str = "1000:1000",
    env: Sequence[str] = (),
    timeout: int = 120,
    runner: Callable[..., Any] = subprocess.run,
    docker_path: str | None = None,
) -> Any:
    """Run one fixed command in the dev ``web`` container.

    E2E setup must fail visibly when Docker, the container or `manage.py shell`
    is unavailable; silently continuing would run tests against a dirty stack.
    """
    docker = docker_path or shutil.which("docker")
    if docker is None:
        raise FixtureError("BA_E2E requires Docker for the local dev stack fixture")
    command = [docker, *compose_args(), "exec", "-T", "--user", user]
    for item in env:
        command.extend(["-e", item])
    command.extend(["web", *args])
    try:
        completed = runner(
            command,
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise FixtureError(f"E2E fixture command timed out after {timeout}s: {args[0]}") from exc
    if completed.returncode != 0:
        stdout = str(getattr(completed, "stdout", ""))[-2000:]
        stderr = str(getattr(completed, "stderr", ""))[-2000:]
        raise FixtureError(
            f"E2E fixture command failed ({completed.returncode}): {args[0]}\n"
            f"stdout: {stdout}\nstderr: {stderr}"
        )
    return completed


def fresh_totp(secret: str, *, after: int | None = None) -> tuple[str, int]:
    """Use the current interval even after a long wait for a scheduled release."""
    totp = pyotp.TOTP(secret)
    deadline = time.monotonic() + totp.interval + 5
    while True:
        current = int(time.time()) // totp.interval
        # Never select the previous interval. It may expire during submission.
        counter = current if after is None else max(current, after + 1)
        if counter <= current + 1:
            return totp.at(counter * totp.interval), counter
        if time.monotonic() >= deadline:
            raise AssertionError("Could not obtain a fresh TOTP window")
        time.sleep(1)
