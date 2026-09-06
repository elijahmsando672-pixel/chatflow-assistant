"""Safe autotype service backed by PyAutoGUI.

This is purely a keyboard-assistance helper. It types text into whatever field
is focused by the human. It NEVER presses Enter, NEVER clicks, NEVER submits,
NEVER selects a window, and NEVER navigates websites or interacts with any
specific service. ESC cancels immediately.

ESC is detected by polling the global Windows key state (GetAsyncKeyState),
which works regardless of which window has focus.
"""
from __future__ import annotations

import ctypes
import logging
import threading
import time

try:
    import pyautogui
except ImportError:  # pragma: no cover - CI without display
    pyautogui = None

logger = logging.getLogger(__name__)

VK_ESCAPE = 0x1B
_user32 = None
if hasattr(ctypes, "windll"):  # Windows only; GetAsyncKeyState is available there
    try:
        _user32 = ctypes.windll.user32
    except Exception:  # pragma: no cover
        _user32 = None


def _esc_pressed() -> bool:
    """True if ESC is currently held/pressed. Global key state on Windows."""
    if _user32 is None:
        return False
    return bool(_user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)


class AutotypeController:
    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._active = False

    @property
    def is_active(self) -> bool:
        return self._active

    def cancel(self) -> None:
        """Request an immediate stop. Safe to call from any thread."""
        self._stop_event.set()

    def _stopped(self) -> bool:
        """Checks both browser-initiated cancel and physical ESC key."""
        return self._stop_event.is_set() or _esc_pressed()

    def countdown(self, seconds: int, on_tick=None) -> bool:
        """Run a cancellable countdown. Returns False if cancelled."""
        self._stop_event.clear()
        self._active = True
        try:
            remaining = int(seconds)
            poll = min(0.1, max(seconds / max(remaining, 1), 0.05))
            while remaining > 0:
                if self._stopped():
                    return False
                if on_tick:
                    on_tick(remaining)
                # Loop in small sleeps so ESC/cancel stays responsive.
                deadline = time.time() + 1.0
                while time.time() < deadline:
                    if self._stopped():
                        return False
                    remaining_fraction = deadline - time.time()
                    time.sleep(min(poll, remaining_fraction))
                remaining -= 1
            return not self._stopped()
        finally:
            self._active = False

    def type_text(self, text: str, interval: float = 0.01) -> bool:
        """Type text into the currently focused field.

        Returns True if completed, False if cancelled mid-typing. Checks for
        cancel/ESC between every character. NEVER presses Enter or clicks.
        """
        if pyautogui is None:  # pragma: no cover
            raise RuntimeError("pyautogui is not available on this system.")

        self._stop_event.clear()
        self._active = True
        completed = True
        try:
            for char in text:
                if self._stopped():
                    completed = False
                    break
                pyautogui.write(char, interval=0.0)
                if interval > 0:
                    self._stop_event.wait(interval)
        finally:
            self._active = False
        return completed


class AutotypeResult:
    def __init__(self, completed: bool, cancelled: bool, chars_typed: int, message: str):
        self.completed = completed
        self.cancelled = cancelled
        self.chars_typed = chars_typed
        self.message = message

    def to_dict(self) -> dict:
        return {
            "completed": self.completed,
            "cancelled": self.cancelled,
            "chars_typed": self.chars_typed,
            "message": self.message,
        }


class AutotypeCoordinator:
    """Higher-level workflow: countdown -> type. ESC cancels at any point."""

    def __init__(self, controller: AutotypeController | None = None) -> None:
        self.controller = controller or AutotypeController()

    def run(self, text: str, countdown_seconds: int = 5, interval: float = 0.01, on_tick=None) -> AutotypeResult:
        if countdown_seconds and not self.controller.countdown(countdown_seconds, on_tick=on_tick):
            return AutotypeResult(
                completed=False, cancelled=True, chars_typed=0, message="Countdown cancelled. Nothing was typed."
            )
        completed = self.controller.type_text(text, interval=interval)
        if not completed:
            return AutotypeResult(
                completed=False,
                cancelled=True,
                chars_typed=0,
                message="Typing stopped. Review the partially entered text before sending.",
            )
        return AutotypeResult(
            completed=True,
            cancelled=False,
            chars_typed=len(text),
            message="Text entered and awaiting your approval - it was NOT sent. Review it, then manually press Send.",
        )


def create_autotype_coordinator() -> AutotypeCoordinator:
    return AutotypeCoordinator()


# Shared singleton used by the HTTP layer.
shared_coordinator = create_autotype_coordinator()