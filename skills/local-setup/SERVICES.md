# More than one service

`assets/stack/` is a working example: nginx in front, two services, a setup step and Postgres. Copy it, then replace the examples. If `local/` already has files, look first: this replaces any with the same name.

```bash
mkdir -p local && cp -R <skill-dir>/assets/stack/. local/
```

`assets/backing.yaml` has MySQL, MongoDB, Redis, RabbitMQ, Kafka, a mail catcher and AWS services to copy from.

```text
browser ──> nginx, http://localhost:8080 ──> web, in Docker
                                        └──> orders, in Docker, or in your editor on port 3001
                                               └──> postgres, in Docker
```

## Routing

- **Copy production's routes.** Same paths or host names, same prefix handling, same body limit. Being on one address also means cookies and CORS behave as they do there.
- **If the gateway has no route for the front end,** it is probably served from somewhere else, such as a CDN. Send `/` to it here, and say so.
- **If production uses host names,** give each its own `server` block, like the one at the end of the proxy template. The headers and limits above the blocks apply to all of them. Chrome, Edge and Firefox send every `*.localhost` name to this machine and treat it as secure, so they need no hosts file or certificate. Some other browsers and tools do not resolve these names: check, and with curl use `--resolve shop.localhost:8080:127.0.0.1`.
- **If something insists on HTTPS** (some sign-in providers do), use `mkcert`. It adds a trusted certificate authority to this machine, so ask first, and never copy its `rootCA-key.pem` anywhere.
- **Services call each other by service name,** `http://orders:3000`, never through published ports. If production sends internal calls through the gateway, use `http://proxy`.

nginx reads its routes only when its container starts, and a plain `up` does not restart it for a changed template. After editing one:

```bash
docker compose -f local/compose.yaml up --wait --force-recreate proxy
```

If a service is running in your editor at the time, put its `PROXY_TO_` setting in front again.

## Running one service in an editor or debugger

This is what people do all day, so make it one command:

```bash
PROXY_TO_ORDERS_URL=http://host.docker.internal:3001 docker compose -f local/compose.yaml up --wait --scale orders=0
```

nginx now sends that route to port 3001 on this machine, and the copy in Docker is stopped. Otherwise it would go on taking jobs from the queue or running schedules, and breakpoints would be missed. If the service has a separate worker or scheduler, stop that too with another `--scale`. Go back with the usual start command. To get right:

- The service outside Docker reaches its database through the published port, for example `localhost:15432`, not `postgres:5432`. Put these values in its own `.env.local.example`.
- On Linux it must listen on Docker's bridge address (usually `172.17.0.1`), or on `0.0.0.0` if you trust the network, because that is where containers reach the machine. With Docker Desktop, `127.0.0.1` is enough.
- It reaches other services through the proxy, `http://localhost:8080/api/...`, because they have no ports of their own.
- If its port or address is fixed in the code, use that port in `PROXY_TO_ORDERS_URL`. If it listens on every address, others on the network can reach it while it runs: tell the user.
- Other containers that call this service directly need the same change: read the address from an environment variable, and add the `extra_hosts` line to them.

Installed packages and virtual environments land in the service's folder, so check that git ignores them.

For edits inside Docker, use [Compose Watch](https://docs.docker.com/compose/how-tos/file-watch/): `sync` for source, `rebuild` for the lockfile, and ignore `node_modules`.

## Services without a Dockerfile

Write a small one in `local/`, such as `local/orders.Dockerfile`, and point `build` at it with `context` and `dockerfile`. Do not reuse a production Dockerfile that leaves out the dev server or the tests; use its `target` for an earlier stage if it has one.

- Start from the official image of the pinned version. Copy the lockfile and install first, then copy the code, so an edit does not reinstall everything.
- Make the server listen on `0.0.0.0` inside the container. Many listen on `127.0.0.1` in development, and then nothing outside can reach them. Set it by option or command, not by editing the app.
- Add `<name>.Dockerfile.dockerignore` next to it with `node_modules`, `.venv`, `.git` and `.env*`. Otherwise this machine's packages, built for another system, overwrite the image's.

## Start order

- Every service others wait for has a `healthcheck` that fails until it can really work.
- Waiting is `condition: service_healthy`. A one-off step (migrations, creating topics or buckets, sample data) is its own service, waited for with `service_completed_successfully`.
- Services should also retry on their own, because production gives no start order. If one does not, tell the user.

## Many repositories

1. List the repositories and check access. Ask before cloning.
2. Clone them side by side, and keep the setup in its own small repository or in the main one. Never put one repository inside another.
3. Build from source only what someone edits. Take the rest from the team's registry, by fixed tag.
4. If each repository has its own Compose file, combine them with `include:`. Each keeps its own relative paths. Names must not clash.

## Too many to run at once

Work out the smallest useful set by following calls from the feature being changed. Then, in order:

1. **Groups.** Give optional services a [profile](https://docs.docker.com/compose/how-tos/profiles/), such as `profiles: [search]`. Leave the core without one, so plain `up` always works.
2. **Fakes.** Answer for a service with recorded responses or its API description. Say which are fake, because they hide changes in the real one.
3. **A shared development environment** for the rest, never production. Ask who else uses it and what may be changed there. Telepresence and mirrord connect a local process to a cluster; both need the team's agreement.

Set limits only when memory is short. Measure with `docker stats` first.

## Things outside your control

| It uses | Locally |
|---|---|
| AWS | `aws` in `backing.yaml` (Moto) for S3, SQS, SNS and DynamoDB. LocalStack now needs an account token, so use it only if the team already has one. MinIO is no longer maintained: do not add it to a new setup. |
| Google Cloud, Azure | Their own emulators: Pub/Sub, Firestore, Azurite. |
| Email | `mail` in `backing.yaml`. Nothing leaves the machine. |
| Sign-in | The provider's development tenant, with a `localhost` return address, or the team's own identity server in Docker. Never switch the check off in shared code. |
| Payments | The provider's test mode. Its command-line tool forwards webhooks here: `stripe listen --forward-to localhost:8080/api/webhooks`. Use the signing secret it prints. |
| Webhooks from others | Replay a saved request. A public tunnel exposes this machine, so ask first and close it afterwards. |
| Feature flags, analytics | A local file or an off switch. |

## Seeing what happens

`docker compose -f local/compose.yaml logs -f orders web` follows chosen services. If the services already send OpenTelemetry, add a local collector and viewer behind a profile. Do not add tracing to code that has none just for this.
