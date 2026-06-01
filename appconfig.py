"""
Central config loader. Reads `config.toml` (gitignored, holds your API keys)
and exports the relevant values as environment variables for the Modal CLI and
the model downloaders.

If `[modal]` keys are left blank, the Modal CLI falls back to your global
`~/.modal.toml` (i.e. whatever `modal setup` configured) — so the framework
works either way.
"""
import os
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.toml"
EXAMPLE_PATH = ROOT / "config.example.toml"

_PLACEHOLDERS = ("", "ak-xxxx", "as-xxxx", "hf_xxxx", "changeme")


def _is_set(value: str) -> bool:
    v = (value or "").strip()
    return bool(v) and not any(v.startswith(p) for p in _PLACEHOLDERS if p)


def load() -> dict:
    if not CONFIG_PATH.exists():
        sys.exit(
            f"Missing {CONFIG_PATH.name}.\n"
            f"  cp {EXAMPLE_PATH.name} {CONFIG_PATH.name}\n"
            f"then fill in your keys (config.toml is gitignored)."
        )
    with CONFIG_PATH.open("rb") as f:
        return tomllib.load(f)


def apply_env(cfg: dict | None = None) -> dict:
    """Load config and push secrets into os.environ. Returns the parsed config."""
    cfg = cfg if cfg is not None else load()

    modal_cfg = cfg.get("modal", {})
    tid, tsec = modal_cfg.get("token_id", ""), modal_cfg.get("token_secret", "")
    if _is_set(tid) and _is_set(tsec):
        os.environ["MODAL_TOKEN_ID"] = tid.strip()
        os.environ["MODAL_TOKEN_SECRET"] = tsec.strip()

    hf = cfg.get("huggingface", {}).get("token", "")
    if _is_set(hf):
        os.environ["HF_TOKEN"] = hf.strip()
        os.environ["HUGGING_FACE_HUB_TOKEN"] = hf.strip()

    return cfg
