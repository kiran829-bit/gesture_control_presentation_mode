"""SCREEN DRAW: Word / PPT / Excel / browser ke UPAR seedha likhne ke liye transparent,
click-through, always-on-top overlay. Abhi sirf Windows par (Tkinter transparentcolor).
Doosre OS par ok=False hota hai aur app camera-window canvas par wapas aa jati hai."""

from __future__ import annotations

import queue
import sys
import threading
from typing import Optional

from .canvas import BUTTONS, COLORS

KEY = "#010203"  # transparent colour-key (koi stroke is rang ki nahi)


def _hex(bgr) -> str:
    b, g, r = bgr
    return f"#{r:02x}{g:02x}{b:02x}"


class NullOverlay:
    ok = False
    reason = "overlay available nahi"

    def show(self): ...
    def hide(self): ...
    def push(self, events, strokes, ui): ...
    def close(self): ...


class ScreenOverlay:
    def __init__(self, width: int, height: int, palette):
        self.w, self.h, self.palette = width, height, palette
        self.q: "queue.Queue" = queue.Queue()
        self._ready = threading.Event()
        self.ok = False
        self.reason = ""
        if not sys.platform.startswith("win"):
            self.reason = "screen overlay abhi sirf Windows par chalta hai"
            return
        threading.Thread(target=self._run, daemon=True).start()
        self._ready.wait(5.0)

    # ---- main thread API ----
    def show(self):
        self.q.put(("show",))

    def hide(self):
        self.q.put(("hide",))

    def push(self, events, strokes, ui):
        self.q.put(("events", events, strokes, ui))

    def close(self):
        self.q.put(("quit",))

    # ---- Tk thread ----
    def _run(self):
        try:
            import tkinter as tk

            root = tk.Tk()
            root.withdraw()
            root.overrideredirect(True)
            root.attributes("-topmost", True)
            root.configure(bg=KEY)
            root.attributes("-transparentcolor", KEY)
            root.geometry(f"{self.w}x{self.h}+0+0")
            cv = tk.Canvas(root, width=self.w, height=self.h, bg=KEY, highlightthickness=0, bd=0)
            cv.pack()
            root.update()
            self._tk, self._root, self._cv = tk, root, cv
            self.ok = True
        except Exception as e:  # noqa: BLE001
            self.reason = f"overlay shuru nahi hua: {e}"
            self._ready.set()
            return
        self._ready.set()
        self._root.after(8, self._poll)
        self._root.mainloop()

    def _clickthrough(self):
        """Mouse clicks overlay ke aar-paar jayen (neeche wali app tak)."""
        try:
            import ctypes

            u = ctypes.windll.user32
            hwnd = int(self._root.wm_frame(), 16)
            GWL_EXSTYLE = -20
            style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
            # LAYERED | TRANSPARENT | TOOLWINDOW | NOACTIVATE
            u.SetWindowLongW(hwnd, GWL_EXSTYLE, style | 0x80000 | 0x20 | 0x80 | 0x08000000)
        except Exception:
            pass

    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "show":
                    self._root.deiconify()
                    self._root.attributes("-topmost", True)
                    self._root.update()
                    self._clickthrough()
                elif kind == "hide":
                    self._root.withdraw()
                elif kind == "quit":
                    self._root.destroy()
                    return
                elif kind == "events":
                    self._apply(msg[1], msg[2], msg[3])
        except queue.Empty:
            pass
        except Exception:
            pass
        self._root.after(8, self._poll)

    def _px(self, width: float) -> int:
        return max(1, int(round(width * self.h / 540.0)))

    def _seg(self, color, width, p0, p1):
        th = self._px(width)
        x0, y0, x1, y1 = p0[0] * self.w, p0[1] * self.h, p1[0] * self.w, p1[1] * self.h
        if p0 == p1:
            r = th / 2
            self._cv.create_oval(x0 - r, y0 - r, x0 + r, y0 + r, fill=_hex(color), outline=_hex(color), tags="stroke")
        else:
            self._cv.create_line(x0, y0, x1, y1, fill=_hex(color), width=th, capstyle="round", tags="stroke")

    def _apply(self, events, strokes, ui):
        cv = self._cv
        for ev in events:
            if ev[0] == "seg":
                self._seg(ev[1], ev[2], ev[3], ev[4])
            elif ev[0] == "redraw":
                cv.delete("stroke")
                for s in strokes or []:
                    if len(s.points) == 1:
                        self._seg(s.color, s.width, s.points[0], s.points[0])
                    for a, b in zip(s.points, s.points[1:]):
                        self._seg(s.color, s.width, a, b)
        if ui is not None:
            self._draw_ui(ui)
        cv.tag_raise("ui")

    def _draw_ui(self, ui):
        cv = self._cv
        cv.delete("ui")
        for i, (label, kind, arg) in enumerate(BUTTONS):
            x0, y0, x1, y1 = self.palette.rects[i]
            fill = _hex(COLORS[arg][1]) if kind == "color" else "#303030"
            active = (kind == "color" and ui["tool"] == "pen" and ui["color_idx"] == arg) or \
                     (kind == "eraser" and ui["tool"] == "eraser")
            outline = "#ffffff" if active else ("#00e5ff" if ui.get("hover") == i else "#777777")
            cv.create_rectangle(x0 * self.w, y0 * self.h, x1 * self.w, y1 * self.h,
                                fill=fill, outline=outline, width=4 if (active or ui.get("hover") == i) else 1, tags="ui")
            txt = "#ffffff" if kind != "color" or label in ("BLACK", "BLUE", "GREEN", "RED") else "#000000"
            cv.create_text((x0 + x1) / 2 * self.w, (y0 + y1) / 2 * self.h, text=label,
                           fill=txt, font=("Segoe UI", 11, "bold"), tags="ui")
        p = ui.get("pointer")
        if p is not None:
            r = 12
            px, py = p[0] * self.w, p[1] * self.h
            col = "#ff3030" if ui.get("drawing") else "#00e5ff"
            cv.create_oval(px - r, py - r, px + r, py + r, outline=col, width=3, tags="ui")
