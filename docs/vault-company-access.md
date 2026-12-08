# Vault MCP in a company: one key per machine, rooms with access rules

🇮🇹 [Italiano](it/vault-company-access.md)

The Vault MCP server (`03-INFRA/deploy/vault-mcp`) can give each machine its own key, record who wrote every
note, and keep some folders to some machines only. Nothing changes until you set `VAULT_MCP_CLIENTS_FILE`:
without it the single `VAULT_TOKEN` works as before, as the client `default` with full access.

This is access control for the MCP door only. Anyone who can read the vault repository, the VPS or the bare
Git repo reads everything in it. The licence limits of [team.md](team.md) still apply.

## Example: a small company

Two rooms: `comune` for everybody, and `direzione` for two machines.

**1. The rooms**, in the vault, versioned in git (`03-INFRA/agent-universal-layer/rooms.yaml`):

```yaml
rooms:
  - name: direzione
    paths:
      - 02-DIREZIONE/**
```

Every note no room claims belongs to the implicit room `comune`. A note claimed by several rooms needs
all of them. Matching ignores case. No file means one room, `comune`, with everything. A malformed file
stops the server at start (and refuses requests if it breaks later): it never opens the vault.
Only the administrator changes this file, from git: the server refuses to write it for every client.

**Rooms were called spaces** until this release. The old file, `spaces.yaml` in the same folder with `spaces:` as
its first line, is still read for this release, and `nexgen doctor` asks you to rename it. Rebuild the server
first (`nexgen deploy vault-mcp`), then `git mv` the file, change the first line and publish: an older server
does not know the new name and would open every room. With both files present the server refuses to serve.

**2. The keys**, by a person at a keyboard on the server, with the clients file outside the vault repository:

```sh
python -m vault_mcp_server.admin add --file /opt/vault-mcp-state/clients.json --id pc-anna  --read comune --write comune
python -m vault_mcp_server.admin add --file /opt/vault-mcp-state/clients.json --id pc-boss1 --read comune,direzione --write comune,direzione
python -m vault_mcp_server.admin add --file /opt/vault-mcp-state/clients.json --id pc-boss2 --read comune,direzione --write comune,direzione
python -m vault_mcp_server.admin list   --file /opt/vault-mcp-state/clients.json
python -m vault_mcp_server.admin revoke --file /opt/vault-mcp-state/clients.json --id pc-anna
```

Each `add` prints the machine's key once; store it on that machine as its bearer token. The file keeps only
the SHA-256 fingerprint, mode 0600. Whatever a client may write it may also read. `*` means every space.
`*` aside, the names after `--read` and `--write` are rooms.
A revoked key stops working on the next request, no restart.

**Do not have a model run this command.** Its output becomes part of the conversation, and a key in a
conversation has leaked. The command refuses to print a key when its output is not a terminal; that is a
guard, not a guarantee.

**3. Turn it on** in the deploy `.env`: `VAULT_MCP_CLIENTS_FILE=/opt/vault-mcp-state/clients.json`, then
redeploy. The single `VAULT_LIBRARY_TOKEN` stops working unless `VAULT_MCP_ALLOW_LEGACY_TOKEN=true`.
A named file that is missing stops the server, rather than falling back to the shared token.

## What each client sees and may do

- Every tool filters by the client's readable rooms: read, search, semantic search, related notes, map,
  recent activity, start page. A note of a room the client cannot read is absent: not as a title, path,
  snippet, count, outgoing link or suggestion, and a hidden note answers like a missing one. A commit message
  appears in recent activity only if the client may read every path that commit touched.
- Writes (create, append, update note, update section) need the note's rooms to be writable.
- `99-SECRETS` and `.git` stay excluded for everyone.
- The semantic sidecar is not room-aware: the server filters its answers by path, and rebuilds them from
  the hits it keeps.

## Who wrote what

Every write commit has the author `<client id> via Vault MCP` and a trailer `Client: <client id>`.
A caller may send `X-Vault-Agent: <bot name>`; it is cleaned (letters, digits, `. _ -` and spaces,
64 characters) and recorded as `Agent: <name>`. It is a **declared label, not a verified identity**:
only the client id is verified, because only the key proves it. A client's bots all share its key.
Each write tool also takes an optional `bot` argument, recorded the same way. `git log` shows both:
`git log --format='%an | %(trailers:key=Agent,valueonly,separator=%x2C) | %s'`.

