#!/usr/bin/env bash
# Promote the garage bridge from a per-user service to a system daemon.
#
#   sudo bash ~/garagebridge/deploy/elevate-to-system.sh [--rotate-token] [--lan|--localhost]
#
# Idempotent: re-run it any time to redeploy code that has been staged into
# ~/garagebridge by tools/deploy-to-pi.sh.
#
# What changes:
#   runs as        pi            ->  garagebridge (system account, no shell)
#   lives in       ~/garagebridge     ->  /opt/garagebridge
#   starts when    that user logs in  ->  the machine boots
#   survives       logout (lingering) ->  everything, including no users at all

set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    echo "This needs root. Run it with sudo." >&2
    exit 1
fi

SOURCE_USER="${SUDO_USER:-}"
if [ -z "$SOURCE_USER" ]; then
    echo "Cannot tell who invoked sudo (SUDO_USER unset)." >&2
    exit 1
fi
SOURCE_HOME="$(getent passwd "$SOURCE_USER" | cut -d: -f6)"
STAGED="$SOURCE_HOME/garagebridge"
DEST=/opt/garagebridge

ROTATE=0
BIND_OVERRIDE=""
for arg in "$@"; do
    case "$arg" in
        --rotate-token) ROTATE=1 ;;
        --lan)       BIND_OVERRIDE="0.0.0.0" ;;
        --localhost) BIND_OVERRIDE="127.0.0.1" ;;
        *) echo "unknown option: $arg" >&2; exit 2 ;;
    esac
done

if [ ! -d "$STAGED" ]; then
    echo "Nothing staged at $STAGED - run tools/deploy-to-pi.sh first." >&2
    exit 1
fi

