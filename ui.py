"""Tk UI on its own thread: recording pill, download progress, Settings, About.

pystray owns the main thread, so every Tk call happens on the UI thread.
Other threads talk to it through UI.post(...), which queues the call.

The look follows the StrataBlue Design System (see theme.py).
"""

import ctypes
import logging
import math
import os
import queue
import threading
import time
import tkinter as tk
from collections import deque
from tkinter import ttk
from typing import Callable

from PIL import Image, ImageDraw, ImageTk

from config import AVAILABLE_MODELS, get_app_dir, get_model_info
from edition import APP_NAME, AUTHOR, PUBLISHER
import hotkey
import theme
from theme import BG, BORDER, BORDER_SOFT, CYAN, DANGER, FG, FG_2, FG_3, SUCCESS, SURFACE, WARN

log = logging.getLogger(__name__)

APP_VERSION = "1.1.0"

PRIVACY_TEXT = (
    "Audio stays in memory and is never written to disk. "
    "Transcripts are typed straight into your app and kept out of clipboard "
    f"history. After a model is downloaded, {APP_NAME} makes no network calls."
)

ATTRIBUTION_TEXT = (
    "Parakeet TDT 0.6B v3 by NVIDIA, licensed CC-BY-4.0 "
    "(ONNX export by istupakov/onnx-asr).\n"
    "Whisper by OpenAI (MIT), run with faster-whisper (MIT)."
)

LANGUAGES = ["auto", "en", "es", "fr", "de", "it", "pt", "nl", "pl", "sv", "da",
             "fi", "no", "cs", "ru", "uk", "ja", "ko", "zh", "ar", "hi", "tr"]

# Win32 bits for a pill that never takes focus
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
HWND_TOPMOST = -1
SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0004, 0x0010
GA_ROOT = 2

_user32 = ctypes.windll.user32
_user32.GetAncestor.restype = ctypes.c_void_p
_user32.GetAncestor.argtypes = (ctypes.c_void_p, ctypes.c_uint)
_user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_user32.GetWindowLongPtrW.argtypes = (ctypes.c_void_p, ctypes.c_int)
_user32.SetWindowLongPtrW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t)
_user32.ShowWindow.argtypes = (ctypes.c_void_p, ctypes.c_int)
_user32.SetWindowPos.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_uint)

_TRANSPARENT = "#010203"


def _work_area() -> tuple[int, int, int, int]:
    """Desktop area above the taskbar, in physical pixels."""
    class RECT(ctypes.Structure):
        _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                    ("r", ctypes.c_long), ("b", ctypes.c_long)]
    rect = RECT()
    _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
    return rect.l, rect.t, rect.r, rect.b


def _ease_out(t: float) -> float:
    return 1 - (1 - min(max(t, 0.0), 1.0)) ** 4  # ease-out-quart


def _rgba(hex_color: str, alpha: float) -> tuple[int, int, int, int]:
    return theme.rgb(hex_color) + (max(0, min(255, round(alpha * 255))),)


