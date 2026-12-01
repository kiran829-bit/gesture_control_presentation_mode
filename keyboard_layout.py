"""On-screen virtual keyboard: layout + hit-test + typing logic (cv2 se independent)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

# (label, value, weight). value "@SHIFT" jaisi special keys.
_ABC = [
    [(c, c, 1) for c in "1234567890"] + [("BKSP", "@BKSP", 1.6)],
    [(c, c, 1) for c in "qwertyuiop"],
    [(c, c, 1) for c in "asdfghjkl"] + [("ENTER", "@ENTER", 1.6)],
    [("SHIFT", "@SHIFT", 1.6)] + [(c, c, 1) for c in "zxcvbnm,."],
    [("123", "@SYM", 1.6), ("SPACE", " ", 6), ("?", "?", 1), ("TAB", "@TAB", 1.4)],
]
_SYM = [
    [(c, c, 1) for c in "1234567890"] + [("BKSP", "@BKSP", 1.6)],
    [(c, c, 1) for c in "!@#$%^&*()"],
    [(c, c, 1) for c in "-_=+[]{};:"] + [("ENTER", "@ENTER", 1.6)],
    [(c, c, 1) for c in "'\"/\\|<>`~"] + [("ABC", "@ABC", 1.6)],
    [("ABC", "@ABC", 1.6), ("SPACE", " ", 6), (".", ".", 1), (",", ",", 1)],
]


@dataclass
class Key:
    label: str
    value: str
    rect: Tuple[float, float, float, float]  # x0, y0, x1, y1 (frame ke normalized coords)

    def contains(self, x: float, y: float) -> bool:
        x0, y0, x1, y1 = self.rect
        return x0 <= x <= x1 and y0 <= y <= y1


class VirtualKeyboard:
    def __init__(self, rect=(0.04, 0.46, 0.96, 0.98)):
        self.rect = rect
        self.layer = "abc"
        self.shift = False
        self._keys: dict = {}
        self._build()

    def _build(self) -> None:
        for name, rows in (("abc", _ABC), ("sym", _SYM)):
            x0, y0, x1, y1 = self.rect
            rh = (y1 - y0) / len(rows)
            keys: List[Key] = []
            for ri, row in enumerate(rows):
                total = sum(w for _, _, w in row)
                cx = x0
                for label, value, w in row:
                    kw = (x1 - x0) * w / total
                    gap = 0.003
                    keys.append(Key(label, value, (cx + gap, y0 + ri * rh + gap, cx + kw - gap, y0 + (ri + 1) * rh - gap)))
                    cx += kw
            self._keys[name] = keys

    @property
    def keys(self) -> List[Key]:
        return self._keys[self.layer]

    def display_label(self, key: Key) -> str:
        if self.shift and len(key.label) == 1 and key.label.isalpha():
            return key.label.upper()
        return key.label

    def key_at(self, x: float, y: float) -> Optional[Key]:
        for k in self.keys:
            if k.contains(x, y):
                return k
        return None

    def press(self, key: Key, io) -> str:
        """Key dabao. OS input `io` ko bhejta hai; kya hua uska text return karta hai."""
        v = key.value
        if v == "@SHIFT":
            self.shift = not self.shift
            return "SHIFT on" if self.shift else "SHIFT off"
        if v == "@SYM":
            self.layer = "sym"
            return "symbols"
        if v == "@ABC":
            self.layer = "abc"
            return "letters"
        if v == "@BKSP":
            io.press("backspace")
            return "BACKSPACE"
        if v == "@ENTER":
            io.press("enter")
            return "ENTER"
        if v == "@TAB":
            io.press("tab")
            return "TAB"
        ch = v.upper() if (self.shift and v.isalpha()) else v
        io.type_text(ch)
        if self.shift:
            self.shift = False  # one-shot shift
        return ch if ch != " " else "SPACE"
