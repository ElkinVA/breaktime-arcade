from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

yaml = pytest.importorskip("yaml")

ROOT = Path(__file__).resolve().parents[2]
COMPOSE_FILES = (
    "compose.yml",
    "compose.dev-lite.yml",
    "compose.staging.yml",
    "compose.prod.yml",
)

ZIP_WORKER_ENV = {
    "DJANGO_SETTINGS_MODULE": "${DJANGO_SETTINGS_MODULE:-config.settings.prod}",
    "BA_RUNTIME_ROLE": "zip-worker",
    "CELERY_BROKER_URL": "redis://redis-zip:6379/0",
    "RUN_MIGRATIONS": "0",
    "RUN_COLLECTSTATIC": "0",
    "ZIP_QUOTA_STATE_ROOT": "${ZIP_QUOTA_STATE_ROOT:-/var/ba/zip/quota}",
    "ZIP_STORAGE_QUOTA_BYTES": "${ZIP_STORAGE_QUOTA_BYTES:-2147483648}",
    "ZIP_STORAGE_MIN_FREE_BYTES": "${ZIP_STORAGE_MIN_FREE_BYTES:-157286400}",
    "ZIP_QUOTA_RESERVATION_TTL_SECONDS": "${ZIP_QUOTA_RESERVATION_TTL_SECONDS:-3600}",
    "ZIP_DISK_RESERVE_BYTES": "${ZIP_DISK_RESERVE_BYTES:-157286400}",
    "ZIP_JOB_DEADLINE_SECONDS": "${ZIP_JOB_DEADLINE_SECONDS:-50}",
    "ZIP_JOB_MAX_BYTES": "${ZIP_JOB_MAX_BYTES:-125829120}",
    "ZIP_STAGING_TTL_SECONDS": "${ZIP_STAGING_TTL_SECONDS:-3600}",
    "ZIP_COMPLETED_TTL_SECONDS": "${ZIP_COMPLETED_TTL_SECONDS:-86400}",
}
SECRET_NAME = re.compile(
    r"(?i)(password|secret|token|passphrase|dsn|hmac|signing|credential|access[_-]?key|api[_-]?key)"
)
SECRET_ENV_NAMES = {
    "ANON_SIGNING_KEY",
    "BACKUP_PASSPHRASE",
    "BACKUP_TARGET_URI",
    "DATABASE_URL",
    "DJANGO_SECRET_KEY",
    "EMAIL_PASSWORD",
    "NICKNAME_HMAC_KEY",
    "POSTGRES_PASSWORD",
    "S3_ACCESS_KEY",
    "S3_SECRET_KEY",
    "SENTRY_DSN",
    "SESSION_BINDING_KEY",
    "TOTP_ISSUER",
}
INTERPOLATION = re.compile(r"^\$\{[A-Z_]+:-(?P<default>.*)\}$")

# The secret-free sandbox runner copies only application/test roots, so these
# infrastructure files are absent there. CI/`make test` run from the repository
# root and must execute every assertion below.
pytestmark = pytest.mark.skipif(
    not all((ROOT / name).is_file() for name in COMPOSE_FILES),
    reason="compose files are not present in the sandbox copy",
)


class _Loader(yaml.SafeLoader):
    """SafeLoader with the Compose merge tags used by compose.prod.yml."""


def _override(loader: Any, node: Any) -> list[Any]:
    return loader.construct_sequence(node, deep=True)


_Loader.add_constructor("!override", _override)
_Loader.add_constructor("!reset", _override)


def _load(name: str) -> dict[str, Any]:
    return yaml.load((ROOT / name).read_text(encoding="utf-8"), Loader=_Loader) or {}


def _default(value: str) -> str:
    match = INTERPOLATION.fullmatch(value)
    assert match is not None, value
    return match.group("default")


def _int_product(expression: str) -> int:
    result = 1
    for factor in expression.split("*"):
        result *= int(factor.strip())
    return result


