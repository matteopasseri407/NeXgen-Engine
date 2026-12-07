# Deploy — self-hosted stack (Cloud-Server mode)

This directory deploys the remote backend services that the Cloud-Server
install mode relies on: **n8n** (automation), **Vault OCR** (self-hosted
text extraction), and **vault-mcp** (the `vault-library` MCP server — the
Git-backed write door for vault notes).

Firecrawl is not here. The scraping/search connector is the vendor's official
cloud API, mounted by each CLI on the workstation wherever that person's
`FIRECRAWL_API_KEY` exists, so there is no stack to deploy for it and no
tunnel to open.

A **Local-Only** install does NOT need any of this — everything runs on the
workstation with native CLI search, model vision for OCR, and no remote
automations.

If you're standing this stack up for more than one person, its credentials
(`.env`, the n8n/OCR tunnels) are shared infrastructure with no
per-person scoping today — read `docs/team.md` before you adopt it as
shared team infra.

## What is here

```
deploy/
├── bootstrap-vps.sh        # one-command deploy on the VPS
├── bootstrap-vps-*.sh      # its phases (firewall, .env secrets, stacks), loaded by bootstrap-vps.sh
├── backup-restore.sh       # volume backup/restore + image-pin rollback
├── backup-restore-*.sh     # one file per command, loaded by backup-restore.sh
├── .env.example            # copy to .env, fill in secrets
├── semantic-search-recipe.md  # spec to build a semantic_search backend (no compose file, see below)
├── n8n/
│   └── docker-compose.yml  # n8n automation engine
├── ocr/
│   ├── docker-compose.yml  # Vault OCR API (RapidOCR)
│   ├── api/                # OCR service source (FastAPI + RapidOCR)
│   └── mcp/                # OCR MCP server (stdio bridge)
└── vault-mcp/
    ├── docker-compose.yml  # vault-library MCP server (Git-backed note writes)
    ├── provision-vault-repo.sh  # idempotent bare repo + worktree + hook
    └── src/                # server source (Python, streamable-http MCP)
```

## Semantic search — recipe, not a deployable stack

Unlike the stacks above, there is no `docker-compose.yml` here for the
`vault-library` MCP's `semantic_search` backend — it is not bundled with
this repository. [`semantic-search-recipe.md`](semantic-search-recipe.md)
is a build specification instead: the exact embedding model, hybrid
ranking algorithm and weights, reranker, and resource footprint the
maintainer's own instance runs, precise enough for an AI coding agent to
implement a compatible backend from scratch. Without one, `vault-mcp`'s
`semantic_search` tool falls back to `semantic_unavailable` and agents use
`search_notes` instead.

## Deploy on a VPS

```bash
# on the VPS
git clone https://github.com/<github-user>/NeXgen-Engine.git
cd NeXgen-Engine/03-INFRA/deploy
cp .env.example .env        # edit and fill in secrets
bash bootstrap-vps.sh
```

Requirements on the VPS: Docker, and the Compose v2 plugin (`docker compose`,
not the legacy standalone `docker-compose`).

Web search does not go through this server any more: agents search with the
Firecrawl cloud connector (their own key) or with their CLI's native search.

## Upgrading the server side

**The VPS is a second install.** Upgrading the engine on your workstation
([`docs/upgrade.md`](../../docs/upgrade.md)) moves that clone only. This directory is engine code too, and the
containers keep running the code they were last built from until something rebuilds them.

Three things now keep that half in step, and they all measure commits rather than versions:

- The `vault-mcp` image carries the engine commit it was built from (a Docker build argument, baked into the image and
  labelled `org.opencontainers.image.revision`), and publishes the short commit on its unauthenticated `/healthz`
  route. Nothing else is published there.
- `nexgen doctor` prints a `deploy.alignment` line on a machine with the server role or a Cloud-Server install: this
  engine's commit, the one in `99-INDEX/ENGINE-PIN.txt`, and the one the running server reports. A server built from
  another commit is reported as a failure with the one command that fixes it.
- After a successful `nexgen update` on a machine with the server role, if `03-INFRA/deploy/vault-mcp` changed in that
  release, the update rebuilds that one service. Unattended updates too, so the timer on a headless VPS is enough.

By hand, on the server:

