---
name: nexgen-secrets
description: Use when creating, finding, rotating or changing a password, API key, token, SSH key or webhook secret, or when a provider says a key is expired, revoked or disabled.
---

# Secrets

`99-SECRETS/` is a git-ignored local space: only `README.md` and `secrets-registry.md` are tracked, and the registry
never holds values. The engine ships no secret manager: real credentials live where the machine keeps them (OS keyring,
per-user environment variables, a CLI's own store). `nexgen secret status` names the missing keys, never a value.

- **New or changed secret:** before the task is done, update `99-SECRETS/secrets-registry.md` with name, provider,
  environment variable, scope and rotation date. Never the value.
- **A key a provider calls expired, revoked or disabled** (not a transient 401 or a rate limit) is dead: stop retrying
  it, do not hunt for other copies, retire it in the machine's secret store, record the date in the registry and tell
  the person a new key is needed. A CLI may keep its own store: change the key through that CLI, not by editing a file
  it no longer reads.
- **Never** paste a secret into a note, log, tool summary or answer.
- **Trust plane.** The semantic index excludes `99-SECRETS`: never use retrieval to recover a credential. The filesystem
  MCP stays scoped to explicit roots: when you register one in `mcp/manifest.yaml`, keep it narrow, never a bare `${HOME}`.
- **A secret that was ever committed** is a leak: rotate it first, then purge it from git history (`SECURITY.md`).
