"""Exercise both alert transitions using only the drill's private network."""

import json
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

METRICS = Path("metrics.txt")
ALERTS = ("BreaktimePublicationFailed", "BreaktimeBackupFailed")


def wait_for(status: str, alert: str) -> None:
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        try:
            with urlopen("http://mail:8025/api/v1/messages", timeout=3) as response:
                messages = json.load(response)["messages"]
        except URLError, TimeoutError:
            time.sleep(1)
            continue
        for message in messages:
            if message["Subject"] != f"{status} {alert}":
                continue
            if [entry["Address"] for entry in message["To"]] != ["operator@example.invalid"]:
                raise RuntimeError("Unexpected drill recipient")
            print(f"Mailpit received {status} for {alert}", flush=True)  # noqa: T201 - drill output
            return
        time.sleep(1)
    raise TimeoutError(f"Missing {status} notification")


for failures, status in [(1, "firing"), (0, "resolved")]:
    pending = METRICS.with_suffix(".new")
    pending.write_text(
        f"ba_publication_failures_last_hour {failures}\n"
        f"ba_backup_last_attempt_failed {failures}\n"
        'ba_probe_success{probe="backup_remote"} 1\n',
        encoding="ascii",
    )
    pending.replace(METRICS)
    for alert in ALERTS:
        wait_for(status, alert)