```bash
nexgen deploy vault-mcp            # or: --source /path/where/the/container/is/built/from
```

It backs up the current source under the machine's state directory, keeps the running image as
`<image>-pre-deploy`, rebuilds **only** the `vault-mcp` service, and probes the result with the two MCP calls a client
makes (handshake and tool list) over the URL the manifest already has. If the probe fails it puts the previous image
back, restores the saved source and exits non-zero saying what it did. It never touches n8n or the OCR stack, and it
prints no secrets.

Two things stay manual:

- **Restarting `vault-mcp` interrupts every agent currently writing to the vault.** Notes are Git-committed per write,
  so nothing in flight is lost, but an in-progress tool call fails. Deploy when you are not mid-session.
- **The OCR API and n8n have no equivalent probe.** A release that touched them is signalled by `CHANGELOG.md`, and the
  redeploy is `bootstrap-vps.sh`, re-run. It is idempotent, rebuilds what changed, leaves the rest running, and never
  rotates a secret already present in `.env`.

Keep the VPS on the same tag your workstations are on rather than on `main`: this is the same "your `VERSION` moves
only when you choose" rule, applied to the half of the install that no workstation controls.

`bootstrap-vps.sh` is still the first-run command, and a stack it builds carries no commit (the build argument is
`unknown`). The doctor says exactly that once and names `nexgen deploy vault-mcp`, which is the deploy that stamps it.

Rollback by image tag still works for a hand-made deploy: each `vault-mcp` build is tagged with its own version, so the
previous image is on the VPS, and `nexgen deploy vault-mcp` keeps one more tag (`<image>-pre-deploy`) of its own. See
"Backup, restore, rollback" below for volumes.

## Image pins

Every service image in the three `docker-compose.yml` files is pinned to an
explicit version tag, so a redeploy on a fresh VPS reproduces the same
images instead of drifting to whatever shipped that day. Every pin can be
overridden with an env var (`N8N_IMAGE`, `OCR_IMAGE`, `VAULT_MCP_IMAGE`) —
see `.env.example`.

## Healthchecks

Every service in all three compose files has a `healthcheck:`. Where a
service exposes no HTTP endpoint of its own, the healthcheck uses the
closest available liveness signal.
`docker compose -f <stack>/docker-compose.yml ps` shows current health once
a service has been up longer than its `start_period`.

## Backup, restore, rollback

`backup-restore.sh` (next to `bootstrap-vps.sh`) covers all three:

```bash
# Back up every named volume in one stack (or all of them)
./backup-restore.sh backup n8n
./backup-restore.sh backup all

# Restore one archive into a volume (stop the stack first)
docker compose -f n8n/docker-compose.yml down
./backup-restore.sh restore backups/n8n-data_20260712T140502Z.tar.gz n8n-data
docker compose -f n8n/docker-compose.yml up -d

# Roll a stack back to a previous image tag (no backup needed)
./backup-restore.sh rollback n8n N8N_IMAGE n8nio/n8n:2.29.9
```

Backups land in `./backups` (override with `BACKUP_DIR`), named
`<volume>_<UTC timestamp>.tar.gz`; only the `RETENTION_COUNT` most recent
archives per volume are kept (default 7). n8n has `n8n-data`; the OCR
service is stateless by design, and vault-mcp's data is the vault itself
(backed up by its own Git remotes, not by this script). Run
`./backup-restore.sh --help` for the full usage.

A backup stops the containers that mount the volume for the few seconds the
copy takes, then starts them again (also if the copy fails): a database file
copied while it is being written can restore into a corrupt database. Set
`BACKUP_HOT=1` to copy without stopping anything and accept that risk. A
restore refuses to run while any container still uses the volume.

Each stack binds to `127.0.0.1` only — they are NOT exposed on the public
interface. You reach them from your workstation over SSH tunnels (see
`03-INFRA/remote-automation.md`).

That binding is the primary defense, but it is a single point of failure —
one mis-typed `127.0.0.1:` in a `docker-compose.yml` and a service is
reachable from the internet with nothing else in the way. As a second,
independent layer, `bootstrap-vps.sh` also configures a **minimum** host
firewall baseline via `ufw` if it is installed: allow OpenSSH, default deny
incoming, default allow outgoing, then enable. It is idempotent (safe to
re-run) and applies the SSH allow rule before enabling deny-by-default, so
it will not lock you out of an existing SSH session. This is not an
enterprise firewall — no rate limiting, no egress filtering, no per-service
rules — just a fail-closed backstop for the compose binding. If `ufw` is
not available, the script prints a warning and skips it rather than
failing; install `ufw` (or configure an equivalent firewall by hand) and
re-run.

