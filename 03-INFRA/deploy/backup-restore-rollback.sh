# shellcheck shell=bash
# nexgen: allow reason="run by hand on the VPS, also to recover after a loss, where only bash and Docker are assured; the engine's Python is not"
# backup-restore part: redeploy a stack with an older image pinned.
# Sourced by backup-restore.sh, not meant to be run on its own; it shares that script's variables
# (DEPLOY_DIR, BACKUP_DIR, RETENTION_COUNT, HELPER_IMAGE), its helpers and `set -euo pipefail`.

cmd_rollback() {
  local stack="${1:?usage: backup-restore.sh rollback <stack> <image-env-var> <previous-image-ref>}"
  local image_var="${2:?usage: backup-restore.sh rollback <stack> <image-env-var> <previous-image-ref>}"
  local previous_ref="${3:?usage: backup-restore.sh rollback <stack> <image-env-var> <previous-image-ref>}"
  local compose_file
  compose_file="$(compose_file_for "$stack")"
  echo "==> rolling back $stack: $image_var=$previous_ref"
  # --env-file required: see the matching comment in bootstrap-vps.sh, same
  # bug (compose's default .env lookup is relative to $compose_file's own
  # directory, not DEPLOY_DIR).
  env "${image_var}=${previous_ref}" docker compose -f "$compose_file" --env-file "$DEPLOY_DIR/.env" up -d
  echo "==> rollback deployed. Verify health, then decide whether to also update"
  echo "    the default pin in $compose_file so it survives a fresh checkout"
  echo "    (env overrides only apply to this invocation)."
}
