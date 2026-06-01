#!/usr/bin/env python
"""
Download generated outputs from the Modal output Volume to a local folder.

    python sync.py                 # one-shot pull into ./generations
    python sync.py --watch         # keep pulling every N seconds
    python sync.py --watch -n 15   # custom interval
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

import appconfig

ROOT = Path(__file__).resolve().parent


def modal_bin() -> str:
    return str(Path(sys.executable).parent / "modal")


def sync_once(volume: str, dest: Path) -> int:
    dest.mkdir(parents=True, exist_ok=True)
    cmd = [modal_bin(), "volume", "get", "--force", volume, "/", str(dest)]
    return subprocess.call(cmd)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--watch", action="store_true", help="poll continuously")
    ap.add_argument("-n", "--interval", type=int, default=30,
                    help="seconds between polls in --watch mode (default 30)")
    args = ap.parse_args()

    cfg = appconfig.apply_env()
    volume = cfg.get("volumes", {}).get("output", "comfyui-output")
    dest = ROOT / cfg.get("sync", {}).get("dest", "generations")

    if not args.watch:
        sys.exit(sync_once(volume, dest))

    print(f"Watching {volume} → {dest} every {args.interval}s. Ctrl-C to stop.")
    try:
        while True:
            sync_once(volume, dest)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nstopped.")


if __name__ == "__main__":
    main()
