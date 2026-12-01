"""Naye features: air-tap / double-click, focus guard, canvas (colors), palette, screen overlay, send."""

import numpy as np

from gesturectl.canvas import BUTTONS, COLORS, CanvasModel, Palette
from gesturectl.config import Config
from gesturectl.controller import Controller, HandFrame, Mode
from gesturectl.gestures import GestureClassifier, TapDetector
from gesturectl.input_backend import DryRunBackend, FocusedBackend
from gesturectl.window_info import FocusGuard
from synth import ASPECT, hand, hand_with_tip_at, make_hand

DT = 1 / 30
CFG = Config()


class Sim:
    def __init__(self, title="Doc - Word", overlay=None, send=None, **cfg):
        self.cfg = Config(**cfg)
        self.io = DryRunBackend((1920, 1080))
        self.sent = []
        self.c = Controller(self.cfg, self.io, title_fn=lambda: title, overlay=overlay,
                            send_fn=send or (lambda path, io: self.sent.append(path)))
        self.c.cfg.canvas_dir = "/tmp/gc_test_canvas"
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


def tip_hand(tip, curl=None, **kw):
    scale = kw.get("scale", 0.22)
    mcp = (tip[0], tip[1] + 0.95 * scale)
    return make_hand("1000", "tucked", mcp_at=mcp, index_curl=curl, **kw)


def do_tap(s, tip=(0.5, 0.35), curl=0.45, down=5, up=5):
    for _ in range(down):
        s.frame(tip_hand(tip, curl))
    for _ in range(up):
        s.frame(tip_hand(tip, 0.0))


# ----------------------------------------------------------------- TapDetector
def test_tap_detector_single_tap():
    td = TapDetector(CFG)
    clf = GestureClassifier(CFG)
    seq = [0.0] * 15 + [0.45] * 5 + [0.0] * 8
    taps = dips = 0
    for i, cu in enumerate(seq):
        lm = tip_hand((0.5, 0.4), cu)
        info = td.update(lm, ASPECT, clf.classify(lm, ASPECT).fingers, i * DT)
        taps += info.tapped
        dips += info.dipping
    assert taps == 1 and dips >= 4


def test_tap_detector_in_plane_downward_flick():
    td = TapDetector(CFG)
    clf = GestureClassifier(CFG)
    taps = 0
    rots = [0] * 15 + [-60] * 4 + [0] * 8   # ungli neeche ki taraf jhuki (camera ke plane mein)
    for i, r in enumerate(rots):
        lm = make_hand("1000", "tucked", index_rot_deg=r)
        taps += td.update(lm, ASPECT, clf.classify(lm, ASPECT).fingers, i * DT).tapped
    assert taps == 1


def test_no_false_taps_from_jitter_or_steady_point():
    td = TapDetector(CFG)
    clf = GestureClassifier(CFG)
    rng = np.random.default_rng(3)
    taps = 0
    for i in range(400):
        lm = make_hand("1000", "tucked", noise=0.002, rng=rng)
        taps += td.update(lm, ASPECT, clf.classify(lm, ASPECT).fingers, i * DT).tapped
    assert taps == 0


def test_tap_ignored_when_hand_is_moving_fast():
    td = TapDetector(CFG)
    clf = GestureClassifier(CFG)
    taps = 0
    for i in range(40):
        curl = 0.45 if 15 <= i < 20 else 0.0
        lm = make_hand("1000", "tucked", mcp_at=(0.2 + 0.015 * i, 0.5), index_curl=curl)  # haath tez chal raha
        taps += td.update(lm, ASPECT, clf.classify(lm, ASPECT).fingers, i * DT).tapped
    assert taps == 0


