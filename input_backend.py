"""OS input (mouse/keyboard). PyAutoGUI asli kaam karta hai; DryRunBackend sirf log
karta hai (testing ya bina display wali machine ke liye)."""

from __future__ import annotations

from typing import List, Tuple


class InputBackend:
    def screen_size(self) -> Tuple[int, int]: raise NotImplementedError
    def move_to(self, x: int, y: int) -> None: raise NotImplementedError
    def mouse_down(self, button: str = "left") -> None: raise NotImplementedError
    def mouse_up(self, button: str = "left") -> None: raise NotImplementedError
    def click(self, button: str = "left") -> None: raise NotImplementedError
    def double_click(self) -> None: raise NotImplementedError
    def scroll(self, notches: float) -> None: raise NotImplementedError
    def press(self, key: str) -> None: raise NotImplementedError
    def hotkey(self, *keys: str) -> None: raise NotImplementedError
    def type_text(self, text: str) -> None: raise NotImplementedError


class PyAutoGUIBackend(InputBackend):
    def __init__(self, is_windows: bool):
        import pyautogui  # lazy: display na ho to import fail hota hai

        pyautogui.PAUSE = 0            # default 0.1s delay har call par => lag. Band.
        pyautogui.MINIMUM_DURATION = 0
        pyautogui.FAILSAFE = False     # cursor corner mein jaye to crash na ho
        self.pg = pyautogui
        self.is_windows = is_windows
        self._acc = 0.0

    def screen_size(self):
        s = self.pg.size()
        return int(s[0]), int(s[1])

    def move_to(self, x, y):
        self.pg.moveTo(int(x), int(y), _pause=False)

    def mouse_down(self, button="left"):
        self.pg.mouseDown(button=button, _pause=False)

    def mouse_up(self, button="left"):
        self.pg.mouseUp(button=button, _pause=False)

    def click(self, button="left"):
        self.pg.click(button=button, _pause=False)

    def double_click(self):
        self.pg.doubleClick(_pause=False)

    def scroll(self, notches: float):
        """+ = upar. Windows mein 120 = 1 notch (chhote chhote steps => smooth scroll);
        Linux/macOS mein integer clicks chahiye, isliye fractional hissa jama karte hain."""
        if self.is_windows:
            amt = int(round(notches * 120))
            if amt:
                self.pg.scroll(amt, _pause=False)
        else:
            self._acc += notches
            whole = int(self._acc)
            if whole:
                self._acc -= whole
                self.pg.scroll(whole, _pause=False)

    def press(self, key):
        self.pg.press(key, _pause=False)

    def hotkey(self, *keys):
        self.pg.hotkey(*keys, _pause=False)

    def type_text(self, text):
        self.pg.write(text, interval=0, _pause=False)


class DryRunBackend(InputBackend):
    def __init__(self, size=(1920, 1080)):
        self.size = size
        self.calls: List[tuple] = []
        self.pos = (0, 0)
        self.scrolled = 0.0

    def screen_size(self):
        return self.size

    def move_to(self, x, y):
        self.pos = (int(x), int(y))
        self.calls.append(("move", self.pos))

    def mouse_down(self, button="left"):
        self.calls.append(("down", button))

    def mouse_up(self, button="left"):
        self.calls.append(("up", button))

    def click(self, button="left"):
        self.calls.append(("click", button))

    def double_click(self):
        self.calls.append(("double_click",))

    def scroll(self, notches):
        self.scrolled += notches
        self.calls.append(("scroll", notches))

    def press(self, key):
        self.calls.append(("press", key))

    def hotkey(self, *keys):
        self.calls.append(("hotkey", keys))

    def type_text(self, text):
        self.calls.append(("type", text))

    # test helpers
    def names(self):
        return [c[0] for c in self.calls]

    def find(self, name):
        return [c for c in self.calls if c[0] == name]

    def clear(self):
        self.calls.clear()
        self.scrolled = 0.0


class FocusedBackend(InputBackend):
    """Keyboard events bhejne se pehle focus asli window (Word/PPT) par wapas karta hai."""

    def __init__(self, inner: InputBackend, guard):
        self.inner, self.guard = inner, guard

    def screen_size(self): return self.inner.screen_size()
    def move_to(self, x, y): self.inner.move_to(x, y)
    def mouse_down(self, button="left"): self.inner.mouse_down(button)
    def mouse_up(self, button="left"): self.inner.mouse_up(button)
    def click(self, button="left"): self.inner.click(button)
    def double_click(self): self.inner.double_click()
    def scroll(self, notches): self.inner.scroll(notches)

    def press(self, key):
        self.guard.restore()
        self.inner.press(key)

    def hotkey(self, *keys):
        self.guard.restore()
        self.inner.hotkey(*keys)

    def type_text(self, text):
        self.guard.restore()
        self.inner.type_text(text)


def make_backend(dry_run: bool, is_windows: bool) -> InputBackend:
    if dry_run:
        return DryRunBackend()
    return PyAutoGUIBackend(is_windows)
