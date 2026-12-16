"""Read the two disposable cgroups from the drill host. Standalone Python 3.10+."""

import json
import re
import select
import subprocess
import sys
import time
from pathlib import Path

FIELDS = ("usage_usec", "throttled_usec", "nr_periods", "nr_throttled")


def raw_clock():
    return time.clock_gettime(time.CLOCK_MONOTONIC_RAW)


def docker(*args):
    return subprocess.check_output(  # noqa: S603 - fixed Docker inspection commands
        ["sudo", "-n", "docker", *args],  # noqa: S607
        text=True,
    ).splitlines()


def discover(name, db_image):
    if not re.fullmatch(r"ba-s4-[0-9a-f]{24}", name) or not re.fullmatch(
        r"sha256:[0-9a-f]{64}", db_image
    ):
        raise ValueError("Invalid fixture")
    label = "ba.s4=" + name
    ids = docker("ps", "--no-trunc", "--filter", "label=" + label, "-q")
    if len(set(ids)) != 4 or len(ids) != 4:
        raise RuntimeError("Incomplete drill")
    fmt = '{{.Name}} {{.Image}} {{.State.Pid}} {{index .Config.Labels "ba.s4"}}'
    groups = {}
    for line in docker("inspect", "-f", fmt, *ids):
        container, image, pid, marker = line.split()
        if marker != name or not pid.isdecimal() or int(pid) == 0:
            raise RuntimeError("Drill changed")
        if container == "/" + name:
            key = "app"
        elif image == db_image:
            key = "db"
        else:
            continue
        entry = (Path("/proc") / pid / "cgroup").read_text().strip()
        if not entry.startswith("0::/") or len(entry) <= 4 or "\n" in entry:
            raise RuntimeError("Expected cgroup v2")
        group = Path("/sys/fs/cgroup") / entry[4:]
        if key in groups or not group.resolve().is_relative_to("/sys/fs/cgroup"):
            raise RuntimeError("Unexpected cgroup")
        groups[key] = group
    if groups.keys() != {"app", "db"} or groups["app"] == groups["db"]:
        raise RuntimeError("Missing or shared cgroup")
    return groups


def read_cpu(folder):
    stat = dict(line.split() for line in (folder / "cpu.stat").read_text().splitlines())
    counters = {field: int(stat[field]) for field in FIELDS}
    for line in (folder / "cpu.pressure").read_text().splitlines():
        kind, *items = line.split()
        if kind in {"some", "full"}:
            values = dict(item.split("=") for item in items)
            counters[kind + "_usec"] = int(values["total"])
    if len(counters) != len(FIELDS) + 2 or min(counters.values()) < 0:
        raise RuntimeError("Invalid CPU counters")
    return counters


def delta(before, after):
    changes = {key: value - before[key] for key, value in after.items()}
    if before.keys() != after.keys() or min(changes.values()) < 0:
        raise RuntimeError("CPU counters reset")
    return changes


def sample(groups, start, duration):
    rows = []
    previous, old, first_read = start, {}, 0
    for index in range(duration + 1):
        due = start + index
        # The client closes stdin on failure. Never keep sampling an abandoned run.
        begin = raw_clock()
        while begin < due:
            if select.select([sys.stdin], [], [], due - begin)[0]:
                raise RuntimeError("Sampling interrupted")
            begin = raw_clock()
        values = {key: read_cpu(folder) for key, folder in groups.items()}
        end = raw_clock()
        if index:
            rows.append(
                {
                    "start_ms": round((previous - start) * 1000, 3),
                    "end_ms": round((begin - start) * 1000, 3),
                    "read_ms": round((end - begin) * 1000, 3),
                    **{key: delta(old[key], values[key]) for key in groups},
                }
            )
        else:
            first_read = round((end - begin) * 1000, 3)
        previous, old = begin, values
    return {"first_read_ms": first_read, "seconds": rows}


def sync():
    for _ in range(3):
        if input() != "clock":
            raise ValueError("Expected clock request")
        sys.stdout.write(str(raw_clock()) + "\n")


def main():
    name, db_image, minutes = sys.argv[1:]
    duration = int(minutes) * 60
    if not 60 <= duration <= 1800:
        raise ValueError("Invalid duration")
    groups = discover(name, db_image)
    limits = {key: (folder / "cpu.max").read_text().strip() for key, folder in groups.items()}
    sys.stdout.write("ready\n")
    sync()
    start = float(input())
    if not 0 < start - raw_clock() < 5:
        raise ValueError("Missed sampling start")
    result = sample(groups, start, duration)
    if discover(name, db_image) != groups:
        raise RuntimeError("Drill changed")
    sys.stdout.write("done\n")
    sync()
    sys.stdout.write(json.dumps({**result, "cpu_max": limits}) + "\n")


if __name__ == "__main__":
    main()
