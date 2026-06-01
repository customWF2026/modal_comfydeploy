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
