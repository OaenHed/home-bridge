#!/usr/bin/env bash
# Deploy the bridge to the Pi and bring it up. Idempotent - safe to re-run.
#
#   tools/deploy-to-pi.sh <user>@<host> [--lan]
#
# Installs into ~/garagebridge as a systemd *user* service, so it needs no
# sudo on the Pi. --lan binds to 0.0.0.0 for rung 1 of the rollout; drop it
# once Tailscale is carrying the traffic (rung 2).

set -euo pipefail

TARGET="${1:?usage: deploy-to-pi.sh <user>@<host> [--lan]}"
BIND_HOST="127.0.0.1"
if [[ "${2:-}" == "--lan" ]]; then
    BIND_HOST="0.0.0.0"
fi

KEY="${GARAGE_PI_KEY:-$HOME/.ssh/bridge_ed25519}"
SSH=(ssh -i "$KEY" -o BatchMode=yes -o StrictHostKeyChecking=accept-new "$TARGET")
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# CRLF endings make bash on the Pi fail with a baffling message, so refuse
# to ship a script that has them. Windows editors and Python text-mode
# writes both introduce them without asking.
for script in "$REPO"/bridge/deploy/*.sh "$REPO"/tools/*.sh; do
    [ -f "$script" ] || continue
    if awk '/\r/ { bad = 1 } END { exit !bad }' "$script"; then
        echo "ERROR: $script has CRLF line endings; bash on the Pi cannot run it." >&2
        echo "       Fix it with: dos2unix, or sed -i to strip carriage returns." >&2
        exit 1
    fi
done

echo "==> shipping bridge/ to $TARGET"
tar -C "$REPO" -cz \
    --exclude='__pycache__' --exclude='.pytest_cache' --exclude='config.toml' \
    bridge | "${SSH[@]}" 'rm -rf ~/garagebridge-incoming && mkdir -p ~/garagebridge-incoming && tar -xz -C ~/garagebridge-incoming'

echo "==> installing"
"${SSH[@]}" "BIND_HOST='$BIND_HOST' bash -s" <<'REMOTE'
set -euo pipefail

mkdir -p ~/garagebridge
# Keep the venv and the existing token; replace the code.
cp -r ~/garagebridge-incoming/bridge/. ~/garagebridge/
rm -rf ~/garagebridge-incoming

# Once the bridge has been promoted to a system daemon, ~/garagebridge is
# only a staging area. Starting a user service here would fight the daemon
# for port 8420, so stop and hand over.
if systemctl is-enabled garagebridge >/dev/null 2>&1; then
    echo
    echo "    system daemon is installed - code staged, not started."
    echo "    finish the redeploy on the Pi with:"
    echo
    echo "        sudo bash ~/garagebridge/deploy/elevate-to-system.sh"
    echo
    exit 0
fi

if [ ! -x ~/garagebridge/.venv/bin/python ]; then
    echo "    creating venv"
    python3 -m venv ~/garagebridge/.venv
fi
~/garagebridge/.venv/bin/pip install -q --upgrade pip
~/garagebridge/.venv/bin/pip install -q -r ~/garagebridge/requirements.txt

# Reuse an existing token - changing it would break every client that
# already has it baked in.
TOKEN=""
if [ -f ~/garagebridge/config.toml ]; then
    TOKEN="$(grep -oP '(?<=^api_token = ")[^"]+' ~/garagebridge/config.toml || true)"
fi
if [ -z "$TOKEN" ]; then
    TOKEN="$(cd ~/garagebridge && .venv/bin/python -m garagebridge new-token)"
    echo "    generated a new API token"
fi

cat > ~/garagebridge/config.toml <<CONFIG
[bridge]
api_token = "${TOKEN}"
bind_host = "${BIND_HOST}"
bind_port = 8420
travel_seconds = 15.0
close_grace_seconds = 5.0
poll_seconds = 2.0
simulate = true
CONFIG
chmod 600 ~/garagebridge/config.toml

mkdir -p ~/.config/systemd/user
cp ~/garagebridge/deploy/garagebridge.user.service ~/.config/systemd/user/garagebridge.service
loginctl enable-linger "$USER" >/dev/null 2>&1 || true
systemctl --user daemon-reload
systemctl --user enable garagebridge >/dev/null 2>&1
systemctl --user restart garagebridge
sleep 3

echo
echo "    service : $(systemctl --user is-active garagebridge)"
echo "    enabled : $(systemctl --user is-enabled garagebridge)"
echo "    linger  : $(loginctl show-user "$USER" 2>/dev/null | grep -oP '(?<=^Linger=).*')"
echo "    health  : $(curl -s --max-time 5 localhost:8420/api/health || echo FAILED)"
echo "    bind    : ${BIND_HOST}:8420"
echo "    TOKEN   : ${TOKEN}"
REMOTE
