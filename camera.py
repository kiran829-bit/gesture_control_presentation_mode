"""Threaded camera: alag thread hamesha latest frame rakhta hai, isliye processing slow
ho to bhi purane frames jama nahi hote (lag nahi aata)."""

from __future__ import annotations

import sys
import threading
import time
from typing import Optional

import cv2
import numpy as np


class Camera:
    def __init__(self, index: int, width: int, height: int):
        backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(index, backend)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(index)
        if not self.cap.isOpened():
            raise RuntimeError(
                f"Camera {index} nahi khula. Kisi aur app (Zoom/Teams) ne camera use to nahi kiya? "
                "Ya --camera 1 try karo."
            )
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._frame: Optional[np.ndarray] = None
        self._seq = 0
        self._lock = threading.Lock()
        self._stop = False
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    def _loop(self) -> None:
        while not self._stop:
            ok, frame = self.cap.read()
            if not ok:
                time.sleep(0.01)
                continue
            with self._lock:
                self._frame = frame
                self._seq += 1

    def read(self, last_seq: int = -1, timeout: float = 1.0):
        """Naya frame aane tak intezar (max timeout). Return (seq, frame) ya (last_seq, None)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self._lock:
                if self._frame is not None and self._seq != last_seq:
                    return self._seq, self._frame.copy()
            time.sleep(0.002)
        return last_seq, None

    def release(self) -> None:
        self._stop = True
        self._t.join(timeout=1)
        self.cap.release()
