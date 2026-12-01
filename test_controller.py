"""End-to-end: synthetic hand frames (30 FPS) -> Controller -> DryRunBackend calls."""

import numpy as np
import pytest

from gesturectl.config import Config
from gesturectl.controller import Controller, HandFrame, Mode
from gesturectl.input_backend import DryRunBackend
from gesturectl.keyboard_layout import VirtualKeyboard
from synth import ASPECT, hand, hand_with_tip_at

DT = 1 / 30
PPT = "Talk.pptx - PowerPoint"


class Sim:
    def __init__(self, title=PPT, **cfg):
        self.cfg = Config(**cfg)
        self.io = DryRunBackend((1920, 1080))
        self.title = title
        self.c = Controller(self.cfg, self.io, title_fn=lambda: self.title)
        self.t = 100.0
        self.st = None

    def frame(self, lm):
        self.t += DT
        self.st = self.c.update(HandFrame(lm, ASPECT) if lm is not None else None, self.t)
        return self.st

    def hold(self, make_lm, seconds):
        for _ in range(int(seconds / DT)):
            self.frame(make_lm())

    def mode(self, m):
        self.c.set_mode(m, self.t)
        self.io.clear()


def test_nav_thumb_up_scrolls_up_and_down_scrolls_down():
    s = Sim()
    s.hold(lambda: hand("THUMB_UP", mcp_at=(0.5, 0.5)), 1.0)
    assert s.io.scrolled > 2
    s.frame(None); s.hold(lambda: None, 0.4)
    s.io.clear()
    s.hold(lambda: hand("THUMB_DOWN", mcp_at=(0.5, 0.5)), 1.0)
    assert s.io.scrolled < -2


def test_scroll_stops_when_gesture_changes():
    s = Sim()
    s.hold(lambda: hand("THUMB_UP"), 0.8)
    s.hold(lambda: hand("FIST"), 0.3)  # stabilizer settle
    s.io.clear()
    s.hold(lambda: hand("FIST"), 0.5)
    assert s.io.scrolled == 0


def test_point_hold_plays_slideshow_once_in_powerpoint():
    s = Sim()
    s.hold(lambda: hand("POINT"), 2.5)
    assert s.io.find("press") == [("press", "f5")]


def test_point_does_not_press_f5_in_browser():
    s = Sim(title="Google Chrome")
    s.hold(lambda: hand("POINT"), 2.0)
    assert ("press", "f5") not in s.io.calls
    assert "pehle PowerPoint" in s.c._msg


def test_allow_any_window_flag():
    s = Sim(title="Google Chrome", play_requires_presentation_window=False)
    s.hold(lambda: hand("POINT"), 1.5)
    assert ("press", "f5") in s.io.calls


def test_fist_hold_stops_slideshow_with_esc():
    s = Sim()
    s.hold(lambda: hand("POINT"), 1.2)          # play
    s.hold(lambda: hand("OPEN_PALM"), 0.4)
    s.title = "PowerPoint Slide Show - Talk.pptx"
    s.hold(lambda: hand("FIST"), 1.5)           # unplay
    assert ("press", "esc") in s.io.calls


def test_fist_does_nothing_in_unrelated_window():
    s = Sim(title="Notepad")
    s.hold(lambda: hand("FIST"), 2.0)
    assert ("press", "esc") not in s.io.calls


def test_palm_swipe_changes_page_both_directions():
    s = Sim()
    s.hold(lambda: hand("OPEN_PALM", mcp_at=(0.30, 0.5)), 0.6)
    s.io.clear()
    for i in range(10):  # haath right -> previous (default: left = next)
        s.frame(hand("OPEN_PALM", mcp_at=(0.30 + 0.045 * i, 0.5)))
    assert s.io.find("press") == [("press", "pageup")]
    s.hold(lambda: hand("OPEN_PALM", mcp_at=(0.7, 0.5)), 1.2)
    s.io.clear()
    for i in range(10):
        s.frame(hand("OPEN_PALM", mcp_at=(0.70 - 0.045 * i, 0.5)))
    assert s.io.find("press") == [("press", "pagedown")]


