"""Exercise real settings and SDK in an offline container with a synthetic error."""

import os
from unittest.mock import patch

import sentry_sdk
from sentry_sdk.transport import HttpTransport


def main() -> None:
    marker = "synthetic-private-7d77"
    os.environ.update(
        DJANGO_SETTINGS_MODULE="config.settings.staging",
        DJANGO_SECRET_KEY="offline-test-key",
        BA_SETTINGS_PROFILE="staging",
        SENTRY_DSN="https://example@errors.invalid/1",
        SENTRY_ENV="staging",
        SENTRY_RELEASE="sha-" + "b" * 40,
    )
    with patch.object(HttpTransport, "capture_envelope", autospec=True) as capture:
        from config.settings import staging  # noqa: F401 - initialises the installed SDK

        sentry_sdk.set_user({"id": marker})
        sentry_sdk.set_extra("task", marker)
        sentry_sdk.add_breadcrumb(message=marker)
        try:
            raise ValueError(marker)
        except ValueError:
            identifier = sentry_sdk.capture_exception()
        capture.assert_called_once()
        envelope = capture.call_args.args[1]
        assert identifier and envelope.headers == {"event_id": identifier}
        assert marker.encode() not in envelope.serialize()
        (item,) = envelope.items
        event = item.get_event()
        assert event["exception"]["values"][0]["type"] == "ValueError"
        assert event["release"] == os.environ["SENTRY_RELEASE"]
        assert event["environment"] == "staging"
        print("Offline exception filtered, class and release preserved")  # noqa: T201


if __name__ == "__main__":
    main()
