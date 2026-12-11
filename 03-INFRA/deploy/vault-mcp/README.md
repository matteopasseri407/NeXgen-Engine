# vault-mcp — the `vault-library` MCP server (Git-backed vault writes)

This is the deployable source of the `vault-library` MCP server: the ONLY
door through which agents write NOTES (Markdown knowledge) to the
KnowledgeVault in Cloud-Server mode. Infra files go through `nexgen vault push`;
notes go through this server. One door per kind of thing — see
`03-INFRA/vault-write-architecture.md` for the full write model.

A small Python package (`src/vault_mcp_server/`, MCP `streamable-http`
transport) that mounts the vault worktree plus its bare repo and exposes:

- read tools: `get_start_here`, `read_note`, `search_notes`, `list_related`,
  `recent_activity`, `map_overview` (token-bounded structural map: broken
  wikilinks with relocation hints, orphan notes, hubs — the probe-first
  compass)
- write tools (only when `VAULT_WRITE_ENABLED=true`): `create_note`,
  `append_note`, `update_note` (guarded by `expected_hash`), and
  `update_section` (surgical single-section edits guarded by a
  per-section hash from `read_note`'s `sections` — concurrent edits to
  other sections of the same note stay valid). Every write result carries
  an advisory `unresolved_links` list (dead wikilinks in what was just
  written, never blocking: a deliberate forward link is legitimate)

`read_note` returns at most 40000 characters of note text per call
(`max_chars` overrides that budget). When the note is longer the result says
so in `content_truncated` and still lists every section with its hash, and
`section: "## Heading"` reads one section with the hash `update_section`
compares against — so a large note is never cut by the client after being
paid for.

Every failure a tool can anticipate reaches the model as a tool error
carrying the reason and the next step ("No note matches 'x'. Closest
matches: a, b. Call search_notes…"; "expected_hash does not match … Call
read_note and retry with the content_hash it returns"), never as a bare
"Error executing tool read_note".

Every write is serialized with a file lock in the Git directory, which the
`post-receive` checkout also takes. A writer that cannot get it is told that
nothing was written and to retry. Writes are restricted to Markdown paths
(`99-SECRETS` and `.git` are always refused) and committed to the bare repo
as author "Vault MCP" (`<computer> via Vault MCP` with a clients file), so
vault history stays clean and attributable. The commit is made only if the
branch has not moved since the write began. Each write tool takes an optional
`bot` argument, recorded as the `Agent:` trailer.

With a memory-space registry there is one instance per space, one token per
computer and no pushes into its repository: see
[docs/vault-company-access.md](../../../docs/vault-company-access.md), which
also covers running the server without Docker.

## Deploy (part of the standard VPS stack)

`bootstrap-vps.sh` in the parent directory does all of this for you (it is
the third stack, after n8n and OCR):

1. generates `VAULT_LIBRARY_TOKEN` into `.env` on first run,
2. runs `provision-vault-repo.sh` (idempotent: bare repo + worktree +
   `post-receive` hook, correct ownership),
3. `docker compose -f vault-mcp/docker-compose.yml --env-file .env up -d --build`.

Set `VAULT_MCP_ENABLED=0` in the environment to skip the stack entirely
(e.g. a VPS that only hosts n8n for a Local-Only install — Local-Only
installs have no remote vault and do not run this server at all).

Like every other stack here, the server binds to `127.0.0.1` only and is
reached exclusively through an SSH tunnel:

```bash
ssh -L 127.0.0.1:<vault-mcp-tunnel-port>:127.0.0.1:8081 <remote-alias> -N
```

## Wiring the agent CLIs

The MCP manifest (`03-INFRA/agent-universal-layer/mcp/manifest.yaml`) already
declares `vault-library`, gated on these two workstation env vars — set them
and run `nexgen sync`; nothing else to configure:

```bash
VAULT_LIBRARY_URL=http://127.0.0.1:<vault-mcp-tunnel-port>/mcp
VAULT_LIBRARY_TOKEN=<the value bootstrap-vps.sh wrote into the VPS .env>
```

`nexgen doctor` probes the endpoint whenever `VAULT_LIBRARY_URL` is set.

## Configuration (container env, set by docker-compose.yml)

| Variable | Default | Meaning |
|---|---|---|
| `VAULT_ROOT` | `/vault` | Worktree mount (host: `VAULT_WORKTREE_DIR`, default `/opt/knowledge-vault`) |
| `VAULT_GIT_DIR` | `/vault.git` | Bare repo mount (host: `VAULT_BARE_DIR`, default `/opt/knowledge-vault.git`) |
| `VAULT_TOKEN` | — | Bearer auth; wired to `VAULT_LIBRARY_TOKEN` from `.env`. Required: a write-enabled server never runs open. |
| `VAULT_WRITE_ENABLED` | `true` | The whole point of this deploy; set `false` for a read-only instance |
| `MAX_WRITE_BYTES` | `262144` | Per-write size cap |
| `EXCLUDE_PATH_PREFIXES` | `99-SECRETS` | Prefixes hidden from the read index (`read_note`, `search_notes`, `list_related`, `map_overview`), comma-separated. The operator list ADDS to a fixed floor of `99-SECRETS`: naming other prefixes never reopens the secrets folder |
| `WRITE_EXCLUDE_PATH_PREFIXES` | `99-SECRETS,.git` | Never writable, regardless of token, comma-separated. The operator list ADDS to a fixed floor of `99-SECRETS` and `.git`: naming other prefixes never reopens them |
| `VAULT_MCP_CLIENTS_FILE` | unset | One key per machine, and rooms (folders only some keys may see): see [docs/vault-company-access.md](../../../docs/vault-company-access.md). Unset keeps the single token |
| `VAULT_MCP_ALLOW_LEGACY_TOKEN` | `false` | With a clients file, lets the single `VAULT_TOKEN` keep working as the full-access client `default` |
| `VAULT_PROBE_TOKEN` | unset | A read-only token the deploy uses to check the instance it started; set by `nexgen deploy vault-mcp` for a space |
| `VAULT_MCP_STOP_ON_STDIN_CLOSE` | `false` | Without Docker: stop cleanly when the program that started the server closes its input |
| `SEMANTIC_ENABLED` | `false` | Semantic search for the single private server; company space instances enable it only when the add-on source is configured |
| `SEMANTIC_TOKEN` | minted per space by the deploy | The secret that space's semantic sidecar asks for. The deploy writes it once into the space's private env files; the compose file only names the variable, so no secret is stored with the code |

For company spaces, set `NEXGEN_SEMANTIC_RAG_SOURCE` in `deploy/.env` to the
server path of the [Hybrid RAG add-on](https://github.com/matteopasseri407/NeXgen-addon-hybrid-rag-search).
Then `nexgen deploy vault-mcp` builds one sidecar per space archive, gives each
its own Compose project and index volume, and connects each MCP server only to
its matching sidecar on the `nexgen-vault-spaces` Docker network. Without this
setting, the space servers keep semantic search disabled. The private
single-Vault setup remains unchanged.

The container runs read-only (`read_only: true`, `tmpfs /tmp`) as the host
deploy user's uid/gid (`VAULT_MCP_UID`/`VAULT_MCP_GID`, pinned into `.env` by
bootstrap) so Git sees one consistent owner on the mounted repo.

## Health

```bash
curl -s http://127.0.0.1:8081/healthz
```
