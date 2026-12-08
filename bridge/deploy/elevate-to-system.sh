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
#
# Kept VERBATIM, whole. It used to be carried over in two pieces - the
# [bridge] block up to the next section header, then a top-level [meross]
# block re-appended after it. That split only worked while a config was
# exactly those two sections. Doors are plural now and own their openers
# ([door.meross] / [door.simulated]), so a file can have five section
# headers and reassembling it from two of them would drop the rest.
TOKEN=""
EXISTING=""
for candidate in "$DEST/config.toml" "$STAGED/config.toml"; do
    if [ -f "$candidate" ]; then
        TOKEN="$(grep -oP '(?<=^api_token = ")[^"]+' "$candidate" || true)"
        # Every byte of it, including the device key - which never passes
        # through a variable this script prints.
        EXISTING="$(cat "$candidate")"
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

if [ -z "$EXISTING" ]; then
    # First install: the only time a template is written.
    cat > "$DEST/config.toml" <<CONFIG
[bridge]
api_token = "${TOKEN}"
bind_host = "127.0.0.1"
bind_port = 8420
# Zero on purpose. The MSG100 holds a socket per request and has very few;
# polling it is what knocked it off the network. It is read when somebody
# actually presses something.
poll_seconds = 0

# Devices are not configured here. Add them on the admin page, which is
# printed in the banner at the end of this script. They are saved in the
# state directory, where this service can actually write - unlike this
# file, which it is deliberately not allowed to touch.
CONFIG
else
    printf '%s
' "$EXISTING" > "$DEST/config.toml"
fi

# Now the deliberate overrides, and only these.
set_bridge_key() {
    key="$1"
    value="$2"
    if grep -qP "^${key} = " "$DEST/config.toml"; then
        sed -i "s|^${key} = .*|${key} = ${value}|" "$DEST/config.toml"
    else
        # Immediately under [bridge], NOT at the end of the file. Appending
        # was safe while a config was one section; with [[door]] blocks
        # below, a line added at the end lands inside the last door and is
        # read as part of it - so a missing bind_host would quietly become
        # a door setting and the bridge would keep listening on loopback.
        sed -i "/^\[bridge\]/a ${key} = ${value}" "$DEST/config.toml"
    fi
}

set_bridge_key api_token "\"${TOKEN}\""
[ -n "$BIND_OVERRIDE" ] && set_bridge_key bind_host "\"${BIND_OVERRIDE}\""

# The [meross] block used to be re-appended here, because the carry-over
# above had split it off. Nothing splits the file any more, so there is
# nothing to put back - and with openers living inside their own door
# there could be several of them to lose.

chown -R garagebridge:garagebridge "$DEST"
chmod 600 "$DEST/config.toml"
chmod 750 "$DEST"

# Check it before anything restarts on it.
#
# A hand edit is the normal way this file changes, and both TOML and this
# bridge have failure modes that look like nothing: a duplicate key is a
# hard TOML error, a retired setting or a door with no opener is refused
# by config.py, and the only symptom of either is a service that will not
# come up. That happened on 2026-11-24 - a second "simulate" line left
# the bridge crash-looping with the real door still live, and the cause
# was only visible four screens deep in journalctl.
#
# This asks the bridge's OWN loader rather than only parsing the TOML, so
# a file that parses but would be rejected is caught here too - and it
# prints which door is real, which is the thing somebody wants to know
# after editing. It runs BEFORE the restart, so a bad config leaves the
# running service untouched rather than taking it down.
#
# CONFIG_CHECK is a variable so deploy/verify-config-guard.sh can run the
# very same command. If that drifts, the guard stops testing the guard.
echo "==> checking the config"
CONFIG_CHECK="-m garagebridge check-config --store /var/lib/garagebridge/catalogue.json --config"
# From $DEST, because that is where the package is. The venv has the
# dependencies but not the bridge itself installed into it - the unit runs
# with WorkingDirectory=/opt/garagebridge for the same reason.
if ! CHECK_OUTPUT="$(cd "$DEST" && "$DEST/.venv/bin/python" $CONFIG_CHECK "$DEST/config.toml" 2>&1)"; then
    echo >&2
    printf '%s\n' "$CHECK_OUTPUT" >&2
    echo >&2
    echo "    Nothing has been restarted. Fix the file and run this again:" >&2
    echo >&2
    echo "        sudo nano $DEST/config.toml" >&2
    echo >&2
    echo "    Two common causes, and the message above names the line:" >&2
    echo >&2
    echo "    'Cannot declare (door,) twice' - a door header is written" >&2
    echo "    [door] with one bracket. Each door needs TWO: [[door]]." >&2
    echo "    Single brackets are only for its opener - [door.meross]" >&2
    echo "    and [door.simulated]." >&2
    echo >&2
    echo "    'Cannot overwrite' / 'declare twice' on a setting - TOML" >&2
    echo "    rejects one that appears twice. Change the existing line" >&2
    echo "    rather than adding a second." >&2
    exit 1
fi
# Held, not printed here. It is the answer to "what did I just deploy and
# where do I click", which belongs in the banner at the end with the rest
# of the state - nobody scrolls back up a deploy log to find a URL.

echo "==> installing the system unit"
install -m 644 "$DEST/deploy/garagebridge.service" /etc/systemd/system/garagebridge.service
systemctl daemon-reload
systemctl enable garagebridge >/dev/null
systemctl restart garagebridge
sleep 3

echo
# WHICH CODE IS NOW RUNNING, before anything else.
#
# The one question an install has to answer, and the only output anybody
# reads is this block - so it belongs here rather than only in the
# journal. It was in the journal alone for a day, and in that day a
# reverted build was tested twice without being installed, because
# "staged" and "running" look identical from the terminal that ran the
# deploy.
#
# Read from the INSTALLED tree, never from the staged one. The staged
# copy is what was shipped; this is what the service will execute.
echo "    code    : $(cat "$DEST/REVISION" 2>/dev/null || echo 'unstamped - not shipped by deploy-to-pi.sh')"
echo "    scope   : system (starts at boot, no login needed)"
echo "    runs as : $(systemctl show garagebridge -p User --value)"
echo "    active  : $(systemctl is-active garagebridge)"
echo "    enabled : $(systemctl is-enabled garagebridge)"
# The bind address, the polling interval and which doors are real were
# all greppped out of the config here. They are printed by the config
# check above instead - by the code that owns the file format, which
# cannot be wrong about it. A door's opener is no longer a single flag
# anyway: with doors plural, "simulated or real" is a question per door.
echo "    health  : $(curl -s --max-time 5 localhost:8420/api/health || echo FAILED)"
# What was checked before the restart, reported after it: the bind, the
# polling interval, the admin page's address, and which doors are real.
# Printed verbatim from the bridge's own loader - this script no longer
# greps the config for any of it.
printf '%s\n' "$CHECK_OUTPUT"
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
