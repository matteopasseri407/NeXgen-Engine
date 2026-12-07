#!/usr/bin/env bash
# nexgen: allow reason="run by hand on the VPS, also to recover after a loss, where only bash and Docker are assured; the engine's Python is not"
# backup-restore — volume backup, restore, and image-pin rollback for the
# Cloud-Server deploy stacks (n8n, ocr).
#
# Usage:
#   backup-restore.sh backup [n8n|ocr|all]
#     Tars + gzips every named volume declared in the target stack's
#     docker-compose.yml, writes it to $BACKUP_DIR, then prunes old
#     archives so only the $RETENTION_COUNT most recent per volume remain.
#     A stack with no named volumes (ocr today) is a no-op. vault-mcp uses
#     host bind mounts, not volumes — the vault is backed up by its own Git
#     remotes, not by this script.
#
#   backup-restore.sh restore <backup-file> <volume-name>
#     Restores one archive into a docker volume, replacing its current
#     content. Destructive — stop the stack that mounts the volume first.
#
#   backup-restore.sh rollback <stack> <image-env-var> <previous-image-ref>
#     Redeploys one stack with an image env var pinned to an older tag
#     (e.g. rollback n8n N8N_IMAGE n8nio/n8n:2.29.9). Nothing is reverted
#     automatically: you choose the prior tag from your own deploy history
#     or registry. If it should stick, also edit the default in the
#     compose file so a future plain `docker compose up -d` keeps it.
#
# Env:
#   BACKUP_DIR        where archives are written (default: ./backups)
#   RETENTION_COUNT   archives kept per volume (default: 7)
#   BACKUP_HOT=1      copy a volume while the containers using it keep running.
#                     Off by default: a database file copied while it is being
#                     written (n8n's SQLite today) can be an archive that
#                     restores into a corrupt database, and nobody finds out
#                     until the day it is needed. By default the containers
#                     that mount the volume are stopped for the few seconds the
#                     copy takes and started again, also on failure.
#
# Archive naming: <volume>_<UTC timestamp>.tar.gz, e.g.
#   n8n-data_20260712T140502Z.tar.gz
#
# WARNING: a backup archive is exactly as sensitive as every credential
# n8n has ever managed -- it's an uncompressed copy of the whole n8n-data
# volume, encryption key included if N8N_ENCRYPTION_KEY wasn't set before
# first boot (see .env.example). $BACKUP_DIR and every archive in it are
# created with restrictive permissions (0700 / 0600) and are git-ignored;
# treat a copy of one leaving this host the same as a copy of .env.

set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$DEPLOY_DIR/backups}"
RETENTION_COUNT="${RETENTION_COUNT:-7}"
HELPER_IMAGE="alpine:3.21"

usage() {
  cat <<'EOF'
Usage:
  backup-restore.sh backup [n8n|ocr|all]
  backup-restore.sh restore <backup-file> <volume-name>
  backup-restore.sh rollback <stack> <image-env-var> <previous-image-ref>

Env:
  BACKUP_DIR        where archives are written (default: ./backups)
  RETENTION_COUNT   archives kept per volume (default: 7)
EOF
}

require() {
  command -v "$1" >/dev/null 2>&1 || { echo "missing: $1" >&2; exit 1; }
}

# Running containers that mount the volume, one id per line.
containers_using() {
  docker ps -q --filter "volume=$1"
}

compose_file_for() {
  case "$1" in
    n8n) echo "$DEPLOY_DIR/n8n/docker-compose.yml" ;;
    ocr) echo "$DEPLOY_DIR/ocr/docker-compose.yml" ;;
    *) echo "unknown stack: $1 (expected n8n or ocr)" >&2; exit 2 ;;
  esac
}


# One file per command, loaded here: they only define functions, which run from the dispatch below.
# shellcheck source=./03-INFRA/deploy/backup-restore-backup.sh
source "$DEPLOY_DIR/backup-restore-backup.sh"
# shellcheck source=./03-INFRA/deploy/backup-restore-restore.sh
source "$DEPLOY_DIR/backup-restore-restore.sh"
# shellcheck source=./03-INFRA/deploy/backup-restore-rollback.sh
source "$DEPLOY_DIR/backup-restore-rollback.sh"

cmd="${1:-}"
if [ -z "$cmd" ] || [ "$cmd" = "-h" ] || [ "$cmd" = "--help" ]; then
  usage
  exit 0
fi
shift || true

require docker

case "$cmd" in
  backup) cmd_backup "${1:-all}" ;;
  restore) cmd_restore "${1:-}" "${2:-}" ;;
  rollback) cmd_rollback "${1:-}" "${2:-}" "${3:-}" ;;
  *) echo "unknown command: $cmd" >&2; usage >&2; exit 2 ;;
esac
