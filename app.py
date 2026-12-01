"""Application loop: camera -> hand tracking -> controller -> window."""

from __future__ import annotations

import time
from typing import Optional

import cv2

from .camera import Camera
from .canvas import Palette
from .config import Config
from .controller import MODE_ORDER, Controller, HandFrame, Mode
from .hand_tracker import HandTracker
from .input_backend import FocusedBackend, make_backend
from .overlay import NullOverlay, ScreenOverlay
from .ui import compose_board, draw_ui
from .window_info import FocusGuard

WINDOW = "Gesture Control  (q = quit)"


def run(cfg: Config, dry_run: bool = False, start_mode: Mode = Mode.NAV, headless: bool = False) -> None:
    raw_io = make_backend(dry_run, cfg.is_windows)
    guard = FocusGuard("Gesture Control")
    io = FocusedBackend(raw_io, guard)         # keys se pehle focus asli window par
    sw, sh = raw_io.screen_size()
    palette = Palette()
    overlay = ScreenOverlay(sw, sh, palette) if (cfg.screen_overlay and not dry_run) else NullOverlay()
    ctrl = Controller(cfg, io, title_fn=guard.target_title, overlay=overlay)
    ctrl.palette = palette
    ctrl.set_mode(start_mode)
    tracker = HandTracker(cfg)
    cam = Camera(cfg.camera_index, cfg.frame_width, cfg.frame_height)
    print(f"[ok] Tracker: {tracker.backend} | Screen: {sw}x{sh} | "
          f"{'DRY-RUN (asli mouse/keyboard nahi chalega)' if dry_run else 'LIVE'} | "
          f"screen-overlay: {'ON' if overlay.ok else 'OFF (' + overlay.reason + ')'}")
    print("[ok] Camera window mein q dabao band karne ke liye. p = pause.")
    print("[tip] Pehle us document par ek baar click karo jismein likhna hai; "
          "baqi focus khud wapas ho jata hai.")

    if not headless:
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(WINDOW, 640, 360)
        try:
            cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)
        except cv2.error:
            pass

    show_help = True
    seq = -1
    fps, t_prev = 0.0, time.monotonic()
    try:
        while True:
            seq, frame = cam.read(seq)
            if frame is None:
                continue
            if cfg.mirror:
                frame = cv2.flip(frame, 1)
            h, w = frame.shape[:2]

            guard.note()
            hands = tracker.process(frame)
            now = time.monotonic()
            hand: Optional[HandFrame] = HandFrame(hands[0], w / h) if hands else None
            st = ctrl.update(hand, now)

            fps = 0.9 * fps + 0.1 / max(now - t_prev, 1e-3)
            t_prev = now

            if headless:
                continue
            if ctrl.board_visible_in_window():
                frame = compose_board(frame, ctrl)
            draw_ui(frame, st, hand.points if hand else None, ctrl, fps, cfg, show_help, guard.target_title())
            cv2.imshow(WINDOW, frame)
            k = cv2.waitKey(1) & 0xFF
            if k in (ord("q"), 27):
                break
            if k == ord("p"):
                ctrl.toggle_pause(now)
            elif k == ord("h"):
                show_help = not show_help
            elif k in [ord(str(i + 1)) for i in range(len(MODE_ORDER))]:
                ctrl.set_mode(MODE_ORDER[k - ord("1")], now)
            elif k == ord("s"):
                ctrl.save_current(now)
            elif k == ord("b"):
                ctrl._say(f"Background: {ctrl.cycle_bg()}", now)
            elif k == ord("c") and ctrl.board is not None:
                ctrl.board.clear()
            elif k == ord("u") and ctrl.board is not None:
                ctrl.board.undo()
            if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                break
    except KeyboardInterrupt:
        pass
    finally:
        ctrl._release_all()
        overlay.close()
        cam.release()
        tracker.close()
        cv2.destroyAllWindows()
        print("[bye] band.")
