import ctypes
import logging
import threading
from typing import Callable

import keyboard

log = logging.getLogger(__name__)

# The keyboard library reports left-hand modifiers without a side prefix.
_ALIASES = {
    "left ctrl": "ctrl", "control": "ctrl", "left control": "ctrl", "ctl": "ctrl",
    "right control": "right ctrl",
    "left shift": "shift",
    "left alt": "alt", "right alt": "alt gr",
    "win": "left windows", "windows": "left windows", "left win": "left windows",
    "lwin": "left windows", "right win": "right windows", "rwin": "right windows",
}

# Ready-made combos offered in Settings. Each is held to record.
PRESETS = {
    "Ctrl + Win": ["ctrl", "left windows"],
    "Ctrl + Alt": ["ctrl", "alt"],
    "Ctrl + Shift + Space": ["ctrl", "shift", "space"],
    "Right Alt": ["alt gr"],
    "Right Ctrl": ["right ctrl"],
    "F9": ["f9"],
}


def normalize(name: str) -> str:
    name = (name or "").strip().lower()
    return _ALIASES.get(name, name)


def describe(keys: list[str]) -> str:
    for label, combo in PRESETS.items():
        if [normalize(k) for k in combo] == [normalize(k) for k in keys]:
            return label
    return " + ".join(k.title() for k in keys)


def _mask_start_menu() -> None:
    """Tap an unassigned virtual key so releasing Win doesn't open Start.

    Windows opens the Start menu when Win is pressed and released with no
    other key in between. VK 0xE8 is unassigned, so the tap has no effect
    anywhere else (the same trick AutoHotkey uses).
    """
    try:
        user32 = ctypes.windll.user32
        user32.keybd_event(0xE8, 0, 0, 0)
        user32.keybd_event(0xE8, 0, 2, 0)
    except Exception:
        pass


class HotkeyMonitor:
    """Push-to-talk: calls on_start when every key in the combo is held and
    on_stop when any of them is released.

    Works without admin rights on Windows. The one limit (a Windows rule
    called UIPI): while an app running as administrator has focus, a
    non-admin VoiceScribe can't see keys or type into it.
    """

    def __init__(self, on_start: Callable, on_stop: Callable,
                 keys: list[str] | None = None):
        self._on_start = on_start
        self._on_stop = on_stop
        self._keys: set[str] = set()
        self._down: set[str] = set()
        self._recording = False
        self._lock = threading.Lock()
        self._hook = None
        self.set_keys(keys or ["ctrl", "left windows"])

    def set_keys(self, keys: list[str]) -> None:
        normalized = {normalize(k) for k in keys if k and k.strip()}
        if not normalized:
            raise ValueError("Hotkey needs at least one key")
        with self._lock:
            self._keys = normalized
            self._down.clear()
            self._recording = False
        log.info("Hotkey set to %s", " + ".join(sorted(normalized)))

    def start(self) -> None:
        """Install the global keyboard hook."""
        if self._hook is not None:
            return
        self._hook = keyboard.hook(self._on_key_event, suppress=False)
        log.info("Hotkey monitor started")

    def stop(self) -> None:
        """Remove the global keyboard hook."""
        if self._hook is None:
            return
        try:
            keyboard.unhook(self._hook)
        except Exception:
            pass
        self._hook = None
        log.info("Hotkey monitor stopped")

    def _on_key_event(self, event: keyboard.KeyboardEvent) -> None:
        name = normalize(event.name or "")
        if name not in self._keys:
            return

        start = stop = False
        with self._lock:
            if event.event_type == keyboard.KEY_DOWN:
                self._down.add(name)
                if self._down >= self._keys and not self._recording:
                    self._recording = start = True
            elif event.event_type == keyboard.KEY_UP:
                self._down.discard(name)
                if self._recording:
                    self._recording = False
                    stop = True

        if start:
            if any("windows" in k for k in self._keys):
                _mask_start_menu()
            log.debug("Hotkey pressed, starting recording")
            threading.Thread(target=self._on_start, daemon=True).start()
        elif stop:
            log.debug("Hotkey released, stopping recording")
            threading.Thread(target=self._on_stop, daemon=True).start()
