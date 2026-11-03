"""Offline test: python -m patternai.identify screenshot.png"""
import sys

import numpy as np
from PIL import Image

from .matcher import CARD_BOX, Matcher, crop
from .ocr import read_options


def identify(m, img):
    names = read_options(img)
    return m.score(crop(img, CARD_BOX), names)


if __name__ == "__main__":
    m = Matcher()
    img = np.array(Image.open(sys.argv[1]).convert("RGB"))
    for name, s, p in sorted(identify(m, img), key=lambda r: -r[1]):
        print(f"{p:6.1%}  {s:.3f}  {name}")
