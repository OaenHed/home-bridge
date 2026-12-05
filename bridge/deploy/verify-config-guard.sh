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

# The same command elevate-to-system.sh uses, read out of it. Kept
# identical on purpose: if that changes and this does not, this test stops
# testing anything.
CONFIG_CHECK="$(grep -oP '(?<=^CONFIG_CHECK=").*(?="$)' "$HERE/elevate-to-system.sh")"
if [ -z "$CONFIG_CHECK" ]; then
    echo "FAIL: could not find CONFIG_CHECK in elevate-to-system.sh" >&2
    exit 1
fi

# Run from the package root so `garagebridge` imports, and with plain
# python3 rather than the venv - check-config deliberately needs nothing
# but the standard library, so this works on a machine where the venv is
# half-built, which is exactly when a config gets checked by hand.
cd "$HERE/.."

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

fails=0

refuses() {
    label="$1"
    file="$2"
    if error="$(python3 $CONFIG_CHECK "$file" 2>&1)"; then
        echo "FAIL: $label was accepted"
        fails=$((fails + 1))
    else
        echo "ok  : $label refused"
    fi
}

accepts() {
    label="$1"
    file="$2"
    if error="$(python3 $CONFIG_CHECK "$file" 2>&1)"; then
        echo "ok  : $label accepted"
    else
        echo "FAIL: $label was refused - $error"
        fails=$((fails + 1))
    fi
}

# The message is the point of refusing: somebody reading it has to know
# what to write instead. A refusal that does not say is a crash with
# better manners.
says() {
    label="$1"
    file="$2"
    wanted="$3"
    error="$(python3 $CONFIG_CHECK "$file" 2>&1 || true)"
    if printf '%s' "$error" | grep -qF "$wanted"; then
        echo "ok  : $label names '$wanted'"
    else
        echo "FAIL: $label never mentions '$wanted'"
        fails=$((fails + 1))
    fi
}

# The shape that took the bridge down, in its current spelling. It was a
# repeated "simulate" line at the time; that setting no longer exists, but
# a repeated anything is still a hard TOML error and still comes out as a
# service that will not start.
cat > "$WORK/duplicate.toml" <<'EOF'
[bridge]
api_token = "a-token-long-enough-to-be-real"
bind_host = "0.0.0.0"
poll_seconds = 0
poll_seconds = 2
EOF
refuses "duplicate key" "$WORK/duplicate.toml"

cat > "$WORK/truncated.toml" <<'EOF'
[bridge]
api_token = "a-token-long-enough-to-be-real
EOF
refuses "unterminated string" "$WORK/truncated.toml"

# Everything below parses as TOML and would have sailed through the old
# gate, which only called tomllib. Each one is a service that comes up
# and then cannot work the garage, so each one is now refused here.

cat > "$WORK/no-opener.toml" <<'EOF'
[bridge]
api_token = "a-token-long-enough-to-be-real"

[[door]]
id = "garage"
name = "Garage"
EOF
refuses "a door with no opener section" "$WORK/no-opener.toml"
says "a door with no opener" "$WORK/no-opener.toml" "[door.meross]"

cat > "$WORK/retired.toml" <<'EOF'
[bridge]
api_token = "a-token-long-enough-to-be-real"

[[door]]
id = "garage"
simulate = true
EOF
refuses "the retired simulate flag" "$WORK/retired.toml"
says "the retired simulate flag" "$WORK/retired.toml" "[door.simulated]"

cat > "$WORK/short-token.toml" <<'EOF'
[bridge]
api_token = "too-short"

[[door]]
id = "test"
[door.simulated]
EOF
refuses "a token too short to be one" "$WORK/short-token.toml"

cat > "$WORK/good.toml" <<'EOF'
[bridge]
api_token = "a-token-long-enough-to-be-real"
bind_host = "0.0.0.0"
bind_port = 8420
poll_seconds = 0

[[door]]
id = "garage"
name = "Garage"
open_seconds = 12.0
close_seconds = 11.0
close_grace_seconds = 5.0

[door.meross]
host = "192.0.2.1"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
channel = 0

[[door]]
id = "test"
name = "Test door"

[door.simulated]
EOF
accepts "a real door with a simulated one beside it" "$WORK/good.toml"

# The legacy whole-file shape, which is still every config written before
# doors could be plural. It must keep working - refusing it would take a
# live garage down to gain nothing.
cat > "$WORK/legacy.toml" <<'EOF'
[bridge]
api_token = "a-token-long-enough-to-be-real"
bind_host = "0.0.0.0"
open_seconds = 12.0
close_seconds = 11.0
poll_seconds = 0

[meross]
host = "192.0.2.1"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
channel = 0
EOF
accepts "a pre-plural config naming one real door" "$WORK/legacy.toml"

# The shape a LIVE config is most likely to be carrying: a real door that
# was wired up years after the template wrote a simulate line, and the
# deploy has preserved it ever since. It must deploy in one go - refusing
# would take a working garage off the air over a line that already agreed
# with reality - while still saying the line is dead.
cat > "$WORK/leftover.toml" <<'EOF'
[bridge]
api_token = "a-token-long-enough-to-be-real"
bind_host = "0.0.0.0"
open_seconds = 12.5
close_seconds = 11.0
poll_seconds = 0
simulate = false

[meross]
host = "192.0.2.1"
device_key = "not-a-real-key"
device_uuid = "not-a-real-uuid"
channel = 0
EOF
accepts "a real door with a leftover simulate = false" "$WORK/leftover.toml"
says "the leftover simulate = false" "$WORK/leftover.toml" "delete the line"

# The fresh-install template must not write devices at all any more.
# Anything it declared would be dead text: the service builds its
# catalogue from the state directory, and a [[door]] in config.toml is
# only ever importable. Writing one would hand every new install a door
# that does nothing and a check that calls it unused.
for dead in "^\[\[door\]\]" "^\[door.simulated\]" "^\[door.meross\]" \
            "^simulate = " "^travel_seconds = "; do
    if grep -q "$dead" "$HERE/elevate-to-system.sh"; then
        echo "FAIL: template still writes '$dead', which nothing reads"
        fails=$((fails + 1))
    else
        echo "ok  : template does not write '$dead'"
    fi
done

echo
if [ "$fails" -eq 0 ]; then
    echo "all good"
else
    echo "$fails failure(s)"
    exit 1
fi
