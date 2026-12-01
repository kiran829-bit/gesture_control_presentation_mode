"""Saari settings ek jagah. Agar koi gesture galat detect ho ya kaam slow/fast lage
to yahin se values tune karo (README mein "Tuning" section dekho)."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)


@dataclass
class Config:
    # ---------------- camera ----------------
    camera_index: int = 0
    frame_width: int = 960
    frame_height: int = 540
    mirror: bool = True  # selfie view: haath right le jao to screen par bhi right

    # ---------------- MediaPipe ----------------
    num_hands: int = 1
    detection_conf: float = 0.6
    presence_conf: float = 0.6
    tracking_conf: float = 0.6
    model_path: str = os.path.join(BASE_DIR, "models", "hand_landmarker.task")
    model_url: str = MODEL_URL

    # ---------------- gesture geometry (palm-size ke hisab se, scale-free) ----------------
    finger_ext_ratio: float = 1.10   # dist(tip,wrist)/dist(pip,wrist) isse zyada => finger khula
    thumb_ext_ratio: float = 1.00    # dist(thumb_tip, pinky_mcp)/palm isse zyada => thumb khula
    thumb_min_len: float = 0.45      # thumb up/down ke liye thumb ki min length (palm ka hissa)
    thumb_vertical_tol: float = 1.2  # |dx| <= tol*|dy|  (~50 degree) => thumb "seedha" up/down
    pinch_on: float = 0.33           # thumb-index tip distance/palm isse kam => pinch shuru
    pinch_off: float = 0.50          # isse zyada => pinch khatam (hysteresis)
    pinch_min_reach: float = 1.00    # pinch tabhi jab thumb tip wrist se itna door ho (fist != pinch)
    vote_window: int = 6             # gesture stabilizer: last N frames
    vote_needed: int = 4             # itne frames same gesture => confirm

    # ---------------- timings (seconds) ----------------
    hold_play_s: float = 0.7         # POINT (ungli) hold => slideshow play
    hold_stop_s: float = 0.7         # FIST (band mutthi) hold => slideshow stop
    hold_mode_s: float = 1.0         # ROCK sign hold => next mode
    hold_erase_s: float = 1.0        # OPEN PALM hold (pen mode) => annotations erase
    hold_rclick_s: float = 0.6       # THREE fingers hold (cursor mode) => right click
    action_cooldown_s: float = 1.0   # ek hi action dobara itni der baad
    lost_grace_s: float = 0.25       # haath itni der ghayab ho to bhi drag/pen na tootay

    # ---------------- scroll ----------------
    scroll_base_speed: float = 5.0   # notches/second shuru mein
    scroll_max_mult: float = 4.0     # lambi der hold par speed itni guna tak badhti hai
    scroll_ramp_s: float = 1.6       # kitni der mein max speed tak pohnche
    scroll_invert: bool = False      # True kar do agar direction ulta lage
    peace_scroll_gain: float = 28.0  # cursor mode: 2 ungli upar/neeche = trackpad scroll

    # ---------------- swipe (slide / page change) ----------------
    swipe_window_s: float = 0.40
    swipe_min_dx: float = 0.26       # frame-width ka hissa
    swipe_max_dy: float = 0.18       # itna se zyada vertical movement => swipe nahi
    swipe_cooldown_s: float = 0.9
    swipe_left_is_next: bool = True  # haath left le jao => next page/slide

    # ---------------- cursor / pen ----------------
    # active region: camera frame ka woh hissa jo poori screen ko cover karta hai
    active_region: tuple = (0.18, 0.12, 0.82, 0.68)  # x0, y0, x1, y1
    pointer_min_cutoff: float = 1.4  # kam => zyada smooth (lekin lag), zyada => responsive
    pointer_beta: float = 0.04       # tez movement par lag kam karta hai
    pointer_history_s: float = 0.12  # pinch shuru hone se itna pehle ki position lock hoti hai

    # ---------------- virtual keyboard ----------------
    keyboard_rect: tuple = (0.04, 0.46, 0.96, 0.98)  # frame ke normalized coords
    dwell_typing: bool = True        # key par dwell_time_s hover => type (pinch/tap ke ilawa)
    dwell_time_s: float = 0.9
    backspace_repeat_delay_s: float = 0.6
    backspace_repeat_rate_s: float = 0.08

    # ---------------- air tap (ungli se "tap" => click, 2 tap => double click) ----------------
    tap_enabled: bool = True
    tap_dip_ratio: float = 0.75      # ungli ki lambai isse kam (baseline ka %) => tap shuru
    tap_recover_ratio: float = 0.88  # wapas itni ho jaye => tap mukammal
    tap_min_s: float = 0.04
    tap_max_s: float = 0.60
    tap_move_max: float = 0.45       # tap ke dauran knuckle itna (palm-size) hile to tap nahi
    double_tap_window_s: float = 0.55

    # ---------------- air canvas / screen draw ----------------
    canvas_dir: str = os.path.join(BASE_DIR, "saved_canvas")
    palette_dwell_s: float = 0.6     # palette button par itni der ungli => select
    color_cycle_hold_s: float = 0.6  # THREE ungliyan hold => agla color
    default_brush: float = 6.0
    screen_overlay: bool = True      # SCREEN mode mein asli screen par draw (sirf Windows)

    # ---------------- safety ----------------
    # Play/Stop (F5/Esc) tabhi bhejo jab active window presentation app ki ho
    # (window title detect na ho sake to allow ho jata hai).
    play_requires_presentation_window: bool = True

    @property
    def is_mac(self) -> bool:
        return sys.platform == "darwin"

    @property
    def is_windows(self) -> bool:
        return sys.platform.startswith("win")
