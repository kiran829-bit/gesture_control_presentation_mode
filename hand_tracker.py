"""MediaPipe wrapper. Nayi mediapipe (Tasks API, model file chahiye - pehli run par khud
download hoti hai) aur purani mediapipe (solutions API) dono support hain."""

from __future__ import annotations

import os
import sys
import time
import urllib.request
from typing import List, Optional

import cv2
import numpy as np


def ensure_model(path: str, url: str) -> str:
    if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print(f"[setup] Hand model download ho raha hai (~8 MB, sirf pehli baar)...\n        {url}")
    tmp = path + ".part"
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
        if os.path.getsize(tmp) < 1_000_000:
            raise RuntimeError("downloaded file bohat chhoti hai")
        os.replace(tmp, path)
    except Exception as e:  # noqa: BLE001
        if os.path.exists(tmp):
            os.remove(tmp)
        raise SystemExit(
            f"\n[error] Model download nahi hua ({e}).\n"
            f"Manually yeh file download karo:\n  {url}\n"
            f"aur is path par rakh do:\n  {path}\n"
        )
    return path


class HandTracker:
    """process(bgr_frame) -> list of (21,3) numpy arrays, normalized coords (0..1)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._last_ts = 0
        import mediapipe as mp

        self.mp = mp
        self._legacy = None
        self._landmarker = None
        if hasattr(mp, "solutions") and hasattr(mp.solutions, "hands"):
            self._legacy = mp.solutions.hands.Hands(
                static_image_mode=False,
                max_num_hands=cfg.num_hands,
                model_complexity=1,
                min_detection_confidence=cfg.detection_conf,
                min_tracking_confidence=cfg.tracking_conf,
            )
            self.backend = "mediapipe-solutions"
        else:
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            model = ensure_model(cfg.model_path, cfg.model_url)
            opts = vision.HandLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=model),
                running_mode=vision.RunningMode.VIDEO,
                num_hands=cfg.num_hands,
                min_hand_detection_confidence=cfg.detection_conf,
                min_hand_presence_confidence=cfg.presence_conf,
                min_tracking_confidence=cfg.tracking_conf,
            )
            self._landmarker = vision.HandLandmarker.create_from_options(opts)
            self.backend = "mediapipe-tasks"

    def process(self, bgr: np.ndarray) -> List[np.ndarray]:
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        if self._legacy is not None:
            rgb.flags.writeable = False
            res = self._legacy.process(rgb)
            if not res.multi_hand_landmarks:
                return []
            return [np.array([[p.x, p.y, p.z] for p in h.landmark]) for h in res.multi_hand_landmarks]

        ts = int(time.monotonic() * 1000)
        if ts <= self._last_ts:
            ts = self._last_ts + 1  # timestamps strictly increasing hone chahiye
        self._last_ts = ts
        img = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        res = self._landmarker.detect_for_video(img, ts)
        return [np.array([[p.x, p.y, p.z] for p in h]) for h in res.hand_landmarks]

    def close(self) -> None:
        if self._legacy is not None:
            self._legacy.close()
        if self._landmarker is not None:
            self._landmarker.close()


# Skeleton connections (drawing ke liye)
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]
