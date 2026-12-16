"""The proxy should retire idle Django sockets before gthread closes them."""

import re
from pathlib import Path

import pytest
from gunicorn.config import Config

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "filename",
    [
        "infra/nginx/dev.conf",
        "infra/nginx/e2e.conf",
        "infra/nginx/staging.conf.j2",
        "infra/nginx/prod.conf.j2",
        "tests/load/server.sh",
    ],
)
def test_django_pool_retires_idle_connections_first(filename):
    text = (ROOT / filename).read_text()
    upstream = re.search(r"upstream\s+django\s*\{([^}]+)\}", text)
    assert upstream
    timeout = re.search(r"\bkeepalive_timeout\s+(\d+)s;", upstream[1])
    assert timeout and 0 < int(timeout[1]) < Config().keepalive
