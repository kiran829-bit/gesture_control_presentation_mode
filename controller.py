"""Main logic: hand landmarks -> OS actions. Camera / MediaPipe / OpenCV window ke bina chalta hai,
isliye poora unit-test ho sakta hai."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, Optional, Tuple

import cv2
import numpy as np

from . import clipboard
from .canvas import BUTTONS, COLORS, CanvasModel, Palette
from .config import Config
from .filters import PointFilter
from .gestures import (
    INDEX_TIP, MIDDLE_TIP, Gesture, GestureClassifier, GestureStabilizer, HoldTrigger,
    PointerTracker, ScrollController, SwipeDetector, TapDetector,
)
from .keyboard_layout import Key, VirtualKeyboard
from .overlay import NullOverlay
from .window_info import active_window_title, is_presentation_window, is_slideshow_window


class Mode(str, Enum):
    NAV = "NAVIGATE"        # scroll, slides, play/stop
    CURSOR = "CURSOR"       # mouse (click, double-click, drag)
    PEN = "PEN"             # app ka apna pen/ink (PPT slideshow, Word Draw tab)
    KEYBOARD = "KEYBOARD"   # virtual keyboard se typing
    CANVAS = "AIR CANVAS"   # camera window mein colored canvas
    SCREEN = "SCREEN DRAW"  # asli screen (Word/PPT ke upar) par colored drawing


MODE_ORDER = [Mode.NAV, Mode.CURSOR, Mode.PEN, Mode.KEYBOARD, Mode.CANVAS, Mode.SCREEN]

MODE_HELP = {
    Mode.NAV: "THUMB UP/DOWN: scroll | SWIPE: next/prev | POINT hold: PLAY | FIST hold: STOP",
    Mode.CURSOR: "POINT: move | TAP: click | 2x TAP: double-click (open) | PINCH: drag | 3 fingers hold: right-click",
    Mode.PEN: "POINT: likho | PEACE: bina likhe move | PALM hold: erase (slideshow)",
    Mode.KEYBOARD: "POINT: key chuno | TAP / PINCH / ruko: type",
    Mode.CANVAS: "POINT: draw | PEACE: move | upar ki patti par ruko: color/tool | 3 fingers hold: next color",
    Mode.SCREEN: "POINT: screen par draw | PEACE: move | patti par ruko: color/tool | 3 fingers hold: next color",
}

BOARD_MODES = (Mode.CANVAS, Mode.SCREEN)


@dataclass
class HandFrame:
    points: np.ndarray      # (21, 3) normalized, display (mirrored) frame ke coords
    aspect: float = 16 / 9  # width / height


@dataclass
class Status:
    mode: Mode = Mode.NAV
    gesture: Gesture = Gesture.NONE
    raw_gesture: Gesture = Gesture.NONE
    paused: bool = False
    progress: Dict[str, float] = field(default_factory=dict)  # hold-ring (UI)
    pointer: Optional[Tuple[float, float]] = None             # camera-frame coords (raw tip / locked)
    board_pointer: Optional[Tuple[float, float]] = None       # canvas/screen coords (0..1)
    hover_key: Optional[Key] = None
    pressed_key: Optional[Key] = None
    palette_hover: Optional[int] = None
    message: str = ""
    drawing: bool = False
    mouse_down: bool = False
    typed: str = ""


class Controller:
    def __init__(self, cfg: Config, io, title_fn: Callable[[], Optional[str]] = active_window_title,
                 overlay=None, send_fn: Optional[Callable] = None):
        self.cfg = cfg
        self.io = io
        self.title_fn = title_fn
        self.overlay = overlay or NullOverlay()
        self.send_fn = send_fn or self._default_send
        self.mode = Mode.NAV
        self.paused = False
        self.screen_w, self.screen_h = io.screen_size()

        self.classifier = GestureClassifier(cfg)
        self.stab = GestureStabilizer(cfg.vote_window, cfg.vote_needed)
        self.scroll = ScrollController(cfg)
        self.swipe = SwipeDetector(cfg)
        self.pointer = PointerTracker(cfg)
        self.tap = TapDetector(cfg)
        self.screen_filter = PointFilter(cfg.pointer_min_cutoff, cfg.pointer_beta)
        self.keyboard = VirtualKeyboard(cfg.keyboard_rect)

        self.palette = Palette()
        self.boards = {
            Mode.CANVAS: CanvasModel(cfg.frame_width / cfg.frame_height, cfg.default_brush),
            Mode.SCREEN: CanvasModel(self.screen_w / self.screen_h, cfg.default_brush),
        }
        self.bg_mode = "white"  # white | black | camera  (sirf CANVAS)

        self.h_mode = HoldTrigger(cfg.hold_mode_s)
        self.h_play = HoldTrigger(cfg.hold_play_s)
        self.h_stop = HoldTrigger(cfg.hold_stop_s)
        self.h_erase = HoldTrigger(cfg.hold_erase_s)
        self.h_rclick = HoldTrigger(cfg.hold_rclick_s)
        self.h_color = HoldTrigger(cfg.color_cycle_hold_s)

        self.slideshow_flag = False   # humne F5 bheja
        self.pen_flag = False         # humne slideshow mein Ctrl+P bheja
        self.typed = ""               # UI ke liye: jo type hua
        self._mouse_down = False
        self._pen_down = False
        self._last_action = -1e9
        self._msg = ""
        self._msg_until = 0.0
        self._async_msg: Optional[str] = None
        self._pinch_prev = False
        self._dwell_key: Optional[Key] = None
        self._dwell_since = 0.0
        self._dwell_fired = False
        self._bk_since: Optional[float] = None
        self._bk_last = 0.0
        self._peace_y: Optional[float] = None
        self._pressed_until = 0.0
        self._pressed_key: Optional[Key] = None
        self._lost_since: Optional[float] = None
        self._pending_tap: Optional[float] = None
        self._tap_key: Optional[Key] = None
        self._tap_was_dipping = False
        self._pal_idx: Optional[int] = None
        self._pal_since = 0.0
        self._pal_fired = False
        self._last_ui = None

    # ------------------------------------------------------------------ helpers
    def _say(self, text: str, now: float, secs: float = 1.6) -> None:
        self._msg, self._msg_until = text, now + secs

    def _cooldown_ok(self, now: float) -> bool:
        return now - self._last_action >= self.cfg.action_cooldown_s

    def _title(self) -> Optional[str]:
        return self.title_fn()

    def _slideshow_active(self) -> bool:
        t = self._title()
        if t is not None and is_slideshow_window(t):
            return True
        return self.slideshow_flag

    def _norm(self, p, now: float) -> Tuple[float, float]:
        """Camera-frame point -> active-region ke andar filtered (0..1) coords."""
        x0, y0, x1, y1 = self.cfg.active_region
        nx = min(max((p[0] - x0) / (x1 - x0), 0.0), 1.0)
        ny = min(max((p[1] - y0) / (y1 - y0), 0.0), 1.0)
        fx, fy = self.screen_filter(nx, ny, now)
        return min(max(fx, 0.0), 1.0), min(max(fy, 0.0), 1.0)

    def _to_screen(self, p, now: float) -> Tuple[int, int]:
        fx, fy = self._norm(p, now)
        return int(fx * (self.screen_w - 1)), int(fy * (self.screen_h - 1))

    def _release_all(self) -> None:
        if self._mouse_down or self._pen_down:
            self.io.mouse_up()
        self._mouse_down = False
        self._pen_down = False
        for b in self.boards.values():
            b.pen_up()

    @property
    def board(self) -> Optional[CanvasModel]:
        return self.boards.get(self.mode)

    def board_visible_in_window(self) -> bool:
        return self.mode == Mode.CANVAS or (self.mode == Mode.SCREEN and not self.overlay.ok)

    def cycle_bg(self) -> str:
        order = ["white", "black", "camera"]
        self.bg_mode = order[(order.index(self.bg_mode) + 1) % 3]
        return self.bg_mode

    # ------------------------------------------------------------------ mode control
    def set_mode(self, mode: Mode, now: float = 0.0) -> None:
        if mode == self.mode:
            return
        self._release_all()
        if self.mode == Mode.PEN and self.pen_flag:
            self.io.hotkey("ctrl", "a")  # PowerPoint: pen band, arrow wapas
            self.pen_flag = False
        if self.mode == Mode.SCREEN:
            self.overlay.hide()
        self.mode = mode
        self.screen_filter.reset()
        self.pointer.reset()
        self.tap.reset()
        for h in (self.h_play, self.h_stop, self.h_erase, self.h_rclick, self.h_color):
            h.reset()
        self.scroll.reset()
        self.swipe.reset()
        self._peace_y = None
        self._pending_tap = None
        self._dwell_key = None
        self._pal_idx = None
        if mode == Mode.PEN and self._slideshow_active():
            self.io.hotkey("ctrl", "p")  # PowerPoint slideshow: pen tool
            self.pen_flag = True
        if mode == Mode.SCREEN:
            if self.overlay.ok:
                self.overlay.show()
                b = self.boards[Mode.SCREEN]
                b.events.append(("redraw",))
                self._last_ui = None
            else:
                self._say(f"SCREEN DRAW: {self.overlay.reason}. Canvas window use ho raha hai", now, 4.0)
                return
        self._say(f"Mode: {mode.value}", now, 2.0)

    def next_mode(self, now: float = 0.0) -> None:
        i = MODE_ORDER.index(self.mode)
        self.set_mode(MODE_ORDER[(i + 1) % len(MODE_ORDER)], now)

    def toggle_pause(self, now: float = 0.0) -> None:
        self.paused = not self.paused
        self._release_all()
        self._say("PAUSED" if self.paused else "RESUMED", now, 2.0)

    # ------------------------------------------------------------------ main update
    def update(self, hand: Optional[HandFrame], now: float) -> Status:
        st = Status(mode=self.mode, paused=self.paused, typed=self.typed)
        if self._async_msg:
            self._say(self._async_msg, now, 3.0)
            self._async_msg = None

        if hand is None:
            # tracking 1-2 frame ke liye ruk sakti hai: tab drag/scroll na toro
            if self._lost_since is None:
                self._lost_since = now
            if now - self._lost_since < self.cfg.lost_grace_s:
                self.scroll.reset()
                st.gesture = self.stab.current
                st.mouse_down = self._mouse_down
                st.drawing = self._pen_down
                return st
            self._on_lost()
            st.gesture = self.stab.push(Gesture.NONE)
            st.message = self._msg if now < self._msg_until else ""
            return st
        self._lost_since = None

        state = self.classifier.classify(hand.points, hand.aspect)
        g = self.stab.push(state.gesture)
        st.raw_gesture, st.gesture = state.gesture, g
        lm = hand.points

        if self.paused:
            self._release_all()
            st.message = "PAUSED (p dabao)"
            return st

        # --- global: ROCK sign hold => agla mode ---
        fired, prog = self.h_mode.update(g == Gesture.ROCK, now)
        st.progress["mode"] = prog
        if fired:
            self.next_mode(now)
            st.mode = self.mode
            return self._finish(st, now)

        handler = {
            Mode.NAV: self._nav, Mode.CURSOR: self._cursor, Mode.PEN: self._pen,
            Mode.KEYBOARD: self._keyboard, Mode.CANVAS: self._draw, Mode.SCREEN: self._draw,
        }[self.mode]
        handler(lm, state, g, hand.aspect, now, st)
        return self._finish(st, now)

    def _finish(self, st: Status, now: float) -> Status:
        st.message = self._msg if now < self._msg_until else ""
        st.mouse_down = self._mouse_down
        st.drawing = self._pen_down or (self.board is not None and self.board._cur is not None)
        st.typed = self.typed
        if self._pressed_key is not None and now < self._pressed_until:
            st.pressed_key = self._pressed_key
        return st

    def _on_lost(self) -> None:
        self._release_all()
        self.scroll.reset()
        self.swipe.reset()
        self.classifier.reset()
        self.pointer.reset()
        self.tap.reset()
        self.screen_filter.reset()
        for h in (self.h_play, self.h_stop, self.h_erase, self.h_rclick, self.h_mode, self.h_color):
            h.reset()
        self._bk_since = None
        self._peace_y = None
        self._dwell_key = None
        self._pinch_prev = False
        self._pending_tap = None
        self._tap_key = None
        self._tap_was_dipping = False
        self._pal_idx = None

    # ------------------------------------------------------------------ NAV mode
    def _nav(self, lm, state, g, aspect, now, st: Status) -> None:
        c = self.cfg

        # 1) scroll: thumb up / down (hold => dheere dheere tez)
        direction = 1 if g == Gesture.THUMB_UP else -1 if g == Gesture.THUMB_DOWN else 0
        notches = self.scroll.update(direction, now)
        if notches:
            self.io.scroll(notches)

        # 2) swipe: khula haath left/right => next/prev page/slide
        wrist = lm[0]
        sw = self.swipe.update(float(wrist[0]), float(wrist[1]), g == Gesture.OPEN_PALM, now)
        if sw:
            next_dir = "left" if c.swipe_left_is_next else "right"
            key = "pagedown" if sw == next_dir else "pageup"
            self.io.press(key)
            self._say("NEXT >>" if key == "pagedown" else "<< PREVIOUS", now)

        # 3) play: ungli (POINT) hold => slideshow start (F5)
        fired, prog = self.h_play.update(g == Gesture.POINT, now)
        st.progress["play"] = prog
        if fired and self._cooldown_ok(now):
            title = self._title()
            if c.play_requires_presentation_window and not is_presentation_window(title):
                self._say("Play: pehle PowerPoint/Slides window active karo", now, 2.5)
            elif self._slideshow_active():
                self._say("Slideshow already chal raha hai", now)
            else:
                self.io.press("f5")
                self.slideshow_flag = True
                self._last_action = now
                self._say("PLAY (F5)", now)

        # 4) stop: poori mutthi band (FIST) hold => slideshow stop (Esc)
        fired, prog = self.h_stop.update(g == Gesture.FIST, now)
        st.progress["stop"] = prog
        if fired and self._cooldown_ok(now):
            title = self._title()
            if title is not None and not (self._slideshow_active() or is_presentation_window(title)):
                self._say("Stop: yahan slideshow nahi chal raha", now)
            else:
                self.io.press("esc")
                self.slideshow_flag = False
                self._last_action = now
                self._say("STOP (Esc)", now)

    # ------------------------------------------------------------------ CURSOR mode
    def _cursor(self, lm, state, g, aspect, now, st: Status) -> None:
        c = self.cfg
        tap = self.tap.update(lm, aspect, state.fingers, now)
        lock = state.pinch or tap.dipping            # click ke dauran pointer na hile
        moving = g in (Gesture.POINT, Gesture.PINCH) or tap.dipping

        if moving:
            p = self.pointer.update(lm, lock, now)
            sx, sy = self._to_screen(p, now)
            self.io.move_to(sx, sy)
            st.pointer = (float(p[0]), float(p[1]))

        # click / drag: pinch dabi => mouse down, chhodi => mouse up
        want_down = g == Gesture.PINCH
        if want_down and not self._mouse_down:
            self.io.mouse_down()
            self._mouse_down = True
        elif not want_down and self._mouse_down:
            self.io.mouse_up()
            self._mouse_down = False

        # air tap: 1 tap = click, 2 tap (0.55s ke andar) = double click (file/folder open)
        if tap.tapped and not self._mouse_down:
            if self._pending_tap is not None and now - self._pending_tap <= c.double_tap_window_s:
                self._pending_tap = None
                self.io.double_click()
                self._say("DOUBLE CLICK (open)", now)
            else:
                self._pending_tap = now
        if self._pending_tap is not None and now - self._pending_tap > c.double_tap_window_s:
            self._pending_tap = None
            self.io.click()
            self._say("CLICK", now, 0.8)
        if self._pending_tap is not None:
            st.progress["tap"] = 0.5

        # 2 ungli (PEACE) upar/neeche => trackpad jaisa scroll
        if g == Gesture.PEACE:
            y = float((lm[INDEX_TIP][1] + lm[MIDDLE_TIP][1]) / 2)
            if self._peace_y is not None:
                self.io.scroll((self._peace_y - y) * c.peace_scroll_gain)  # haath upar => scroll up
            self._peace_y = y
        else:
            self._peace_y = None

        # 3 ungliyan hold => right click
        fired, prog = self.h_rclick.update(g == Gesture.THREE, now)
        st.progress["rclick"] = prog
        if fired:
            self.io.click("right")
            self._say("RIGHT CLICK", now)

    # ------------------------------------------------------------------ PEN mode
    def _pen(self, lm, state, g, aspect, now, st: Status) -> None:
        if g in (Gesture.POINT, Gesture.PEACE):
            tip = lm[INDEX_TIP][:2]
            sx, sy = self._to_screen(np.asarray(tip, dtype=float), now)
            self.io.move_to(sx, sy)
            st.pointer = (float(tip[0]), float(tip[1]))
        else:
            self.screen_filter.reset()

        want_down = g == Gesture.POINT
        if want_down and not self._pen_down:
            self.io.mouse_down()
            self._pen_down = True
        elif not want_down and self._pen_down:
            self.io.mouse_up()
            self._pen_down = False

        # khula haath hold => annotations erase (sirf slideshow mein, warna 'e' document mein type ho jata)
        fired, prog = self.h_erase.update(g == Gesture.OPEN_PALM, now)
        st.progress["erase"] = prog
        if fired:
            if self._slideshow_active():
                self.io.press("e")
                self._say("ERASE ink", now)
            else:
                self._say("Erase sirf slideshow mein", now)

    # ------------------------------------------------------------------ KEYBOARD mode
    def _keyboard(self, lm, state, g, aspect, now, st: Status) -> None:
        c = self.cfg
        kb = self.keyboard
        tap = self.tap.update(lm, aspect, state.fingers, now)
        lock = state.pinch or tap.dipping
        active = g in (Gesture.POINT, Gesture.PINCH) or tap.dipping

        hover: Optional[Key] = None
        if active:
            p = self.pointer.update(lm, lock, now)
            st.pointer = (float(p[0]), float(p[1]))
            hover = kb.key_at(float(p[0]), float(p[1]))
        st.hover_key = hover

        # --- air tap = key press (dip shuru hone par jo key thi, wahi dabti hai) ---
        if tap.dipping and not self._tap_was_dipping:
            self._tap_key = hover
        self._tap_was_dipping = tap.dipping
        if tap.tapped and self._tap_key is not None:
            self._press(self._tap_key, now)
            self._tap_key = None

        # --- pinch = key press (rising edge) ---
        pinch_now = g == Gesture.PINCH
        if pinch_now and not self._pinch_prev:
            if hover is not None:  # pointer pehle se pinch-safe (knuckle + locked offset)
                self._press(hover, now)
                self._bk_since = now if hover.value == "@BKSP" else None
                self._bk_last = now
        elif pinch_now and self._bk_since is not None and hover is not None and hover.value == "@BKSP":
            if (now - self._bk_since > c.backspace_repeat_delay_s
                    and now - self._bk_last > c.backspace_repeat_rate_s):
                self._press(hover, now)   # BKSP dabaye rakho => repeat
                self._bk_last = now
        if not pinch_now:
            self._bk_since = None
        self._pinch_prev = pinch_now

        # --- dwell: key par ruko => type (har hover par ek hi baar) ---
        if c.dwell_typing and g == Gesture.POINT and not lock and hover is not None:
            if hover is not self._dwell_key:
                self._dwell_key, self._dwell_since, self._dwell_fired = hover, now, False
            elif not self._dwell_fired:
                prog = (now - self._dwell_since) / c.dwell_time_s
                st.progress["dwell"] = min(prog, 1.0)
                if prog >= 1.0:
                    self._dwell_fired = True
                    self._press(hover, now)
        elif not (g == Gesture.POINT and hover is not None and hover is self._dwell_key):
            self._dwell_key = None

    def _press(self, key: Key, now: float) -> None:
        what = self.keyboard.press(key, self.io)
        self._pressed_key = key
        self._pressed_until = now + 0.18
        if what == "BACKSPACE":
            self.typed = self.typed[:-1]
        elif what == "SPACE":
            self.typed = (self.typed + " ")[-50:]
        elif what == "ENTER":
            self.typed = (self.typed + "/")[-50:]
        elif len(what) == 1:
            self.typed = (self.typed + what)[-50:]
        self._say(f"typed: {what}", now, 0.8)

    # ------------------------------------------------------------------ CANVAS / SCREEN modes
    def _draw(self, lm, state, g, aspect, now, st: Status) -> None:
        mode = self.mode
        board = self.boards[mode]
        c = self.cfg
        active = g in (Gesture.POINT, Gesture.PEACE)

        if active:
            tip = lm[INDEX_TIP][:2]
            fx, fy = self._norm(tip, now)
            st.pointer = (float(tip[0]), float(tip[1]))
            st.board_pointer = (fx, fy)
            idx = self.palette.hit(fx, fy)
            if idx is not None:
                board.pen_up()
                st.palette_hover = idx
                self._palette_dwell(idx, board, now, st)
            else:
                self._pal_idx = None
                if g == Gesture.POINT:
                    board.draw(fx, fy)
                else:
                    board.pen_up()
        else:
            board.pen_up()
            self.screen_filter.reset()
            self._pal_idx = None

        # 3 ungliyan hold => agla color
        fired, prog = self.h_color.update(g == Gesture.THREE, now)
        st.progress["color"] = prog
        if fired:
            board.cycle_color()
            self._say(f"Color: {board.color_name}", now)

        events = board.pop_events()
        if mode == Mode.SCREEN and self.overlay.ok:
            redraw = any(e[0] == "redraw" for e in events)
            ui = {
                "tool": board.tool, "color_idx": board.color_idx, "hover": st.palette_hover,
                "pointer": st.board_pointer, "drawing": board._cur is not None,
            }
            key = (board.tool, board.color_idx, st.palette_hover,
                   None if st.board_pointer is None else (round(st.board_pointer[0], 3), round(st.board_pointer[1], 3)),
                   ui["drawing"])
            if events or key != self._last_ui:
                self.overlay.push(events, list(board.strokes) if redraw else None, ui)
                self._last_ui = key

    def _palette_dwell(self, idx: int, board: CanvasModel, now: float, st: Status) -> None:
        if idx != self._pal_idx:
            self._pal_idx, self._pal_since, self._pal_fired = idx, now, False
            return
        if self._pal_fired:
            return
        prog = (now - self._pal_since) / self.cfg.palette_dwell_s
        st.progress["palette"] = min(prog, 1.0)
        if prog >= 1.0:
            self._pal_fired = True
            self._palette_action(idx, board, now)

    def _palette_action(self, idx: int, board: CanvasModel, now: float) -> None:
        label, kind, arg = BUTTONS[idx]
        if kind == "color":
            board.set_color(arg)
            self._say(f"Color: {label}", now)
        elif kind == "eraser":
            board.set_eraser()
            self._say("ERASER (stroke par ungli phiro)", now)
        elif kind == "thin":
            board.thinner()
            self._say(f"Brush: {board.width:.0f}", now)
        elif kind == "thick":
            board.thicker()
            self._say(f"Brush: {board.width:.0f}", now)
        elif kind == "undo":
            self._say("UNDO" if board.undo() else "Undo ke liye kuch nahi", now)
        elif kind == "clear":
            board.clear()
            self._say("CLEAR (UNDO se wapas aa sakta hai)", now)
        elif kind == "save":
            path = self._export(board, now)
            if path:
                self._say(f"Saved: {os.path.basename(path)}", now, 3.0)
        elif kind == "send":
            path = self._export(board, now)
            if path:
                self._say("SEND: document mein paste ho raha hai...", now, 3.0)
                self.send_fn(path, self.io)

    def _export(self, board: CanvasModel, now: float) -> Optional[str]:
        img = board.export_image()
        if img is None:
            self._say("Canvas khali hai - pehle kuch likho", now)
            return None
        os.makedirs(self.cfg.canvas_dir, exist_ok=True)
        path = os.path.join(self.cfg.canvas_dir, time.strftime("canvas_%Y%m%d_%H%M%S.png"))
        cv2.imwrite(path, img)
        return path

    def save_current(self, now: float = 0.0) -> Optional[str]:
        """Keyboard shortcut ('s') ke liye."""
        b = self.board
        if b is None:
            self._say("Save: CANVAS/SCREEN mode mein", now)
            return None
        path = self._export(b, now)
        if path:
            self._say(f"Saved: {os.path.basename(path)}", now, 3.0)
        return path

    def _default_send(self, path: str, io) -> None:
        """Image clipboard par copy karo, phir Ctrl+V (background thread - UI na atke)."""
        def work():
            if clipboard.copy_image(path):
                io.hotkey("command" if self.cfg.is_mac else "ctrl", "v")
                self._async_msg = "Document mein paste ho gaya (Ctrl+V)"
            else:
                self._async_msg = f"Clipboard copy nahi hui. Image saved: {os.path.basename(path)}"

        threading.Thread(target=work, daemon=True).start()
