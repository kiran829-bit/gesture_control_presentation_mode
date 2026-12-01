"""Gesture recognition (pure geometry - camera/MediaPipe ke bina test ho sakta hai).

Hand ke 21 landmarks (MediaPipe numbering):
 0 wrist | 1-4 thumb | 5-8 index | 9-12 middle | 13-16 ring | 17-20 pinky
Saari detection palm-size (wrist -> middle MCP) se normalize hai, isliye haath
camera se door/qareeb ya ghuma hua ho tab bhi kaam karti hai.
"""

from __future__ import annotations

import math
from collections import Counter, deque
from dataclasses import dataclass
from enum import Enum
from typing import Deque, Optional, Tuple

import numpy as np

WRIST = 0
THUMB_MCP, THUMB_IP, THUMB_TIP = 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_TIP = 5, 6, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP = 9, 10, 12
RING_PIP, RING_TIP = 14, 16
PINKY_MCP, PINKY_PIP, PINKY_TIP = 17, 18, 20

FINGERS = ((6, 8), (10, 12), (14, 16), (18, 20))  # (pip, tip) index/middle/ring/pinky


class Gesture(str, Enum):
    NONE = "NONE"
    FIST = "FIST"
    OPEN_PALM = "OPEN_PALM"
    POINT = "POINT"          # sirf index khuli
    PEACE = "PEACE"          # index + middle
    THREE = "THREE"          # index + middle + ring
    ROCK = "ROCK"            # index + pinky
    THUMB_UP = "THUMB_UP"
    THUMB_DOWN = "THUMB_DOWN"
    PINCH = "PINCH"          # thumb + index tip mile hue
    OTHER = "OTHER"


@dataclass
class HandState:
    gesture: Gesture
    fingers: Tuple[bool, bool, bool, bool]  # index, middle, ring, pinky extended
    thumb_extended: bool
    pinch: bool
    palm_size: float


def _d(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))


