# shellcheck shell=bash
# nexgen: allow reason="runs on a fresh VPS before Python exists, and is one phase of bootstrap-vps.sh"
# bootstrap-vps phase: the .env file and the secrets generated into it.
# Sourced by bootstrap-vps.sh at this point of the run, not meant to be run on its own; it shares
# the variables and `set -euo pipefail` of the script that loads it.

if [ -f .env ]; then
  # .env.example is world-readable on purpose (placeholder values, no
  # secrets, lives in a public repo). A plain `cp .env.example .env` does
  # not change that, so the REAL secrets filled into .env can stay
  # world-readable unless something tightens it explicitly. Idempotent and
  # safe to run on every invocation, not just first setup, in case it
  # drifts back open later.
  chmod 600 .env
else
  echo "missing: .env (cp .env.example .env, then fill in secrets)"
  exit 1
fi

# Auto-generates a secret INTO .env the first time it's needed, instead of
# asking the user to invent or remember one by hand. Idempotent: a value
# already present in .env (non-empty) is left untouched on every later run,
# so this never rotates a secret out from under a running deploy.
ensure_env_secret() {
  local var="$1"
  local current
  # A variable the template does not carry yet is not an error: it is appended below. grep exits 1 when
  # it finds nothing, which under `set -e -o pipefail` used to stop the whole bootstrap right here.
  current="$({ grep -E "^${var}=" .env || true; } | tail -1 | cut -d '=' -f2-)"
  if [ -n "$current" ]; then
    return 0
  fi
  local generated
  generated="$(openssl rand -hex 32)"
  if grep -qE "^${var}=" .env; then
    local tmp
    tmp="$(mktemp)"
    awk -v var="$var" -v val="$generated" -F'=' 'BEGIN{OFS="="} $1==var{$0=var"="val} {print}' .env > "$tmp"
    mv "$tmp" .env
  else
    printf '%s=%s\n' "$var" "$generated" >> .env
  fi
  chmod 600 .env
  echo "  generated ${var} in .env (auto, first run)"
}

# N8N_ENCRYPTION_KEY: n8n encrypts every credential it stores with this key.
# Leave it unset and n8n auto-generates one INSIDE the n8n-data volume on
# first boot instead -- which means it silently rides along in plaintext
# inside every volume backup made by backup-restore.sh, so anyone who gets a
# copy of a backup tarball can decrypt every credential n8n ever held.
# Generating it here means it lives in .env (chmod 600 above, git-ignored)
# rather than inside the backed-up volume.
ensure_env_secret N8N_ENCRYPTION_KEY

# VAULT_OCR_TOKEN: bearer auth for the vault-ocr-api container AND the
# workstation vault-ocr MCP client (see ocr/api/app.py). Generated
# unconditionally on first run so the API never comes up without a token
# (ocr/api/app.py fails closed with HTTP 503 when VAULT_OCR_TOKEN is empty).
ensure_env_secret VAULT_OCR_TOKEN

# VAULT_LIBRARY_TOKEN: bearer auth for the vault-mcp container AND the
# workstation CLIs (manifest.yaml reads the same variable name). Generated
# unconditionally, like the n8n key: a write-enabled vault server must never
# come up open, and the value has to exist before its compose stack starts.
ensure_env_secret VAULT_LIBRARY_TOKEN

# Non-secret sibling of ensure_env_secret: pins a machine-derived value
# (e.g. the deploy user's uid/gid) into .env on first run, so later compose
# invocations — cron, CI, another shell — resolve the exact same value.
# Same idempotence rule: a non-empty value already in .env is never touched.
ensure_env_value() {
  local var="$1"
  local value="$2"
  local current
  # A variable the template does not carry yet is not an error: it is appended below. grep exits 1 when
  # it finds nothing, which under `set -e -o pipefail` used to stop the whole bootstrap right here.
  current="$({ grep -E "^${var}=" .env || true; } | tail -1 | cut -d '=' -f2-)"
  if [ -n "$current" ]; then
    return 0
  fi
  if grep -qE "^${var}=" .env; then
    local tmp
    tmp="$(mktemp)"
    awk -v var="$var" -v val="$value" -F'=' 'BEGIN{OFS="="} $1==var{$0=var"="val} {print}' .env > "$tmp"
    mv "$tmp" .env
  else
    printf '%s=%s\n' "$var" "$value" >> .env
  fi
  chmod 600 .env
  echo "  pinned ${var} in .env (auto, first run)"
}
