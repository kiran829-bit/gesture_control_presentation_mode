"""Active window ka title aur FOCUS GUARD.

Focus guard kyun? Camera window mein keys (1-6, p, ...) dabane ya us par click karne se focus camera
window par chala jata hai. Phir virtual keyboard / F5 / Ctrl+V sab camera window mein jate hain aur
Word/PPT tak nahi pohnchte ("cursor chalta hai par likha nahi jata"). FocusGuard yaad rakhta hai ke
aakhri asli (non-camera) window kaun si thi aur keys bhejne se pehle focus wahan wapas kar deta hai.
"""

from __future__ import annotations

import subprocess
import sys
import time
from typing import Any, Optional

PRESENTATION_WORDS = (
    "powerpoint", ".ppt", ".pptx", "impress", "slide show", "slideshow",
    "slides", "presentation", "keynote", "canva", "prezi",
)
SLIDESHOW_WORDS = ("slide show", "slideshow", "presenting", "impress")
_MAC_IGNORE = ("python", "terminal", "iterm2", "iterm", "code", "pycharm", "cmd")

_WIN = sys.platform.startswith("win")
_MAC = sys.platform == "darwin"
_u32 = None


def _win_api():
    global _u32
    if _u32 is None:
        import ctypes
        from ctypes import wintypes

        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = wintypes.HWND
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.SetForegroundWindow.restype = wintypes.BOOL
        u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.IsIconic.argtypes = [wintypes.HWND]
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.IsWindow.argtypes = [wintypes.HWND]
        _u32 = u
    return _u32


def _run(cmd) -> Optional[str]:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=1.5)
        return out.stdout.strip() or None
    except Exception:
        return None


# ---- platform primitives: id = hwnd (win) / window id (linux) / app name (mac) ----
def _fg_id() -> Any:
    try:
        if _WIN:
            return _win_api().GetForegroundWindow() or None
        if _MAC:
            return _run(["osascript", "-e",
                         'tell application "System Events" to get name of first '
                         "application process whose frontmost is true"])
        return _run(["xdotool", "getactivewindow"])
    except Exception:
        return None


def _title_of(wid: Any) -> Optional[str]:
    if wid is None:
        return None
    try:
        if _WIN:
            u = _win_api()
            import ctypes

            n = u.GetWindowTextLengthW(wid)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(wid, buf, n + 1)
            return buf.value
        if _MAC:
            return str(wid)
        return _run(["xdotool", "getwindowname", str(wid)])
    except Exception:
        return None


def _activate(wid: Any) -> bool:
    try:
        if _WIN:
            u = _win_api()
            if not u.IsWindow(wid):
                return False
            if u.IsIconic(wid):
                u.ShowWindow(wid, 9)  # SW_RESTORE
            return bool(u.SetForegroundWindow(wid))
        if _MAC:
            return _run(["osascript", "-e", f'tell application "{wid}" to activate']) is not None or True
        _run(["xdotool", "windowactivate", str(wid)])
        return True
    except Exception:
        return False


def _console_hwnd() -> Any:
    if not _WIN:
        return None
    try:
        import ctypes

        return ctypes.windll.kernel32.GetConsoleWindow() or None
    except Exception:
        return None


def active_window_title() -> Optional[str]:
    """None => detect nahi ho saka (is surat mein code allow kar deta hai)."""
    return _title_of(_fg_id())


class FocusGuard:
    """Aakhri asli window yaad rakho; keys se pehle focus wahan wapas karo."""

    def __init__(self, own_title_prefix: str = "Gesture Control", period_s: float = 0.15):
        self.own_prefix = own_title_prefix.lower()
        self.period = period_s
        self._target: Any = None
        self._last = 0.0
        self._console = _console_hwnd()
        self.restored = 0

    def _is_own(self, wid: Any) -> bool:
        if wid is None:
            return True
        if _WIN and self._console is not None and wid == self._console:
            return True
        t = (_title_of(wid) or "").lower()
        if _MAC:
            return any(w == t or w in t for w in _MAC_IGNORE)
        return t.startswith(self.own_prefix)

    def note(self, now: Optional[float] = None) -> None:
        """Har frame bulao (khud rate-limit karta hai)."""
        now = time.monotonic() if now is None else now
        if now - self._last < self.period:
            return
        self._last = now
        wid = _fg_id()
        if wid is not None and not self._is_own(wid):
            self._target = wid

    def foreground_is_own(self) -> bool:
        wid = _fg_id()
        return wid is not None and self._is_own(wid)

    def restore(self) -> bool:
        """Agar focus camera window par hai to asli window par wapas bhejo."""
        if self._target is None:
            return False
        wid = _fg_id()
        if wid is None or wid == self._target or not self._is_own(wid):
            return False
        ok = _activate(self._target)
        if ok:
            self.restored += 1
            time.sleep(0.06)  # OS ko focus badalne ka waqt do
        return ok

    def target_title(self) -> Optional[str]:
        """Us window ka title jis mein keys jayengi (None = pata nahi)."""
        wid = _fg_id()
        if wid is not None and not self._is_own(wid):
            return _title_of(wid)
        return _title_of(self._target) if self._target is not None else None


def is_presentation_window(title: Optional[str]) -> bool:
    if title is None:
        return True  # unknown => rok mat
    t = title.lower()
    return any(w in t for w in PRESENTATION_WORDS)


def is_slideshow_window(title: Optional[str]) -> bool:
    if title is None:
        return False
    t = title.lower()
    return any(w in t for w in SLIDESHOW_WORDS)
