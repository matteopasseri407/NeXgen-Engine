# Vault write architecture

Principle: **one door per kind of thing.** It depends on the installation's mode (`99-INDEX/USER-PROFILE.md`).

## The two doors

- **Notes (Markdown).**
  - *Cloud-Server mode:* only through the `vault-library` MCP (`create_note`, `append_note`, `update_note`,
    `update_section`). The server serializes writes with a lock and an `expected_hash` check (whole note for
    `update_note`, per section for `update_section`) and commits to the remote repository as "Vault MCP". An agent never
    commits notes by hand: an unreachable server is an outage to report (`03-INFRA/offline-emergency-mode.md`), never
    permission to use raw git.
  - *Local-Only mode:* there is no server and nothing to serialize against, so editing the local Markdown and committing it
    with plain `git` is the correct and only path.
- **Infrastructure files (scripts, manifests, hooks, configuration):** `nexgen vault push -m "message" <file...>`. It commits
  and publishes to the configured authoritative remote, then to its mirrors; a mirror never becomes a second source of
  truth. In Local-Only mode it commits locally and skips only the remote push. `nexgen publish` is the same command.

## Live components

- **`vault-library` MCP.** The serialized note writer. Its source is `03-INFRA/deploy/vault-mcp/`, deployed by
  `bootstrap-vps.sh` (bare repository and worktree included); a Cloud-Server install without it is incomplete.
- **The guard timer** (`nexgen guard`): locked authoritative pull, automatic propagation of the derived configs, healthcheck;
  no automatic push. Unsafe git states block it. `nexgen sync` is the manual run. Publishing local commits is the separate
  `nexgen vault push`.
- **`sync/remotes.yaml`:** the data-owned declaration of one authoritative remote and optional mirrors. Sync, doctor and
  publish all read this same policy (`docs/sync-contract.md`).

## Rules

1. One source of truth for everything; everything else is generated or a read-only mirror.
2. Notes through the MCP, infrastructure through `nexgen vault push`. Never two doors on the same thing.
3. Volatile data (a calendar agenda, a quote) is never versioned: read it live from its connector.
4. Every new stable note must be reachable from the hub. Right after `create_note`, add an inbound pointer in
   `00-START-HERE.md` with a one-line description and the path. A note the hub does not list is orphaned.

## Known limits

- Some CLI settings files may still hold a token in plain text rather than reading an environment variable.
- A fully unattended cold install with no experienced operator is not independently validated; see "Platform status" in the
  README.
