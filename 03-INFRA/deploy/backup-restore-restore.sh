# shellcheck shell=bash
# nexgen: allow reason="run by hand on the VPS, also to recover after a loss, where only bash and Docker are assured; the engine's Python is not"
# backup-restore part: put an archive back into a volume.
# Sourced by backup-restore.sh, not meant to be run on its own; it shares that script's variables
# (DEPLOY_DIR, BACKUP_DIR, RETENTION_COUNT, HELPER_IMAGE), its helpers and `set -euo pipefail`.

cmd_restore() {
  local archive="${1:?usage: backup-restore.sh restore <backup-file> <volume-name>}"
  local volume="${2:?usage: backup-restore.sh restore <backup-file> <volume-name>}"
  [ -f "$archive" ] || { echo "no such backup file: $archive" >&2; exit 1; }
  local archive_dir archive_base
  archive_dir="$(cd "$(dirname "$archive")" && pwd)"
  archive_base="$(basename "$archive")"
  echo "==> restoring $archive into volume '$volume'"
  echo "    this REPLACES the current content of '$volume'."
  # Not a reminder any more: emptying a volume under a running database is how
  # a restore ends up as a corrupt one.
  local running
  running="$(containers_using "$volume" | tr '\n' ' ')"
  if [ -n "${running// /}" ]; then
    echo "refusing: containers are still using '$volume': $running" >&2
    echo "stop the stack that mounts it first (docker compose -f <stack>/docker-compose.yml down)." >&2
    exit 1
  fi
  read -r -p "    type 'yes' to continue: " confirm
  [ "$confirm" = "yes" ] || { echo "aborted"; exit 1; }
  docker volume create "$volume" >/dev/null
  # The archive name travels as an argument, not spliced into the shell
  # command the container runs: a name with a quote or a space stays a name.
  docker run --rm \
    -v "${volume}:/volume" \
    -v "${archive_dir}:/backup:ro" \
    "$HELPER_IMAGE" \
    sh -c 'rm -rf /volume/* /volume/.[!.]* 2>/dev/null; tar xzf "/backup/$1" -C /volume' _ "$archive_base"
  echo "==> restore done. Restart the stack: docker compose -f <stack>/docker-compose.yml up -d"
}
