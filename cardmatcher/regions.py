"""Cropping helpers: fractional regions -> pixel crops."""
import cv2
import numpy as np


def crop(frame, region):
    h, w = frame.shape[:2]
    x0, y0, x1, y1 = region
    return frame[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]


def inset(img, frac):
    h, w = img.shape[:2]
    dx, dy = int(w * frac), int(h * frac)
    return img[dy:h - dy, dx:w - dx]


def get_card(frame, cfg):
    card = inset(crop(frame, cfg["regions"]["card"]), cfg["card_inset"])
    return cv2.resize(card, tuple(cfg["ref_size"]), interpolation=cv2.INTER_AREA)


def get_options(frame, cfg):
    return [crop(frame, r) for r in cfg["regions"]["options"]]


def fingerprint(img, size=(24, 32)):
    """Tiny grayscale thumbnail used to detect that something changed on screen."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    return cv2.resize(g, size, interpolation=cv2.INTER_AREA).astype(np.float32)


def changed(a, b, threshold):
    return a is None or b is None or float(np.abs(a - b).mean()) > threshold


def text_mask(img, size=(40, 10)):
    """Downsampled mask of the bright (white) text pixels of a button."""
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    m = (g >= 235).astype(np.float32)
    return cv2.resize(m, size, interpolation=cv2.INTER_AREA)


def text_changed(a, b, threshold=0.02):
    return a is None or b is None or float(np.abs(a - b).mean()) > threshold


def union_box(cfg, pad=0.01):
    """Smallest fractional box that contains the card and all four buttons."""
    boxes = [cfg["regions"]["card"]] + cfg["regions"]["options"]
    x0 = max(0.0, min(b[0] for b in boxes) - pad)
    y0 = max(0.0, min(b[1] for b in boxes) - pad)
    x1 = min(1.0, max(b[2] for b in boxes) + pad)
    y1 = min(1.0, max(b[3] for b in boxes) + pad)
    return [x0, y0, x1, y1]


def localize(cfg, box):
    """Copy of cfg whose regions are expressed relative to `box` (for a partial screen grab)."""
    import copy

    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    conv = lambda r: [(r[0] - x0) / w, (r[1] - y0) / h, (r[2] - x0) / w, (r[3] - y0) / h]  # noqa: E731
    out = copy.deepcopy(cfg)
    out["regions"]["card"] = conv(cfg["regions"]["card"])
    out["regions"]["options"] = [conv(r) for r in cfg["regions"]["options"]]
    return out
