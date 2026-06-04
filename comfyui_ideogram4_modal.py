"""
ComfyUI on Modal.com, wired for the **Ideogram 4.0** text-to-image workflow
(`reference/image_ideogram4_t2iapi.json`). Serves the web UI via a Modal tunnel
and reads/writes the same persistent Volumes as the Wan deploy.

IMPORTANT: do NOT rename this file to `modal.py` — Python would import this file
instead of the installed `modal` package.

Run it:
    # 1. one-time: pull the Ideogram 4 weights into the volume
    .venv/bin/modal run download_ideogram4.py
    # 2. point deploy.py at this script, then deploy
    #    (set  script = "comfyui_ideogram4_modal.py"  in config.toml [app]),
    #    or run directly:
    .venv/bin/modal serve comfyui_ideogram4_modal.py     # dev: live URL, Ctrl-C to stop
    .venv/bin/modal deploy comfyui_ideogram4_modal.py    # persistent URL

Then open the URL, drag in reference/image_ideogram4_t2iapi.json, and Queue.
"""
import subprocess
import threading
import time
from pathlib import Path

import modal

# ---------------------------------------------------------------------------
# Container image
#
# Ideogram 4.0 has day-0 support in ComfyUI >= 0.24.0, so we install the latest
# stable release. ComfyUI-Manager is baked in so the utility nodes used by the
# reference workflow (Resolution Selector, Math Expression, JSON Extract, etc.)
# can be installed from the UI via "Install Missing Custom Nodes" if they are
# not already part of core.
# ---------------------------------------------------------------------------
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "wget", "libgl1", "libglib2.0-0")  # deps for image ops
    # fastapi[standard] is REQUIRED by @modal.web_server.
    .pip_install("fastapi[standard]==0.115.4")
    .pip_install("comfy-cli==1.10.3")
    # `--version latest` installs the latest stable ComfyUI release (>= 0.24.0
    # gives native Ideogram 4 nodes: CLIPLoader type=ideogram4, Ideogram4
    # Scheduler, DualModelGuider, EmptyFlux2LatentImage, TextGenerate, ...).
    # `--cuda-version 13.0` pins the PyTorch cu130 wheels (CUDA 13, now the
    # PyTorch default). The wheel bundles the CUDA 13 runtime, so no system
    # CUDA toolkit / -devel base image is needed (we don't compile any kernels).
    # Modal's H100 driver (>= R580) supports CUDA 13.
    .run_commands(
        "comfy --skip-prompt install --fast-deps --nvidia "
        "--cuda-version 13.0 --version latest"
    )
    # ComfyUI-Manager: lets the reference workflow's utility nodes be installed
    # on demand from the web UI.
    .run_commands("comfy node install comfyui-manager")
)

app = modal.App("comfyui-ideogram4", image=image)

# ---------------------------------------------------------------------------
# Persistent volumes — shared with the Wan deploy so models downloaded by
# download_ideogram4.py are picked up here.
# ---------------------------------------------------------------------------
model_volume = modal.Volume.from_name("comfyui-models", create_if_missing=True)
output_volume = modal.Volume.from_name("comfyui-output", create_if_missing=True)

MODELS_DIR = "/data/models"
OUTPUT_DIR = "/data/output"

# Tells ComfyUI to also search /data/models for every model type, so anything
# placed in the comfyui-models volume is picked up.
EXTRA_MODEL_PATHS_YAML = f"""\
comfyui_modal:
  base_path: {MODELS_DIR}/
  is_default: true
  checkpoints: checkpoints/
  clip: clip/
  clip_vision: clip_vision/
  configs: configs/
  controlnet: controlnet/
  diffusion_models: diffusion_models/
  embeddings: embeddings/
  loras: loras/
  text_encoders: text_encoders/
  unet: unet/
  upscale_models: upscale_models/
  vae: vae/
"""


@app.function(
    gpu="H100",  # "T4" | "L4" | "A10G" | "L40S" | "A100-80GB" | "H100" | "B200"
    # Ideogram 4 fp8 loads two ~9.3 GB diffusion models (cond + uncond) plus a
    # 10.6 GB qwen3vl text encoder and the 9 GB gemma4 text-gen model; H100 80GB
    # comfortably holds the working set with ComfyUI's load/unload management.
    scaledown_window=300,
    timeout=3600,
    max_containers=1,
    volumes={
        MODELS_DIR: model_volume,
        OUTPUT_DIR: output_volume,
    },
)
@modal.concurrent(max_inputs=10)
@modal.web_server(8188, startup_timeout=120)
def ui():
    """Launch ComfyUI bound to 0.0.0.0 so Modal's tunnel can reach it."""
    # Make sure the model subdirs exist in the volume (first run is empty).
    for sub in ("checkpoints", "clip", "clip_vision", "configs", "controlnet",
                "diffusion_models", "embeddings", "loras", "text_encoders",
                "unet", "upscale_models", "vae"):
        Path(MODELS_DIR, sub).mkdir(parents=True, exist_ok=True)
    Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)

    extra_paths = Path("/root/extra_model_paths.yaml")
    extra_paths.write_text(EXTRA_MODEL_PATHS_YAML)

    # Periodically commit the output volume so generations become visible to
    # `modal volume get` (and therefore to sync.py) WITHOUT waiting for the
    # container to scale down.
    def _periodic_commit():
        while True:
            time.sleep(30)
            try:
                output_volume.commit()
            except Exception as exc:  # pragma: no cover - best-effort
                print(f"[commit] output volume commit failed: {exc}")

    threading.Thread(target=_periodic_commit, daemon=True).start()

    subprocess.Popen(
        "comfy launch -- "
        "--listen 0.0.0.0 --port 8188 "
        f"--output-directory {OUTPUT_DIR} "
        f"--extra-model-paths-config {extra_paths}",
        shell=True,
    )
