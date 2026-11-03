"""Read the four option names (fixed regions) and snap them to known card names.

RapidOCR (ONNX) with one single-threaded engine per button, so the four buttons are read in parallel.
Results are cached on disk by the button's text pixels: a name that was read once is instant forever.
"""
import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from . import config as cfgmod
from . import regions
from .library import squash

CACHE_FILE = cfgmod.ROOT / "data" / "ocr_cache.json"


class OptionReader:
    def __init__(self, names, min_match=78):
        self.names = list(names)
        self.min_match = min_match
        self._squashed = [squash(n) for n in self.names]
        self._engines = None
        self._pool = None
        self.ready = threading.Event()
        self.error = None
        self._cache = self._load_cache()
        self._by_name = {}
        for k, (_, name) in self._cache.items():
            self._by_name.setdefault(squash(name), set()).add(k)

    # ---- engine loading (run load() in a background thread) ----
    def load(self):
        try:
            import onnxruntime as ort
            import rapidocr_onnxruntime.utils as u
            from rapidocr_onnxruntime import RapidOCR

            class _SO(ort.SessionOptions):          # 1 thread per engine: no CPU oversubscription
                def __init__(self):
                    super().__init__()
                    self.intra_op_num_threads = 1
                    self.inter_op_num_threads = 1

            u.SessionOptions = _SO
            self._pool = ThreadPoolExecutor(max_workers=4)
            # det_limit 'max' 480: the default ('min' 736) upscales a 108px-high button ~7x = ~20x slower
            self._engines = list(self._pool.map(
                lambda _: RapidOCR(det_model_path=None, det_limit_type="max", det_limit_side_len=480), range(4)))
            dummy = np.full((100, 400, 3), 190, np.uint8)
            cv2.putText(dummy, "Warm Up", (60, 65), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (255, 255, 255), 4)
            list(self._pool.map(lambda i: self._engines[i](dummy, use_cls=False), range(4)))  # warm up
            self.ready.set()
        except Exception as e:  # noqa: BLE001
            self.error = repr(e)

    # ---- cache ----
    def _load_cache(self):
        try:
            raw = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            return {k: (v[0], v[1]) for k, v in raw.items() if v[1]}     # never trust cached failures
        except Exception:
            return {}

    def _save_cache(self):
        try:
            CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            CACHE_FILE.write_text(json.dumps(self._cache, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    def add_name(self, name):
        if name not in self.names:
            self.names.append(name)
            self._squashed.append(squash(name))

    def remember(self, img, text, name):
        """Learn that this button picture means `name` (used by the reveal screen's green button)."""
        k = self._key(img)
        self._cache[k] = (text, name)
        self._by_name.setdefault(squash(name), set()).add(k)
        self._save_cache()

    def cached(self, imgs):
        """Instant, no OCR: [(text, name) or None] for buttons whose picture was seen before."""
        return [self._cache.get(self._key(i)) for i in imgs]

    @staticmethod
    def _key(img):
        return hashlib.sha1(np.packbits(regions.text_mask(img, (96, 24)) > 0.2).tobytes()).hexdigest()

    # ---- reading ----
    def _read_one(self, i, img):
        res, _ = self._engines[i % 4](img, use_cls=False)
        if not res:
            return ""
        res = sorted(res, key=lambda r: r[0][0][0])        # left to right
        return " ".join(r[1] for r in res).strip()

    def snap(self, text):
        """-> matched name or None (fuzzy, spacing-tolerant)."""
        from rapidfuzz import fuzz, process

        if not text or not self.names:
            return None
        best = process.extractOne(squash(text), self._squashed, scorer=fuzz.ratio)
        return self.names[best[2]] if best and best[1] >= self.min_match else None

    def read_options(self, imgs):
        """4 button crops -> [(raw text, matched name|None)]. Needs ready to be set."""
        keys = [self._key(i) for i in imgs]
        todo = [i for i, k in enumerate(keys) if k not in self._cache]
        if todo:
            texts = list(self._pool.map(lambda i: self._read_one(i, imgs[i]), todo))
            fresh = {}
            for i, t in zip(todo, texts):
                name = self.snap(t)
                fresh[keys[i]] = (t, name)
                if name:                                   # only successful reads are cached
                    self._cache[keys[i]] = (t, name)
                    self._by_name.setdefault(squash(name), set()).add(keys[i])
            if any(fresh[keys[i]][1] for i in todo):
                self._save_cache()
            return [self._cache.get(k) or fresh[k] for k in keys]
        return [self._cache[k] for k in keys]
