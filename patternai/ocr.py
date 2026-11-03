"""Read the four option labels with fixed-region OCR."""
import numpy as np
from rapidocr_onnxruntime import RapidOCR

from .matcher import OPTION_BOXES, crop

_ocr = RapidOCR()


def read_options(img_rgb):
    out = []
    for box in OPTION_BOXES:
        c = crop(img_rgb, box)
        res, _ = _ocr(np.ascontiguousarray(c[:, :, ::-1]))
        out.append(" ".join(r[1] for r in res) if res else "")
    return out
