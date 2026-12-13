"""Gunicorn lifecycle hooks for Prometheus multiprocess metrics.

The master clears the shared directory on a full Gunicorn start. Worker
restarts deliberately keep their old files: the metric is cumulative for the
container lifetime, so a graceful restart neither resets the aggregate nor
double-counts a worker. A full container/Gunicorn restart starts a new counter
series, which Prometheus treats as a counter reset.
"""

from __future__ import annotations

import os
from pathlib import Path


def on_starting(server) -> None:
    path = os.environ.get("PROMETHEUS_MULTIPROC_DIR", "").strip()
    if not path:
        return
    try:
        Path(path).mkdir(mode=0o700, parents=True, exist_ok=True)
        for entry in Path(path).iterdir():
            prefix = entry.name.split("_", 1)[0]
            if (
                entry.is_file()
                and not entry.is_symlink()
                and entry.name.endswith(".db")
                and prefix in {"counter", "gauge", "histogram", "summary"}
            ):
                entry.unlink()
    except OSError:
        # Metrics must never block application startup.
        return