# ----------------------------------------------------------------- CURSOR: click / double click
def test_single_tap_clicks_after_double_window():
    s = Sim(); s.mode(Mode.CURSOR)
    s.hold(lambda: tip_hand((0.5, 0.35)), 0.6)
    s.io.clear()
    do_tap(s)
    s.hold(lambda: tip_hand((0.5, 0.35)), 0.8)
    assert s.io.find("click") == [("click", "left")]
    assert not s.io.find("double_click")


def test_double_tap_opens_with_double_click():
    s = Sim(); s.mode(Mode.CURSOR)
    s.hold(lambda: tip_hand((0.5, 0.35)), 0.6)
    s.io.clear()
    do_tap(s)
    s.hold(lambda: tip_hand((0.5, 0.35)), 0.15)
    do_tap(s)
    s.hold(lambda: tip_hand((0.5, 0.35)), 1.0)
    assert s.io.find("double_click") == [("double_click",)]
    assert not s.io.find("click")


def test_cursor_does_not_move_during_tap():
    s = Sim(); s.mode(Mode.CURSOR)
    s.hold(lambda: tip_hand((0.5, 0.35)), 0.8)
    before = s.io.pos
    s.io.clear()
    do_tap(s)
    worst = max(abs(c[1][0] - before[0]) + abs(c[1][1] - before[1]) for c in s.io.find("move"))
    assert worst < 40, worst


def test_tap_can_be_disabled():
    s = Sim(tap_enabled=False); s.mode(Mode.CURSOR)
    s.hold(lambda: tip_hand((0.5, 0.35)), 0.6)
    do_tap(s)
    s.hold(lambda: tip_hand((0.5, 0.35)), 1.0)
    assert not s.io.find("click") and not s.io.find("double_click")


# ----------------------------------------------------------------- KEYBOARD: tap / dwell
def center(kb, label):
    k = next(k for k in kb.keys if k.label == label)
    return ((k.rect[0] + k.rect[2]) / 2, (k.rect[1] + k.rect[3]) / 2)


def test_keyboard_tap_types_key():
    cx = center(Sim().c.keyboard, "k")
    s2 = Sim(dwell_typing=False); s2.mode(Mode.KEYBOARD)
    s2.hold(lambda: tip_hand(cx, scale=0.12), 0.6)
    for _ in range(5):
        s2.frame(tip_hand(cx, 0.45, scale=0.12))
    for _ in range(6):
        s2.frame(tip_hand(cx, 0.0, scale=0.12))
    assert [c[1] for c in s2.io.find("type")] == ["k"]
    assert s2.c.typed.endswith("k")


def test_dwell_types_once_per_hover_and_not_repeating():
    s = Sim(dwell_typing=True); s.mode(Mode.KEYBOARD)
    cx = center(s.c.keyboard, "m")
    s.hold(lambda: tip_hand(cx, scale=0.12), 4.0)
    assert [c[1] for c in s.io.find("type")] == ["m"]   # 4 sec ruka rahe tab bhi ek hi baar


def test_dwell_disabled_does_not_type():
    s = Sim(dwell_typing=False); s.mode(Mode.KEYBOARD)
    cx = center(s.c.keyboard, "m")
    s.hold(lambda: tip_hand(cx, scale=0.12), 3.0)
    assert not s.io.find("type")


def test_typed_text_buffer_tracks_backspace():
    s = Sim(dwell_typing=False); s.mode(Mode.KEYBOARD)
    kb = s.c.keyboard
    for label in ("a", "b", "BKSP"):
        cx = center(kb, label)
        s.hold(lambda: tip_hand(cx, scale=0.12), 0.4)
        s.hold(lambda: make_hand("0111", "tucked", pinch=True, mcp_at=(cx[0], cx[1] + 0.95 * 0.12), scale=0.12), 0.35)
        s.hold(lambda: tip_hand(cx, scale=0.12), 0.4)
    assert s.c.typed == "a"


# ----------------------------------------------------------------- Focus guard
class FakeGuard:
    def __init__(self):
        self.n = 0

    def restore(self):
        self.n += 1


