"""
Download the Wan 2.2 14B I2V (fp16) model set into the `comfyui-models` Modal
Volume, so the ComfyUI deployment can use them.

Run:
    modal run download_models.py
"""
import shutil
from pathlib import Path

import modal

app = modal.App("comfyui-model-downloader")

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("huggingface_hub[hf_transfer]==0.26.2")
    .env({"HF_HUB_ENABLE_HF_TRANSFER": "1"})
)

model_volume = modal.Volume.from_name("comfyui-models", create_if_missing=True)

REPO = "Comfy-Org/Wan_2.2_ComfyUI_Repackaged"

# (remote path within the repo, local ComfyUI subfolder)
FILES = [
    ("split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp16.safetensors", "diffusion_models"),
    ("split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp16.safetensors", "diffusion_models"),
    ("split_files/text_encoders/umt5_xxl_fp16.safetensors", "text_encoders"),
    ("split_files/vae/wan_2.1_vae.safetensors", "vae"),
    ("split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", "loras"),
    ("split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", "loras"),
]

MODELS_DIR = Path("/data/models")


@app.function(
    image=image,
    volumes={str(MODELS_DIR): model_volume},
    timeout=3600,
    cpu=8.0,
    memory=32768,
)
def download():
    from huggingface_hub import hf_hub_download

    staging = MODELS_DIR / "_dl"  # same filesystem as the volume -> move is a rename
    staging.mkdir(parents=True, exist_ok=True)

    for remote, sub in FILES:
        fname = remote.split("/")[-1]
        dst_dir = MODELS_DIR / sub
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / fname
        if dst.exists():
            print(f"[skip] already present: {sub}/{fname}")
            continue
        print(f"[get ] {remote}")
        local = hf_hub_download(repo_id=REPO, filename=remote, local_dir=str(staging))
        shutil.move(local, dst)
        print(f"[ok  ] -> {sub}/{fname}  ({dst.stat().st_size / 1e9:.1f} GB)")
        model_volume.commit()

    shutil.rmtree(staging, ignore_errors=True)
    model_volume.commit()

    print("\n=== models now in volume ===")
    for sub in ("diffusion_models", "text_encoders", "vae", "loras"):
        d = MODELS_DIR / sub
        if d.exists():
            for f in sorted(d.iterdir()):
                print(f"  {sub}/{f.name}  ({f.stat().st_size / 1e9:.1f} GB)")


@app.local_entrypoint()
def main():
    download.remote()
