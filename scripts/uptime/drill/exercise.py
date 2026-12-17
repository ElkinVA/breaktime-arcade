"""Run inside the private drill network with only generated TLS keys and fake mail."""

import json
import ssl
import sys
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import probe
from check import Handler

DIRECTORY = Path("/tmp")  # noqa: S108 - private tmpfs inside the observer
BASELINE = DIRECTORY / "baseline.json"
OUTAGE = {"SkipsterExternalUnavailable", "SkipsterGameTLSFailed", "SkipsterTLSUnavailable"}
MISSING = {"SkipsterExternalProbeMissing"}
BOTH = ("primary", "reserve")


def serve():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain("/site.crt", "/site.key")
    with ThreadingHTTPServer(("", 8443), Handler) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.serve_forever()


def wait_for(description, check, timeout=65):
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        try:
            if check():
                print(f"{description} in {time.monotonic() - start:.1f}s", flush=True)  # noqa: T201
                return
        except URLError, TimeoutError, ConnectionError:
            pass
        time.sleep(2)
    raise TimeoutError(description)


def publish(healthy):
    context = ssl.create_default_context(cafile="/site.crt")

    def observe():
        metrics = probe.observe("portal.test", "play.games.test", context, 8443)
        signals = ("alive", "ready", "game_tls")
        if not all(f"ba_external_{name} {int(healthy)}\n" in metrics for name in signals):
            return False
        probe.publish(DIRECTORY, metrics)
        return True

    wait_for(f"HTTPS observation healthy={healthy}", observe, 30)


def get(url):
    # Every address comes from this module's fixed set of Compose services.
    with urlopen(url, timeout=3) as response:  # noqa: S310
        return json.load(response)


def healthy_rules():
    groups = get("http://prometheus:9090/api/v1/rules")["data"]["groups"]
    rules = [rule for group in groups for rule in group["rules"]]
    return len(rules) == 5 and all(
        rule["health"] == "ok" and rule["state"] == "inactive" for rule in rules
    )


def messages(channel):
    inbox = get(f"http://{channel}:8025/api/v1/messages?limit=100")["messages"]
    for mail in inbox:
        if [item["Address"] for item in mail["To"]] != [f"{channel}@example.invalid"]:
            raise ValueError(f"Unexpected {channel} recipient")
    return {mail["ID"]: mail["Subject"] for mail in inbox}


def verify(status, alerts, channels):
    baseline = json.loads(BASELINE.read_text())
    expected = {f"{status} {name}" for name in alerts}
    pending = {}

    def delivered():
        for channel in channels:
            subjects = {
                subject
                for uid, subject in messages(channel).items()
                if uid not in baseline[channel]
            }
            pending[channel] = sorted(expected - subjects)
        return not any(pending.values())

    try:
        wait_for(
            f"{status} {sorted(alerts)} on {channels}",
            delivered,
            205 if alerts == MISSING and status == "firing" else 70,
        )
    except TimeoutError as error:
        raise TimeoutError(f"Missing mail: {pending}") from error


def main(step):
    if step == "serve":
        serve()
    elif step == "start":
        publish(True)
    elif step == "ready":
        wait_for("External rules healthy", healthy_rules)
        BASELINE.write_text(json.dumps({key: list(messages(key)) for key in BOTH}))
    elif step == "outage":
        publish(False)
        verify("firing", OUTAGE, BOTH)
    elif step == "restart":
        publish(True)
        verify("resolved", OUTAGE, BOTH)
        # Exclude all earlier deliveries, including any initial scrape gap.
        BASELINE.write_text(json.dumps({"reserve": list(messages("reserve"))}))
    elif step == "stale":
        verify("firing", MISSING, ("reserve",))
        started = int((DIRECTORY / "skipster.prom").read_text().splitlines()[0].split()[1])
        if time.time() - started <= 150:
            raise RuntimeError("Premature stale-probe notification")
    elif step == "resume":
        publish(True)
        verify("resolved", MISSING, ("reserve",))
        wait_for("All external alerts cleared", healthy_rules)
    else:
        raise ValueError(step)


if __name__ == "__main__":
    main(sys.argv[1])
