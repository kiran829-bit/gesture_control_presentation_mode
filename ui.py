"""Camera window par overlay: skeleton, mode, gesture, progress rings, virtual keyboard."""

from __future__ import annotations

import cv2
import numpy as np

from .canvas import BUTTONS, COLORS
from .controller import MODE_HELP, Mode, Status
from .hand_tracker import HAND_CONNECTIONS

FONT = cv2.FONT_HERSHEY_SIMPLEX
MODE_COLORS = {
    Mode.NAV: (255, 170, 60),
    Mode.CURSOR: (80, 220, 120),
    Mode.PEN: (60, 120, 255),
    Mode.KEYBOARD: (220, 120, 255),
    Mode.CANVAS: (40, 200, 255),
    Mode.SCREEN: (60, 60, 255),
}


def _text(img, s, org, scale=0.6, color=(255, 255, 255), thick=1, shadow=True):
    if shadow:
        cv2.putText(img, s, (org[0] + 1, org[1] + 1), FONT, scale, (0, 0, 0), thick + 2, cv2.LINE_AA)
    cv2.putText(img, s, org, FONT, scale, color, thick, cv2.LINE_AA)


def draw_skeleton(img, lm, color=(255, 255, 255)):
    h, w = img.shape[:2]
    pts = [(int(x * w), int(y * h)) for x, y, *_ in lm]
    for a, b in HAND_CONNECTIONS:
        cv2.line(img, pts[a], pts[b], color, 2, cv2.LINE_AA)
    for p in pts:
        cv2.circle(img, p, 3, (0, 200, 255), -1, cv2.LINE_AA)


