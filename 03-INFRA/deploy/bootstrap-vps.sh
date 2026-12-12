#!/usr/bin/env bash
# nexgen: allow reason="bootstraps the VPS before Python is available"
# Bootstrap VPS — deploy the NeXgen Engine self-hosted stack.
#
# Run ON the VPS, from the repo root (after cloning NeXgen-Engine):
#   cd NeXgen-Engine/03-INFRA/deploy
#   cp .env.example .env   # fill in secrets
#   bash bootstrap-vps.sh
#
# Brings up: Vault OCR and vault-mcp (the Git-backed write door for vault
# notes). Each stack is independent; you can comment out the ones you do not
# need (n8n requires N8N_ENABLED=1; vault-mcp also honors VAULT_MCP_ENABLED=0).
# Firecrawl is not deployed
# here: the connector is the vendor's cloud API, mounted by the CLIs on the
# workstation wherever FIRECRAWL_API_KEY exists.
#
# Images are pinned to explicit version tags in each docker-compose.yml (no
# :latest — see the comment at the top of each compose file for how to also
# pin a sha256 digest). To roll a stack back to a previous image after a bad
# deploy, or to back up / restore the n8n volume, use backup-restore.sh next
# to this script:
#   ./backup-restore.sh backup [n8n|ocr|all]
#   ./backup-restore.sh restore <backup-file> <volume-name>
#   ./backup-restore.sh rollback <stack> <image-env-var> <previous-image-ref>

set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DEPLOY_DIR"

require() {
  command -v "$1" >/dev/null 2>&1 || { echo "missing: $1"; exit 1; }
}

require docker
require openssl
docker compose version >/dev/null 2>&1 || {
  echo "missing: the Docker Compose v2 plugin ('docker compose'). Legacy"
  echo "docker-compose (v1) is not supported by this script."
  exit 1
}

# The phases below are loaded in the order they ran when this was one file; each shares this script's variables.
# shellcheck source=./03-INFRA/deploy/bootstrap-vps-firewall.sh
source "$DEPLOY_DIR/bootstrap-vps-firewall.sh"
# shellcheck source=./03-INFRA/deploy/bootstrap-vps-env.sh
source "$DEPLOY_DIR/bootstrap-vps-env.sh"
# shellcheck source=./03-INFRA/deploy/bootstrap-vps-stacks.sh
source "$DEPLOY_DIR/bootstrap-vps-stacks.sh"

echo
echo "Stacks up. Health checks:"
if grep -qx 'N8N_ENABLED=1' .env; then
  echo "  n8n:        http://127.0.0.1:5678/healthz"
fi
echo "  ocr:        curl -s http://127.0.0.1:3033/health"
compgen -G "spaces/*/docker-compose.yml" >/dev/null || echo "  vault-mcp:  curl -s http://127.0.0.1:8081/healthz"
echo "  (or: docker compose -f <stack>/docker-compose.yml ps, once the"
echo "  per-service healthchecks above have had time to run)"
echo
echo "Next: create SSH tunnels from your workstation to these ports."
echo "See 03-INFRA/remote-automation.md for the tunnel map and 99-INDEX/USER-PROFILE.md"
echo "for the port variables to fill in."
echo
echo "Backup / restore / rollback: see ./backup-restore.sh --help and the"
echo "'Backup, restore, rollback' section of README.md."
