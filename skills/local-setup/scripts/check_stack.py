#!/usr/bin/env python3
"""Check a Docker Compose setup for what goes wrong on a developer's machine, before starting it.

  docker compose -f local/compose.yaml --profile "*" config --format json | python3 check_stack.py

Problems (exit code 1) can expose, mix up or change something outside this setup. Notes are for you
to judge. Settings can hold secrets, so it prints nothing of a value except a host it read for certain.
"""
import ipaddress
import json
import re
import socket
import sys
from urllib.parse import unquote

LOOPBACK = {"127.0.0.1", "::1"}
ANY = "0.0.0.0"
NEAR = LOOPBACK | {"localhost", "0.0.0.0", "::", "host.docker.internal", "*", "+", ".", "(local)", "(localdb)"}
NEAR_ENDINGS = (".localhost", ".example", ".invalid", ".test", ".example.com", ".example.org", ".example.net")
# Compose names a project after its folder when the file does not. These are folders many projects have.
FOLDER_NAMES = {"local", "docker", "compose", "dev", "deploy", "app", "devcontainer"}
DOCKER_SOCKETS = ("/var/run/docker.sock", "/run/docker.sock")

SCHEME = re.compile(r"(?:^|(?<=[\s,;\"'\[:]))[a-z][a-z0-9+.-]*://", re.IGNORECASE)
# How a value can be written: addresses, alone or in a list; name=value pairs; or Go's user:password@tcp(host).
ADDRESSES = re.compile(r"[\s\"'\[]*(?:jdbc:)?[a-z][a-z0-9+.-]*://", re.IGNORECASE)
PAIRS = re.compile(r"\s*[a-z][\w .-]*=", re.IGNORECASE)
OPTIONS = re.compile(r"\s*--?[a-z]", re.IGNORECASE)  # As on a command line: -Xmx1g -Ddb.host=...
GO_ADDRESS = re.compile(r"[^()]*@tcp6?\(([^()]*)\)(?:/[^()@]*)?", re.IGNORECASE)
HOST_NAMES = {"server", "data source", "host", "hostname", "hostaddr", "addr", "address", "network address", "endpoint", "accountendpoint", "bootstrap.servers"}
# DB_HOST, db.host, DBHOST.
HOST_KEY = re.compile(r"(?:^|[_.:-])[a-z0-9]*(?:HOST(?:S|NAMES?|ADDR)?|SERVERS?|ENDPOINTS?|BROKERS?|ADDR(?:S|ESS|ESSES)?)$", re.IGNORECASE)
# These only end like one: WEB_SERVER=puma, --character-set-server=utf8mb4.
LIKE_A_HOST_KEY = re.compile(r"(?:(?:^|[_.:-])(?:(?:G|V|LOCAL)HOSTS?|(?:OB|HTTP|(?:WEB|APP)[_.-]?)SERVERS?)|MAC[_.-]?ADDR(?:ESS)?|(?:CHARACTER[_-]SET|COLLATION)[_-]SERVER)$", re.IGNORECASE)
SWITCHES = {"true", "false", "yes", "no", "on", "off", "none", "null"}
# Values of these can look like a host name and are not: com.acme.Main, shop.app.
NOT_A_HOST_KEY = re.compile(r"(?:MODULE|CLASS|PACKAGE|FILE|PATH|FLASK_APP|CELERY_APP)$", re.IGNORECASE)
PYTHON_MODULE = re.compile(r"\b(python[\d.]*\s+-m|(?:celery|flask)\s+(?:-A|--app))[\s=]+[\w.:]+")
HOST = re.compile(r"(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)*[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.?", re.IGNORECASE)
# A host name in the middle of any text. Two-letter endings are countries, unless they are usually files.
ANY_HOST = re.compile(r"(?<![\w.-])(?!config\.ru\b)(?:\d{1,3}(?:\.\d{1,3}){3}|(?:[a-z0-9_-]+\.)+(?:com|net|org|io|dev|app|cloud|internal|local|corp|lan|info|biz|tech|xyz|online|store|site|systems|network|"
                      r"(?!py|js|ts|sh|md|rs|so|pl|cc|ps|mk|ml|db|gz|xz|go|rb|ex|hs|jl|kt|cs|fs|vb|tf)[a-z]{2}))(?![\w-]|\.\w|:[a-z_])", re.IGNORECASE)