## Reach the stacks from your workstation

Create persistent SSH tunnels (port variables come from
`99-INDEX/USER-PROFILE.md`):

```bash
ssh -L 127.0.0.1:<n8n-tunnel-port>:127.0.0.1:5678 \
    -L 127.0.0.1:<ocr-tunnel-port>:127.0.0.1:3033 \
    -L 127.0.0.1:<vault-mcp-tunnel-port>:127.0.0.1:8081 \
    <remote-alias> -N
```

Or run them as systemd user units (recommended for always-on use).

## Vault MCP (`vault-library`)

The `vault-library` MCP server (Git-backed read/write to the vault from
agents) ships in `vault-mcp/` and is deployed by `bootstrap-vps.sh` as the
third stack: it provisions the bare vault repo + worktree on the VPS
(`vault-mcp/provision-vault-repo.sh`, idempotent), generates
`VAULT_LIBRARY_TOKEN` into `.env`, and starts the container on
`127.0.0.1:8081`. In Cloud-Server mode this is the ONLY door for writing
notes — agents never commit notes with raw git; see
`03-INFRA/vault-write-architecture.md` for the write model (note → MCP,
infra → `vault-push`, one door per type) and `vault-mcp/README.md` for the
component details.

To wire the agent CLIs on the workstation, set (then re-run `agent-sync`):

```bash
VAULT_LIBRARY_URL=http://127.0.0.1:<vault-mcp-tunnel-port>/mcp
VAULT_LIBRARY_TOKEN=<value bootstrap-vps.sh wrote into the VPS .env>
```

Set `VAULT_MCP_ENABLED=0` before running `bootstrap-vps.sh` to skip this
stack (e.g. a VPS that only hosts n8n for a Local-Only install).

## Vault OCR (`vault-ocr-api`)

`ocr/` builds the OCR API (FastAPI + RapidOCR) and runs it on
`127.0.0.1:3033`. Workstations reach it through the OCR tunnel with the
`vault-ocr` MCP server, which sends the same token.

`POST /ocr` requires a bearer token. `bootstrap-vps.sh` generates
`VAULT_OCR_TOKEN` into `.env` like the other secrets, and the MCP client reads
the same variable name, so one value covers both sides: put the generated
value on the workstation too. Without a token the service fails closed and
answers `503 VAULT_OCR_TOKEN not configured`. That is the intended state of a
stack nobody gave a token, not a bug.

| Response | Meaning |
| --- | --- |
| `401` | missing or wrong `Authorization: Bearer <token>` |
| `429` | too many concurrent requests; `Retry-After` says when to come back |
| `503` | `VAULT_OCR_TOKEN` is not configured on the server |
| `504` | the request ran past `VAULT_OCR_REQUEST_TIMEOUT_S` |

`GET /health` stays unauthenticated on purpose: it is what the container's own
healthcheck probes, so it must answer before any token reaches the service.

`VAULT_OCR_ALLOW_NO_TOKEN=1` re-opens `POST /ocr` without authentication when
no token is set, logging a one-time warning. It exists for a local,
tunnel-only box that cannot keep a token, and it is not recommended: it leaves
an OCR service open to anyone who reaches the port.

Concurrency is bounded twice. uvicorn refuses past `--limit-concurrency 4`
connections, and the API serves at most `VAULT_OCR_MAX_CONCURRENT` OCR jobs at
once (default 2), answering `429` with `Retry-After` instead of piling tasks up
on the threadpool. `VAULT_OCR_REQUEST_TIMEOUT_S` (default 120) caps one
request and answers `504` when recognition runs long. Both are optional
overrides in `.env.example`.

## Resource notes

- n8n: 1g memory limit.
- OCR: 2g memory, 1.5 CPU (RapidOCR model load). Keep one worker.
- vault-mcp: 512m memory limit.
- Add `--memory` caps to any extra container you add; an uncapped OOM can
  take down the whole VPS.
