"""One-shot health check. Run by file path with python -I, outside the Django app."""

import os
import socket
import sys

from celery import Celery

# The solo development worker can spend several seconds handling a task before
# responding to a control message. Compose also bounds broker connection time.
REPLY_TIMEOUT = 10


def main(prefix: str) -> int:
    if prefix not in {"celery", "zip"}:
        return 1
    # Both workers receive their own broker URL. Never fall back to the main
    # broker from the isolated ZIP worker, even if its environment is incomplete.
    broker = os.environ.get("CELERY_BROKER_URL")
    if not broker:
        return 1
    target = f"{prefix}@{socket.gethostname()}"
    try:
        # Only the control client is needed. Skip Django setup and task discovery.
        with Celery("probe", broker=broker, fixups=[], set_as_current=False) as app:
            replies = app.control.ping(destination=[target], timeout=REPLY_TIMEOUT)
    except Exception:
        # Broker exceptions may include the URL in the Docker health log.
        return 1
    return 0 if replies == [{target: {"ok": "pong"}}] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) == 2 else 1)
