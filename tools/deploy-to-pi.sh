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
if [ ! -f "$KEY" ]; then
    # The default is a placeholder, because the name of somebody's key is
    # nobody else's business. Say so plainly: ssh's own message for a
    # missing identity file is a warning followed by "Permission denied
    # (publickey)", which reads as a key that was REJECTED.
    echo "No ssh key at $KEY." >&2
    echo "Point GARAGE_PI_KEY at yours:" >&2
    echo >&2
    echo "    GARAGE_PI_KEY=~/.ssh/your_key $0 $*" >&2
    exit 1
fi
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

# Stamp what is being shipped, because the Pi cannot work it out later:
# it has no checkout and no git, and /opt is unreadable without root. The
# bridge logs this line at startup - see garagebridge/revision.py, which
# exists because "is the fix deployed?" was twice unanswerable.
STAMP="$REPO/bridge/REVISION"
if git -C "$REPO" rev-parse --short HEAD >/dev/null 2>&1; then
    DIRTY=""
    git -C "$REPO" diff --quiet HEAD -- bridge || DIRTY="+dirty"
    REV="$(git -C "$REPO" rev-parse --short HEAD)$DIRTY"
else
    # Honest rather than silent. A tree with no git is a legitimate
    # way to deploy and an illegitimate way to pretend you know what
    # is on the Pi.
    REV="no git here"
fi
echo "$REV, staged $(date '+%Y-%m-%d %H:%M')" > "$STAMP"
echo "==> shipping bridge/ to $TARGET ($(cat "$STAMP"))"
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

if [ -f ~/garagebridge/config.toml ]; then
    # Never overwritten. It used to be rewritten from the template on every
    # run, which was harmless while every door was a simulation and is not
    # any more: a door wired to an MSG100 lives in this file, and quietly
    # replacing it with a fake would leave a healthy-looking service that
    # cannot open the garage.
    echo "    keeping the existing config.toml"
else
    cat > ~/garagebridge/config.toml <<CONFIG
[bridge]
api_token = "${TOKEN}"
bind_host = "${BIND_HOST}"
bind_port = 8420
# Zero on purpose. The MSG100 holds a socket per request and has very few;
# polling it is what knocked it off the network.
poll_seconds = 0

# Devices are not configured here - add them on the admin page at
# http://<this-pi>:8420/admin. They are saved in the state directory
# beside the enrolled tokens.
CONFIG
fi
chmod 600 ~/garagebridge/config.toml

mkdir -p ~/.config/systemd/user
cp ~/garagebridge/deploy/garagebridge.user.service ~/.config/systemd/user/garagebridge.service
loginctl enable-linger "$USER" >/dev/null 2>&1 || true
systemctl --user daemon-reload
systemctl --user enable garagebridge >/dev/null 2>&1

# Ask the bridge's own loader before restarting on it. A config it refuses
# would otherwise come out as a crash-looping service, and the reason only
# visible deep in journalctl - the running one is left alone instead.
if ! CHECK_OUTPUT="$(cd ~/garagebridge && .venv/bin/python -m garagebridge check-config --config ~/garagebridge/config.toml 2>&1)"; then
    echo
    printf '%s\n' "$CHECK_OUTPUT"
    echo
    echo "    Nothing was restarted. Fix it and run this again:"
    echo
    echo "        nano ~/garagebridge/config.toml"
    exit 1
fi
printf '%s\n' "$CHECK_OUTPUT"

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
