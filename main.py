#!/usr/bin/env python3
"""Gesture Control - hand gestures se Word / PPT / Excel / PDF / browser control karo.

Chalane ka tareeqa:   python main.py
Sirf test (asli mouse/keyboard nahi):   python main.py --dry-run
"""

import argparse

from gesturectl.config import Config
from gesturectl.controller import Mode


def parse_args():
    ap = argparse.ArgumentParser(description="Hand gesture presentation / document controller")
    ap.add_argument("--camera", type=int, default=0, help="camera index (default 0)")
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--height", type=int, default=540)
    ap.add_argument("--no-mirror", action="store_true", help="frame mirror band karo")
    ap.add_argument("--mode", choices=["nav", "cursor", "pen", "keyboard", "canvas", "screen"], default="nav")
    ap.add_argument("--dry-run", action="store_true", help="OS input bhejne ke bajaye sirf dikhao")
    ap.add_argument("--no-dwell", action="store_true", help="keyboard: ruk kar type band (sirf tap/pinch)")
    ap.add_argument("--no-overlay", action="store_true", help="SCREEN mode: screen overlay band, canvas window use ho")
    ap.add_argument("--no-tap", action="store_true", help="ungli ka air-tap click band (sirf pinch)")
    ap.add_argument("--invert-scroll", action="store_true", help="scroll direction ulta")
    ap.add_argument("--hands", type=int, default=1, choices=[1, 2], help="track karne wale haath")
    ap.add_argument("--model", default=None, help="hand_landmarker.task ka path (optional)")
    ap.add_argument("--allow-any-window", action="store_true",
                    help="F5/Esc kisi bhi window mein bhejo (presentation check band)")
    return ap.parse_args()


def main():
    a = parse_args()
    cfg = Config(camera_index=a.camera, frame_width=a.width, frame_height=a.height,
                 mirror=not a.no_mirror, dwell_typing=not a.no_dwell, screen_overlay=not a.no_overlay, tap_enabled=not a.no_tap, scroll_invert=a.invert_scroll,
                 num_hands=a.hands,
                 play_requires_presentation_window=not a.allow_any_window)
    if a.model:
        cfg.model_path = a.model

    from gesturectl.app import run  # heavy imports (cv2, mediapipe) yahan

    run(cfg, dry_run=a.dry_run, start_mode={"nav": Mode.NAV, "cursor": Mode.CURSOR,
                                            "pen": Mode.PEN, "keyboard": Mode.KEYBOARD,
                                            "canvas": Mode.CANVAS, "screen": Mode.SCREEN}[a.mode])


if __name__ == "__main__":
    main()
