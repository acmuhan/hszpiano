"""Keyboard playback logic with ESC interrupt."""

from __future__ import annotations

import time
from threading import Event
from typing import Any, Dict, List, Set

import pyautogui

try:
    import keyboard
except ImportError as exc:  # pragma: no cover
    keyboard = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


class PlaybackError(RuntimeError):
    """Raised when playback cannot start or fails unexpectedly."""


def _safe_release_all(pressed_keys: Set[str]) -> None:
    for key in list(pressed_keys):
        try:
            pyautogui.keyUp(key)
        except Exception:
            pass
        finally:
            pressed_keys.discard(key)


def play_events(events: List[Dict[str, Any]], speed: float = 1.0, start_delay: float = 3.0) -> Dict[str, str]:
    """Play mapped key events with global ESC interrupt support."""
    if keyboard is None:
        raise PlaybackError(
            "Missing dependency 'keyboard'. Install with: pip install keyboard"
        ) from _IMPORT_ERROR

    if speed <= 0:
        raise ValueError("speed must be > 0")

    if not events:
        return {"status": "completed", "reason": "No events to play."}

    pyautogui.PAUSE = 0
    pyautogui.FAILSAFE = False

    stop_flag = Event()
    pressed_keys: Set[str] = set()
    reason = "Completed"
    status = "completed"
    hotkey_id = None

    try:
        hotkey_id = keyboard.add_hotkey("esc", lambda: stop_flag.set())
        print("[Playback] Press ESC to stop.")

        if start_delay > 0:
            print(f"[Playback] Starting in {start_delay:.1f}s...")
            countdown_end = time.monotonic() + start_delay
            while time.monotonic() < countdown_end:
                if stop_flag.is_set():
                    status = "interrupted"
                    reason = "Interrupted by ESC during countdown"
                    return {"status": status, "reason": reason}
                time.sleep(0.01)

        start_at = time.monotonic()

        for event in events:
            if stop_flag.is_set():
                status = "interrupted"
                reason = "Interrupted by ESC"
                break

            target_time = start_at + (float(event["time"]) / speed)
            while True:
                if stop_flag.is_set():
                    status = "interrupted"
                    reason = "Interrupted by ESC"
                    break

                remaining = target_time - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(0.01, remaining))

            if stop_flag.is_set():
                break

            key = str(event["key"])
            action = str(event["action"])

            if action == "down":
                pyautogui.keyDown(key)
                pressed_keys.add(key)
            elif action == "up":
                pyautogui.keyUp(key)
                pressed_keys.discard(key)

    except Exception as exc:
        status = "error"
        reason = f"Playback error: {exc}"
    finally:
        _safe_release_all(pressed_keys)
        if hotkey_id is not None:
            try:
                keyboard.remove_hotkey(hotkey_id)
            except Exception:
                pass

    return {"status": status, "reason": reason}