def read_hosts(text):
    """The hosts in `user:password@host:port,host:port`, and whether all of it was understood."""
    before, _, after = text.rpartition("@")
    # With several logins in one list, or an @ in a password, only what follows the last @ is certain.
    found, certain = set(), not ("@" in before and "," in before)
    for part in filter(None, (part.strip() for part in after.split(","))):
        match = re.fullmatch(r"(?:\[([0-9a-f:.]+)\]|([^:\[\]]*))(?::\d*)?", part, re.IGNORECASE)
        host = (match.group(1) or match.group(2)) if match else part
        host = re.sub(r"^\*?\.(?=.)", "", host)
        if host in NEAR or HOST.fullmatch(host) or (":" in host and is_ip(host)):
            found.add(host.lower())
        elif host:
            return set(), False
    return found, certain


def is_ip(text):
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return True


def read_addresses(value):
    """The hosts in one or more scheme://... addresses."""
    found, certain, schemes = set(), True, list(SCHEME.finditer(value))
    for n, scheme in enumerate(schemes):
        rest = value[scheme.end():schemes[n + 1].start() if n + 1 < len(schemes) else len(value)]
        address = re.split(r"[/?#;\s\"'\\]", rest, maxsplit=1)[0]
        if "@" in rest[len(address):]:
            return found, False  # Part of a password, or of the path: it could be either, and so could the rest.
        if not address and len(schemes) == 1 and "?" in rest:  # postgresql:///name?host=...
            hosts, sure = read_pairs(rest.split("?", 1)[1], "&")
        else:
            hosts, sure = read_hosts(address)
            if "?" in rest:  # postgresql://db/name?host=... goes to the second one.
                more, known = read_pairs(rest.split("?", 1)[1], "&", {"host", "hostaddr"})
                hosts, sure = hosts | more, sure and known
        found, certain = found | hosts, certain and sure
        if "?" in rest and n + 1 < len(schemes):
            return found, False  # What looks like the next address may be inside an option of this one.
    return found, certain


def read_pairs(value, separator, host_names=frozenset(HOST_NAMES)):
    """The hosts in name=value pairs: `Server=...;Password=...`, or `host=... password=...`."""
    pairs = [pair.partition("=") for pair in value.split(separator)]
    hosts = [text.strip() for name, _, text in pairs if name.strip().lower() in host_names]
    if separator == "&":
        if hosts and re.search(r"(?:pass|pwd|secret|token|key)[^&=]*=.*&host", value, re.IGNORECASE):
            return set(), False  # An & in a password is easily left as it is.
        hosts = [unquote(host) for host in hosts]
    if len(hosts) > 1 or (hosts and re.search(r"[\"'{]", value)) or any(re.search(r"[\s=]", host) for host in hosts):
        return set(), False  # One of them may be the inside of a password.
    if not hosts or hosts[0].startswith("/"):  # A socket on this machine.
        return set(), True
    if SCHEME.match(hosts[0]):
        return read_addresses(hosts[0])
    text = re.sub(r"^(?:tcp|np|lpc|admin):", "", hosts[0], flags=re.IGNORECASE)
    return read_hosts(re.sub(r",\d+$", "", text.split("\\")[0]))


def targets(key, value):
    """The hosts a setting points at, and whether it was understood.

    The format is decided first, and only the place where it keeps its host is read. The rest may be a secret."""
    go = GO_ADDRESS.fullmatch(value)
    if ADDRESSES.match(value):
        return read_addresses(value)
    if PAIRS.match(value):
        return read_pairs(value, ";" if ";" in value else None)
    if go:
        return read_hosts(go.group(1))
    if value.lower().startswith("jdbc:") or "://" in value or "@tcp" in value:
        return set(), False
    key = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", key)
    if HOST_KEY.search(key) and not LIKE_A_HOST_KEY.search(key) and value.lower() not in SWITCHES and not value.isdigit() and not value.startswith("/"):
        value = re.sub(r",\s+", ",", value.strip())
        return (set(), False) if re.search(r"[\s;=]", value) else read_hosts(value)
    return set(), True


def is_outside(host, names):
    host = host.lower().rstrip(".")
    return host not in names and host not in NEAR and not (host.startswith("127.") and is_ip(host)) and not f".{host}".endswith(NEAR_ENDINGS)


def outside(key, value, names, show=True):
    """What to say about a setting that leaves this setup, or may do so."""
    if show and OPTIONS.match(value):
        return outside_words(value, names)
    found, certain = targets(key, value)
    hosts = [f", at {host}" if show else "" for host in sorted(found) if is_outside(host, names)]
    notes = [f"points outside this setup{host}. Make sure it is not production" for host in dict.fromkeys(hosts)]
    if not certain:
        notes.append("could not be read for certain. Look where it points")
    elif not NOT_A_HOST_KEY.search(key) and any(is_outside(host, names | found) for host in ANY_HOST.findall(value)):
        notes.append("seems to contain a host name outside this setup. Make sure it is not production")
    return notes


