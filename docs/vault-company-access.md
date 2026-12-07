# Vault MCP in a company: one key per machine, spaces with access rules

🇮🇹 [Italiano](it/vault-company-access.md)

The Vault MCP server (`03-INFRA/deploy/vault-mcp`) can give each machine its own key, record who wrote every
note, and keep some folders to some machines only. Nothing changes until you set `VAULT_MCP_CLIENTS_FILE`:
without it the single `VAULT_TOKEN` works as before, as the client `default` with full access.

This is access control for the MCP door only. Anyone who can read the vault repository, the VPS or the bare
Git repo reads everything in it. The licence limits of [team.md](team.md) still apply.

## Example: a small company

Two rooms: `comune` for everybody, and `direzione` for two machines.

**1. The rooms**, in the vault, versioned in git (`03-INFRA/agent-universal-layer/spaces.yaml`):

```yaml
spaces:
  - name: direzione
    paths:
      - 02-DIREZIONE/**
```

Every note no space claims belongs to the implicit space `comune`. A note claimed by several spaces needs
all of them. Matching ignores case. No file means one space, `comune`, with everything. A malformed file
stops the server at start (and refuses requests if it breaks later): it never opens the vault.
Only the administrator changes this file, from git: the server refuses to write it for every client.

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
A revoked key stops working on the next request, no restart.

**Do not have a model run this command.** Its output becomes part of the conversation, and a key in a
conversation has leaked. The command refuses to print a key when its output is not a terminal; that is a
guard, not a guarantee.

**3. Turn it on** in the deploy `.env`: `VAULT_MCP_CLIENTS_FILE=/opt/vault-mcp-state/clients.json`, then
redeploy. The single `VAULT_LIBRARY_TOKEN` stops working unless `VAULT_MCP_ALLOW_LEGACY_TOKEN=true`.
A named file that is missing stops the server, rather than falling back to the shared token.

## What each client sees and may do

- Every tool filters by the client's readable spaces: read, search, semantic search, related notes, map,
  recent activity, start page. A note of a space the client cannot read is absent: not as a title, path,
  snippet, count, outgoing link or suggestion, and a hidden note answers like a missing one. A commit message
  appears in recent activity only if the client may read every path that commit touched.
- Writes (create, append, update note, update section) need the note's spaces to be writable.
- `99-SECRETS` and `.git` stay excluded for everyone.
- The semantic sidecar is not space-aware: the server filters its answers by path, and rebuilds them from
  the hits it keeps.

## Who wrote what

Every write commit has the author `<client id> via Vault MCP` and a trailer `Client: <client id>`.
A caller may send `X-Vault-Agent: <bot name>`; it is cleaned (letters, digits, `. _ -` and spaces,
64 characters) and recorded as `Agent: <name>`. It is a **declared label, not a verified identity**:
only the client id is verified, because only the key proves it. A client's bots all share its key.

## Limits

- One key identifies a machine, not a person or a bot. Revoke by machine.
- Reading is decided per request, but the index of all readable notes is cached for 10 seconds.
- Space rules cover the MCP server only; the Git history of the vault holds everything.
