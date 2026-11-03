"""Small always-on-top, click-through box in the bottom-right corner showing the suggestion."""
import json
import sys
import tkinter as tk

from . import config as cfgmod

POS_FILE = cfgmod.ROOT / "data" / "overlay_pos.json"


def _dpi_aware():
    """Must run before Tk exists, or Windows scales the window position (box lands in the wrong place)."""
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


class Overlay:
    def __init__(self, width=350, height=205, margin=24, bottom_margin=70):
        _dpi_aware()
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-alpha", 0.92)
        self.root.configure(bg="#14110d")
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x, y = sw - width - margin, int(sh * 0.76)
        try:
            pos = json.loads(POS_FILE.read_text())
            x = min(max(0, int(pos["x"])), sw - 60)
            y = min(max(0, int(pos["y"])), sh - 40)
        except Exception:
            pass
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        try:
            self._logo = tk.PhotoImage(file=str(cfgmod.ROOT / "assets" / "icon_36.png"))
        except Exception:
            self._logo = None
        self.title = tk.Label(self.root, text="Card matcher", fg="#f7a21b", bg="#14110d",
                              font=("Segoe UI", 10, "bold"), anchor="w",
                              image=self._logo, compound="left", padx=6)
        self.title.pack(fill="x", padx=10, pady=(8, 0))
        self.best = tk.Label(self.root, text="waiting...", fg="#ffffff", bg="#14110d",
                             font=("Segoe UI", 15, "bold"), anchor="w", wraplength=width - 20, justify="left")
        self.best.pack(fill="x", padx=10)
        self.detail = tk.Label(self.root, text="", fg="#b9b2a6", bg="#14110d",
                               font=("Consolas", 9), anchor="w", justify="left")
        self.detail.pack(fill="x", padx=10, pady=(4, 8))
        self.root.update_idletasks()
        self._no_focus()
        self._drag = (0, 0)
        for w in (self.root, self.title, self.best, self.detail):
            w.bind("<ButtonPress-1>", self._start_drag)
            w.bind("<B1-Motion>", self._do_drag)
            w.bind("<ButtonRelease-1>", self._save_pos)
        self.title.config(text="Card matcher  (drag to move)")

    def _start_drag(self, e):
        self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())

    def _do_drag(self, e):
        self.root.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}")

    def _save_pos(self, _e=None):
        try:
            POS_FILE.parent.mkdir(parents=True, exist_ok=True)
            POS_FILE.write_text(json.dumps({"x": self.root.winfo_x(), "y": self.root.winfo_y()}))
        except Exception:
            pass

    def _no_focus(self):
        """Never steal keyboard focus from Roblox (Windows). Mouse clicks still work, for dragging."""
        if sys.platform != "win32":
            return
        import ctypes
        GWL_EXSTYLE, NOACTIVATE, TOOLWINDOW, LAYERED = -20, 0x08000000, 0x80, 0x80000
        hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | NOACTIVATE | TOOLWINDOW | LAYERED)
        # keep this window out of screen captures, so the OCR never reads the overlay itself
        for h in {hwnd, self.root.winfo_id()}:
            try:
                ctypes.windll.user32.SetWindowDisplayAffinity(h, 0x11)   # WDA_EXCLUDEFROMCAPTURE
            except Exception:
                pass

    def show(self, result):
        """Call from the Tk thread. `result` is a matcher.Result (or None)."""
        if result is None:
            self.best.config(text="starting...", fg="#b9b2a6")
            self.detail.config(text="")
            return
        self.title.config(text=("Card matcher  " + result.ms).strip() + "   (drag to move)")
        if result.status:
            self.best.config(text=result.status, fg="#b9b2a6")
            self.detail.config(text="")
            return
        if result.best is None:
            if not result.hint:
                self.best.config(text="waiting for a round...", fg="#b9b2a6")
                self.detail.config(text="")
                return
            top = result.hint[0]
            self.best.config(text=top[0], fg="#9ecbff")
            self.detail.config(text="reading the buttons...\n" + "\n".join(
                f"  {s:.2f}  {n[:32]}" for n, s in result.hint))
            return
        b = result.options[result.best]
        sure = result.margin >= 0.08
        self.best.config(text=f"{b.name or b.text or '?'}", fg="#7CFC8A" if sure else "#ffd166")
        pos = ["top-left", "top-right", "bottom-left", "bottom-right"][result.best]
        lines = [f"-> button {result.best + 1} ({pos})" + ("" if sure else "  unsure")]
        if result.note:
            lines.append(f"! {result.note}")
        for i, o in enumerate(result.options):
            mark = ">" if i == result.best else " "
            sc = f"{o.score:.2f}" if o.score is not None else " ?  "
            lines.append(f"{mark} {sc}  {(o.name or o.text or '-')[:30]}")
        self.detail.config(text="\n".join(lines))

    def run(self, poll):
        """poll() is called every 100 ms in the Tk thread and returns the latest Result."""
        def tick():
            self.root.attributes("-topmost", True)
            self.show(poll())
            self.root.after(100, tick)
        tick()
        self.root.mainloop()
