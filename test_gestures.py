import numpy as np
import pytest

from gesturectl.config import Config
from gesturectl.filters import OneEuroFilter
from gesturectl.gestures import (
    Gesture, GestureClassifier, GestureStabilizer, HoldTrigger, PointerTracker,
    ScrollController, SwipeDetector,
)
from synth import ASPECT, hand, hand_with_tip_at, make_hand

CFG = Config()
UPRIGHT = ["FIST", "OPEN_PALM", "POINT", "PEACE", "THREE", "ROCK", "PINCH"]


def classify(lm):
    return GestureClassifier(CFG).classify(lm, ASPECT)


@pytest.mark.parametrize("name", UPRIGHT)
@pytest.mark.parametrize("rot", [-35, -15, 0, 15, 35])
@pytest.mark.parametrize("scale", [0.12, 0.22, 0.34])
def test_upright_gestures_rotation_and_scale_invariant(name, rot, scale):
    assert classify(hand(name, rot_deg=rot, scale=scale)).gesture == Gesture[name]


@pytest.mark.parametrize("rot", [-25, -10, 0, 10, 25])
def test_thumb_up(rot):
    assert classify(hand("THUMB_UP", rot_deg=90 + rot)).gesture == Gesture.THUMB_UP


@pytest.mark.parametrize("rot", [-25, -10, 0, 10, 25])
def test_thumb_down(rot):
    assert classify(hand("THUMB_DOWN", rot_deg=-90 + rot)).gesture == Gesture.THUMB_DOWN


def test_fist_not_confused_with_pinch_or_thumb():
    st = classify(hand("FIST"))
    assert st.gesture == Gesture.FIST and not st.pinch


def test_sideways_thumb_is_not_up_or_down():
    # thumb bahar ki taraf (horizontal) => na up na down
    g = classify(hand("THUMB_UP", rot_deg=0)).gesture
    assert g not in (Gesture.THUMB_UP, Gesture.THUMB_DOWN)


@pytest.mark.parametrize("name", UPRIGHT + ["THUMB_UP", "THUMB_DOWN"])
def test_noise_accuracy(name):
    """Landmark jitter ke saath bhi >=90% frames sahi (stabilizer is se bhi behtar karega)."""
    rng = np.random.default_rng(42)
    clf = GestureClassifier(CFG)
    ok = 0
    n = 200
    for _ in range(n):
        lm = hand(name, noise=0.002, rng=rng)
        ok += clf.classify(lm, ASPECT).gesture == Gesture[name]
    assert ok / n >= 0.90, f"{name}: {ok}/{n}"


def test_pinch_hysteresis():
    clf = GestureClassifier(CFG)
    assert clf.classify(hand("PINCH"), ASPECT).pinch
    # thoda sa khula (on < d < off) => pinch bana rahe
    lm = hand("PINCH")
    lm[4, 0] += 0.34 * 0.22 / ASPECT
    d = np.linalg.norm((lm[4, :2] - lm[8, :2]) * [ASPECT, 1]) / np.linalg.norm((lm[0, :2] - lm[9, :2]) * [ASPECT, 1])
    assert CFG.pinch_on < d < CFG.pinch_off
    assert clf.classify(lm, ASPECT).pinch
    # poora khula => band
    assert not clf.classify(hand("POINT"), ASPECT).pinch


def test_stabilizer_ignores_glitch_frames():
    s = GestureStabilizer(6, 4)
    for _ in range(6):
        s.push(Gesture.FIST)
    assert s.current == Gesture.FIST
    s.push(Gesture.POINT)
    s.push(Gesture.POINT)
    assert s.push(Gesture.FIST) == Gesture.FIST  # 2 galat frames ignore
    for _ in range(5):
        s.push(Gesture.POINT)
    assert s.current == Gesture.POINT


def test_hold_trigger_fires_once_and_rearms():
    h = HoldTrigger(0.5)
    fired = [h.update(True, t / 30)[0] for t in range(40)]
    assert sum(fired) == 1
    assert fired.index(True) == 15
    h.update(False, 2.0)
    assert h.update(True, 2.1)[0] is False
    assert h.update(True, 2.7)[0] is True


def test_swipe_detects_direction_and_cooldown():
    s = SwipeDetector(CFG)
    out = []
    for i in range(10):  # haath right ko 0.35s mein 0.35 frame-width
        out.append(s.update(0.3 + 0.04 * i, 0.5, True, i / 30))
    assert "right" in out and out.count("right") == 1
    s2 = SwipeDetector(CFG)
    out = [s2.update(0.7 - 0.04 * i, 0.5, True, i / 30) for i in range(10)]
    assert "left" in out
    # dheeri movement swipe nahi
    s3 = SwipeDetector(CFG)
    assert not any(s3.update(0.3 + 0.005 * i, 0.5, True, i / 30) for i in range(60))
    # vertical movement swipe nahi
    s4 = SwipeDetector(CFG)
    assert not any(s4.update(0.3 + 0.04 * i, 0.3 + 0.04 * i, True, i / 30) for i in range(10))


def test_scroll_ramps_up_and_stops():
    sc = ScrollController(CFG)
    assert sc.update(1, 0.0) == 0.0
    early = sum(sc.update(1, t / 30) for t in range(1, 15))
    late = sum(sc.update(1, t / 30) for t in range(60, 75))
    assert early > 0 and late > early * 2
    assert sc.update(0, 3.0) == 0.0
    inv = ScrollController(Config(scroll_invert=True))
    inv.update(1, 0.0)
    assert inv.update(1, 0.1) < 0


def test_one_euro_reduces_jitter_but_tracks_motion():
    rng = np.random.default_rng(1)
    f = OneEuroFilter(1.4, 0.04)
    raw, out = [], []
    for i in range(120):
        x = 0.5 + rng.normal(0, 0.004)
        raw.append(x)
        out.append(f(x, i / 30))
    assert np.std(out[30:]) < np.std(raw[30:]) * 0.6
    f2 = OneEuroFilter(1.4, 0.04)
    last = 0
    for i in range(60):  # tez movement
        last = f2(i / 60.0, i / 30)
    assert abs(last - 59 / 60.0) < 0.12


def test_pointer_stays_put_when_pinching():
    """Pinch karte waqt index tip hilta hai; pointer nahi hilna chahiye."""
    pt = PointerTracker(CFG)
    target = (0.5, 0.4)
    t = 0.0
    for _ in range(15):  # pehle ishara
        lm = hand_with_tip_at("POINT", target)
        p = pt.update(lm, False, t)
        t += 1 / 30
    assert np.allclose(p, target, atol=1e-6)
    drift = 0.0
    for _ in range(10):  # pinch: tip neeche/thumb ki taraf aata hai
        lm = hand_with_tip_at("POINT", target)
        lm[8, 1] += 0.06
        lm[8, 0] -= 0.02
        p = pt.update(lm, True, t)
        t += 1 / 30
        drift = max(drift, float(np.linalg.norm(p - np.array(target))))
    assert drift < 0.01, drift