class _Pill:
    """The floating status pill, drawn with Pillow for smooth edges."""

    W, H = 260, 48
    BARS = 14
    SS = 3          # supersampling
    FADE_IN, FADE_OUT = 0.18, 0.14

    def __init__(self, root: tk.Tk, level_source: Callable[[], float]):
        self.root = root
        self.level_source = level_source
        self.scale = max(root.winfo_fpixels("1i") / 96.0, 1.0)
        self.w, self.h = int(self.W * self.scale), int(self.H * self.scale)
        self.mode: str | None = None
        self.text = ""
        self.fraction = 0.0
        self.history: deque[float] = deque([0.0] * self.BARS, maxlen=self.BARS)
        self._mode_since = 0.0
        self._appear = 0.0
        self._leaving: float | None = None
        self._alpha = -1.0
        self.font = theme.pil_font(round(13 * self.scale), "semibold")
        self.font_small = theme.pil_font(round(12 * self.scale), "regular")
        self.font_mono = theme.pil_font(round(12 * self.scale), "regular")

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=_TRANSPARENT)
        self.win.attributes("-transparentcolor", _TRANSPARENT)
        self.win.attributes("-topmost", True)
        left, _top, right, bottom = _work_area()
        self.x = left + (right - left - self.w) // 2
        self.y = bottom - self.h - int(28 * self.scale)
        self.win.geometry(f"{self.w}x{self.h}+{self.x}+{self.y}")
        self.photo = ImageTk.PhotoImage("RGB", (self.w, self.h))
        tk.Label(self.win, image=self.photo, bd=0, bg=_TRANSPARENT,
                 highlightthickness=0).pack()
        self.win.update_idletasks()

        self.hwnd = _user32.GetAncestor(self.win.winfo_id(), GA_ROOT)
        style = _user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
        _user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE,
                                  style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
        _user32.ShowWindow(self.hwnd, SW_HIDE)
        self.visible = False

    # -- state ---------------------------------------------------------------

    def show(self, mode: str, text: str = "", fraction: float = 0.0) -> None:
        if mode != self.mode:
            self._mode_since = time.monotonic()
            if mode == "recording":
                self.history.extend([0.0] * self.BARS)
        self.mode, self.text, self.fraction = mode, text, fraction
        if not self.visible:
            self._appear = time.monotonic()
            self._set_alpha(0.0)
            _user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
            _user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            self.visible = True
        elif self._leaving is not None:
            # Came back while fading out: fade in again from the current level
            self._appear = time.monotonic() - self.FADE_IN * max(self._alpha, 0.0)
        self._leaving = None
        self.draw()

    def hide(self) -> None:
        if self.visible and self._leaving is None:
            self._leaving = time.monotonic()

    def _hide_now(self) -> None:
        self.mode = None
        self._leaving = None
        if self.visible:
            _user32.ShowWindow(self.hwnd, SW_HIDE)
            self.visible = False

    def _set_alpha(self, a: float) -> None:
        if abs(a - self._alpha) > 0.01:
            self._alpha = a
            self.win.attributes("-alpha", a)

    # -- drawing -------------------------------------------------------------

    def draw(self) -> None:
        if not self.visible or self.mode is None:
            return
        now = time.monotonic()
        t_in = _ease_out((now - self._appear) / self.FADE_IN)
        t_out = 0.0
        if self._leaving is not None:
            t_out = min((now - self._leaving) / self.FADE_OUT, 1.0)
            if t_out >= 1.0:
                self._hide_now()
                return
        self._set_alpha(t_in * (1 - t_out ** 2))
        lift = round((1 - t_in) * 10 * self.scale + t_out * 6 * self.scale)
        _user32.SetWindowPos(self.hwnd, None, self.x, self.y + lift, 0, 0,
                             SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
        self.photo.paste(self._render(now))

    def _render(self, now: float) -> Image.Image:
        s, S = self.scale, self.SS
        W, H = self.w * S, self.h * S
        cy = H / 2
        img = Image.new("RGBA", (W, H), theme.rgb(_TRANSPARENT) + (255,))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H // 2, fill=theme.SURFACE,
                            outline=theme.BORDER, width=S)

        fx = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        e = ImageDraw.Draw(fx)
        hx, hr = 24 * s * S, 6 * s * S
        since = now - self._mode_since

        if self.mode == "recording":
            phase = (since % 1.4) / 1.4
            ring = hr + 9 * s * S * _ease_out(phase)
            e.polygon(theme.hexagon(hx, cy, ring), fill=_rgba(DANGER, 0.35 * (1 - phase)))
            e.polygon(theme.hexagon(hx, cy, hr), fill=_rgba(DANGER, 1))
            # Scrolling waveform: newest bar on the right, older bars fade out
            self.history.append(max(0.0, min(1.0, self.level_source())))
            bw, gap = 3 * s * S, 2.5 * s * S
            x = W - 22 * s * S - self.BARS * (bw + gap) + gap
            max_h = H - 20 * s * S
            for i, lvl in enumerate(self.history):
                bh = max(3 * s * S, (lvl ** 0.7) * max_h)
                alpha = 0.3 + 0.7 * (i / (self.BARS - 1))
                e.rounded_rectangle((x, cy - bh / 2, x + bw, cy + bh / 2), radius=bw / 2,
                                    fill=_rgba(CYAN, alpha))
                x += bw + gap
        elif self.mode == "transcribing":
            e.polygon(theme.hexagon(hx, cy, hr + 1 * s * S, rotation=since * 120),
                      outline=_rgba(CYAN, 1), width=round(1.8 * s * S))
            for i in range(3):
                t = since * 2 * math.pi * 1.1 - i * 0.7
                dy = math.sin(t) * 3.5 * s * S
                a = 0.45 + 0.55 * (math.sin(t) + 1) / 2
                dx = W - (46 - i * 11) * s * S
                r = 2.6 * s * S
                e.ellipse((dx - r, cy - dy - r, dx + r, cy - dy + r), fill=_rgba(CYAN, a))
        elif self.mode == "progress":
            e.polygon(theme.hexagon(hx, cy, hr, rotation=since * 60),
                      outline=_rgba(CYAN, 1), width=round(1.8 * s * S))
            bx0, bx1 = 42 * s * S, W - 22 * s * S
            by, th = cy + 9 * s * S, 3 * s * S
            e.rounded_rectangle((bx0, by - th / 2, bx1, by + th / 2), radius=th / 2,
                                fill=_rgba(BORDER, 1))
            if self.fraction > 0:
                fill_x = bx0 + max(th, (bx1 - bx0) * min(self.fraction, 1.0))
                e.rounded_rectangle((bx0, by - th / 2, fill_x, by + th / 2), radius=th / 2,
                                    fill=_rgba(CYAN, 1))
            else:  # waiting for the first byte: a sliding sheen
                seg = (bx1 - bx0) * 0.25
                p = (since % 1.2) / 1.2
                sx = bx0 + (bx1 - bx0 + seg) * p - seg
                e.rounded_rectangle((max(bx0, sx), by - th / 2, min(bx1, sx + seg), by + th / 2),
                                    radius=th / 2, fill=_rgba(CYAN, 0.8))

        img = Image.alpha_composite(img, fx).convert("RGB")
        img = img.resize((self.w, self.h), Image.LANCZOS)

        # Text at 1x so glyphs stay crisp
        t = ImageDraw.Draw(img)
        tx, mid = round(42 * s), self.h / 2
        if self.mode == "recording":
            t.text((tx, mid), "Listening", font=self.font, fill=FG, anchor="lm")
            secs = int(since)
            tw = t.textlength("Listening", font=self.font)
            t.text((tx + tw + 8 * s, mid), f"{secs // 60}:{secs % 60:02d}", font=self.font_mono,
                   fill=FG_3, anchor="lm")
        elif self.mode == "transcribing":
            t.text((tx, mid), "Transcribing", font=self.font, fill=FG, anchor="lm")
        elif self.mode == "progress":
            t.text((tx, mid - 6 * s), self.text, font=self.font_small, fill=FG, anchor="lm")
        return img


