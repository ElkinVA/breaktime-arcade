from unittest.mock import MagicMock

import pytest

from config import worker_ping


@pytest.fixture
def factory(monkeypatch):
    make = MagicMock()
    monkeypatch.setattr(worker_ping, "Celery", make)
    monkeypatch.setattr(worker_ping.socket, "gethostname", lambda: "node")
    monkeypatch.setenv("CELERY_BROKER_URL", "redis://own-broker:6379/0")
    return make


@pytest.mark.parametrize("prefix", ["celery", "zip"])
def test_accepts_only_the_targeted_worker(factory, prefix):
    target = f"{prefix}@node"
    ping = factory.return_value.__enter__.return_value.control.ping
    ping.return_value = [{target: {"ok": "pong"}}]
    assert worker_ping.main(prefix) == 0
    factory.assert_called_once_with(
        "probe", broker="redis://own-broker:6379/0", fixups=[], set_as_current=False
    )
    ping.assert_called_once_with(destination=[target], timeout=10)


@pytest.mark.parametrize(
    "reply",
    [
        None,
        [],
        [{"celery@node": {"ok": "pong"}}],
        [{"zip@other": {"ok": "pong"}}],
        [{"zip@node": {"error": "pong"}}],
        [{"zip@node": {"ok": "not pong"}}],
        [{"zip@node": {"ok": "pong"}}, {"zip@node": {"ok": "pong"}}],
    ],
)
def test_missing_wrong_or_extra_reply_fails(factory, reply):
    factory.return_value.__enter__.return_value.control.ping.return_value = reply
    assert worker_ping.main("zip") == 1


def test_no_cross_broker_fallback(monkeypatch, factory):
    assert worker_ping.main("other") == 1
    monkeypatch.delenv("CELERY_BROKER_URL")
    monkeypatch.setenv("REDIS_BROKER_URL", "redis://regular:6379/2")
    for prefix in ("zip", "celery"):
        assert worker_ping.main(prefix) == 1
    factory.assert_not_called()


def test_connection_error_fails_without_exposing_broker_details(factory, capsys):
    factory.return_value.__enter__.return_value.control.ping.side_effect = OSError("private")
    assert worker_ping.main("celery") == 1
    assert capsys.readouterr() == ("", "")