def test_focused_backend_restores_focus_before_keys_only():
    g, inner = FakeGuard(), DryRunBackend()
    io = FocusedBackend(inner, g)
    io.move_to(10, 10); io.click(); io.scroll(1); io.mouse_down(); io.mouse_up(); io.double_click()
    assert g.n == 0                      # mouse actions ko focus badalne ki zaroorat nahi
    io.press("a"); io.hotkey("ctrl", "v"); io.type_text("x")
    assert g.n == 3
    assert inner.find("type") == [("type", "x")]


def test_focus_guard_ignores_own_window_and_remembers_target(monkeypatch):
    import gesturectl.window_info as wi

    state = {"fg": 1, "activated": []}
    titles = {1: "Report - Word", 2: "Gesture Control  (q = quit)"}
    monkeypatch.setattr(wi, "_fg_id", lambda: state["fg"])
    monkeypatch.setattr(wi, "_title_of", lambda w: titles.get(w))
    monkeypatch.setattr(wi, "_activate", lambda w: state["activated"].append(w) or True)
    monkeypatch.setattr(wi.time, "sleep", lambda s: None)
    g = wi.FocusGuard("Gesture Control", period_s=0)
    g.note(1.0)                           # Word foreground => target
    state["fg"] = 2                       # camera window ne focus le liya
    g.note(2.0)
    assert g.target_title() == "Report - Word"
    assert g.restore() is True and state["activated"] == [1]
    state["fg"] = 1
    assert g.restore() is False           # pehle se sahi window par
    assert state["activated"] == [1]


# ----------------------------------------------------------------- Canvas model
def test_canvas_draw_colors_and_eraser_undo_clear():
    m = CanvasModel(16 / 9)
    assert [n for n, _ in COLORS][:3] == ["RED", "BLACK", "YELLOW"]
    for x in np.linspace(0.2, 0.5, 10):
        m.draw(x, 0.5)
    m.pen_up()
    m.set_color(2)
    for x in np.linspace(0.2, 0.5, 10):
        m.draw(x, 0.7)
    m.pen_up()
    assert [s.color for s in m.strokes] == [COLORS[0][1], COLORS[2][1]]
    m.set_eraser()
    m.draw(0.35, 0.7)                     # peeli stroke par ungli
    assert len(m.strokes) == 1 and m.strokes[0].color == COLORS[0][1]
    assert m.undo() and len(m.strokes) == 2
    m.clear()
    assert m.strokes == []
    assert m.undo() and len(m.strokes) == 2   # clear bhi undo hota hai


def test_canvas_big_jump_starts_new_stroke():
    m = CanvasModel()
    m.draw(0.1, 0.1); m.draw(0.12, 0.1); m.draw(0.9, 0.9)
    assert len(m.strokes) == 2


def test_canvas_render_and_export_have_the_ink_colors():
    m = CanvasModel()
    for i, c in enumerate((0, 1, 2)):
        m.set_color(c)
        for x in np.linspace(0.2, 0.7, 20):
            m.draw(x, 0.3 + 0.15 * i)
        m.pen_up()
    img = m.render(960, 540, np.full((540, 960, 3), 255, np.uint8))
    for _, bgr in COLORS[:3]:
        assert (np.abs(img.astype(int) - np.array(bgr)).sum(axis=2) < 40).any(), bgr
    ex = m.export_image()
    assert ex is not None and ex.shape[0] < 540 and ex.shape[1] < 1280 and ex.mean() > 150
    assert CanvasModel().export_image() is None


def test_palette_hit():
    p = Palette()
    assert p.hit(0.5, 0.6) is None
    for i, r in enumerate(p.rects):
        assert p.hit((r[0] + r[2]) / 2, (r[1] + r[3]) / 2) == i
    assert len(p.rects) == len(BUTTONS)


