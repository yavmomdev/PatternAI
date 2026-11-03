"""Match a blurred card crop against reference cards (CLIP embeddings + colour layout)."""
import re
from pathlib import Path

import cv2
import numpy as np
import open_clip
import torch
from PIL import Image
from rapidfuzz import fuzz, process

LIB = Path(__file__).resolve().parent.parent / "library"
CACHE = Path(__file__).resolve().parent.parent / ".cache"

# Layout of the game UI as fractions of the window (measured on a 1920x1080 capture).
CARD_BOX = (297 / 1920, 231 / 1080, 783 / 1920, 879 / 1080)
OPTION_BOXES = [
    (884 / 1920, 468 / 1080, 1290 / 1920, 573 / 1080),
    (1304 / 1920, 468 / 1080, 1710 / 1920, 573 / 1080),
    (884 / 1920, 588 / 1080, 1290 / 1920, 693 / 1080),
    (1304 / 1920, 588 / 1080, 1710 / 1920, 693 / 1080),
]
BLUR_SIGMAS = (12, 20, 30)  # reference blurs tried; the game's exact blur is unknown


def crop(img, box):
    h, w = img.shape[:2]
    x0, y0, x1, y1 = box
    return img[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]


def clean(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def layout(img):
    """Tiny colour thumbnail of a (blurred) image, normalised; robust to blur."""
    t = cv2.resize(img, (6, 8), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
    t -= t.mean()
    return t / (np.linalg.norm(t) + 1e-6)


class Matcher:
    def __init__(self, model="ViT-B-32", pretrained="laion2b_s34b_b79k"):
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        self.model, _, self.pre = open_clip.create_model_and_transforms(model, pretrained=pretrained, device=self.dev)
        self.model.eval()
        self.files = sorted(p for p in LIB.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})
        self.names = [p.name.split("__")[0] for p in self.files]
        self.keys = [clean(n) for n in self.names]
        CACHE.mkdir(exist_ok=True)
        self.index = {}

    @torch.no_grad()
    def embed(self, rgb_imgs):
        x = torch.stack([self.pre(Image.fromarray(i)) for i in rgb_imgs]).to(self.dev)
        e = self.model.encode_image(x)
        return torch.nn.functional.normalize(e, dim=-1).cpu().numpy()

    def refs_for(self, name):
        """Blurred embeddings + layouts for every library image whose name matches `name`."""
        idxs = [i for i, k in enumerate(self.keys) if k == clean(name)]
        if not idxs:
            best = process.extractOne(clean(name), self.keys, scorer=fuzz.ratio)
            idxs = [i for i, k in enumerate(self.keys) if best and k == best[0]]
        out = []
        for i in idxs:
            if i not in self.index:
                img = np.array(Image.open(self.files[i]).convert("RGB").resize((320, 440)))
                blurs = [cv2.GaussianBlur(img, (0, 0), s * 320 / 486) for s in BLUR_SIGMAS]
                self.index[i] = (self.embed(blurs), [layout(b) for b in blurs])
            out.append(self.index[i])
        return out

    def score(self, card_rgb, option_names):
        card = cv2.resize(card_rgb, (320, 440))
        ce = self.embed([card])[0]
        cl = layout(card)
        scores = []
        for n in option_names:
            refs = self.refs_for(n)
            s = max((float((E @ ce).max()) + 0.5 * max(float(l @ cl) for l in L) for E, L in refs), default=-9)
            scores.append(s)
        s = np.array(scores)
        p = np.exp((s - s.max()) * 10)
        return list(zip(option_names, s.tolist(), (p / p.sum()).tolist()))

    def known(self, name):
        best = process.extractOne(clean(name), self.keys, scorer=fuzz.ratio)
        return bool(best and best[1] >= 75)
