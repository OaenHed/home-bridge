"""Prove the Pi actually rebooted and the bridge came back by itself.

The naive version of this - "did the SSH port stop answering?" - reports
success on any two-second network blip, which is exactly what happened on
the first attempt. Wifi hiccups and the Pi's own network restarting during
an apt upgrade both look identical to a reboot from the outside.

So this does not watch the port at all. It records the kernel's boot
timestamp first, and only declares victory when that timestamp CHANGES.
A blip cannot fake that.

    python tools/watch-reboot.py [--minutes 20]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time

HOST = "pi@192.168.1.126"
KEY = "~/.ssh/bridge_ed25519"


def ssh(command: str, timeout: int = 10) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            ["ssh", "-i", KEY, "-o", "BatchMode=yes",
             "-o", f"ConnectTimeout={timeout}", HOST, command],
            capture_output=True, text=True, timeout=timeout + 5,
        )
        return result.returncode == 0, result.stdout.strip()
    except Exception:
        return False, ""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=float, default=20.0)
    args = parser.parse_args()

    ok, before = ssh("uptime -s")
    if not ok:
        print("cannot reach the Pi right now - is it already rebooting?")
        before = ""
    print(f"boot timestamp before : {before or '(unknown)'}")
    print("waiting for that to CHANGE - a dropped connection alone proves nothing\n")

    deadline = time.time() + args.minutes * 60
    reported_down = False

    while time.time() < deadline:
        ok, now = ssh("uptime -s", timeout=5)

        if not ok:
            if not reported_down:
                print(f"[{time.strftime('%H:%M:%S')}] unreachable (could be a blip, could be the reboot)")
                reported_down = True
            time.sleep(5)
            continue

        if before and now == before:
            if reported_down:
                print(f"[{time.strftime('%H:%M:%S')}] back, but boot time unchanged -> that was a blip, still waiting")
                reported_down = False
            time.sleep(5)
            continue

        print(f"[{time.strftime('%H:%M:%S')}] REBOOT CONFIRMED - boot time moved to {now}")
        break
    else:
        print("\ntimed out - no reboot observed. Boot persistence remains UNPROVEN.")
        return 2

    # The real question: did the daemon start with nobody logged in?
    print("\nchecking the bridge came back on its own...")
    for attempt in range(40):
        ok, state = ssh("systemctl is-active garagebridge", timeout=8)
        if ok and state == "active":
            _, health = ssh("curl -s --max-time 5 localhost:8420/api/health")
            _, who = ssh("systemctl show garagebridge -p User --value")
            _, users = ssh("who | wc -l")
            print(f"  daemon       : {state}")
            print(f"  running as   : {who}")
            print(f"  health       : {health}")
            print(f"  logged-in users at the time: {users}")
            print("\nBOOT PERSISTENCE PROVEN." if users == "0"
                  else "\nBOOT PERSISTENCE PROVEN (note: a session is open, but a system daemon does not depend on one).")
            return 0
        time.sleep(5)

    print("  daemon did NOT come back - boot persistence FAILED")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