def outside_words(text, names):
    """The same for a command line, word by word."""
    notes, option = [], ""
    for word in PYTHON_MODULE.sub(r"\1", text).split():
        # --db-host=..., --db-host ..., -Dspring.datasource.url=..., DATABASE_URL=..., or the word itself.
        word = word.strip("\"'")
        text = re.sub(r"^(?:-D|-+)", "", word)
        pair = re.fullmatch(r"([\w.-]+)=(.*)", text)
        key, value = pair.groups() if pair else ("" if word.startswith("-") else option, text)
        option = text if word.startswith("--") and not pair else ""
        # Without the host: a password with a space in it is cut, and its middle can look like one.
        notes += outside(key, value.strip("\"'"), names, show=False)
    return list(dict.fromkeys(notes))


def in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def check(config, busy=in_use):
    problems, notes = [], []
    services = config.get("services") or {}
    names = set(services)
    for name, service in services.items():
        names |= {name.lower(), (service.get("hostname") or name).lower()}
        for network in (service.get("networks") or {}).values():
            names |= set((network or {}).get("aliases") or [])
    if re.search(r"change-?me", config.get("name") or "", re.IGNORECASE):
        problems.append("the project still has its placeholder name: choose one no other project uses")
    elif config.get("name") in FOLDER_NAMES:
        problems.append(f"the project is called {config['name']}, which is only the name of its folder: set name: to one no other project uses")
    for kind, lines in (("volume", problems), ("network", notes)):
        for item in (config.get(f"{kind}s") or {}).values():
            label = (item or {}).get("name") or ""
            if (item or {}).get("external"):
                notes.append(f"{kind} {label} belongs to something outside this setup. Make sure sharing it is meant")
            elif label and not label.startswith(config.get("name") or ""):
                lines.append(f"{kind} {label} has a fixed name, so another project using it shares it: leave out its name:")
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
            source = str(volume.get("source", ""))
            if source.endswith("docker.sock"):
                problems.append(f"{name}: mounts docker.sock, which gives it control of every container")
            elif source.startswith("/") and any(socket_file.startswith(source.rstrip("/") + "/") for socket_file in DOCKER_SOCKETS):
                problems.append(f"{name}: mounts {source}, which holds docker.sock and so gives it control of every container")
        for port in service.get("ports") or []:
            number = str(port.get("published") or "")
            if port.get("host_ip") not in LOOPBACK:
                problems.append(f"{name}: port {number or port.get('target')} is open to your network, put 127.0.0.1: in front")
            if not number.isdigit():
                continue
            # The same number is free to be used again for UDP, or on another address of this machine.
            address, slot = port.get("host_ip") or ANY, (number, port.get("protocol") or "tcp")
            taken = published.setdefault(slot, {})
            other = next((taken[one] for one in taken if one == address or ANY in (one, address)), None)
            if other:
                problems.append(f"{name}: port {number} is also published by {other}")
            elif slot[1] == "tcp" and not taken and busy(int(number)):
                notes.append(f"{name}: port {number} is in use now. Fine if this setup is running, otherwise choose another")
            taken[address] = name
        for other, how in (service.get("depends_on") or {}).items():
            if how.get("condition") == "service_started":
                notes.append(f"{name}: starts before {other} is ready, use service_healthy or service_completed_successfully")
            elif how.get("condition") == "service_healthy" and not (services.get(other) or {}).get("healthcheck"):
                notes.append(f"{name}: waits for {other} to be healthy, and only its image could say so: no healthcheck here")
        # Front ends often get their addresses when they are built.
        for kind, settings in (("", service.get("environment")), ("build argument ", (service.get("build") or {}).get("args"))):
            for key, value in (settings or {}).items():
                empty = value is None or value == ""
                notes += [f"{name}: {kind}{key} {note}" for note in (["is empty"] if empty else outside(key, str(value), names))]
        for part in ("entrypoint", "command"):
            words = service.get(part) or []
            text = words if isinstance(words, str) else " ".join(map(str, words))
            notes += [f"{name}: its {part} {note}" for note in outside_words(text, names)]
    return problems, notes


def main():
    try:
        config = json.load(sys.stdin)
    except ValueError:
        sys.exit('check_stack: expected JSON. Run: docker compose -f local/compose.yaml --profile "*" config --format json | python3 check_stack.py')
    problems, notes = check(config)
    for title, lines in (("problems", problems), ("notes", notes)):
        print(f"{title}: {len(lines) or 'none'}")
        for line in lines:
            print("  " + line)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
