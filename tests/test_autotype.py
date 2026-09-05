"""Tests for the autotype service using mocked PyAutoGUI (no real keyboard)."""
import time
from unittest.mock import MagicMock, patch

import pytest

from backend.services import autotype_service
from backend.services.autotype_service import (
    AutotypeController,
    AutotypeCoordinator,
    _esc_pressed,
)


def make_pyautogui(monkeypatch):
    fake = MagicMock()
    calls = []

    def write(char, interval=0.0):
        calls.append(char)

    fake.write.side_effect = write
    monkeypatch.setattr(autotype_service, "pyautogui", fake)
    # Disable global ESC polling so tests are deterministic.
    monkeypatch.setattr(autotype_service, "_user32", None)
    monkeypatch.setattr(autotype_service, "_esc_pressed", lambda: False)
    return fake, calls


def test_esc_pressed_returns_false_without_user32(monkeypatch):
    monkeypatch.setattr(autotype_service, "_user32", None)
    assert _esc_pressed() is False


def test_esc_pressed_detects_esc_when_pressed(monkeypatch):
    user32 = MagicMock()
    user32.GetAsyncKeyState.return_value = 0x8000  # high bit set = pressed
    monkeypatch.setattr(autotype_service, "_user32", user32)
    assert _esc_pressed() is True


def test_type_text_writes_every_character(monkeypatch):
    fake, calls = make_pyautogui(monkeypatch)
    controller = AutotypeController()
    completed = controller.type_text("hello world", interval=0)
    assert completed is True
    assert "".join(calls) == "hello world"


def test_cancel_stops_typing(monkeypatch):
    fake, calls = make_pyautogui(monkeypatch)
    controller = AutotypeController()

    real_write = fake.write.side_effect
    writes = 0

    def slow_write(char, interval=0.0):
        nonlocal writes
        writes += 1
        if writes == 2:
            controller.cancel()
        return real_write(char, interval)

    fake.write.side_effect = slow_write
    done = controller.type_text("abcdefgh", interval=0.001)
    assert done is False
    assert len(calls) < 8  # stopped mid-way


def test_esc_emergency_stop(monkeypatch):
    """If ESC is detected as pressed, typing must stop immediately."""
    fake, calls = make_pyautogui(monkeypatch)
    monkeypatch.setattr(autotype_service, "_esc_pressed", lambda: True)

    controller = AutotypeController()
    # type_text checks _stopped() before each write, so nothing should be typed.
    done = controller.type_text("abcdef", interval=0)
    assert done is False
    assert calls == []


def test_countdown_cancelled(generate_ticks=None):
    controller = AutotypeController()
    starts = {"n": 0}
    ticks = []

    def on_tick(remaining):
        ticks.append(remaining)
        starts["n"] += 1
        if starts["n"] == 1:
            controller.cancel()

    result = controller.countdown(3, on_tick=on_tick)
    assert result is False
    assert ticks  # countdown visibly ran before cancel


def test_coordinator_returns_cancelled_countdown(monkeypatch):
    fake, calls = make_pyautogui(monkeypatch)
    coordinator = AutotypeCoordinator()
    monkeypatch.setattr(coordinator.controller, "countdown", lambda *a, **k: False)

    result = coordinator.run("hello", countdown_seconds=5, interval=0)
    assert result.cancelled is True
    assert result.completed is False
    assert calls == []  # nothing typed


def test_coordinator_completes(monkeypatch):
    fake, calls = make_pyautogui(monkeypatch)
    coordinator = AutotypeCoordinator()
    monkeypatch.setattr(coordinator.controller, "countdown", lambda *a, **k: True)

    result = coordinator.run("hi", countdown_seconds=1, interval=0)
    assert result.completed is True
    assert result.cancelled is False
    assert "".join(calls) == "hi"


@pytest.mark.parametrize("n", [5, 4, 3, 2, 1])
def test_countdown_ticks_all_numbers(n):
    controller = AutotypeController()
    ticks = []

    def on_tick(remaining):
        ticks.append(remaining)
        if remaining <= 1:
            controller.cancel()

    controller.countdown(n, on_tick=on_tick)
    assert ticks[0] == n
    assert 1 in ticks


def test_cancel_is_threadsafe():
    controller = AutotypeController()

    def worker():
        time.sleep(0.05)
        controller.cancel()

    import threading

    t = threading.Thread(target=worker)
    t.start()
    assert controller.countdown(3, on_tick=lambda r: None) is False
    t.join()