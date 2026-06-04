# modal_comfydeploy

Deploy [ComfyUI](https://github.com/comfyanonymous/ComfyUI) on [Modal](https://modal.com)
with a web UI on a GPU, persistent model + output volumes, and simple
config-driven deploy/sync scripts.

Pre-wired for the **Wan 2.2 14B image-to-video** workflow (fp16, full quality),
with [SageAttention](https://github.com/thu-ml/SageAttention) enabled.

## Layout

| File | Purpose |
|------|---------|
| `comfyui_modal.py` | The Modal app — builds the image, mounts volumes, serves the ComfyUI web UI |
| `download_models.py`| Downloads the Wan 2.2 14B fp16 model set into the `comfyui-models` volume |
| `comfyui_ideogram4_modal.py` | Modal app variant wired for the Ideogram 4.0 text-to-image workflow (ComfyUI + ComfyUI-Manager) |
| `download_ideogram4.py` | Downloads the Ideogram 4.0 model set into the `comfyui-models` volume |
| `reference/image_ideogram4_t2iapi.json` | The Ideogram 4.0 text-to-image workflow |
| `deploy.py` | `modal deploy` (or `--serve`) using keys from `config.toml` |
| `sync.py` | Pulls generated outputs from the Modal volume to `./generations` |
| `appconfig.py` | Loads `config.toml` and exports credentials |
| `config.example.toml` | Template — copy to `config.toml` and fill in |
| `wan22_i2v_14B_fp16.json` | The Wan 2.2 I2V workflow, pointed at the fp16 models |

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install modal

cp config.example.toml config.toml   # then edit config.toml with your keys
```

Get a Modal token at <https://modal.com/settings/tokens>, or leave `[modal]`
blank in `config.toml` and run `.venv/bin/modal setup` to use global auth.

> ⚠️ **`config.toml` holds secrets and is gitignored. Never commit it.**

## Usage

```bash
# 1. Download the models into the persistent volume (one-time, ~71 GB)
.venv/bin/python -m modal run download_models.py    # or: .venv/bin/modal run download_models.py

# 2. Deploy the web UI
.venv/bin/python deploy.py            # persistent URL
.venv/bin/python deploy.py --serve    # dev mode, live-reload

# 3. Open the printed URL, drag in wan22_i2v_14B_fp16.json, load an image, Queue.

# 4. Pull your generated videos locally
.venv/bin/python sync.py              # one-shot
.venv/bin/python sync.py --watch      # keep syncing
```

## Ideogram 4.0 (text-to-image)

An alternative workflow using [Ideogram 4.0](https://huggingface.co/Comfy-Org/Ideogram-4)
(open-weight, fp8) for high-quality text-to-image with structured/JSON control.

```bash
# 1. Download the Ideogram 4 model set into the volume (one-time, ~48 GB):
#    ideogram4_fp8_scaled + ideogram4_unconditional_fp8_scaled (diffusion),
#    qwen3vl_8b_fp8_scaled + gemma4_e4b_it_fp8_scaled (text encoders),
#    flux2-vae (vae).
.venv/bin/modal run download_ideogram4.py

# 2. Deploy the Ideogram-4 web UI (ComfyUI >= 0.24.0 + ComfyUI-Manager):
.venv/bin/modal serve comfyui_ideogram4_modal.py    # dev, live-reload
.venv/bin/modal deploy comfyui_ideogram4_modal.py   # persistent URL
#    (or set  script = "comfyui_ideogram4_modal.py"  under [app] in config.toml
#     and use  python deploy.py  as usual)

# 3. Open the URL, drag in reference/image_ideogram4_t2iapi.json, Queue.
#    If ComfyUI flags missing nodes, use Manager → "Install Missing Custom
#    Nodes", then refresh. (Baked-in node installs don't survive a cold start;
#    re-run the install or bake them into the image for a persistent deploy.)
```

> The Ideogram 4 weights carry a **non-commercial** model license. Commercial use
> needs a separate license from Ideogram. If the HF repo is gated for your
> account, put a token under `[huggingface]` in `config.toml`.

## GPU / cost notes

- GPU is set in `comfyui_modal.py` (`gpu="H100"`). Options: `T4`, `L4`, `A10G`,
  `L40S`, `A100-80GB`, `H100`, `B200`. Changing it requires a redeploy.
- The container scales to zero after `scaledown_window` seconds of no requests,
  but **an open ComfyUI browser tab keeps it warm (and billing)**. Stop it
  explicitly when idle:
  ```bash
  .venv/bin/modal app stop comfyui-deployment
  ```
- Volumes (`comfyui-models`, `comfyui-output`) persist independently of the app.
