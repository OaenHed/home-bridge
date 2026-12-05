#!/usr/bin/env bash
# Proves the elevate script keeps settings it was never told about.
#
# The failure this guards against is silent: a setting not on an allowlist
# used to be reset on every deploy, which is how poll_seconds kept coming
# back as 2.0 and polling the MSG100 until it dropped off the network.
#
# It also pins the two things that broke when doors became plural. The
# carry-over used to rebuild the file from a [bridge] block plus a
# top-level [meross] block, which drops every other section; and a setting
# that had to be ADDED was appended at the end of the file, which now
# lands inside the last door instead of in [bridge].
#
# Run from the bridge directory:  bash deploy/verify-preserves.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# Deliberately has NO bind_host: the override has to be inserted rather
# than replaced, which is the case that used to land it in a door.
cat > "$WORK/existing.toml" <<'TOML'
[bridge]
api_token = "old-token-value"
bind_port = 8420
poll_seconds = 0
token_store = "/var/lib/garagebridge/devices.json"
enrol_networks = ["192.168.1.0/24"]

[[door]]
id = "garage"
name = "Garage"
open_seconds = 12.5
close_seconds = 11.0
close_grace_seconds = 4.0

[door.meross]
host = "192.168.1.116"
device_key = "A-SECRET-THAT-MUST-SURVIVE"
device_uuid = "abc"
channel = 0

[[door]]
id = "test"
name = "Test door"

[door.simulated]
starts_open = true
TOML

DEST="$WORK"
TOKEN="a-rotated-token-long-enough-to-be-real"
BIND_OVERRIDE="0.0.0.0"

# --- the exact logic from elevate-to-system.sh ---------------------------
EXISTING="$(cat "$WORK/existing.toml")"

printf '%s\n' "$EXISTING" > "$DEST/config.toml"

set_bridge_key() {
    key="$1"
    value="$2"
    if grep -qP "^${key} = " "$DEST/config.toml"; then
        sed -i "s|^${key} = .*|${key} = ${value}|" "$DEST/config.toml"
    else
        sed -i "/^\[bridge\]/a ${key} = ${value}" "$DEST/config.toml"
    fi
}

set_bridge_key api_token "\"${TOKEN}\""
[ -n "$BIND_OVERRIDE" ] && set_bridge_key bind_host "\"${BIND_OVERRIDE}\""
# -------------------------------------------------------------------------

fail=0
check() {
    if grep -qF "$1" "$DEST/config.toml"; then
        echo "  ok    $2"
    else
        echo "  FAIL  $2"
        fail=1
    fi
}

echo "settings it was never told to keep:"
check "poll_seconds = 0"                                  "poll_seconds stays 0"
check "token_store = \"/var/lib/garagebridge/devices.json\"" "token_store survives"
check "enrol_networks = [\"192.168.1.0/24\"]"            "enrol_networks survives"
check "open_seconds = 12.5"                               "a measured travel time survives"

echo "every door, and every opener:"
check "id = \"garage\""                                   "the real door survives"
check "id = \"test\""                                     "the simulated door survives"
check "A-SECRET-THAT-MUST-SURVIVE"                        "device key survives"
check "channel = 0"                                       "channel survives"
check "starts_open = true"                                "the simulated door's own setting survives"

echo "deliberate overrides:"
check "api_token = \"${TOKEN}\""                          "token rotated"
if grep -q 'old-token-value' "$DEST/config.toml"; then
    echo "  FAIL  old token still present"
    fail=1
else
    echo "  ok    old token gone"
fi

# An inserted key has to land in [bridge]. Appended at the end of the file
# it would be read as part of the last door's own table, and the bridge
# would go on listening on loopback while the file plainly said otherwise.
bind_line="$(grep -n '^bind_host = ' "$DEST/config.toml" | head -1 | cut -d: -f1)"
door_line="$(grep -n '^\[\[door\]\]' "$DEST/config.toml" | head -1 | cut -d: -f1)"
if [ -n "$bind_line" ] && [ "$bind_line" -lt "$door_line" ]; then
    echo "  ok    bind_host inserted into [bridge], above the doors"
else
    echo "  FAIL  bind_host did not land in [bridge] (line ${bind_line:-none})"
    fail=1
fi

# The point of all of the above: the carried-over file is one the bridge
# will actually accept. Checked with its own loader, which is the same
# thing elevate-to-system.sh asks before it restarts anything.
echo "the result, read by the bridge itself:"
if output="$(cd "$HERE/.." && python3 -m garagebridge check-config --config "$DEST/config.toml" 2>&1)"; then
    echo "  ok    config accepted"
    printf '%s\n' "$output" | sed 's/^/      /'
else
    echo "  FAIL  the carried-over config was refused"
    printf '%s\n' "$output" | sed 's/^/      /'
    fail=1
fi

exit "$fail"
