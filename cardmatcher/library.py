"""Reference library: one image per card/skin -> blurred like the game -> thumbnail vectors.

The index is incremental: new images (e.g. cards learned while playing) are appended without rebuilding.
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from . import features

IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
FORMAT = "px2"


def squash(text):
    """Lower-case alphanumerics only: tolerant to OCR spacing ('Lordof Wisdom')."""
    return re.sub(r"[^a-z0-9]", "", text.lower())


def name_from_file(path):
    stem = Path(path).stem.split("__")[0]   # 'Name__Theme' -> 'Name' (skins share the card's name)
    return stem.replace("_", " ").strip()


def imread(path):
    data = np.fromfile(str(path), dtype=np.uint8)  # works with non-ASCII paths on Windows
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def list_files(references_dir):
    return {e.name: e.stat().st_size for e in os.scandir(references_dir)
            if Path(e.name).suffix.lower() in IMG_EXT}


class Library:
    def __init__(self, names, feats, files=None, sizes=None):
        self.names = names                                  # one entry per image (repeats for skins)
        self.feats = feats                                  # (N, S, D)
        self.files = files or [""] * len(names)
        self.sizes = sizes or [0] * len(names)
        n, s, d = feats.shape
        self.flat = feats.reshape(n * s, d).astype(np.float32)
        self.unique = sorted(set(names))
        pos = {u: i for i, u in enumerate(self.unique)}
        self.owner = np.repeat([pos[x] for x in names], s)
        self.by_squash = {squash(u): i for i, u in enumerate(self.unique)}

    def extended(self, names, feats, files, sizes):
        """New library with extra images appended (the old one stays valid for readers)."""
        return Library(self.names + names, np.concatenate([self.feats, feats.astype(self.feats.dtype)]),
                       self.files + files, self.sizes + sizes)

    def scores(self, q):
        """Best similarity per unique card name (max over its images and blur strengths)."""
        sims = self.flat @ q
        best = np.full(len(self.unique), -1.0, dtype=np.float32)
        np.maximum.at(best, self.owner, sims)
        return best

    def top(self, q, k=3, scores=None):
        sc = self.scores(q) if scores is None else scores
        order = np.argsort(-sc)[:k]
        return [(self.unique[i], float(sc[i])) for i in order]

    def index_of(self, name):
        return self.by_squash.get(squash(name))

    def save(self, folder, sigmas):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        np.save(folder / "features.npy", self.feats.astype(np.float16))
        (folder / "meta.json").write_text(json.dumps(
            {"fmt": FORMAT, "sigmas": sigmas, "names": self.names, "files": self.files, "sizes": self.sizes},
            ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, folder, sigmas):
        folder = Path(folder)
        try:
            meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
            if meta.get("fmt") != FORMAT or meta.get("sigmas") != sigmas:
                return None
            return cls(meta["names"], np.load(folder / "features.npy").astype(np.float32),
                       meta["files"], meta["sizes"])
        except Exception:
            return None


def _compute(references_dir, filenames, sigmas, progress=None):
    done = [0]

    def one(fn):
        img = imread(Path(references_dir) / fn)
        if img is None:
            return None
        ref = features.prepare_reference(img)
        done[0] += 1
        if progress and done[0] % 100 == 0:
            progress(done[0], len(filenames))
        return name_from_file(fn), np.stack(features.ref_vectors(ref, sigmas)), fn

    with ThreadPoolExecutor(max_workers=max(2, os.cpu_count() or 2)) as ex:
        return [r for r in ex.map(one, filenames) if r]


def build(references_dir, cfg, progress=None):
    cur = list_files(references_dir)
    if not cur:
        raise SystemExit(f"No reference images in {references_dir}. Run the installer / `scrape --index` first.")
    rows = _compute(references_dir, sorted(cur), cfg["blur_sigmas"], progress)
    return Library([r[0] for r in rows], np.stack([r[1] for r in rows]).astype(np.float32),
                   [r[2] for r in rows], [cur[r[2]] for r in rows])


def add_image(lib, references_dir, filename, cfg):
    """Library with one more image (already saved in references_dir) appended."""
    rows = _compute(references_dir, [filename], cfg["blur_sigmas"])
    if not rows:
        return lib
    size = list_files(references_dir).get(filename, 0)
    return lib.extended([rows[0][0]], rows[0][1][None], [filename], [size])


def ensure(cfg, index_dir, references_dir, progress=None):
    """Load the saved index; append new images; rebuild only if images were removed/changed."""
    sigmas = cfg["blur_sigmas"]
    cur = list_files(references_dir)
    lib = Library.load(index_dir, sigmas)
    if lib is not None:
        have = dict(zip(lib.files, lib.sizes))
        if all(cur.get(f) == s for f, s in have.items()):
            new = sorted(f for f in cur if f not in have)
            if not new:
                return lib
            rows = _compute(references_dir, new, sigmas, progress)
            if rows:
                lib = lib.extended([r[0] for r in rows], np.stack([r[1] for r in rows]),
                                   [r[2] for r in rows], [cur[r[2]] for r in rows])
            lib.save(index_dir, sigmas)
            return lib
    lib = build(references_dir, cfg, progress)
    lib.save(index_dir, sigmas)
    return lib
