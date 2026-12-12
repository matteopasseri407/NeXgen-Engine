# shellcheck shell=bash
# nexgen: allow reason="runs on a fresh VPS before Python exists, and is one phase of bootstrap-vps.sh"
# bootstrap-vps phase: bring the optional n8n, OCR and vault-mcp stacks up.
# Sourced by bootstrap-vps.sh at this point of the run, not meant to be run on its own; it shares
# the variables and `set -euo pipefail` of the script that loads it.

# --env-file .env is explicit and REQUIRED here, not cosmetic: docker
# compose's default .env lookup is relative to the directory of the first
# -f file (e.g. n8n/), not this script's cwd, so a bare `-f n8n/docker-
# compose.yml` silently ignores the .env created at DEPLOY_DIR above and
# every ${VAR} falls back to its compose-file default (often empty),
# dropping secrets without any error. Confirmed live with `docker compose
# ... config`, 2026-07-12: a secret such as N8N_MCP_TOKEN resolved to the
# empty fallback without --env-file, and correctly from .env with it.
if grep -qx 'N8N_ENABLED=1' .env; then
  echo "==> optional n8n"
  docker compose -f n8n/docker-compose.yml --env-file .env up -d --build
else
  echo "==> optional n8n skipped (set N8N_ENABLED=1 to install it)"
fi

echo "==> Vault OCR"
docker compose -f ocr/docker-compose.yml --env-file .env up -d --build

# vault-mcp: the Git-backed write door for vault NOTES (notes go through
# MCP, never raw git — see 03-INFRA/vault-write-architecture.md). Provision
# the bare repo + worktree first (idempotent), then start the container.
# VAULT_MCP_ENABLED=0 skips the whole stack (e.g. a VPS that only hosts n8n
# for a Local-Only install, which has no remote vault at all).
# A server with memory spaces runs one instance each: starting the single one here would replace one of them.
if [ "${VAULT_MCP_ENABLED:-1}" != "0" ] && compgen -G "spaces/*/docker-compose.yml" >/dev/null; then
  echo "==> vault-mcp runs one instance per memory space: update them with 'nexgen deploy vault-mcp'"
  for instance in spaces/*/instance.env; do
    echo "  health: curl -s http://127.0.0.1:$(sed -n 's/^VAULT_MCP_PORT=//p' "$instance" | tr -d '\r')/healthz  (${instance%/instance.env})"
  done
elif [ "${VAULT_MCP_ENABLED:-1}" != "0" ]; then
  echo "==> vault-mcp"
  bash vault-mcp/provision-vault-repo.sh
  ensure_env_value VAULT_MCP_UID "$(id -u)"
  ensure_env_value VAULT_MCP_GID "$(id -g)"
  docker compose -f vault-mcp/docker-compose.yml --env-file .env up -d --build
else
  echo "==> vault-mcp skipped (VAULT_MCP_ENABLED=0)"
fi
