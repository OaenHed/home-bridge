#!/usr/bin/env bash
# Proves the elevate script keeps settings it was never told about.
#
# The failure this guards against is silent: a setting not on an allowlist
# used to be reset on every deploy, which is how poll_seconds kept coming
# back as 2.0 and polling the MSG100 until it dropped off the network.
#
# Run from the bridge directory:  bash deploy/verify-preserves.sh
set -euo pipefail

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

cat > "$WORK/existing.toml" <<'TOML'
[bridge]
api_token = "old-token-value"
bind_host = "0.0.0.0"
bind_port = 8420
travel_seconds = 12.5
close_grace_seconds = 4.0
poll_seconds = 0
simulate = false
token_store = "/var/lib/garagebridge/devices.json"
enrol_networks = ["192.168.1.0/24"]

[meross]
host = "192.168.1.116"
device_key = "A-SECRET-THAT-MUST-SURVIVE"
device_uuid = "abc"
channel = 0
TOML

DEST="$WORK"
TOKEN="rotated-token"
BIND_OVERRIDE="0.0.0.0"

# --- the exact logic from elevate-to-system.sh ---------------------------
BRIDGE_BLOCK="$(sed -n '/^\[bridge\]/,/^\[meross\]/p' "$WORK/existing.toml" | grep -v '^\[meross\]' || true)"
MEROSS="$(sed -n '/^\[meross\]/,$p' "$WORK/existing.toml" || true)"

printf '%s\n' "$BRIDGE_BLOCK" > "$DEST/config.toml"

set_bridge_key() {
    key="$1"
    value="$2"
    if grep -qP "^${key} = " "$DEST/config.toml"; then
        sed -i "s|^${key} = .*|${key} = ${value}|" "$DEST/config.toml"
    else
        printf '%s = %s\n' "$key" "$value" >> "$DEST/config.toml"
    fi
}

set_bridge_key api_token "\"${TOKEN}\""
[ -n "$BIND_OVERRIDE" ] && set_bridge_key bind_host "\"${BIND_OVERRIDE}\""

if [ -n "$MEROSS" ]; then
    printf '\n%s\n' "$MEROSS" >> "$DEST/config.toml"
fi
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
check "travel_seconds = 12.5"                             "travel_seconds survives"
check "simulate = false"                                  "simulate survives"

echo "the [meross] block:"
check "A-SECRET-THAT-MUST-SURVIVE"                        "device key survives"
check "channel = 0"                                       "channel survives"

echo "deliberate overrides:"
check "api_token = \"rotated-token\""                     "token rotated"
if grep -q 'old-token-value' "$DEST/config.toml"; then
    echo "  FAIL  old token still present"
    fail=1
else
    echo "  ok    old token gone"
fi

exit "$fail"
