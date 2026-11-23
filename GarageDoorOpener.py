"""Visual Studio entry point - press F5 to run the bridge locally.

The real code lives in bridge/garagebridge. This exists so the scaffolded
VS Python project has something useful as its startup file.
"""

import sys
from pathlib import Path

BRIDGE = Path(__file__).resolve().parent / "bridge"
sys.path.insert(0, str(BRIDGE))

from garagebridge.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or ["run", "--config", str(BRIDGE / "config.toml")]))
