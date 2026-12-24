#!/usr/bin/env python3
"""Check a Docker Compose setup for what goes wrong on a developer's machine, before starting it.

  docker compose --profile "*" config --format json | python3 check_stack.py

Problems (exit code 1) can expose, mix up or change something outside this setup. Notes are for you
to judge. It never prints the value of a setting, because values can be secrets.
"""
import json
import re
import socket
import sys

LOOPBACK = {"127.0.0.1", "::1"}
NEAR = LOOPBACK | {"localhost", "0.0.0.0", "host.docker.internal"}
ADDRESS = re.compile(r"\b[a-z][a-z0-9+.-]*://(?:[^/\s@,]*@)?(\[[0-9a-f:]+\]|[^/\s:,?#\"']+)", re.IGNORECASE)
HOST_KEY = re.compile(r"(?:^|_)(?:HOST|HOSTNAME|SERVER|ENDPOINT|BROKERS?|ADDR)$", re.IGNORECASE)


def hosts(key, value):
    """The machines a setting points at: from addresses in it, or the whole value of a *_HOST setting."""
    found = [host.strip("[]") for host in ADDRESS.findall(value)]
    if not found and HOST_KEY.search(key):
        found = [part.strip().rsplit(":", 1)[0] for part in value.split(",") if part.strip()]
    return {host.lower() for host in found}


def in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def check(config, busy=in_use):
    problems, notes = [], []
    services = config.get("services") or {}
    names = set(services) | NEAR
    for name, service in services.items():
        names |= {name, service.get("hostname") or name}
        for network in (service.get("networks") or {}).values():
            names |= set((network or {}).get("aliases") or [])
    if re.search(r"change-?me", config.get("name") or "", re.IGNORECASE):
        problems.append("the project still has its placeholder name: choose one no other project uses")
    published = {}
    for name, service in services.items():
        image = service.get("image") or ""
        if image and not service.get("build") and "@" not in image and image.rsplit("/", 1)[-1].partition(":")[2] in ("", "latest"):
            problems.append(f"{name}: {image} has no fixed version, so it can change under you")
        if service.get("container_name"):
            problems.append(f"{name}: container_name can clash with another project's container")
        if service.get("privileged"):
            problems.append(f"{name}: privileged gives it control of this machine")
        if service.get("network_mode") == "host":
            problems.append(f"{name}: network_mode host skips the setup's own network")
        for volume in service.get("volumes") or []:
            if str(volume.get("source", "")).endswith("docker.sock"):
                problems.append(f"{name}: mounts docker.sock, which gives it control of every container")
        for port in service.get("ports") or []:
            number = str(port.get("published") or "")
            if port.get("host_ip") not in LOOPBACK:
                problems.append(f"{name}: port {number or port.get('target')} is open to your network, put 127.0.0.1: in front")
            if not number.isdigit():
                continue
            if number in published:
                problems.append(f"{name}: port {number} is also published by {published[number]}")
            elif busy(int(number)):
                notes.append(f"{name}: port {number} is in use now. Fine if this setup is running, otherwise choose another")
            published[number] = name
        for other, how in (service.get("depends_on") or {}).items():
            if how.get("condition") == "service_started":
                notes.append(f"{name}: starts before {other} is ready, use service_healthy or service_completed_successfully")
            elif how.get("condition") == "service_healthy" and not (services.get(other) or {}).get("healthcheck"):
                notes.append(f"{name}: waits for {other} to be healthy, and only its image could say so: no healthcheck here")
        for key, value in (service.get("environment") or {}).items():
            if value is None or value == "":
                notes.append(f"{name}: {key} is empty")
                continue
            for host in sorted(hosts(key, str(value)) - names):
                if not host.endswith((".localhost", ".example", ".invalid", ".test")):
                    notes.append(f"{name}: {key} points outside this setup, at {host}. Make sure it is not production")
    return problems, notes


def main():
    try:
        config = json.load(sys.stdin)
    except ValueError:
        sys.exit('check_stack: expected JSON. Run: docker compose --profile "*" config --format json | python3 check_stack.py')
    problems, notes = check(config)
    for title, lines in (("problems", problems), ("notes", notes)):
        print(f"{title}: {len(lines) or 'none'}")
        for line in lines:
            print("  " + line)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
