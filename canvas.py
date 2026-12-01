"""Air canvas ka model: strokes, colors, eraser, undo, palette. Coordinates normalized (0..1)
hain, isliye ek hi model camera-window board aur poori screen overlay dono par chalta hai."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import cv2
import numpy as np

# (naam, BGR)
COLORS = [
    ("RED", (0, 0, 255)),
    ("BLACK", (0, 0, 0)),
    ("YELLOW", (0, 230, 255)),
    ("BLUE", (255, 80, 0)),
    ("GREEN", (0, 170, 0)),
]

# (label, kind, arg)
BUTTONS = [
    ("RED", "color", 0), ("BLACK", "color", 1), ("YELLOW", "color", 2),
    ("BLUE", "color", 3), ("GREEN", "color", 4),
    ("ERASER", "eraser", None), ("-", "thin", None), ("+", "thick", None),
    ("UNDO", "undo", None), ("CLEAR", "clear", None),
    ("SAVE", "save", None), ("SEND", "send", None),
]


@dataclass
class Stroke:
    color: Tuple[int, int, int]
    width: float
    points: List[Tuple[float, float]] = field(default_factory=list)


class CanvasModel:
    MAX_JUMP = 0.30       # itni badi chhalang => nayi stroke
    ERASE_RADIUS = 0.035  # normalized (height ke hisab se)

    def __init__(self, aspect: float = 16 / 9, brush: float = 6.0):
        self.aspect = aspect
        self.strokes: List[Stroke] = []
        self._cur: Optional[Stroke] = None
        self.color_idx = 0
        self.width = brush
        self.tool = "pen"                 # "pen" | "eraser"
        self._history: List[List[Stroke]] = []
        self._erasing = False
        self.events: list = []            # overlay ke liye incremental updates

    # ---- state ----
    @property
    def color(self):
        return COLORS[self.color_idx][1]

    @property
    def color_name(self) -> str:
        return "ERASER" if self.tool == "eraser" else COLORS[self.color_idx][0]

    def _snapshot(self) -> None:
        self._history.append(list(self.strokes))
        del self._history[:-60]

    def pop_events(self) -> list:
        ev, self.events = self.events, []
        return ev

    # ---- tools ----
    def set_color(self, i: int) -> None:
        self.color_idx = i % len(COLORS)
        self.tool = "pen"
        self.pen_up()

    def cycle_color(self) -> None:
        self.set_color(self.color_idx + 1)

    def set_eraser(self) -> None:
        self.tool = "eraser"
        self.pen_up()

    def thicker(self) -> None:
        self.width = min(self.width + 2, 30)

    def thinner(self) -> None:
        self.width = max(self.width - 2, 2)

    # ---- drawing ----
    def draw(self, x: float, y: float) -> None:
        if self.tool == "eraser":
            self._erase(x, y)
            return
        if self._cur is None:
            self._snapshot()
            self._cur = Stroke(self.color, self.width, [(x, y)])
            self.strokes.append(self._cur)
            self.events.append(("seg", self._cur.color, self._cur.width, (x, y), (x, y)))
            return
        lx, ly = self._cur.points[-1]
        if math.hypot((x - lx) * self.aspect, y - ly) > self.MAX_JUMP:
            self._cur = None
            self.draw(x, y)
            return
        self._cur.points.append((x, y))
        self.events.append(("seg", self._cur.color, self._cur.width, (lx, ly), (x, y)))

    def pen_up(self) -> None:
        self._cur = None
        self._erasing = False

    def _erase(self, x: float, y: float) -> None:
        r = self.ERASE_RADIUS
        keep = [s for s in self.strokes
                if not any(math.hypot((px - x) * self.aspect, py - y) < r for px, py in s.points)]
        if len(keep) != len(self.strokes):
            if not self._erasing:
                self._snapshot()
                self._erasing = True
            self.strokes = keep
            self.events.append(("redraw",))

    def undo(self) -> bool:
        self.pen_up()
        if not self._history:
            return False
        self.strokes = self._history.pop()
        self.events.append(("redraw",))
        return True

    def clear(self) -> None:
        self.pen_up()
        if self.strokes:
            self._snapshot()          # clear bhi undo ho sakta hai
        self.strokes = []
        self.events.append(("redraw",))

    # ---- rendering ----
    @staticmethod
    def stroke_px(width: float, h: int) -> int:
        return max(1, int(round(width * h / 540.0)))

    def render(self, w: int, h: int, bg: np.ndarray) -> np.ndarray:
        img = bg.copy()
        for s in self.strokes:
            th = self.stroke_px(s.width, h)
            pts = np.array([(x * w, y * h) for x, y in s.points], dtype=np.float32)
            if len(pts) == 1:
                cv2.circle(img, tuple(int(v) for v in pts[0]), max(1, th // 2), s.color, -1, cv2.LINE_AA)
            else:
                cv2.polylines(img, [np.round(pts).astype(np.int32)], False, s.color, th, cv2.LINE_AA)
                for p in (pts[0], pts[-1]):
                    cv2.circle(img, tuple(int(v) for v in p), max(1, th // 2), s.color, -1, cv2.LINE_AA)
        return img

    def export_image(self, pad: int = 30, width: int = 1280) -> Optional[np.ndarray]:
        """Sirf likhe hue hisse ki white-background image (Word/PPT mein paste ke liye)."""
        if not self.strokes:
            return None
        h = int(width / self.aspect)
        img = self.render(width, h, np.full((h, width, 3), 255, np.uint8))
        xs = [x * width for s in self.strokes for x, _ in s.points]
        ys = [y * h for s in self.strokes for _, y in s.points]
        half = self.stroke_px(max(s.width for s in self.strokes), h)
        x0, x1 = max(int(min(xs)) - pad - half, 0), min(int(max(xs)) + pad + half, width)
        y0, y1 = max(int(min(ys)) - pad - half, 0), min(int(max(ys)) + pad + half, h)
        return img[y0:y1, x0:x1].copy()


class Palette:
    """Upar ki patti: 12 buttons (normalized rects)."""

    def __init__(self, y0: float = 0.09, y1: float = 0.19, x0: float = 0.03, x1: float = 0.97):
        n = len(BUTTONS)
        w = (x1 - x0) / n
        self.y0, self.y1 = y0, y1
        self.rects = [(x0 + i * w + 0.004, y0, x0 + (i + 1) * w - 0.004, y1) for i in range(n)]

    def hit(self, x: float, y: float) -> Optional[int]:
        if not (self.y0 - 0.02 <= y <= self.y1 + 0.02):  # thora margin: button par aana asaan
            return None
        for i, (a, b, c, d) in enumerate(self.rects):
            if a - 0.003 <= x <= c + 0.003:
                return i
        return None
