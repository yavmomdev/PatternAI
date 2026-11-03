"""Live helper: watches the Roblox window and shows suggestions in a corner overlay.

Run: uv run python -m patternai.live
"""
import ctypes
import sys
from ctypes import wintypes

import mss
import numpy as np
from PyQt6.QtCore import QThread, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QGuiApplication
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from .identify import identify
from .matcher import Matcher
from .ocr import read_options

u32 = ctypes.windll.user32


def roblox_client_rect():
    hwnd = u32.FindWindowW(None, "Roblox")
    if not hwnd or u32.IsIconic(hwnd):
        return None
    r = wintypes.RECT()
    u32.GetClientRect(hwnd, ctypes.byref(r))
    p = wintypes.POINT(0, 0)
    u32.ClientToScreen(hwnd, ctypes.byref(p))
    return {"left": p.x, "top": p.y, "width": r.right, "height": r.bottom}


class Worker(QThread):
    result = pyqtSignal(str)

    def run(self):
        m = Matcher()
        known = set(m.names)
        last = None
        with mss.mss() as sct:
            while True:
                self.msleep(400)
                rect = roblox_client_rect()
                if not rect or rect["width"] < 400:
                    continue
                img = np.array(sct.grab(rect))[:, :, 2::-1]
                opts = read_options(img)
                if sum(m.known(o) for o in opts) < 3:
                    last = None
                    self.result.emit("")
                    continue
                if opts == last:
                    continue
                last = opts
                rows = sorted(identify(m, img), key=lambda r: -r[1])
                self.result.emit("\n".join(f"{'>' if i == 0 else ' '} {p:4.0%}  {n}" for i, (n, s, p) in enumerate(rows)))


def main():
    app = QApplication(sys.argv)
    w = QWidget()
    w.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                     | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
    w.setStyleSheet("background:#111c;border-radius:8px")
    lay = QVBoxLayout(w)
    lab = QLabel("")
    lab.setFont(QFont("Consolas", 12))
    lab.setStyleSheet("color:#ffb000;background:transparent")
    lay.addWidget(lab)

    def show(t):
        if not t:
            w.hide()
            return
        lab.setText(t)
        w.adjustSize()
        g = QGuiApplication.primaryScreen().availableGeometry()
        w.move(g.right() - w.width() - 20, g.bottom() - w.height() - 20)
        w.show()

    th = Worker()
    th.result.connect(show)
    th.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
