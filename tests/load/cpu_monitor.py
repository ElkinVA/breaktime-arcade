"""Align an optional out-of-band CPU probe with the S1/S4 request schedule."""

import json
import shlex
import subprocess
from contextlib import contextmanager
from pathlib import Path

from .cpu_probe import raw_clock


def synchronize(proc):
    trials = []
    for _ in range(3):
        start = raw_clock()
        proc.stdin.write("clock\n")
        proc.stdin.flush()
        remote = float(proc.stdout.readline())
        end = raw_clock()
        trials.append((end - start, remote - (start + end) / 2))
    return min(trials)


def validate(result, duration, before, after):
    rows = result["seconds"]
    if len(rows) != duration:
        raise RuntimeError("Incomplete CPU timeline")
    previous = rows[0]["start_ms"]
    errors = [abs(previous) + result["first_read_ms"]]
    for i, row in enumerate(rows, 1):
        if row["start_ms"] != previous or row["end_ms"] <= previous:
            raise RuntimeError("Invalid CPU timeline")
        previous = row["end_ms"]
        errors.append(abs(previous - 1000 * i) + row["read_ms"])
    drift = abs(after[1] - before[1]) * 1000
    uncertainty = max(before[0], after[0]) * 500 + drift + max(errors)
    result.update(
        rtt_ms=[round(sync[0] * 1000, 3) for sync in (before, after)],
        offset_change_ms=round(drift, 3),
        max_sample_error_ms=round(max(errors), 3),
        aligned=uncertainty < 100,
        clock="CLOCK_MONOTONIC_RAW",
    )
    return result


@contextmanager
def observe(host, name, db_image, minutes):
    source = Path(__file__).with_name("cpu_probe.py").read_text()
    remote = shlex.join(["python3", "-u", "-c", source, name, db_image, str(minutes)])
    ssh = [
        "ssh",
        "-T",
        "-oBatchMode=yes",
        "-oStrictHostKeyChecking=yes",
        "-oServerAliveInterval=15",
        "--",
        host,
        remote,
    ]
    with subprocess.Popen(  # noqa: S603 - fixed command with quoted arguments
        ssh, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as proc:
        if proc.stdout.readline() != "ready\n":
            raise RuntimeError("CPU probe unavailable")
        before = synchronize(proc)
        begin = raw_clock() + 0.5
        proc.stdin.write(f"{begin + before[1]}\n")
        proc.stdin.flush()
        result = {}
        yield begin, result
        if proc.stdout.readline() != "done\n":
            raise RuntimeError("CPU sampling failed")
        after = synchronize(proc)
        data = json.loads(proc.stdout.readline())
        if proc.wait() != 0:
            raise RuntimeError("CPU probe failed")
        result.update(validate(data, minutes * 60, before, after))