class GestureClassifier:
    """Stateful (sirf pinch hysteresis ke liye)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._pinch = False

    def reset(self) -> None:
        self._pinch = False

    def classify(self, landmarks: np.ndarray, aspect: float = 1.0) -> HandState:
        c = self.cfg
        pts = np.asarray(landmarks, dtype=float)[:, :2] * np.array([aspect, 1.0])
        palm = max(_d(pts[WRIST], pts[MIDDLE_MCP]), 1e-6)

        fingers = tuple(
            _d(pts[tip], pts[WRIST]) > _d(pts[pip], pts[WRIST]) * c.finger_ext_ratio
            for pip, tip in FINGERS
        )
        thumb_ext = _d(pts[THUMB_TIP], pts[PINKY_MCP]) / palm > c.thumb_ext_ratio

        # --- pinch (hysteresis) ---
        pinch_dist = _d(pts[THUMB_TIP], pts[INDEX_TIP]) / palm
        reach = _d(pts[THUMB_TIP], pts[WRIST]) / palm
        if self._pinch:
            self._pinch = pinch_dist < c.pinch_off and reach > c.pinch_min_reach * 0.9
        else:
            self._pinch = pinch_dist < c.pinch_on and reach > c.pinch_min_reach

        g = self._label(pts, fingers, thumb_ext, palm)
        if self._pinch:
            g = Gesture.PINCH
        return HandState(g, fingers, thumb_ext, self._pinch, palm)

    def _label(self, pts, fingers, thumb_ext, palm) -> Gesture:
        i, m, r, p = fingers
        n = sum(fingers)
        if n == 0:
            if thumb_ext:
                v = pts[THUMB_TIP] - pts[THUMB_MCP]  # image coords: y neeche ki taraf badhta hai
                length = float(np.linalg.norm(v)) / palm
                if length >= self.cfg.thumb_min_len and abs(v[0]) <= self.cfg.thumb_vertical_tol * abs(v[1]):
                    return Gesture.THUMB_UP if v[1] < 0 else Gesture.THUMB_DOWN
                return Gesture.OTHER
            return Gesture.FIST
        if n == 4:
            return Gesture.OPEN_PALM
        if (i, m, r, p) == (True, False, False, False):
            return Gesture.POINT
        if (i, m, r, p) == (True, True, False, False):
            return Gesture.PEACE
        if (i, m, r, p) == (True, True, True, False):
            return Gesture.THREE
        if (i, m, r, p) == (True, False, False, True):
            return Gesture.ROCK
        return Gesture.OTHER


class GestureStabilizer:
    """Majority vote + hysteresis: ek-do frame ki galat detection ignore hoti hai."""

    def __init__(self, window: int = 6, needed: int = 4):
        self.window = window
        self.needed = needed
        self._buf: Deque[Gesture] = deque(maxlen=window)
        self.current = Gesture.NONE

    def reset(self) -> None:
        self._buf.clear()
        self.current = Gesture.NONE

    def push(self, g: Gesture) -> Gesture:
        self._buf.append(g)
        top, count = Counter(self._buf).most_common(1)[0]
        if count >= self.needed:
            self.current = top
        return self.current


class HoldTrigger:
    """Jab condition `hold_s` seconds tak lagatar sach rahe to ek baar fire karo.
    Dobara fire karne ke liye condition pehle band honi chahiye."""

    def __init__(self, hold_s: float):
        self.hold_s = hold_s
        self._since: Optional[float] = None
        self._fired = False

    def reset(self) -> None:
        self._since = None
        self._fired = False

    def update(self, active: bool, now: float) -> Tuple[bool, float]:
        if not active:
            self.reset()
            return False, 0.0
        if self._since is None:
            self._since = now
        elapsed = now - self._since
        if self._fired:
            return False, 1.0
        if elapsed >= self.hold_s:
            self._fired = True
            return True, 1.0
        return False, elapsed / self.hold_s


class SwipeDetector:
    """Khuley haath ki left/right swipe. Return: 'left' / 'right' / None
    (direction screen par dikhne wali hai, mirror ke baad)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._hist: Deque[Tuple[float, float, float]] = deque()
        self._last_fire = -1e9

    def reset(self) -> None:
        self._hist.clear()

    def update(self, x: float, y: float, active: bool, now: float) -> Optional[str]:
        c = self.cfg
        if not active:
            self._hist.clear()
            return None
        self._hist.append((now, x, y))
        while self._hist and now - self._hist[0][0] > c.swipe_window_s:
            self._hist.popleft()
        if now - self._last_fire < c.swipe_cooldown_s or len(self._hist) < 3:
            return None
        t0, x0, y0 = self._hist[0]
        dx, dy = x - x0, y - y0
        if abs(dx) >= c.swipe_min_dx and abs(dy) <= c.swipe_max_dy and abs(dx) > 2.0 * abs(dy):
            self._last_fire = now
            self._hist.clear()
            return "right" if dx > 0 else "left"
        return None


