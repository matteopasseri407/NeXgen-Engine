# shellcheck shell=bash
# nexgen: allow reason="run by hand on the VPS, also to recover after a loss, where only bash and Docker are assured; the engine's Python is not"
# backup-restore part: copy a volume into an archive, and keep only the newest archives.
# Sourced by backup-restore.sh, not meant to be run on its own; it shares that script's variables
# (DEPLOY_DIR, BACKUP_DIR, RETENTION_COUNT, HELPER_IMAGE), its helpers and `set -euo pipefail`.

# Prints the named top-level volumes declared by a compose file, one per
# line. Matches this repo's compose style: a bare top-level `volumes:`
# block with 2-space-indented `<name>:` entries and no nested driver
# config. Prints nothing if the file has no such block.
volumes_for() {
  local compose_file="$1"
  awk '
    /^volumes:/ { in_block=1; next }
    in_block && /^[^[:space:]]/ { in_block=0 }
    in_block && /^  [A-Za-z0-9_.-]+:/ { sub(/:.*/, "", $1); print $1 }
  ' "$compose_file"
}

do_backup_one() {
  local volume="$1"
  mkdir -p "$BACKUP_DIR"
  chmod 700 "$BACKUP_DIR"
  local stamp
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  local archive_name="${volume}_${stamp}.tar.gz"

  local running=()
  if [ "${BACKUP_HOT:-0}" != "1" ]; then
    local id
    while IFS= read -r id; do
      [ -n "$id" ] && running+=("$id")
    done < <(containers_using "$volume")
  fi
  if [ "${#running[@]}" -gt 0 ]; then
    echo "==> stopping ${#running[@]} container(s) using '$volume' for a consistent copy (BACKUP_HOT=1 to skip)"
    docker stop "${running[@]}" >/dev/null
  fi
  # Started again whatever happens below: a failed backup must not leave the
  # service down.
  local status=0
  echo "==> backing up volume '$volume' -> $BACKUP_DIR/$archive_name"
  docker run --rm \
    -v "${volume}:/volume:ro" \
    -v "$BACKUP_DIR:/backup" \
    "$HELPER_IMAGE" \
    tar czf "/backup/$archive_name" -C /volume . || status=$?
  if [ "${#running[@]}" -gt 0 ]; then
    docker start "${running[@]}" >/dev/null || echo "WARNING: could not restart: ${running[*]}" >&2
  fi
  if [ "$status" -ne 0 ]; then
    rm -f -- "$BACKUP_DIR/$archive_name"
    echo "backup of '$volume' failed (exit $status)" >&2
    exit "$status"
  fi
  # Tighten immediately after creation -- never leave a window where the
  # archive sits at whatever default mode the helper container's umask
  # produced (typically world-readable).
  chmod 600 "$BACKUP_DIR/$archive_name"
  prune_old_backups "$volume"
}

prune_old_backups() {
  local volume="$1"
  # shellcheck disable=SC2012
  ls -1t "$BACKUP_DIR/${volume}"_*.tar.gz 2>/dev/null \
    | tail -n "+$((RETENTION_COUNT + 1))" \
    | while IFS= read -r old; do
        echo "    pruning old backup: $old"
        rm -f -- "$old"
      done
}

cmd_backup() {
  local target="${1:-all}"
  local stacks=()
  case "$target" in
    all) stacks=(n8n ocr) ;;
    n8n|ocr) stacks=("$target") ;;
    *) echo "unknown backup target: $target" >&2; usage >&2; exit 2 ;;
  esac
  local any_volume=0
  local stack compose_file volume
  for stack in "${stacks[@]}"; do
    compose_file="$(compose_file_for "$stack")"
    while IFS= read -r volume; do
      [ -n "$volume" ] || continue
      any_volume=1
      do_backup_one "$volume"
    done < <(volumes_for "$compose_file")
  done
  if [ "$any_volume" -eq 0 ]; then
    echo "no named volumes declared for target '$target' — nothing to back up"
    echo "(ocr is stateless in this stack today; only n8n has a volume)"
  fi
}
