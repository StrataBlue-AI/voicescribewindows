"""Small Windows helpers: single instance, start with Windows, DPI awareness."""

import ctypes
import logging
import sys
import winreg
from pathlib import Path

from edition import APP_NAME

log = logging.getLogger(__name__)

MUTEX_NAME = "Local\\VoiceScribe.SingleInstance"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE = "VoiceScribe"
ERROR_ALREADY_EXISTS = 183

_mutex = None


def acquire_single_instance() -> bool:
    """Return False if another VoiceScribe is already running for this user.

    The installer uses the same mutex name (AppMutex) to ask the user to
    close VoiceScribe before upgrading.
    """
    global _mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    _mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def message_box(text: str, title: str = APP_NAME, icon: int = 0x40) -> None:
    ctypes.windll.user32.MessageBoxW(None, text, title, icon)


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def launch_command() -> str:
    """Command line that starts this app without a console window."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    main = Path(__file__).with_name("main.py")
    return f'"{pythonw if pythonw.exists() else exe}" "{main}"'


def is_start_with_windows() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            winreg.QueryValueEx(key, _RUN_VALUE)
            return True
    except OSError:
        return False


def set_start_with_windows(enabled: bool) -> None:
    """Per-user Run key, so no admin rights are needed."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, _RUN_VALUE, 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(key, _RUN_VALUE)
                except FileNotFoundError:
                    pass
    except OSError:
        log.exception("Could not update start-with-Windows setting")