# ----------------------------------------------------------------- CANVAS mode via gestures
def stroke_over(s, pts, y=0.4):
    for x in pts:
        s.frame(hand_with_tip_at("POINT", (x, y)))


def test_canvas_mode_draws_with_point_and_lifts_with_peace():
    s = Sim(); s.mode(Mode.CANVAS)
    stroke_over(s, np.linspace(0.3, 0.6, 30), 0.45)
    b = s.c.board
    assert b.strokes and len(b.strokes[0].points) > 5 and s.st.drawing
    n = len(b.strokes[0].points)
    s.hold(lambda: hand_with_tip_at("PEACE", (0.7, 0.45)), 0.6)
    assert not s.st.drawing and len(b.strokes[0].points) <= n + 4
    assert s.io.calls == []               # canvas mode asli mouse/keyboard nahi chalata


def test_palette_dwell_selects_color_and_does_not_draw_there():
    s = Sim(); s.mode(Mode.CANVAS)
    b = s.c.board
    yellow = s.c.palette.rects[2]
    # active region mapping ulta: board (fx,fy) -> camera frame coords
    x0, y0, x1, y1 = s.cfg.active_region
    cam = (x0 + (x1 - x0) * (yellow[0] + yellow[2]) / 2, y0 + (y1 - y0) * (yellow[1] + yellow[3]) / 2)
    s.hold(lambda: hand_with_tip_at("POINT", cam), 1.5)
    assert b.color_name == "YELLOW" and not b.strokes


def test_three_fingers_cycle_color():
    s = Sim(); s.mode(Mode.CANVAS)
    s.hold(lambda: hand("THREE"), 0.9)
    assert s.c.board.color_name == "BLACK"


def test_palette_buttons_work_undo_clear_eraser_thickness():
    s = Sim(); s.mode(Mode.CANVAS)
    b = s.c.board
    for x in np.linspace(0.2, 0.5, 8):
        b.draw(x, 0.6)
    b.pen_up()
    act = lambda label: s.c._palette_action([l for l, _, _ in BUTTONS].index(label), b, s.t)
    w0 = b.width
    act("+"); assert b.width == w0 + 2
    act("-"); act("-"); assert b.width == w0 - 2
    act("ERASER"); assert b.tool == "eraser"
    act("RED"); assert b.tool == "pen"
    act("CLEAR"); assert b.strokes == []
    act("UNDO"); assert len(b.strokes) == 1


def test_save_and_send_export_png_and_call_send_fn(tmp_path):
    s = Sim(); s.cfg.canvas_dir = str(tmp_path)
    s.mode(Mode.CANVAS)
    b = s.c.board
    for x in np.linspace(0.2, 0.5, 8):
        b.draw(x, 0.6)
    b.pen_up()
    labels = [l for l, _, _ in BUTTONS]
    s.c._palette_action(labels.index("SAVE"), b, s.t)
    assert len(list(tmp_path.glob("*.png"))) == 1 and "Saved" in s.c._msg
    s.c._palette_action(labels.index("SEND"), b, s.t)
    assert len(s.sent) == 1 and s.sent[0].endswith(".png")
    empty = Sim(); empty.cfg.canvas_dir = str(tmp_path)
    empty.mode(Mode.CANVAS)
    empty.c._palette_action(labels.index("SEND"), empty.c.board, 0)
    assert empty.sent == [] and "khali" in empty.c._msg


def test_default_send_pastes_with_ctrl_v(monkeypatch, tmp_path):
    import gesturectl.controller as ctl

    monkeypatch.setattr(ctl.clipboard, "copy_image", lambda p: True)
    io = DryRunBackend()
    c = Controller(Config(), io, title_fn=lambda: None)
    done = []
    c._default_send(str(tmp_path / "x.png"), io)
    for _ in range(100):
        if io.find("hotkey"):
            break
        import time; time.sleep(0.01)
    assert io.find("hotkey") == [("hotkey", ("ctrl", "v"))]


