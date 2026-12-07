---
tags:
  - infra
  - automation
  - n8n
status: active
type: runbook
---

# Automation backend (n8n)

The optional `n8n` module: an n8n server, usually on a machine you rent, reached through the `n8n-mcp` MCP server.
Absent unless this machine declares it (`nexgen modules list`); a Local-Only install has none. The skill is `nexgen-n8n`.

## When to use it

Only when the person asks or the task touches automations, workflows, webhooks, scheduled jobs or runtime state that may
live in n8n. Describe what a workflow will do and when, and wait for a yes before you create, change or remove one. Before
changing, publishing, diagnosing or verifying a workflow read `03-INFRA/n8n-workflow-regression-runbook.md`.

## Connection

The server is reached over SSH (administration) and a local SSH tunnel (UI, API, MCP); never point a CLI at the server's
public address. The MCP endpoint is `http://127.0.0.1:<tunnel-port>/mcp-server/http`, with the bearer token in
`N8N_MCP_TOKEN` (the manifest skips the server when it is not set). The SSH alias and the ports are in
`99-INDEX/USER-PROFILE.md`. Deploying the stack: `03-INFRA/deploy/README.md`.

## Read-only inspection

```bash
ssh <remote-alias> "sudo docker ps"
ssh <remote-alias> "sudo docker logs --tail 200 <n8n-container>"
```

## Secrets and backups

- n8n credentials live in n8n's own store, never in the Vault. `N8N_MCP_TOKEN` is referenced by name, never by value.
- Back up the `n8n-data` volume with `03-INFRA/deploy/backup-restore.sh backup n8n`.
- When the server is unreachable: `03-INFRA/offline-emergency-mode.md`.