def draw_keyboard(img, kb, st: Status):
    h, w = img.shape[:2]
    overlay = img.copy()
    for k in kb.keys:
        x0, y0, x1, y1 = k.rect
        p0, p1 = (int(x0 * w), int(y0 * h)), (int(x1 * w), int(y1 * h))
        hot = st.hover_key is k
        flash = st.pressed_key is k
        col = (0, 200, 90) if flash else (255, 190, 80) if hot else (60, 60, 60)
        cv2.rectangle(overlay, p0, p1, col, -1)
    cv2.addWeighted(overlay, 0.55, img, 0.45, 0, img)
    for k in kb.keys:
        x0, y0, x1, y1 = k.rect
        p0, p1 = (int(x0 * w), int(y0 * h)), (int(x1 * w), int(y1 * h))
        cv2.rectangle(img, p0, p1, (200, 200, 200), 1)
        label = kb.display_label(k)
        scale = 0.5 if len(label) > 1 else 0.7
        (tw, th), _ = cv2.getTextSize(label, FONT, scale, 1)
        cx, cy = (p0[0] + p1[0]) // 2, (p0[1] + p1[1]) // 2
        _text(img, label, (cx - tw // 2, cy + th // 2), scale, shadow=False)


def compose_board(frame, ctrl):
    """CANVAS mode: camera frame ki jagah white/black board (ya camera ke upar) par strokes."""
    h, w = frame.shape[:2]
    if ctrl.bg_mode == "camera":
        bg = frame
    else:
        bg = np.full((h, w, 3), 255 if ctrl.bg_mode == "white" else 0, np.uint8)
    return ctrl.board.render(w, h, bg)


def draw_palette(img, palette, board, st: Status):
    h, w = img.shape[:2]
    for i, (label, kind, arg) in enumerate(BUTTONS):
        x0, y0, x1, y1 = palette.rects[i]
        p0, p1 = (int(x0 * w), int(y0 * h)), (int(x1 * w), int(y1 * h))
        fill = COLORS[arg][1] if kind == "color" else (60, 60, 60)
        active = (kind == "color" and board.tool == "pen" and board.color_idx == arg) or \
                 (kind == "eraser" and board.tool == "eraser")
        cv2.rectangle(img, p0, p1, fill, -1)
        edge = (255, 255, 255) if active else (0, 230, 255) if st.palette_hover == i else (120, 120, 120)
        cv2.rectangle(img, p0, p1, edge, 3 if (active or st.palette_hover == i) else 1)
        dark = kind == "color" and label in ("YELLOW",)
        (tw, th), _ = cv2.getTextSize(label, FONT, 0.45, 1)
        cv2.putText(img, label, ((p0[0] + p1[0] - tw) // 2, (p0[1] + p1[1] + th) // 2), FONT, 0.45,
                    (0, 0, 0) if dark else (255, 255, 255), 1, cv2.LINE_AA)
    _text(img, f"brush {board.width:.0f}", (int(0.03 * w), int(0.215 * h)), 0.45, (60, 60, 60) if False else (255, 255, 255))


def draw_ring(img, center, radius, frac, color):
    cv2.ellipse(img, center, (radius, radius), -90, 0, 360, (70, 70, 70), 4, cv2.LINE_AA)
    cv2.ellipse(img, center, (radius, radius), -90, 0, int(360 * frac), color, 4, cv2.LINE_AA)


def draw_ui(img, st: Status, lm, ctrl, fps: float, cfg, show_help: bool = True, target=None):
    keyboard = ctrl.keyboard
    h, w = img.shape[:2]
    col = MODE_COLORS[st.mode]
    if ctrl.board_visible_in_window():
        draw_palette(img, ctrl.palette, ctrl.board, st)
        if st.board_pointer is not None:
            c = (int(st.board_pointer[0] * w), int(st.board_pointer[1] * h))
            cv2.circle(img, c, 9, (0, 0, 255) if st.drawing else (255, 0, 255), 2, cv2.LINE_AA)

    if st.mode in (Mode.CURSOR, Mode.PEN):
        x0, y0, x1, y1 = cfg.active_region
        cv2.rectangle(img, (int(x0 * w), int(y0 * h)), (int(x1 * w), int(y1 * h)), col, 1)
    if st.mode == Mode.KEYBOARD:
        draw_keyboard(img, keyboard, st)
    if lm is not None:
        draw_skeleton(img, lm)
    if st.pointer is not None:
        c = (int(st.pointer[0] * w), int(st.pointer[1] * h))
        cv2.circle(img, c, 10, (0, 0, 255) if (st.mouse_down or st.drawing) else col, 2, cv2.LINE_AA)

    # top bar
    cv2.rectangle(img, (0, 0), (w, 38), (20, 20, 20), -1)
    _text(img, f"MODE: {st.mode.value}", (10, 26), 0.7, col, 2, shadow=False)
    _text(img, f"{st.gesture.value}", (260, 26), 0.6, (255, 255, 255), 1, shadow=False)
    _text(img, f"{fps:4.0f} FPS", (w - 90, 26), 0.55, (180, 180, 180), 1, shadow=False)
    if st.paused:
        _text(img, "PAUSED", (w // 2 - 40, 26), 0.7, (0, 0, 255), 2, shadow=False)

    # hold progress rings
    labels = {"mode": "MODE", "play": "PLAY", "stop": "STOP", "erase": "ERASE", "rclick": "R-CLICK",
              "dwell": "TYPE", "tap": "TAP", "color": "COLOR", "palette": "SELECT"}
    x = 30
    for key, frac in st.progress.items():
        if 0.0 < frac < 1.0:
            ry = 80 if not ctrl.board_visible_in_window() else int(h * 0.33)
            draw_ring(img, (x, ry), 18, frac, col)
            _text(img, labels.get(key, key), (x - 22, ry + 38), 0.4)
            x += 70

    if st.mode == Mode.KEYBOARD:
        _text(img, f"typing into: {target or '??? (pehle document par click karo)'}"[:70], (10, 100), 0.5,
              (0, 255, 255) if target else (0, 120, 255))
        _text(img, "typed: " + (st.typed or ""), (10, 122), 0.55, (255, 255, 255))

    if st.message:
        (tw, _), _ = cv2.getTextSize(st.message, FONT, 0.9, 2)
        my = 80 if not ctrl.board_visible_in_window() else int(h * 0.30)
        _text(img, st.message, ((w - tw) // 2, my), 0.9, (0, 160, 255) if ctrl.bg_mode == "white" and ctrl.board_visible_in_window() else (0, 255, 255), 2)

    if show_help:
        # keyboard mode mein neeche jagah nahi, help upar dikhao
        y1, y2 = (h - 32, h - 12) if st.mode != Mode.KEYBOARD else (58, 78)
        _text(img, "keys: 1-6 modes | p pause | h help | q quit | s save | b bg | ROCK hold = next mode",
              (10, y1), 0.42, (170, 170, 170))
        _text(img, MODE_HELP[st.mode], (10, y2), 0.45, (230, 230, 230))
    return img