# ----------------------------------------------------------------- SCREEN mode + overlay
class FakeOverlay:
    ok = True
    reason = ""

    def __init__(self):
        self.log = []

    def show(self): self.log.append(("show",))
    def hide(self): self.log.append(("hide",))
    def close(self): self.log.append(("close",))

    def push(self, events, strokes, ui):
        self.log.append(("push", events, strokes, ui))


def test_screen_mode_streams_segments_to_overlay_and_shows_hides():
    ov = FakeOverlay()
    s = Sim(overlay=ov); s.mode(Mode.SCREEN)
    assert ("show",) in ov.log
    stroke_over(s, np.linspace(0.3, 0.6, 20), 0.45)
    segs = [e for l in ov.log if l[0] == "push" for e in l[1] if e[0] == "seg"]
    assert len(segs) > 5 and segs[0][1] == COLORS[0][1]
    s.c.board.set_color(1)
    s.c.set_mode(Mode.NAV, s.t)
    assert ov.log[-1] == ("hide",)
    assert s.io.calls == []


def test_screen_mode_without_overlay_falls_back_to_window_canvas():
    s = Sim(); s.mode(Mode.SCREEN)        # NullOverlay => ok False
    assert s.c.board_visible_in_window()
    assert "SCREEN DRAW" in s.c._msg


def test_screen_redraw_sends_strokes_after_undo():
    ov = FakeOverlay()
    s = Sim(overlay=ov); s.mode(Mode.SCREEN)
    stroke_over(s, np.linspace(0.3, 0.6, 12), 0.45)
    s.hold(lambda: hand("PEACE", mcp_at=(0.5, 0.6)), 0.3)
    s.c.board.undo()
    s.hold(lambda: hand("PEACE", mcp_at=(0.5, 0.6)), 0.2)
    pushes = [l for l in ov.log if l[0] == "push" and l[2] is not None]
    assert pushes and pushes[-1][2] == []


def test_mode_cycle_reaches_canvas_and_screen():
    s = Sim()
    seen = []
    for _ in range(6):
        s.c.next_mode(s.t)
        seen.append(s.c.mode)
    assert Mode.CANVAS in seen and Mode.SCREEN in seen and seen[-1] == Mode.NAV


# ----------------------------------------------------------------- Overlay drawing logic (mock Tk canvas)
def test_screen_overlay_drawing_logic_with_mock_canvas():
    from unittest.mock import MagicMock

    from gesturectl.overlay import ScreenOverlay, _hex

    assert _hex((0, 0, 255)) == "#ff0000" and _hex((0, 230, 255)) == "#ffe600"
    ov = ScreenOverlay(1920, 1080, Palette())     # Linux par thread shuru nahi hota (ok=False)
    assert ov.ok is False and "Windows" in ov.reason
    ov._cv, ov._root = MagicMock(), MagicMock()
    m = CanvasModel(16 / 9)
    m.set_color(2)
    for x in (0.2, 0.25, 0.3):
        m.draw(x, 0.5)
    ev = m.pop_events()
    ui = {"tool": "pen", "color_idx": 2, "hover": 1, "pointer": (0.3, 0.5), "drawing": True}
    ov._apply(ev, None, ui)
    lines = ov._cv.create_line.call_args_list
    assert len(lines) == 2 and lines[0].kwargs["fill"] == "#ffe600"
    assert ov._cv.create_oval.called                     # pehla point (dot) + pointer ring
    assert ov._cv.create_rectangle.call_count == len(BUTTONS)
    ov._cv.reset_mock()
    ov._apply([("redraw",)], list(m.strokes), None)
    ov._cv.delete.assert_any_call("stroke")
    assert ov._cv.create_line.call_count == 2
    # queue commands
    ov.show(); ov.hide(); ov.push([], None, None)
    ov._poll()
    ov._root.deiconify.assert_called_once()
    ov._root.withdraw.assert_called_once()
