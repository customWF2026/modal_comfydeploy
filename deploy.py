#!/usr/bin/env python
"""
Deploy the ComfyUI app to Modal, using credentials from config.toml.

    python deploy.py            # modal deploy (persistent URL)
    python deploy.py --serve    # modal serve (dev, live-reload, Ctrl-C to stop)
"""
import argparse
import subprocess
import sys
from pathlib import Path

import appconfig

ROOT = Path(__file__).resolve().parent


def modal_bin() -> str:
    return str(Path(sys.executable).parent / "modal")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--serve", action="store_true",
                    help="use `modal serve` (dev) instead of `modal deploy`")
    args = ap.parse_args()

    cfg = appconfig.apply_env()
    script = cfg.get("app", {}).get("script", "comfyui_modal.py")
    verb = "serve" if args.serve else "deploy"

    cmd = [modal_bin(), verb, str(ROOT / script)]
    print("→", " ".join(cmd))
    sys.exit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
