"""Image ko clipboard par copy karna (taake Ctrl+V se Word / PPT mein paste ho jaye)."""

from __future__ import annotations

import subprocess
import sys


def copy_command(path: str):
    """OS ke hisab se command (list) return karta hai, ya None."""
    if sys.platform.startswith("win"):
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; "
            f"$i=[System.Drawing.Image]::FromFile('{path}'); "
            "[System.Windows.Forms.Clipboard]::SetImage($i); $i.Dispose()"
        )
        return ["powershell", "-NoProfile", "-STA", "-Command", ps]
    if sys.platform == "darwin":
        return ["osascript", "-e", f'set the clipboard to (read (POSIX file "{path}") as «class PNGf»)']
    return ["xclip", "-selection", "clipboard", "-t", "image/png", "-i", path]


def copy_image(path: str, timeout: float = 15.0) -> bool:
    cmd = copy_command(path)
    if cmd is None:
        return False
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return r.returncode == 0
    except Exception:
        return False
