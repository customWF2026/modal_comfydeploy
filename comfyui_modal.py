"""
ComfyUI on Modal.com — serves the web UI via a Modal tunnel and persists models
+ generated outputs to Modal Volumes (so they can be synced locally).

IMPORTANT: do NOT rename this file to `modal.py`. Python would import this file
instead of the installed `modal` package (`import modal` would resolve to itself).

Run it:
    ./deploy.sh                          # reads tokens from config.toml, deploys
    # or manually:
    modal serve comfyui_modal.py         # dev: live URL, auto-reloads, Ctrl-C to stop
    modal deploy comfyui_modal.py        # persistent deployment with a stable URL

Sync generations to ./generations locally:
    ./sync.sh                            # or: python sync.py --watch
"""
import subprocess
import threading
import time
from pathlib import Path

import modal

# ---------------------------------------------------------------------------
# Container image
# ---------------------------------------------------------------------------
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "wget", "libgl1", "libglib2.0-0")  # deps for image ops
    # fastapi[standard] is REQUIRED by @modal.web_server.
    .pip_install("fastapi[standard]==0.115.4")
    .pip_install("comfy-cli==1.10.3")
    # `--version latest` installs the latest stable ComfyUI release.
    .run_commands(
        "comfy --skip-prompt install --fast-deps --nvidia --version latest"
    )
    # SageAttention = faster attention with no model-weight quantization and no
    # LoRA. Triton ships with the torch wheel; sageattention's kernels JIT at
    # runtime on the GPU (no nvcc / build needed here). Enabled via the
    # --use-sage-attention launch flag below.
    .pip_install("sageattention==1.0.6")
    # --- Optional: pre-bake custom nodes / models into the image ---
    # .run_commands("comfy node install comfyui-manager")
)

app = modal.App("comfyui-deployment", image=image)

# ---------------------------------------------------------------------------
# Persistent volumes
#
# These are mounted at FRESH, EMPTY paths (/data/...). Mounting onto the
# populated ComfyUI dirs (models/, user/) fails with
# "cannot mount volume on non-empty path" — so we point ComfyUI at /data
# instead, via CLI flags below.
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
    # H100: HBM3 ~3.35 TB/s + FP8 cores -> ~2x A100 for this fp16 video gen, and
    # better $/video despite the higher hourly rate.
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
        f"--extra-model-paths-config {extra_paths} "
        "--use-sage-attention",
        shell=True,
    )