def test_swipe_direction_can_be_flipped():
    s = Sim(swipe_left_is_next=False)
    s.hold(lambda: hand("OPEN_PALM", mcp_at=(0.30, 0.5)), 0.6)
    s.io.clear()
    for i in range(10):
        s.frame(hand("OPEN_PALM", mcp_at=(0.30 + 0.045 * i, 0.5)))
    assert s.io.find("press") == [("press", "pagedown")]


def test_rock_hold_cycles_modes():
    s = Sim()
    s.hold(lambda: hand("ROCK"), 0.5)
    assert s.c.mode == Mode.NAV                       # abhi hold poora nahi
    s.hold(lambda: hand("ROCK"), 1.0)
    assert s.c.mode == Mode.CURSOR
    s.hold(lambda: hand("FIST"), 0.3)
    s.hold(lambda: hand("ROCK"), 1.5)
    assert s.c.mode == Mode.PEN


def test_cursor_moves_with_finger_and_is_smooth():
    s = Sim(); s.mode(Mode.CURSOR)
    xs = np.linspace(0.30, 0.70, 40)
    for x in xs:
        s.frame(hand_with_tip_at("POINT", (x, 0.35)))
    moves = [c[1] for c in s.io.find("move")]
    assert moves[-1][0] > moves[len(moves) // 2][0] > moves[5][0]
    steps = np.diff([m[0] for m in moves])
    assert (steps >= 0).all()                         # peeche nahi jata
    assert moves[-1][0] > 1000


def test_pinch_clicks_and_cursor_does_not_jump():
    s = Sim(); s.mode(Mode.CURSOR)
    target = (0.5, 0.35)
    s.hold(lambda: hand_with_tip_at("POINT", target), 0.8)
    before = s.io.pos
    s.io.clear()
    s.hold(lambda: hand_with_tip_at("PINCH", target), 0.6)
    assert s.io.find("down") == [("down", "left")]
    positions = [c[1] for c in s.io.find("move")]
    assert positions, "pinch ke dauran move calls"
    worst = max(abs(p[0] - before[0]) + abs(p[1] - before[1]) for p in positions)
    assert worst < 60, f"pinch par cursor {worst}px hila"
    s.hold(lambda: hand_with_tip_at("POINT", target), 0.5)
    assert s.io.find("up") == [("up", "left")]


def test_drag_keeps_button_down_while_moving():
    s = Sim(); s.mode(Mode.CURSOR)
    s.hold(lambda: hand_with_tip_at("POINT", (0.35, 0.35)), 0.6)
    s.io.clear()
    for x in np.linspace(0.35, 0.65, 30):
        s.frame(hand_with_tip_at("PINCH", (x, 0.35)))
    names = s.io.names()
    assert names.count("down") == 1 and "up" not in names
    assert s.io.pos[0] > 1000


def test_hand_lost_releases_mouse_after_grace():
    s = Sim(); s.mode(Mode.CURSOR)
    s.hold(lambda: hand_with_tip_at("POINT", (0.5, 0.35)), 0.5)
    s.hold(lambda: hand_with_tip_at("PINCH", (0.5, 0.35)), 0.5)
    s.frame(None)
    assert "up" not in s.io.names()                   # 1 frame glitch: drag nahi tootta
    s.hold(lambda: None, 0.5)
    assert "up" in s.io.names()


def test_right_click_with_three_fingers():
    s = Sim(); s.mode(Mode.CURSOR)
    s.hold(lambda: hand("THREE"), 1.5)
    assert s.io.find("click") == [("click", "right")]


def test_peace_scrolls_in_cursor_mode():
    s = Sim(); s.mode(Mode.CURSOR)
    s.hold(lambda: hand("PEACE", mcp_at=(0.5, 0.6)), 0.4)
    s.io.clear()
    for i in range(15):
        s.frame(hand("PEACE", mcp_at=(0.5, 0.6 - 0.01 * i)))   # haath upar
    assert s.io.scrolled > 0


def test_pen_draws_with_point_and_lifts_with_peace():
    s = Sim(); s.mode(Mode.PEN)
    for x in np.linspace(0.3, 0.6, 25):
        s.frame(hand_with_tip_at("POINT", (x, 0.4)))
    assert s.st.drawing and s.io.names().count("down") == 1
    s.hold(lambda: hand_with_tip_at("PEACE", (0.6, 0.4)), 0.5)
    assert not s.st.drawing and "up" in s.io.names()


def test_pen_sends_ctrl_p_in_slideshow_and_erases():
    s = Sim(title="PowerPoint Slide Show - Talk.pptx")
    s.c.set_mode(Mode.PEN, s.t)
    assert ("hotkey", ("ctrl", "p")) in s.io.calls
    s.hold(lambda: hand("OPEN_PALM"), 1.6)
    assert ("press", "e") in s.io.calls
    s.c.set_mode(Mode.NAV, s.t)
    assert ("hotkey", ("ctrl", "a")) in s.io.calls


def test_pen_erase_never_types_e_outside_slideshow():
    s = Sim(title="Document1 - Word", ); s.mode(Mode.PEN)
    s.hold(lambda: hand("OPEN_PALM"), 2.0)
    assert ("press", "e") not in s.io.calls


def _key_center(kb, label):
    k = next(k for k in kb.keys if k.label == label)
    x0, y0, x1, y1 = k.rect
    return ((x0 + x1) / 2, (y0 + y1) / 2)


def test_virtual_keyboard_types_with_pinch_even_if_finger_drifts():
    s = Sim(); s.mode(Mode.KEYBOARD)
    typed = ""
    for ch in "hi":
        cx = _key_center(s.c.keyboard, ch)
        s.hold(lambda: hand_with_tip_at("POINT", cx, scale=0.12), 0.5)
        s.hold(lambda: hand_with_tip_at("PINCH", cx, scale=0.12), 0.4)
        s.hold(lambda: hand_with_tip_at("POINT", cx, scale=0.12), 0.4)
    assert [c[1] for c in s.io.find("type")] == ["h", "i"]


def test_keyboard_space_enter_backspace_shift():
    s = Sim(); s.mode(Mode.KEYBOARD)

    def tap(label):
        cx = _key_center(s.c.keyboard, label)
        s.hold(lambda: hand_with_tip_at("POINT", cx, scale=0.12), 0.5)
        s.hold(lambda: hand_with_tip_at("PINCH", cx, scale=0.12), 0.3)
        s.hold(lambda: hand_with_tip_at("POINT", cx, scale=0.12), 0.4)

    tap("SHIFT"); tap("a"); tap("a"); tap("SPACE"); tap("ENTER")
    assert [c[1] for c in s.io.find("type")] == ["A", "a", " "]
    assert ("press", "enter") in s.io.calls
    s.io.clear()
    tap("BKSP")
    assert ("press", "backspace") in s.io.calls


def test_backspace_repeats_when_held():
    s = Sim(); s.mode(Mode.KEYBOARD)
    cx = _key_center(s.c.keyboard, "BKSP")
    s.hold(lambda: hand_with_tip_at("POINT", cx, scale=0.12), 0.5)
    s.hold(lambda: hand_with_tip_at("PINCH", cx, scale=0.12), 1.6)
    assert s.io.names().count("press") >= 5


def test_dwell_typing():
    s = Sim(dwell_typing=True); s.mode(Mode.KEYBOARD)
    cx = _key_center(s.c.keyboard, "q")
    s.hold(lambda: hand_with_tip_at("POINT", cx, scale=0.12), 1.6)
    assert [c[1] for c in s.io.find("type")][:1] == ["q"]


def test_pause_blocks_all_actions():
    s = Sim(); s.c.toggle_pause(s.t)
    s.hold(lambda: hand("THUMB_UP"), 1.0)
    s.hold(lambda: hand("POINT"), 1.5)
    assert s.io.calls == []
    s.c.toggle_pause(s.t)
    s.hold(lambda: hand("THUMB_UP"), 1.0)
    assert s.io.scrolled > 0


def test_keyboard_layout_basics():
    kb = VirtualKeyboard()
    assert kb.key_at(0.5, 0.2) is None
    assert all(0 <= k.rect[0] < k.rect[2] <= 1 and 0 <= k.rect[1] < k.rect[3] <= 1 for k in kb.keys)
    io = DryRunBackend()
    sym = next(k for k in kb.keys if k.value == "@SYM")
    kb.press(sym, io)
    assert kb.layer == "sym"
    kb.press(next(k for k in kb.keys if k.label == "@"), io)
    assert io.find("type") == [("type", "@")]
