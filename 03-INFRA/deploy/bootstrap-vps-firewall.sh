# shellcheck shell=bash
# nexgen: allow reason="runs on a fresh VPS before Python exists, and is one phase of bootstrap-vps.sh"
# bootstrap-vps phase: host firewall baseline (ufw).
# Sourced by bootstrap-vps.sh at this point of the run, not meant to be run on its own; it shares
# the variables and `set -euo pipefail` of the script that loads it.

configure_firewall() {
  # Host-level baseline: 127.0.0.1 binding in each docker-compose.yml is
  # the primary defense against exposing these services to the internet,
  # but that is a single point of failure -- one mis-typed binding and a
  # service is world-reachable with nothing else in the way. ufw is a
  # second, independent layer.
  #
  # This is a MINIMUM baseline, not an enterprise firewall: it only
  # guarantees "deny inbound except SSH" so a bad compose binding fails
  # closed instead of open. It does not do rate limiting, egress
  # filtering, fail2ban, or per-service rules -- add those separately if
  # the threat model needs them.
  #
  # Idempotent and safe to re-run: `ufw allow`/`ufw default` are no-ops
  # (or overwrite harmlessly) if already set, and `ufw enable --force`
  # on an already-enabled firewall just reasserts the same rules.
  if ! command -v ufw >/dev/null 2>&1; then
    echo "WARNING: ufw not found -- skipping host firewall setup."
    echo "  The only thing standing between these services and the public"
    echo "  internet is the 127.0.0.1 binding in each docker-compose.yml."
    echo "  Install ufw (e.g. 'apt-get install ufw' on Debian/Ubuntu) and"
    echo "  re-run this script, or configure an equivalent firewall by hand."
    return 0
  fi

  # ufw needs root. Without this check, a non-root user (the default login
  # on Oracle Cloud's recommended free-tier image, the platform this README
  # points at) would hit a bare "Permission denied" from the first `ufw`
  # call below and abort under `set -e` -- before any stack comes up, but
  # with no actionable message either. Prefer sudo (it prompts for a
  # password interactively same as any other first-run setup step); only
  # skip, gracefully, if there is truly no escalation path.
  local SUDO=""
  if [ "$(id -u)" -ne 0 ]; then
    if command -v sudo >/dev/null 2>&1; then
      SUDO="sudo"
    else
      echo "WARNING: ufw needs root and no 'sudo' is available on this host"
      echo "  -- skipping host firewall setup. Re-run as root, install sudo,"
      echo "  or configure ufw by hand: ufw allow OpenSSH && ufw default deny"
      echo "  incoming && ufw default allow outgoing && ufw --force enable"
      echo "  The only thing standing between these services and the public"
      echo "  internet is the 127.0.0.1 binding in each docker-compose.yml."
      return 0
    fi
  fi

  echo "==> Host firewall (ufw baseline)"
  # Allow SSH FIRST -- must land before default-deny/enable below, or a
  # fresh `ufw enable` on a box with no prior rules can cut off the very
  # SSH session running this script.
  $SUDO ufw allow OpenSSH
  # OpenSSH's ufw profile only covers the default port 22. A host with SSH
  # moved to a non-standard port (a common hardening step) would otherwise
  # lock itself out on `default deny incoming` below. Derive the real
  # listening port(s) from sshd itself rather than only from this session's
  # own connection: SSH_CONNECTION alone is blind on the browser/serial
  # console case (no SSH_CONNECTION at all) -- exactly the lockout this
  # exists to catch -- and only ever reports the one port THIS session
  # happens to be using, missing any other port sshd also listens on.
  # Preference order: sshd's own effective config (authoritative, requires
  # the sshd binary and enough privilege to dump it) -> the raw config file
  # (works even when `sshd -T` can't run) -> this session's SSH_CONNECTION
  # (works with neither of the above, but only sees its own port) -> no
  # extra port detected, same as before (the OpenSSH profile above still
  # covers 22).
  detected_ssh_ports=""
  if command -v sshd >/dev/null 2>&1; then
    detected_ssh_ports="$($SUDO sshd -T 2>/dev/null | awk '/^port /{print $2}')"
  fi
  if [ -z "$detected_ssh_ports" ] && [ -f /etc/ssh/sshd_config ]; then
    detected_ssh_ports="$(awk 'tolower($1)=="port"{print $2}' /etc/ssh/sshd_config 2>/dev/null)"
  fi
  if [ -z "$detected_ssh_ports" ]; then
    detected_ssh_ports="$(printf '%s' "${SSH_CONNECTION:-}" | awk '{print $4}')"
  fi
  # sshd can listen on several ports at once -- allow every one detected,
  # not just the first.
  while IFS= read -r ssh_port; do
    case "$ssh_port" in
      '') continue ;;
      *[!0-9]*) continue ;;  # defensive: never pass a non-numeric token to ufw
      22) continue ;;        # already covered by the OpenSSH profile above
    esac
    $SUDO ufw allow "$ssh_port"/tcp
    echo "  also allowed detected non-default SSH port $ssh_port/tcp"
  done <<EOF
$detected_ssh_ports
EOF
  $SUDO ufw default deny incoming
  $SUDO ufw default allow outgoing
  $SUDO ufw --force enable
  echo "  ufw enabled: deny incoming by default, OpenSSH allowed, outgoing allowed."
  echo "  This is a minimum baseline, not a substitute for per-service hardening."
}

configure_firewall
