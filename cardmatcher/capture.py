"""Screen capture of the Roblox game area (Windows), with full-monitor fallback."""
import sys

import numpy as np

try:
    import mss
except ImportError:  # offline mode works without mss
    mss = None


def _enable_dpi_awareness():
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def find_client_rect(title):
    """Screen rectangle {left, top, width, height} of the window's client area, or None."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, title)
    if not hwnd or user32.IsIconic(hwnd):
        return None
    rect = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    pt = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    if rect.right < 100 or rect.bottom < 100:
        return None
    return {"left": pt.x, "top": pt.y, "width": rect.right, "height": rect.bottom}


class Grabber:
    """Create it in the thread that uses it (mss handles are thread-bound)."""

    def __init__(self, cfg):
        if mss is None:
            raise RuntimeError("mss is not installed: pip install mss")
        _enable_dpi_awareness()
        self.cfg = cfg
        self.sct = mss.mss()

    def grab(self, box=None):
        """Game area (or the fractional sub-box [x0,y0,x1,y1] of it) as a BGR uint8 array."""
        area = find_client_rect(self.cfg["window_title"])
        if area is None:
            area = self.sct.monitors[self.cfg["monitor"]]
        if box is not None:
            x0, y0, x1, y1 = box
            area = {"left": area["left"] + int(area["width"] * x0), "top": area["top"] + int(area["height"] * y0),
                    "width": max(1, int(area["width"] * (x1 - x0))), "height": max(1, int(area["height"] * (y1 - y0)))}
        shot = self.sct.grab(area)
        return np.ascontiguousarray(np.array(shot)[:, :, :3])  # BGRA -> BGR
