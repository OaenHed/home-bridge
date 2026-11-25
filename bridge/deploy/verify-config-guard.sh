#!/usr/bin/env bash
#
# The config guard in elevate-to-system.sh, exercised both ways.
#
# A duplicate key is the failure this exists for. TOML rejects a setting
# that appears twice, and the only symptom is a service that will not come
# up - on 2026-11-24 a second "simulate" line left the bridge crash-looping
# with the real door still live, and the cause was four screens deep in
# journalctl. The guard runs BEFORE the restart, so a bad file now leaves
# the running service alone instead of taking it down.
#
# Run from anywhere:  bash deploy/verify-config-guard.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"

# The same one-liner elevate-to-system.sh uses. Kept identical on purpose:
# if that changes and this does not, this test stops testing anything.
PARSE_CHECK="$(grep -oP '(?<=^PARSE_CHECK=").*(?="$)' "$HERE/elevate-to-system.sh")"
if [ -z "$PARSE_CHECK" ]; then
    echo "FAIL: could not find PARSE_CHECK in elevate-to-system.sh" >&2
    exit 1
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fails=0

refuses() {
    label="$1"
    file="$2"
    if error="$(python3 -c "$PARSE_CHECK" "$file" 2>&1)"; then
        echo "FAIL: $label was accepted"
        fails=$((fails + 1))
    else
        echo "ok  : $label refused - ${error##*: }"
    fi
}

accepts() {
    label="$1"
    file="$2"
    if error="$(python3 -c "$PARSE_CHECK" "$file" 2>&1)"; then
        echo "ok  : $label accepted"
    else
        echo "FAIL: $label was refused - $error"
        fails=$((fails + 1))
    fi
}

# The exact shape that took the bridge down.
cat > "$WORK/duplicate.toml" <<'EOF'
[bridge]
api_token = "not-a-real-token"
bind_host = "0.0.0.0"
simulate = true
poll_seconds = 0
simulate = false
EOF
refuses "duplicate key" "$WORK/duplicate.toml"

cat > "$WORK/truncated.toml" <<'EOF'
[bridge]
api_token = "not-a-real-token
EOF
refuses "unterminated string" "$WORK/truncated.toml"

cat > "$WORK/good.toml" <<'EOF'
[bridge]
api_token = "not-a-real-token"
bind_host = "0.0.0.0"
bind_port = 8420
open_seconds = 12.0
close_seconds = 11.0
close_grace_seconds = 5.0
poll_seconds = 0
simulate = false

[meross]
host = "192.0.2.1"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
channel = 0
EOF
accepts "a real-shaped config" "$WORK/good.toml"

# The keys config.py actually reads. The template wrote travel_seconds for
# a while, which nothing has ever looked at, so a fresh install silently
# took the defaults instead of the figure written in front of it.
for key in open_seconds close_seconds; do
    if grep -q "^${key} = " "$HERE/elevate-to-system.sh"; then
        echo "ok  : fresh-install template sets $key"
    else
        echo "FAIL: fresh-install template is missing $key"
        fails=$((fails + 1))
    fi
done

if grep -q "^travel_seconds = " "$HERE/elevate-to-system.sh"; then
    echo "FAIL: template still writes travel_seconds, which config.py ignores"
    fails=$((fails + 1))
else
    echo "ok  : template no longer writes the ignored travel_seconds"
fi

echo
if [ "$fails" -eq 0 ]; then
    echo "all good"
else
    echo "$fails failure(s)"
    exit 1
fi