class ScrollController:
    """Thumb up/down hold par smooth, dheere-dheere tez hota scroll.
    update() us frame mein bhejne wale 'notches' (float) return karta hai (+ = upar)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._dir = 0
        self._since = 0.0
        self._last = 0.0
        self._acc = 0.0

    def reset(self) -> None:
        self._dir = 0
        self._acc = 0.0

    def update(self, direction: int, now: float) -> float:
        c = self.cfg
        if direction == 0:
            self.reset()
            return 0.0
        if direction != self._dir:
            self._dir, self._since, self._last, self._acc = direction, now, now, 0.0
            return 0.0
        dt = min(now - self._last, 0.1)
        self._last = now
        ramp = min((now - self._since) / c.scroll_ramp_s, 1.0)
        speed = c.scroll_base_speed * (1.0 + (c.scroll_max_mult - 1.0) * ramp)
        sign = -1 if c.scroll_invert else 1
        return sign * direction * speed * dt


class PointerTracker:
    """Ungli ki nok (tip) ka stable pointer.

    Problem: pinch / tap (click) karte waqt index tip hilta hai, to cursor/keyboard-key
    galat jagah click hota hai. Solution: pinch shuru hone par tip ki *pehle wali*
    position (pointer_history_s pehle) lock hoti hai aur pinch ke dauran
    pointer = index MCP (knuckle) + us waqt ka tip-offset. Knuckle pinch mein
    nahi hilta, to click bilkul wahin lagta hai jahan aap ishara kar rahe the."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._hist: Deque[Tuple[float, np.ndarray]] = deque(maxlen=60)
        self._locked: Optional[np.ndarray] = None
        self._was_pinch = False

    def reset(self) -> None:
        self._hist.clear()
        self._locked = None
        self._was_pinch = False

    def update(self, lm: np.ndarray, lock: bool, now: float) -> np.ndarray:
        tip = np.asarray(lm[INDEX_TIP][:2], dtype=float)
        mcp = np.asarray(lm[INDEX_MCP][:2], dtype=float)
        if not lock:
            self._hist.append((now, tip - mcp))
            self._locked = None
            self._was_pinch = False
            return tip
        if not self._was_pinch:
            self._was_pinch = True
            offset = None
            for t, off in reversed(self._hist):
                if now - t >= self.cfg.pointer_history_s:
                    offset = off
                    break
            if offset is None:
                offset = self._hist[0][1] if self._hist else tip - mcp
            self._locked = offset.copy()
        return mcp + self._locked


@dataclass
class TapInfo:
    dipping: bool = False   # tap chal raha hai (pointer lock karo)
    tapped: bool = False    # tap abhi mukammal hua


class TapDetector:
    """Ungli ka "air tap": index ungli seedhi (pointing) hai, phir ek jhatke se camera ki taraf /
    neeche jhukti hai aur wapas seedhi => 1 tap. Ungli ki lambai (knuckle->tip, seedhi halat ki
    direction mein) baseline ke 75% se kam ho jaye aur 0.6s ke andar wapas 88% ho jaye."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.reset()

    def reset(self) -> None:
        self._u: Optional[np.ndarray] = None
        self._e = 0.0
        self._phase = "idle"
        self._t0 = 0.0
        self._mcp0: Optional[np.ndarray] = None

    def update(self, lm: np.ndarray, aspect: float, fingers, now: float) -> TapInfo:
        c = self.cfg
        if not c.tap_enabled:
            return TapInfo()
        if any(fingers[1:]):          # sirf "pointing" posture mein (baqi 3 ungliyan band)
            self.reset()
            return TapInfo()
        pts = np.asarray(lm, dtype=float)[:, :2] * np.array([aspect, 1.0])
        palm = max(_d(pts[WRIST], pts[MIDDLE_MCP]), 1e-6)
        mcp = pts[INDEX_MCP]
        v = pts[INDEX_TIP] - mcp
        n = float(np.linalg.norm(v))

        if self._phase == "idle":
            if self._u is not None and float(v @ self._u) / palm < c.tap_dip_ratio * self._e:
                self._phase, self._t0, self._mcp0 = "dip", now, mcp.copy()
                return TapInfo(dipping=True)
            if fingers[0] and n / palm > 0.5:      # baseline seekho (ungli seedhi)
                u = v / n
                if self._u is None:
                    self._u, self._e = u, n / palm
                else:
                    nu = 0.85 * self._u + 0.15 * u
                    self._u = nu / max(float(np.linalg.norm(nu)), 1e-9)
                    self._e = 0.85 * self._e + 0.15 * float(v @ self._u) / palm
            return TapInfo()

        dt = now - self._t0
        proj = float(v @ self._u) / palm
        moved = float(np.linalg.norm(mcp - self._mcp0)) / palm
        if dt > c.tap_max_s or moved > c.tap_move_max:
            self._phase, self._u = "idle", None       # tap nahi tha: baseline dobara seekho
            return TapInfo()
        if proj > c.tap_recover_ratio * self._e:
            self._phase = "idle"
            return TapInfo(tapped=dt >= c.tap_min_s)
        return TapInfo(dipping=True)
