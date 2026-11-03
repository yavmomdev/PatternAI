"""Configuration: screen regions (as fractions of the game area), blur and model settings."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"

# All regions are [x0, y0, x1, y1] as FRACTIONS of the captured game area (the Roblox
# client area, without the window title bar). Defaults were measured on a 1920x1080
# maximized window. If your layout differs, run `python -m cardmatcher calibrate`.
DEFAULT = {
    "window_title": "Roblox",      # window to capture; falls back to the primary monitor
    "monitor": 1,                  # mss monitor index used as fallback
    "regions": {
        "card": [0.1547, 0.2030, 0.4078, 0.8566],
        "options": [
            [0.4604, 0.4414, 0.6724, 0.5495],
            [0.6792, 0.4414, 0.8911, 0.5495],
            [0.4604, 0.5626, 0.6724, 0.6707],
            [0.6792, 0.5626, 0.8911, 0.6707],
        ],
    },
    "card_inset": 0.012,           # trim the orange card border (fraction of width/height)
    "ref_size": [120, 160],        # cards are compared at this size (w, h)
    "blur_sigmas": [0.045, 0.06, 0.08],  # game blur ~0.06 of card width; 3 values cover mismatch
    "sharp_threshold": 150.0,      # Laplacian variance above this = card is revealed (not blurred)
    "ocr": {"min_match": 78},
    "poll_seconds": 0.12,
    "change_threshold": 3.0,
    "paths": {
        "references": "data/references",
        "index": "data/index_px",
    },
}


def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def load(path=None):
    cfg = copy.deepcopy(DEFAULT)
    p = Path(path) if path else CONFIG_PATH
    if p.exists():
        _merge(cfg, json.loads(p.read_text(encoding="utf-8")))
    return cfg


def save(cfg, path=None):
    p = Path(path) if path else CONFIG_PATH
    p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def resolve(cfg, key):
    """Absolute path for an entry of cfg['paths']."""
    return ROOT / cfg["paths"][key]
