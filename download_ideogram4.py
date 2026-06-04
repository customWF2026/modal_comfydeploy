"""
Download the Ideogram 4.0 model set into the `comfyui-models` Modal Volume, so
the ComfyUI deployment can run the text-to-image workflow in
`reference/image_ideogram4_t2iapi.json`.

Ideogram 4.0 (open-weight, released 2026-06-03) is repackaged for ComfyUI by
Comfy-Org. The reference workflow loads:
  - ideogram4_fp8_scaled.safetensors              (diffusion model)
  - ideogram4_unconditional_fp8_scaled.safetensors(diffusion model, for the
                                                    DualModelGuider negative pass)
  - qwen3vl_8b_fp8_scaled.safetensors             (CLIP / text encoder, type=ideogram4)
  - gemma4_e4b_it_fp8_scaled.safetensors          (text-gen model for the
                                                    TextGenerate prompt->JSON node)
  - flux2-vae.safetensors                         (VAE — shared with Flux 2)

Run:
    .venv/bin/modal run download_ideogram4.py
    # or, to pick up an HF token from config.toml (only needed if the repos are
    # gated for you):
    .venv/bin/python -m modal run download_ideogram4.py
"""
import os
import shutil
from pathlib import Path

import modal

app = modal.App("comfyui-ideogram4-downloader")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("huggingface_hub[hf_transfer]==0.26.2")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)

model_volume = modal.Volume.from_name("comfyui-models", create_if_missing=True)

# (repo_id, remote path within the repo, local ComfyUI subfolder)
FILES = [
    ("Comfy-Org/Ideogram-4", "diffusion_models/ideogram4_fp8_scaled.safetensors", "diffusion_models"),
    ("Comfy-Org/Ideogram-4", "diffusion_models/ideogram4_unconditional_fp8_scaled.safetensors", "diffusion_models"),
    ("Comfy-Org/Ideogram-4", "text_encoders/qwen3vl_8b_fp8_scaled.safetensors", "text_encoders"),
    ("Comfy-Org/Ideogram-4", "vae/flux2-vae.safetensors", "vae"),
    ("Comfy-Org/gemma-4", "text_encoders/gemma4_e4b_it_fp8_scaled.safetensors", "text_encoders"),
]

MODELS_DIR = Path("/data/models")


@app.function(
    image=image,
    volumes={str(MODELS_DIR): model_volume},
    timeout=3600,
    cpu=8.0,
    memory=32768,
)
def download(token: str | None = None):
    from huggingface_hub import hf_hub_download

    staging = MODELS_DIR / "_dl"  # same filesystem as the volume -> move is a rename
    staging.mkdir(parents=True, exist_ok=True)

    for repo, remote, sub in FILES:
        fname = remote.split("/")[-1]
        dst_dir = MODELS_DIR / sub
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / fname
        if dst.exists():
            print(f"[skip] already present: {sub}/{fname}")
            continue
        print(f"[get ] {repo}  {remote}")
        local = hf_hub_download(
            repo_id=repo, filename=remote, local_dir=str(staging), token=token
        )
        shutil.move(local, dst)
        print(f"[ok  ] -> {sub}/{fname}  ({dst.stat().st_size / 1e9:.1f} GB)")
        model_volume.commit()

    shutil.rmtree(staging, ignore_errors=True)
    model_volume.commit()

    print("\n=== ideogram4 models now in volume ===")
    for sub in ("diffusion_models", "text_encoders", "vae"):
        d = MODELS_DIR / sub
        if d.exists():
            for f in sorted(d.iterdir()):
                print(f"  {sub}/{f.name}  ({f.stat().st_size / 1e9:.1f} GB)")


@app.local_entrypoint()
def main():
    # Pick up an optional HF token from config.toml (the repos are public today,
    # but Ideogram's weights carry a non-commercial license that may become
    # gated for your account). Falls back to no token if config/env is absent.
    token = os.environ.get("HF_TOKEN")
    if not token:
        try:
            import appconfig

            appconfig.apply_env()
            token = os.environ.get("HF_TOKEN")
        except SystemExit:
            pass  # no config.toml — proceed unauthenticated
    download.remote(token or None)