## One instance per memory space

Rooms (above) hide folders of one vault behind one server. A **memory space** is separate: its own instance
of the server, with its own container, repository, port and tokens. The list is
`03-INFRA/agent-universal-layer/mcp/spaces.yaml` in the company's Vault (start from `spaces.yaml.example`).
It is not the rooms file one folder up. Without it nothing changes.

On the server, `nexgen deploy vault-mcp` deploys every space (`--space <name>` for one; `--dry-run` shows
the plan and writes nothing; `--json`). Repositories are created under `VAULT_SPACES_ROOT` (default `/opt`);
the `common` space keeps the repository, keys and variable names the server already has.

### Give a computer its token, or take it away

A person does this, at the server's keyboard, as the deploy user, after the space is deployed:

```sh
cd <engine>/03-INFRA/deploy/vault-mcp/src
python3 -m vault_mcp_server.admin add    --space administration --id office-1               # read and write
python3 -m vault_mcp_server.admin add    --space administration --id office-2 --read-only
python3 -m vault_mcp_server.admin list   --space administration                             # names and modes
python3 -m vault_mcp_server.admin revoke --space administration --id office-2
```

`add` prints the token once, with the name of the variable that holds it on that computer
(`VAULT_ADMINISTRATION_TOKEN`; `VAULT_LIBRARY_TOKEN` for `common`). Type it there, then clear the screen.
Who may have a token, and in which mode, is what [the registry](spaces.md) answers, roles included and
ignoring case; the command stores the computer's name in lowercase. A read-only token reads everything and every write tool tells it why it was refused.
A revoked token stops working on the next request.

### One door for writing

The notes of a space are written by its server only: a `pre-receive` hook refuses the push. On the `common`
space one kind of push still passes, so `nexgen vault push` keeps delivering the manifest and the registry:
the branch moves forward (no rewrite, no other branch) and only files under `03-INFRA/` change, in every commit.
The other spaces take no push at all.

**First alignment of a new computer** that holds notes the server does not have yet: its push is refused, and
the refusal prints these three steps, and `nexgen init --for company` lists them ahead. A person does them, with a shell on the server:

1. on the server: `touch <repo>.git/nexgen-allow-push`;
2. on that computer, within 15 minutes: `nexgen vault push`;
3. on the server: `rm <repo>.git/nexgen-allow-push`.

These steps assume the computer's Vault is a clone of the server's. A Vault with a history of its own is not
pushed at all (`nexgen vault push` stops before the server): clone the server's Vault, copy the notes into the
clone, then follow the three steps.

The same door is the owner's emergency way. The checkout that follows an accepted push waits for the server's
write lock, and a write based on a commit that is no longer current is refused ("read and retry").

### A server without Docker, on one computer

`python -m vault_mcp_server` runs the same server as a background process:

| Variable | Value |
|---|---|
| `PYTHONPATH` | `<engine>/03-INFRA/deploy/vault-mcp/src` |
| `VAULT_ROOT`, `VAULT_GIT_DIR` | the vault folder and its Git directory (`<vault>/.git`) |
| `VAULT_WRITE_ENABLED` | `true` |
| `VAULT_MCP_CLIENTS_FILE` | outside the vault, existing, with at least one client |
| `MCP_HOST`, `MCP_PORT` | `127.0.0.1` and `8080` unless set |
| `VAULT_MCP_STOP_ON_STDIN_CLOSE` | `true`: start it with a pipe as input, and close the pipe to stop it cleanly |

Health is `GET /healthz`, the MCP address `/mcp`. Writes are refused while the vault holds changes that are
not committed: the refusal names the files (only those the caller may read) and says to commit them to keep
them or restore them to drop them. On Windows start it with `CREATE_NO_WINDOW` and send its output to a log file.

## Limits

- One key identifies a machine, not a person or a bot. Revoke by machine.
- Reading is decided per request, but the index of all readable notes is cached for 10 seconds.
- Room rules cover the MCP server only; the Git history of the vault holds everything.
