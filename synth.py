"""Synthetic hand generator: 21 MediaPipe-style landmarks, 3D finger bending
(camera ki taraf curl) ko 2D mein project karke. Rotation, scale, noise support."""

from __future__ import annotations

import math
from typing import Optional

import numpy as np

ASPECT = 16 / 9

# canonical hand: wrist (0,0), palm size 1, y up
_MCP = {"index": (0.32, 0.95), "middle": (0.0, 1.0), "ring": (-0.30, 0.95), "pinky": (-0.58, 0.85)}
_SEG = {"index": (0.45, 0.28, 0.22), "middle": (0.50, 0.31, 0.23),
        "ring": (0.46, 0.29, 0.22), "pinky": (0.36, 0.20, 0.19)}
_BASE = {"index": 5, "middle": 9, "ring": 13, "pinky": 17}

_THUMB = {
    "tucked": [(0.30, 0.20), (0.42, 0.40), (0.30, 0.62), (0.15, 0.72)],
    "out":    [(0.30, 0.20), (0.52, 0.42), (0.78, 0.52), (1.00, 0.60)],
    "side":   [(0.30, 0.20), (0.45, 0.40), (0.55, 0.62), (0.60, 0.82)],  # khula haath, thumb saath
}

TIP_RISE = 0.95  # POINT mein index tip MCP se kitna upar (palm ke hisaab se)


def _finger(name: str, curl: float):
    mx, my = _MCP[name]
    s1, s2, s3 = _SEG[name]
    a1 = math.radians(80 * curl)
    a2 = a1 + math.radians(100 * curl)
    a3 = a2 + math.radians(60 * curl)
    pip = (mx, my + s1 * math.cos(a1))
    dip = (mx, pip[1] + s2 * math.cos(a2))
    tip = (mx, dip[1] + s3 * math.cos(a3))
    return [(mx, my), pip, dip, tip]


def make_hand(fingers: str = "0000", thumb: str = "tucked", rot_deg: float = 0.0,
              scale: float = 0.22, mcp_at=(0.5, 0.6), pinch: bool = False,
              noise: float = 0.0, rng: Optional[np.random.Generator] = None,
              aspect: float = ASPECT, index_curl: Optional[float] = None,
              index_rot_deg: float = 0.0) -> np.ndarray:
    """fingers: 4 chars index,middle,ring,pinky: '1' khula, '0' band.
    mcp_at: index MCP (normalized frame coords) kahan ho."""
    pts = [None] * 21
    pts[0] = (0.0, 0.0)
    for i, name in enumerate(("index", "middle", "ring", "pinky")):
        curl = 0.0 if fingers[i] == "1" else 1.0
        if pinch and name == "index":
            curl = 0.4
        if index_curl is not None and name == "index":
            curl = index_curl
        for k, p in enumerate(_finger(name, curl)):
            pts[_BASE[name] + k] = p
    if index_rot_deg:  # index ungli knuckle ke gird in-plane ghumao (neeche jhukna)
        rr = math.radians(index_rot_deg)
        R = np.array([[math.cos(rr), -math.sin(rr)], [math.sin(rr), math.cos(rr)]])
        base = np.array(pts[5])
        for k in (6, 7, 8):
            pts[k] = tuple(base + R @ (np.array(pts[k]) - base))
    th = list(_THUMB[thumb])
    if pinch:
        tip = pts[8]
        t = (tip[0] + 0.04, tip[1] - 0.02)
        c = th[0]
        th = [c, (c[0] + (t[0] - c[0]) * 0.35, c[1] + (t[1] - c[1]) * 0.35),
              (c[0] + (t[0] - c[0]) * 0.7, c[1] + (t[1] - c[1]) * 0.7), t]
    pts[1:5] = th

    a = np.array(pts, dtype=float)
    r = math.radians(rot_deg)
    rot = np.array([[math.cos(r), -math.sin(r)], [math.sin(r), math.cos(r)]])
    a = a @ rot.T
    # canonical (y up) -> normalized image (y down), index MCP ko mcp_at par rakho
    out = np.zeros((21, 3))
    out[:, 0] = a[:, 0] * scale / aspect
    out[:, 1] = -a[:, 1] * scale
    out[:, 0] += mcp_at[0] - out[5, 0]
    out[:, 1] += mcp_at[1] - out[5, 1]
    if noise:
        rng = rng or np.random.default_rng(0)
        out[:, :2] += rng.normal(0, noise, size=(21, 2))
    return out


# gesture -> hand parameters
RECIPES = {
    "FIST": dict(fingers="0000", thumb="tucked"),
    "OPEN_PALM": dict(fingers="1111", thumb="side"),
    "POINT": dict(fingers="1000", thumb="tucked"),
    "PEACE": dict(fingers="1100", thumb="tucked"),
    "THREE": dict(fingers="1110", thumb="tucked"),
    "ROCK": dict(fingers="1001", thumb="tucked"),
    "PINCH": dict(fingers="0111", thumb="tucked", pinch=True),
}


def hand(gesture: str, **kw) -> np.ndarray:
    if gesture == "THUMB_UP":
        base = dict(fingers="0000", thumb="out", rot_deg=90)
    elif gesture == "THUMB_DOWN":
        base = dict(fingers="0000", thumb="out", rot_deg=-90)
    else:
        base = dict(RECIPES[gesture])
    base.update(kw)
    return make_hand(**base)


def hand_with_tip_at(gesture: str, tip_xy, **kw) -> np.ndarray:
    """Hand jiska index tip (POINT jaisa upright hand mein) tip_xy par ho."""
    scale = kw.get("scale", 0.22)
    mcp = (tip_xy[0], tip_xy[1] + TIP_RISE * scale)
    return hand(gesture, mcp_at=mcp, **kw)