# Carry over EVERYTHING the user has tuned. Only the code is replaced.
# A redeploy that quietly reverted a configured door to the simulator would
# be the worst kind of bug - the service looks perfectly healthy and the
# garage just stops answering.
echo "==> carrying over the existing settings"
# Keep EVERYTHING, override only what was asked for.
#
# This used to list the settings worth preserving and rebuild the rest from
# a template. Anything not on the list was silently reset on every deploy -
# which is how poll_seconds kept returning to 2.0 and polling the MSG100
# until it fell off the network. A new setting had to be remembered here or
# it quietly stopped existing, and nothing failed loudly when that happened.
#
# So the default is now "preserve", and the list is of things we deliberately
# CHANGE. Add nothing here when adding a config option.
TOKEN=""
BRIDGE_BLOCK=""
MEROSS=""
for candidate in "$DEST/config.toml" "$STAGED/config.toml"; do
    if [ -f "$candidate" ]; then
        TOKEN="$(grep -oP '(?<=^api_token = ")[^"]+' "$candidate" || true)"
        # [bridge] is everything up to the next section header.
        BRIDGE_BLOCK="$(sed -n '/^\[bridge\]/,/^\[meross\]/p' "$candidate"             | grep -v '^\[meross\]' || true)"
        # The whole [meross] block, verbatim - including the device key,
        # which never passes through a variable we print.
        MEROSS="$(sed -n '/^\[meross\]/,$p' "$candidate" || true)"
        break
    fi
done

echo "==> stopping the per-user service"
# Must happen before the system one starts, or they fight over port 8420.
if systemctl --machine="${SOURCE_USER}@" --user is-enabled garagebridge >/dev/null 2>&1; then
    systemctl --machine="${SOURCE_USER}@" --user disable --now garagebridge >/dev/null 2>&1 || true
fi
su - "$SOURCE_USER" -c 'systemctl --user disable --now garagebridge' >/dev/null 2>&1 || true
rm -f "$SOURCE_HOME/.config/systemd/user/garagebridge.service"
su - "$SOURCE_USER" -c 'systemctl --user daemon-reload' >/dev/null 2>&1 || true

echo "==> creating the service account"
if ! id garagebridge >/dev/null 2>&1; then
    adduser --system --group --no-create-home --shell /usr/sbin/nologin garagebridge
    echo "    created system user 'garagebridge'"
else
    echo "    system user 'garagebridge' already exists"
fi

echo "==> installing code to $DEST"
mkdir -p "$DEST"
# Everything except the venv, which is rebuilt - a venv cannot be relocated,
# its scripts hard-code their own absolute paths.
(cd "$STAGED" && tar -c --exclude=.venv --exclude=__pycache__ --exclude=.pytest_cache --exclude=config.toml .) \
    | tar -x -C "$DEST"

if [ ! -x "$DEST/.venv/bin/python" ]; then
    echo "==> building the virtualenv"
    python3 -m venv "$DEST/.venv"
fi
"$DEST/.venv/bin/pip" install -q --upgrade pip
"$DEST/.venv/bin/pip" install -q -r "$DEST/requirements.txt"

if [ "$ROTATE" -eq 1 ] || [ -z "$TOKEN" ]; then
    TOKEN="$(cd "$DEST" && .venv/bin/python -m garagebridge new-token)"
    echo "==> minted a NEW api token - every client must be updated"
fi

if [ -z "$BRIDGE_BLOCK" ]; then
    # First install: the only time a template is written.
    cat > "$DEST/config.toml" <<CONFIG
[bridge]
api_token = "${TOKEN}"
bind_host = "127.0.0.1"
bind_port = 8420
# Measured with a stopwatch, average of three. These are the names
# config.py actually reads - it had "travel_seconds" here for a while,
# which nothing has ever looked at, so a fresh install quietly took the
# defaults instead of the value written right in front of it.
open_seconds = 12.0
close_seconds = 11.0
close_grace_seconds = 5.0
# Zero on purpose. The MSG100 holds a socket per request and has very few;
# polling it is what knocked it off the network. It is read when somebody
# actually presses something.
poll_seconds = 0
simulate = true
CONFIG
else
    printf '%s
' "$BRIDGE_BLOCK" > "$DEST/config.toml"
fi

# Now the deliberate overrides, and only these.
set_bridge_key() {
    key="$1"
    value="$2"
    if grep -qP "^${key} = " "$DEST/config.toml"; then
        # Only within [bridge] - [meross] is appended later, so the whole
        # file is [bridge] at this point.
        sed -i "s|^${key} = .*|${key} = ${value}|" "$DEST/config.toml"
    else
        printf '%s = %s
' "$key" "$value" >> "$DEST/config.toml"
    fi
}

set_bridge_key api_token "\"${TOKEN}\""
[ -n "$BIND_OVERRIDE" ] && set_bridge_key bind_host "\"${BIND_OVERRIDE}\""

if [ -n "$MEROSS" ]; then
    printf '
%s
' "$MEROSS" >> "$DEST/config.toml"
fi

chown -R garagebridge:garagebridge "$DEST"
chmod 600 "$DEST/config.toml"
chmod 750 "$DEST"

# Parse it before anything restarts on it.
#
# A hand edit is the normal way this file changes, and TOML has failure
# modes that look like nothing: a duplicate key is a hard error, and the
# only symptom is a service that will not come up. That happened on
# 2026-11-24 - a second "simulate" line left the bridge crash-looping
# with the real door still live, and the cause was only visible four
# screens deep in journalctl.
#
# Refusing here costs a second and names the line. Note this runs BEFORE
# the restart, so a bad config leaves the running service untouched
# rather than taking it down.
#
# Written as -c rather than a heredoc: a heredoc inside $( ) makes bash
# warn about an unterminated document on every run, and a deploy script
# that cries wolf is a deploy script nobody reads.
echo "==> checking the config parses"
PARSE_CHECK="import sys, tomllib; tomllib.load(open(sys.argv[1], 'rb'))"
if ! PARSE_ERROR="$(python3 -c "$PARSE_CHECK" "$DEST/config.toml" 2>&1)"; then
    echo >&2
    echo "    REFUSED - $DEST/config.toml does not parse:" >&2
    echo >&2
    echo "        ${PARSE_ERROR##*: }" >&2
    echo >&2
    echo "    Nothing has been restarted. Fix the file and run this again:" >&2
    echo >&2
    echo "        sudo nano $DEST/config.toml" >&2
    echo >&2
    echo "    A duplicate key is the usual cause - TOML rejects a setting" >&2
    echo "    that appears twice. Change the existing line rather than" >&2
    echo "    adding a second one." >&2
    exit 1
fi

echo "==> installing the system unit"
install -m 644 "$DEST/deploy/garagebridge.service" /etc/systemd/system/garagebridge.service
systemctl daemon-reload
systemctl enable garagebridge >/dev/null
systemctl restart garagebridge
sleep 3

echo
echo "    scope   : system (starts at boot, no login needed)"
echo "    runs as : $(systemctl show garagebridge -p User --value)"
echo "    active  : $(systemctl is-active garagebridge)"
echo "    enabled : $(systemctl is-enabled garagebridge)"
echo "    bind    : $(grep -oP '(?<=^bind_host = ")[^"]+' "$DEST/config.toml"):8420"
SIMULATE="$(grep -oP '(?<=^simulate = ).*' "$DEST/config.toml" | tr -d ' ' || true)"
POLL="$(grep -oP '(?<=^poll_seconds = ).*' "$DEST/config.toml" | tr -d ' ' || true)"
echo "    polling : ${POLL:-0} (0 = only when asked)"
if [ "$SIMULATE" = "true" ]; then
    echo "    mode    : SIMULATED door - no hardware will move"
else
    echo "    mode    : REAL hardware"
fi
echo "    health  : $(curl -s --max-time 5 localhost:8420/api/health || echo FAILED)"
# The token is NOT printed. It used to be, for convenience, and that put
# the one secret guarding the door into terminal scrollback, shell history
# and any transcript of the session - including a redeployment that did not
# need to know it. Read it deliberately when you actually need it:
#     sudo grep api_token /opt/garagebridge/config.toml
if [ "${ROTATE:-0}" = "1" ]; then
    echo "    token   : ROTATED - read it with:"
    echo "              sudo grep api_token ${DEST}/config.toml"
else
    echo "    token   : unchanged (not shown)"
fi
echo
echo "    logs: journalctl -u garagebridge -f"