def test_zip_worker_isolation() -> None:
    data = _load("compose.yml")
    service = data["services"]["zip-worker"]

    assert service["networks"] == ["zipnet"]
    assert data["networks"]["zipnet"] == {"internal": True}
    assert "zipnet" not in data["services"]["redis-broker"]["networks"]
    assert service["read_only"] is True
    assert service["pids_limit"] == 64
    assert service["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in service["security_opt"]
    assert service["mem_limit"] == "512m"
    assert service["cpus"] == "1.0"
    assert "/tmp:rw,size=64m,mode=1777" in service["tmpfs"]
    assert "zip" in service["command"]
    assert "-Q" in service["command"]
    assert "--pool=prefork" in service["command"]
    assert service["entrypoint"] == ["/app/infra/scripts/entrypoint-zip-worker.sh"]
    assert service["volumes"] == [
        "zip_uploads:/var/ba/zip/uploads:ro",
        "zip_artifacts:/var/ba/zip/artifacts",
        "zip_quota:/var/ba/zip/quota",
    ]
    assert service["depends_on"] == {
        "zip-volume-init": {"condition": "service_completed_successfully"},
        "redis-zip": {"condition": "service_healthy"},
    }


def test_zip_worker_has_no_env_file_and_exact_allowlist() -> None:
    service = _load("compose.yml")["services"]["zip-worker"]

    assert "env_file" not in service
    assert service["environment"] == ZIP_WORKER_ENV


def test_zip_worker_environment_has_no_secret_names() -> None:
    environment = _load("compose.yml")["services"]["zip-worker"]["environment"]

    assert not set(environment) & SECRET_ENV_NAMES
    assert not [name for name in environment if SECRET_NAME.search(name)]


def test_zip_worker_env_defaults_match_settings() -> None:
    source = (ROOT / "config/settings/base.py").read_text(encoding="utf-8")
    environment = _load("compose.yml")["services"]["zip-worker"]["environment"]

    for name, value in ZIP_WORKER_ENV.items():
        if name in {
            "RUN_MIGRATIONS",
            "RUN_COLLECTSTATIC",
            "ZIP_QUOTA_STATE_ROOT",
            "BA_RUNTIME_ROLE",
        }:
            continue
        if name == "DJANGO_SETTINGS_MODULE":
            assert _default(value) == "config.settings.prod"
            continue
        if name == "CELERY_BROKER_URL":
            assert value == "redis://redis-zip:6379/0"
            assert '"redis://redis-broker:6379/2"' in source
            continue
        match = re.search(rf'env_int\("{name}", ([^)\n]+)\)', source)
        assert match is not None, name
        expression = match.group(1).strip()
        if expression == "ZIP_DISK_RESERVE_BYTES":
            assert _default(value) == _default(environment["ZIP_DISK_RESERVE_BYTES"])
        else:
            assert int(_default(value)) == _int_product(expression)


def test_zip_quota_environment_matches_web_exactly() -> None:
    data = _load("compose.yml")
    web = data["services"]["web"]["environment"]
    zip_worker = data["services"]["zip-worker"]["environment"]

    for name in (
        "ZIP_QUOTA_STATE_ROOT",
        "ZIP_STORAGE_QUOTA_BYTES",
        "ZIP_STORAGE_MIN_FREE_BYTES",
        "ZIP_QUOTA_RESERVATION_TTL_SECONDS",
    ):
        assert zip_worker[name] == web[name]


def test_prod_overlay_only_pins_zip_worker_image() -> None:
    prod = _load("compose.prod.yml") or {}
    services = prod.get("services") or {}
    service = services.get("zip-worker")

    # Production pins the release image but must not add an env_file or
    # change the secret-free environment/isolation asserted above.
    assert service is not None
    assert set(service) == {"image"}
    assert service["image"].startswith("ba/app:${IMAGE_TAG:?")


def test_zip_broker_is_isolated_from_default_broker() -> None:
    data = _load("compose.yml")
    zip_worker = data["services"]["zip-worker"]
    zip_broker = data["services"]["redis-zip"]

    assert zip_worker["environment"]["CELERY_BROKER_URL"] == "redis://redis-zip:6379/0"
    assert zip_worker["networks"] == ["zipnet"]
    assert "zipnet" not in data["services"]["redis-broker"]["networks"]
    assert set(zip_broker["networks"]) == {"internal", "zipnet"}
    assert zip_worker["depends_on"]["redis-zip"] == {"condition": "service_healthy"}
    assert "redis-broker" not in zip_worker["depends_on"]
    assert "redis_zip_data:/data" in zip_broker["volumes"]
    assert "redis_zip_data" in data["volumes"]
    # Publishers must use the isolated broker explicitly, not the shared one.
    for service in ("web", "worker"):
        value = data["services"][service]["environment"]["CELERY_ZIP_BROKER_URL"]
        assert value == "${CELERY_ZIP_BROKER_URL:-redis://redis-zip:6379/0}"


@pytest.mark.parametrize("service", ["worker", "zip-worker"])
def test_worker_healthcheck_allows_celery_control_latency(service: str) -> None:
    """The dev-lite solo worker needs a realistic control-queue round trip.

    A 5 s ``celery inspect ping`` deadline produced false unhealthy states
    although the worker was alive and the broker queues were empty.
    """
    healthcheck = _load("compose.yml")["services"][service]["healthcheck"]

    prefix = "zip" if service == "zip-worker" else "celery"
    assert healthcheck["test"][0] == "CMD-SHELL"
    command = " ".join(healthcheck["test"][1].split())
    assert command == (
        "if test -f /app/config/worker_ping.py; then "
        f"exec timeout -k 2 20 python -I /app/config/worker_ping.py {prefix}; fi; "
        f"timeout -k 2 20 celery -A config inspect ping -d {prefix}@$$HOSTNAME -t 10 | grep -q pong"
    )
    assert healthcheck["interval"] == "30s"
    assert healthcheck["retries"] == 3
    assert healthcheck["timeout"] == "25s"


def test_regular_worker_does_not_consume_zip() -> None:
    service = _load("compose.yml")["services"]["worker"]
    command = service["command"]

    assert "-Q" in command
    assert "default,celery" in command
    assert "zip" not in command
    # The default worker, not the read-only zip-worker, owns upload cleanup;
    # its inherited media/app_var/static mounts must survive the override.
    assert service["volumes"] == [
        "static_data:/app/staticfiles",
        "media_data:/app/media",
        "app_var:/app/var",
        "runtime_data:/app/runtime",
        "zip_uploads:/var/ba/zip/uploads",
    ]
    assert service["environment"]["ZIP_PUBLIC_RUNTIME_ROOT"] == "/app/runtime"


def test_web_volume_access() -> None:
    data = _load("compose.yml")
    service = data["services"]["web"]

    assert "zip_uploads:/var/ba/zip/uploads" in service["volumes"]
    assert "zip_artifacts:/var/ba/zip/artifacts:ro" in service["volumes"]
    assert "zip_quota:/var/ba/zip/quota" in service["volumes"]
    assert "runtime_data:/app/runtime" in service["volumes"]
    assert service["environment"]["ZIP_PUBLIC_RUNTIME_ROOT"] == "/app/runtime"
    assert "runtime_data:/app/runtime:ro" in data["services"]["nginx"]["volumes"]


def test_zip_volume_init_hands_roots_to_shared_uid() -> None:
    data = _load("compose.yml")
    service = data["services"]["zip-volume-init"]
    command = " ".join(service["command"])

    assert service["user"] == "0:0"
    assert "10001:10001" in command
    assert "chmod 700" in command
    assert "/var/ba/zip/quota" in command
    assert service["cap_drop"] == ["ALL"]
    assert set(service["cap_add"]) == {"CHOWN", "DAC_OVERRIDE", "FOWNER"}
    assert service["network_mode"] == "none"
    assert service["volumes"] == [
        "zip_uploads:/var/ba/zip/uploads",
        "zip_artifacts:/var/ba/zip/artifacts",
        "zip_quota:/var/ba/zip/quota",
        "runtime_data:/app/runtime",
    ]
    assert data["services"]["web"]["depends_on"]["zip-volume-init"] == {
        "condition": "service_completed_successfully"
    }


def test_system_wide_quota_is_shared_and_configured() -> None:
    data = _load("compose.yml")
    web_env = data["services"]["web"]["environment"]
    zip_env = data["services"]["zip-worker"]["environment"]

    for environment in (web_env, zip_env):
        # Raw YAML keeps the compose interpolation expression; the default
        # must point at the shared volume and be non-zero.
        assert "/var/ba/zip/quota" in environment["ZIP_QUOTA_STATE_ROOT"]
        assert "2147483648" in environment["ZIP_STORAGE_QUOTA_BYTES"]
        assert "157286400" in environment["ZIP_STORAGE_MIN_FREE_BYTES"]
        assert "3600" in environment["ZIP_QUOTA_RESERVATION_TTL_SECONDS"]
    # The quota state must be a real shared volume, not a path inside the
    # read-only zip_uploads mount.
    assert "zip_quota" in data["volumes"]
    assert "zip_quota:/var/ba/zip/quota" in data["services"]["web"]["volumes"]
    assert "zip_quota:/var/ba/zip/quota" in data["services"]["zip-worker"]["volumes"]
    # Published runtimes are never included in the quota roots/mounts.
    assert "zip_quota:/app/runtime" not in data["services"]["web"]["volumes"]


def test_dev_lite_and_staging_overlays() -> None:
    dev = _load("compose.dev-lite.yml")
    dev_zip = dev["services"]["zip-worker"]
    assert dev_zip["environment"]["DJANGO_SETTINGS_MODULE"] == "config.settings.dev"
    assert "env_file" not in dev_zip
    assert "default,celery" in dev["services"]["worker"]["command"]

    staging = _load("compose.staging.yml")
    staging_zip = staging["services"]["zip-worker"]
    assert "env_file" not in staging_zip
    assert staging_zip["environment"]["DJANGO_SETTINGS_MODULE"] == "config.settings.staging"
    # The staging overlay must not weaken base isolation or widen the env.
    for key in ("networks", "security_opt", "cap_drop", "read_only", "tmpfs", "volumes", "user"):
        assert key not in staging_zip
    assert set(staging_zip["environment"]) == {"DJANGO_SETTINGS_MODULE"}