class UI:
    def __init__(self, level_source: Callable[[], float]):
        self._level_source = level_source
        self._queue: queue.Queue = queue.Queue()
        self._ready = threading.Event()
        self._root: tk.Tk | None = None
        self._pill: _Pill | None = None
        self._settings: tk.Toplevel | None = None
        self._about: tk.Toplevel | None = None
        self.overlay_enabled = True
        self.fonts: theme.Fonts | None = None
        self.scale = 1.0

    # -- thread plumbing ------------------------------------------------------

    def start(self) -> None:
        threading.Thread(target=self._run, name="ui", daemon=True).start()
        self._ready.wait(5)

    def post(self, fn: Callable, *args) -> None:
        self._queue.put((fn, args))

    def stop(self) -> None:
        self.post(lambda: self._root.quit() if self._root else None)

    def _run(self) -> None:
        theme.load_bundled_fonts()
        self._root = tk.Tk()
        self._root.withdraw()
        self._root.title(APP_NAME)
        self.scale = max(self._root.winfo_fpixels("1i") / 96.0, 1.0)
        try:
            self.fonts = theme.install(self._root)
        except Exception:
            log.exception("Theme unavailable")
            self.fonts = theme.Fonts(self._root)
        try:
            from icons import make_icon
            self._icon_photo = ImageTk.PhotoImage(make_icon("idle", 32))
            self._root.iconphoto(True, self._icon_photo)  # applies to all dialogs
        except Exception:
            log.debug("Window icon unavailable", exc_info=True)
        try:
            self._pill = _Pill(self._root, self._level_source)
        except Exception:
            log.exception("Overlay unavailable")
        self._ready.set()
        self._pump()
        self._root.mainloop()

    def _pump(self) -> None:
        # Schedule first: a modal dialog runs a nested event loop inside fn(),
        # and the pill should keep animating while it's open.
        self._root.after(33, self._pump)
        try:
            while True:
                fn, args = self._queue.get_nowait()
                try:
                    fn(*args)
                except Exception:
                    log.exception("UI call failed")
        except queue.Empty:
            pass
        if self._pill is not None and self._pill.visible:
            self._pill.draw()

    # -- pill (safe to call from any thread) ---------------------------------

    def show_recording(self) -> None:
        if self.overlay_enabled:
            self.post(lambda: self._pill and self._pill.show("recording"))

    def show_transcribing(self) -> None:
        if self.overlay_enabled:
            self.post(lambda: self._pill and self._pill.show("transcribing"))

    def show_progress(self, text: str, fraction: float) -> None:
        # Shown even with the overlay off: a first-run download must be visible.
        self.post(lambda: self._pill and self._pill.show("progress", text, fraction))

    def hide_pill(self) -> None:
        self.post(lambda: self._pill and self._pill.hide())

    # -- building blocks ------------------------------------------------------

    def _px(self, v: float) -> int:
        return max(1, round(v * self.scale))

    def _window(self, title: str) -> tk.Toplevel:
        win = tk.Toplevel(self._root)
        win.withdraw()
        win.title(title)
        win.configure(bg=BG)
        win.resizable(False, False)
        return win

    @staticmethod
    def _tracked(text: str) -> str:
        """Uppercase with hair spaces: the eyebrow's wide letter-spacing."""
        return " ".join(text.upper())

    def _label(self, parent, text, font=None, fg=FG, **kw) -> tk.Label:
        return tk.Label(parent, text=text, font=font or self.fonts.body, fg=fg, bg=BG,
                        bd=0, highlightthickness=0, **kw)

    def _header(self, parent, eyebrow: str, subtitle: str) -> None:
        f = self.fonts
        self._label(parent, self._tracked(eyebrow), f.eyebrow, CYAN).pack(anchor="w")
        title = tk.Frame(parent, bg=BG)
        title.pack(anchor="w", pady=(self._px(4), 0))
        # The wordmark's light/bold contrast: Voice light, Scribe strong
        self._label(title, "Voice", f.title_light).pack(side="left")
        self._label(title, "Scribe", f.title_strong).pack(side="left")
        self._label(parent, subtitle, f.body, FG_2).pack(anchor="w", pady=(self._px(2), 0))

    def _rule(self, parent, tick: bool = True) -> tk.Frame:
        """Hairline section break with a short cyan tick at its start."""
        row = tk.Frame(parent, bg=BG)
        if tick:
            tk.Frame(row, bg=CYAN, width=self._px(20), height=self._px(2)).pack(side="left")
        tk.Frame(row, bg=BORDER_SOFT, height=1).pack(side="left", fill="x", expand=True)
        return row

    def _section(self, parent, row: int, icon: str, text: str) -> None:
        box = tk.Frame(parent, bg=BG)
        box.grid(row=row, column=0, columnspan=2, sticky="ew",
                 pady=(self._px(18), self._px(8)))
        self._rule(box).pack(fill="x")
        head = tk.Frame(box, bg=BG)
        head.pack(anchor="w", pady=(self._px(12), 0))
        if self.fonts.icon_small:
            self._label(head, icon, self.fonts.icon_small, CYAN).pack(side="left", padx=(0, self._px(8)))
        self._label(head, self._tracked(text), self.fonts.eyebrow, CYAN).pack(side="left")

    def _hint(self, parent, text: str, **kw) -> tk.Label:
        return self._label(parent, text, self.fonts.caption, FG_3, justify="left", anchor="w", **kw)

    def _button(self, parent, text: str, command, primary: bool = False) -> ttk.Button:
        return ttk.Button(parent, text=text, command=command, cursor="hand2",
                          style="Primary.TButton" if primary else "Ghost.TButton")

    def _combo(self, parent, var, values, readonly=True, width=40) -> ttk.Combobox:
        return ttk.Combobox(parent, textvariable=var, values=values, width=width,
                            state="readonly" if readonly else "normal",
                            style="SB.TCombobox", font=self.fonts.body)

    # -- dialogs --------------------------------------------------------------

    def _dialog(self, parent, title: str, message: str, ok: str = "OK",
                cancel: str | None = None, tone: str = "info") -> bool:
        """A modal StrataBlue message box. Returns True for the OK button."""
        win = self._window(title)
        owner = parent if parent is not None and parent is not self._root \
            and parent.winfo_exists() and parent.winfo_viewable() else None
        if owner is not None:
            win.transient(owner)
        else:
            win.attributes("-topmost", True)
        result = {"ok": False}
        p = self._px
        frm = tk.Frame(win, bg=BG, padx=p(28), pady=p(24))
        frm.pack(fill="both", expand=True)
        color = {"error": DANGER, "warn": WARN}.get(tone, CYAN)
        self._label(frm, self._tracked({"error": "Something went wrong",
                                         "warn": "Heads up"}.get(tone, APP_NAME)),
                    self.fonts.eyebrow, color).pack(anchor="w")
        self._label(frm, title, self.fonts.heading).pack(anchor="w", pady=(p(6), p(6)))
        self._label(frm, message, self.fonts.body, FG_2, wraplength=p(380),
                    justify="left").pack(anchor="w")

        def close(value: bool):
            result["ok"] = value
            win.destroy()

        btns = tk.Frame(frm, bg=BG)
        btns.pack(fill="x", pady=(p(22), 0))
        self._button(btns, ok, lambda: close(True), primary=True).pack(side="right")
        if cancel:
            self._button(btns, cancel, lambda: close(False)).pack(side="right", padx=(0, p(8)))
        win.bind("<Return>", lambda _e: close(True))
        win.bind("<Escape>", lambda _e: close(False))
        win.protocol("WM_DELETE_WINDOW", lambda: close(False))
        theme.present(win)
        win.grab_set()
        win.wait_window()
        return result["ok"]

    def show_error(self, title: str, message: str) -> None:
        self.post(lambda: self._dialog(self._root, title, message, tone="error"))

    def open_about(self, offline: bool, model_label: str) -> None:
        self.post(self._build_about, offline, model_label)

    def _build_about(self, offline: bool, model_label: str) -> None:
        if self._about is not None and self._about.winfo_exists():
            self._about.lift()
            self._about.focus_force()
            return
        f, p = self.fonts, self._px
        win = self._about = self._window(f"About {APP_NAME}")
        frm = tk.Frame(win, bg=BG, padx=p(28), pady=p(24))
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        head = tk.Frame(frm, bg=BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew")
        self._header(head, "About", "Private, local dictation for Windows.")
        version = f"v{APP_VERSION}"
        chip = theme.chip(version, f, self.scale)
        tk.Label(head, image=chip, text=version, compound="center", font=f.caption,
                 fg=FG_2, bg=BG, bd=0).place(relx=1.0, rely=0.0, anchor="ne")

        # Status
        self._section(frm, 1, theme.ICON_INFO, "Status")
        status_ok = offline
        rows = [("Offline mode", "On. No network connections." if offline else "Downloading a model",
                 SUCCESS if status_ok else WARN),
                ("Model", model_label, None)]
        for i, (name, value, dot) in enumerate(rows):
            self._label(frm, name, f.body, FG_2).grid(row=2 + i, column=0, sticky="w",
                                                     padx=(0, p(24)), pady=p(3))
            val = tk.Frame(frm, bg=BG)
            val.grid(row=2 + i, column=1, sticky="w", pady=p(3))
            if dot:
                self._label(val, "●", f.caption, dot).pack(side="left", padx=(0, p(6)))
            self._label(val, value, f.body_semi).pack(side="left")

        # Privacy
        self._section(frm, 4, theme.ICON_LOCK, "Privacy")
        self._label(frm, PRIVACY_TEXT, f.body, FG_2, wraplength=p(440), justify="left").grid(
            row=5, column=0, columnspan=2, sticky="w")

        # Licenses
        self._section(frm, 6, theme.ICON_BOOK, "Models and licenses")
        self._label(frm, ATTRIBUTION_TEXT, f.body, FG_2, wraplength=p(440), justify="left").grid(
            row=7, column=0, columnspan=2, sticky="w")

        credit = f"Created by {AUTHOR}."
        if PUBLISHER != AUTHOR:
            credit += f" Published by {PUBLISHER}."
        self._label(frm, credit, f.caption, FG_3).grid(
            row=8, column=0, columnspan=2, sticky="w", pady=(p(18), 0))

        foot = tk.Frame(frm, bg=BG)
        foot.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(p(20), 0))
        self._button(foot, "Close", win.destroy, primary=True).pack(side="right")
        self._button(foot, "Open Data Folder",
                     lambda: os.startfile(get_app_dir())).pack(side="right", padx=(0, p(8)))
        win.bind("<Escape>", lambda _e: win.destroy())
        theme.present(win)

    def open_settings(self, config: dict, devices: list[str], downloaded: set[str],
                      on_save: Callable[[dict], None]) -> None:
        self.post(self._build_settings, config, devices, downloaded, on_save)

    def _build_settings(self, config: dict, devices: list[str], downloaded: set[str],
                        on_save: Callable[[dict], None]) -> None:
        if self._settings is not None and self._settings.winfo_exists():
            self._settings.lift()
            self._settings.focus_force()
            return
        f, p = self.fonts, self._px
        win = self._settings = self._window(f"{APP_NAME} Settings")
        frm = tk.Frame(win, bg=BG, padx=p(28), pady=p(24))
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        row = 0

        head = tk.Frame(frm, bg=BG)
        head.grid(row=row, column=0, columnspan=2, sticky="ew")
        self._header(head, "Settings", "Hold a key, speak, let go. Your words land where you type.")
        row += 1

        def label(text):
            self._label(frm, text, f.body, FG_2).grid(row=row, column=0, sticky="nw",
                                                     padx=(0, p(20)), pady=(p(9), p(4)))

        def control(widget, hint: str | None = None, stretch: bool = True):
            box = tk.Frame(frm, bg=BG)
            box.grid(row=row, column=1, sticky="ew", pady=p(4))
            widget(box).pack(fill="x" if stretch else "none", anchor="w")
            if hint:
                self._hint(box, hint).pack(anchor="w", pady=(p(5), 0))

        # -- Transcription
        self._section(frm, row, theme.ICON_GLOBE, "Transcription")
        row += 1

        def model_text(m):
            suffix = "" if m["name"] in downloaded else f"   {m['size_mb']} MB download"
            return m["label"] + suffix
        model_labels = [model_text(m) for m in AVAILABLE_MODELS]
        model_var = tk.StringVar(value=next(
            (model_text(m) for m in AVAILABLE_MODELS if m["name"] == config["model"]), model_labels[0]))
        label("Model")
        control(lambda b: self._combo(b, model_var, model_labels, width=72))
        row += 1

        lang_var = tk.StringVar(value=config.get("language") or "auto")
        label("Language")
        control(lambda b: self._combo(b, lang_var, LANGUAGES, readonly=False, width=10),
                "Whisper only. Parakeet detects the language itself.", stretch=False)
        row += 1

        # -- Input
        self._section(frm, row, theme.ICON_MIC, "Input")
        row += 1
        hk_var = tk.StringVar(value=hotkey.describe(config.get("hotkey") or []))
        label("Hold to talk")
        control(lambda b: self._combo(b, hk_var, list(hotkey.PRESETS), readonly=False, width=24),
                "Pick one, or type keys like  ctrl + shift + d", stretch=False)
        row += 1

        mic_options = ["System default"] + devices
        mic_var = tk.StringVar(value=config.get("microphone") or "System default")
        label("Microphone")
        control(lambda b: self._combo(b, mic_var, mic_options, width=48))
        row += 1

        # -- Vocabulary
        self._section(frm, row, theme.ICON_BOOK, "Vocabulary")
        row += 1
        vocab_box = tk.Frame(frm, bg=BG)
        vocab_box.grid(row=row, column=0, columnspan=2, sticky="ew")
        field = ttk.Frame(vocab_box, style="Field.TFrame", padding=p(4))
        field.pack(fill="x")
        vocab_text = tk.Text(field, height=4, width=1, font=f.body, wrap="none", bg=SURFACE, fg=FG,
                             insertbackground=CYAN, selectbackground=theme.BLUE,
                             selectforeground=FG, relief="flat", bd=0, highlightthickness=0,
                             padx=p(8), pady=p(6), undo=True)
        vocab_text.insert("1.0", "\n".join(config.get("vocabulary") or []))
        vocab_text.pack(fill="both", expand=True)
        vocab_text.bind("<FocusIn>", lambda _e: field.configure(style="FieldFocus.TFrame"))
        vocab_text.bind("<FocusOut>", lambda _e: field.configure(style="Field.TFrame"))
        self._hint(vocab_box, "One per line. A name like  StrataBlue  also fixes \"strata blue\".\n"
                              "For other fixes use  heard words => Correct Words").pack(
            anchor="w", pady=(p(6), 0))
        row += 1

        # -- Behavior
        self._section(frm, row, theme.ICON_SETTINGS, "Behavior")
        row += 1
        overlay_var = tk.BooleanVar(value=config.get("show_overlay", True))
        startup_var = tk.BooleanVar(value=config.get("start_with_windows", False))
        toggles = tk.Frame(frm, bg=BG)
        toggles.grid(row=row, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(toggles, text="Show the recording overlay", variable=overlay_var,
                        style="Switch.TCheckbutton", cursor="hand2").pack(anchor="w")
        ttk.Checkbutton(toggles, text=f"Start {APP_NAME} when I sign in to Windows",
                        variable=startup_var, style="Switch.TCheckbutton",
                        cursor="hand2").pack(anchor="w", pady=(p(6), 0))
        row += 1

        def save():
            keys = _parse_hotkey(hk_var.get())
            if keys is None:
                self._dialog(win, "Hotkey not recognized",
                             f"Couldn't read the hotkey \"{hk_var.get()}\". "
                             "Pick a preset, or type keys joined by +.", tone="error")
                return
            new = dict(config)
            new["model"] = AVAILABLE_MODELS[model_labels.index(model_var.get())]["name"]
            new["language"] = lang_var.get().strip().lower() or "auto"
            new["hotkey"] = keys
            new["microphone"] = None if mic_var.get() == "System default" else mic_var.get()
            new["vocabulary"] = [ln.strip() for ln in vocab_text.get("1.0", "end").splitlines() if ln.strip()]
            new["show_overlay"] = overlay_var.get()
            new["start_with_windows"] = startup_var.get()
            info = get_model_info(new["model"])
            if new["model"] not in downloaded and info:
                if not self._dialog(
                        win, "Download model",
                        f"{info['label']} needs a one-time {info['size_mb']} MB download. "
                        f"This is the only time {APP_NAME} goes online.",
                        ok="Download", cancel="Cancel", tone="warn"):
                    return
            win.destroy()
            threading.Thread(target=on_save, args=(new,), daemon=True).start()

        foot = tk.Frame(frm, bg=BG)
        foot.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(p(26), 0))
        self._rule(foot, tick=False).pack(fill="x", pady=(0, p(18)))
        note = tk.Frame(foot, bg=BG)
        note.pack(side="left")
        if f.icon_small:
            self._label(note, theme.ICON_LOCK, f.icon_small, FG_3).pack(side="left", padx=(0, p(6)))
        self._hint(note, "Runs offline. Audio never leaves this PC.").pack(side="left")
        self._button(foot, "Save", save, primary=True).pack(side="right")
        self._button(foot, "Cancel", win.destroy).pack(side="right", padx=(0, p(8)))
        win.bind("<Escape>", lambda _e: win.destroy())
        theme.present(win)


def _parse_hotkey(text: str) -> list[str] | None:
    text = (text or "").strip()
    if text in hotkey.PRESETS:
        return list(hotkey.PRESETS[text])
    keys = [hotkey.normalize(k) for k in text.replace(",", "+").split("+") if k.strip()]
    if not keys:
        return None
    try:
        import keyboard
        for k in keys:
            keyboard.key_to_scan_codes(k)
    except (ValueError, ImportError):
        return None
    return keys
