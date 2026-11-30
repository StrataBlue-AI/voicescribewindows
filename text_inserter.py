"""Insert transcribed text into the focused window.

Default path: type the text as Unicode keystrokes with SendInput. The clipboard
is never touched, so nothing lands in Windows clipboard history (Win+V) or
cloud clipboard sync, and whatever the user had copied (including images)
is left alone.

Fallback for very long text: put it on the clipboard with the formats that
tell Windows to keep it out of clipboard history and cloud sync, press Ctrl+V,
then restore the previous clipboard text.

Uses ctypes only, no pywin32/pyperclip/pyautogui.
"""

import ctypes
import logging
import threading
import time
from ctypes import wintypes

log = logging.getLogger(__name__)

# Above this many characters, typing gets slow in some apps; paste instead.
TYPE_MAX_CHARS = 1500

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK_RETURN = 0x0D
VK_TAB = 0x09
VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_V = 0x56

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short

user32.OpenClipboard.argtypes = (wintypes.HWND,)
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = (wintypes.UINT,)
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = (wintypes.UINT, wintypes.HANDLE)
user32.SetClipboardData.restype = wintypes.HANDLE
user32.IsClipboardFormatAvailable.argtypes = (wintypes.UINT,)
user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
user32.RegisterClipboardFormatW.argtypes = (wintypes.LPCWSTR,)
user32.RegisterClipboardFormatW.restype = wintypes.UINT
kernel32.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = (wintypes.HGLOBAL,)
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = (wintypes.HGLOBAL,)
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.GlobalFree.argtypes = (wintypes.HGLOBAL,)
kernel32.GlobalFree.restype = wintypes.HGLOBAL

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


# -- Keystrokes ---------------------------------------------------------------

def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.u.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def _send(inputs: list[INPUT]) -> bool:
    if not inputs:
        return True
    arr = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        log.warning("SendInput sent %d of %d events (error %d)",
                    sent, len(inputs), ctypes.get_last_error())
        return False
    return True


def wait_for_modifiers_released(timeout: float = 1.5) -> None:
    """Typing while Ctrl/Win is still held would trigger shortcuts.

    The user usually has let go by the time transcription finishes, but on a
    fast model that is not guaranteed.
    """
    deadline = time.monotonic() + timeout
    keys = (VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN)
    while time.monotonic() < deadline:
        if not any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in keys):
            return
        time.sleep(0.02)
    log.debug("Modifiers still held after %.1fs, inserting anyway", timeout)


def _text_to_inputs(text: str) -> list[INPUT]:
    inputs: list[INPUT] = []
    text = text.replace("\r\n", "\n")
    for ch in text:
        if ch == "\n":
            inputs += [_key(VK_RETURN), _key(VK_RETURN, flags=KEYEVENTF_KEYUP)]
            continue
        if ch == "\t":
            inputs += [_key(VK_TAB), _key(VK_TAB, flags=KEYEVENTF_KEYUP)]
            continue
        # Characters outside the BMP (emoji) are sent as two UTF-16 units.
        data = ch.encode("utf-16-le")
        for i in range(0, len(data), 2):
            unit = int.from_bytes(data[i:i + 2], "little")
            inputs.append(_key(scan=unit, flags=KEYEVENTF_UNICODE))
            inputs.append(_key(scan=unit, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    return inputs


def type_text(text: str) -> bool:
    """Type text into the focused window without using the clipboard.

    Returns False only if nothing could be sent (so a fallback won't duplicate
    text that was partly typed).
    """
    inputs = _text_to_inputs(text)
    chunk = 400  # events per SendInput call; keeps slow apps from dropping keys
    for i in range(0, len(inputs), chunk):
        if not _send(inputs[i:i + chunk]):
            return i > 0
        if i + chunk < len(inputs):
            time.sleep(0.005)
    return True


# -- Clipboard fallback -------------------------------------------------------

def _open_clipboard(retries: int = 10) -> bool:
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def _get_clipboard_text() -> str | None:
    if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
        return None
    if not _open_clipboard():
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def _alloc(data: bytes) -> int | None:
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        return None
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        return None
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(handle)
    return handle


def _set_private_clipboard_text(text: str) -> bool:
    """Put text on the clipboard, excluded from clipboard history and cloud sync.

    See "Cloud Clipboard and Clipboard History Formats" in the Win32 docs:
    ExcludeClipboardContentFromMonitorProcessing, CanIncludeInClipboardHistory=0
    and CanUploadToCloudClipboard=0.
    """
    if not _open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        handle = _alloc((text + "\0").encode("utf-16-le"))
        if not handle or not user32.SetClipboardData(CF_UNICODETEXT, handle):
            if handle:
                kernel32.GlobalFree(handle)
            return False
        zero_dword = (0).to_bytes(4, "little")
        for fmt_name, payload in (
            ("ExcludeClipboardContentFromMonitorProcessing", b"\0"),
            ("CanIncludeInClipboardHistory", zero_dword),
            ("CanUploadToCloudClipboard", zero_dword),
        ):
            fmt = user32.RegisterClipboardFormatW(fmt_name)
            h = _alloc(payload)
            if fmt and h and not user32.SetClipboardData(fmt, h):
                kernel32.GlobalFree(h)
        return True
    finally:
        user32.CloseClipboard()


def paste_text_private(text: str) -> bool:
    original = _get_clipboard_text()
    if not _set_private_clipboard_text(text):
        log.error("Could not open the clipboard")
        return False
    time.sleep(0.03)
    ok = _send([
        _key(VK_CONTROL), _key(VK_V),
        _key(VK_V, flags=KEYEVENTF_KEYUP), _key(VK_CONTROL, flags=KEYEVENTF_KEYUP),
    ])

    def _restore():
        time.sleep(0.4)
        if original is not None:
            # Also marked private, so restoring doesn't add a duplicate history entry.
            _set_private_clipboard_text(original)
        elif _open_clipboard():
            user32.EmptyClipboard()
            user32.CloseClipboard()

    threading.Thread(target=_restore, daemon=True).start()
    return ok


# -- Public API ---------------------------------------------------------------

def insert_text(text: str) -> None:
    """Insert text at the cursor of the focused window."""
    if not text:
        return
    wait_for_modifiers_released()
    if len(text) <= TYPE_MAX_CHARS:
        log.debug("Typing %d characters", len(text))
        if type_text(text):
            return
        log.warning("Typing failed, falling back to private clipboard paste")
    else:
        log.debug("Pasting %d characters via private clipboard", len(text))
    paste_text_private(text)
