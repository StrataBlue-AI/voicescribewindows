"""Tk UI on its own thread: recording pill, download progress, Settings, About.

pystray owns the main thread, so every Tk call happens on the UI thread.
Other threads talk to it through UI.post(...), which queues the call.
"""

import ctypes
import logging
import os
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from config import AVAILABLE_MODELS, get_app_dir, get_model_info
import hotkey

log = logging.getLogger(__name__)

APP_VERSION = "1.1.0"

PRIVACY_TEXT = (
    "Audio stays in memory and is never written to disk. "
    "Transcripts are typed straight into your app and kept out of clipboard "
    "history. After a model is downloaded, VoiceScribe makes no network calls."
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
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE = 0x0001, 0x0002, 0x0010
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
_PILL_BG = "#1f1f23"
_DOT = {"recording": "#e5484d", "transcribing": "#f5a524", "progress": "#3e8ef7"}


def _work_area() -> tuple[int, int, int, int]:
    """Desktop area above the taskbar, in physical pixels."""
    class RECT(ctypes.Structure):
        _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long),
                    ("r", ctypes.c_long), ("b", ctypes.c_long)]
    rect = RECT()
    _user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
    return rect.l, rect.t, rect.r, rect.b


class _Pill:
    W, H = 232, 44

    def __init__(self, root: tk.Tk, level_source: Callable[[], float]):
        self.root = root
        self.level_source = level_source
        self.scale = max(root.winfo_fpixels("1i") / 96.0, 1.0)
        self.w, self.h = int(self.W * self.scale), int(self.H * self.scale)
        self.mode: str | None = None
        self.text = ""
        self.fraction = 0.0
        self._tick = 0

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=_TRANSPARENT)
        self.win.attributes("-transparentcolor", _TRANSPARENT)
        self.win.attributes("-topmost", True)
        left, _top, right, bottom = _work_area()
        x = left + (right - left - self.w) // 2
        y = bottom - self.h - int(24 * self.scale)
        self.win.geometry(f"{self.w}x{self.h}+{x}+{y}")
        self.canvas = tk.Canvas(self.win, width=self.w, height=self.h,
                                bg=_TRANSPARENT, highlightthickness=0, bd=0)
        self.canvas.pack()
        self.win.update_idletasks()

        self.hwnd = _user32.GetAncestor(self.win.winfo_id(), GA_ROOT)
        style = _user32.GetWindowLongPtrW(self.hwnd, GWL_EXSTYLE)
        _user32.SetWindowLongPtrW(self.hwnd, GWL_EXSTYLE,
                                  style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
        _user32.ShowWindow(self.hwnd, SW_HIDE)
        self.visible = False

    def show(self, mode: str, text: str = "", fraction: float = 0.0) -> None:
        self.mode, self.text, self.fraction = mode, text, fraction
        if not self.visible:
            _user32.ShowWindow(self.hwnd, SW_SHOWNOACTIVATE)
            _user32.SetWindowPos(self.hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                                 SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            self.visible = True
        self.draw()

    def hide(self) -> None:
        self.mode = None
        if self.visible:
            _user32.ShowWindow(self.hwnd, SW_HIDE)
            self.visible = False

    def _rounded(self, x0, y0, x1, y1, r, **kw) -> None:
        c = self.canvas
        c.create_oval(x0, y0, x0 + 2 * r, y1, **kw)
        c.create_oval(x1 - 2 * r, y0, x1, y1, **kw)
        c.create_rectangle(x0 + r, y0, x1 - r, y1, **kw)

    def draw(self) -> None:
        if not self.visible or self.mode is None:
            return
        s = self.scale
        c = self.canvas
        c.delete("all")
        self._tick += 1
        self._rounded(0, 0, self.w, self.h, self.h // 2, fill=_PILL_BG, outline=_PILL_BG)

        cy = self.h // 2
        dot_r = int(5 * s)
        dot_x = int(22 * s)
        color = _DOT.get(self.mode, "#888888")
        if self.mode == "recording" and (self._tick // 12) % 2:
            color = "#9e2f33"  # slow blink
        c.create_oval(dot_x - dot_r, cy - dot_r, dot_x + dot_r, cy + dot_r, fill=color, outline="")

        font = ("Segoe UI", 10)
        text_x = int(36 * s)
        if self.mode == "recording":
            c.create_text(text_x, cy, text="Listening", anchor="w", fill="#f2f2f2", font=font)
            # Live mic meter: 9 bars, centre bars react most
            level = self.level_source()
            bars, bw, gap = 9, int(4 * s), int(3 * s)
            x = self.w - int(20 * s) - bars * (bw + gap)
            for i in range(bars):
                weight = 1.0 - abs(i - bars // 2) / (bars / 1.4)
                h = max(int(3 * s), int(level * weight * (self.h - 16 * s)))
                c.create_rectangle(x, cy - h // 2, x + bw, cy + h // 2, fill="#f2f2f2", outline="")
                x += bw + gap
        elif self.mode == "transcribing":
            dots = "." * (1 + (self._tick // 6) % 3)
            c.create_text(text_x, cy, text="Transcribing" + dots, anchor="w", fill="#f2f2f2", font=font)
        elif self.mode == "progress":
            c.create_text(text_x, cy - int(7 * s), text=self.text, anchor="w", fill="#f2f2f2",
                          font=("Segoe UI", 9))
            bx0, bx1 = text_x, self.w - int(20 * s)
            by = cy + int(9 * s)
            c.create_rectangle(bx0, by - 2, bx1, by + 2, fill="#3a3a40", outline="")
            if self.fraction > 0:
                c.create_rectangle(bx0, by - 2, bx0 + int((bx1 - bx0) * self.fraction), by + 2,
                                   fill=_DOT["progress"], outline="")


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

    # -- thread plumbing ------------------------------------------------------

    def start(self) -> None:
        threading.Thread(target=self._run, name="ui", daemon=True).start()
        self._ready.wait(5)

    def post(self, fn: Callable, *args) -> None:
        self._queue.put((fn, args))

    def stop(self) -> None:
        self.post(lambda: self._root.quit() if self._root else None)

    def _run(self) -> None:
        self._root = tk.Tk()
        self._root.withdraw()
        self._root.title("VoiceScribe")
        try:
            from PIL import ImageTk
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
        self._root.after(33, self._pump)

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

    # -- dialogs --------------------------------------------------------------

    def show_error(self, title: str, message: str) -> None:
        self.post(lambda: messagebox.showerror(title, message, parent=self._root))

    def open_about(self, offline: bool, model_label: str) -> None:
        self.post(self._build_about, offline, model_label)

    def _build_about(self, offline: bool, model_label: str) -> None:
        if self._about is not None and self._about.winfo_exists():
            self._about.lift()
            self._about.focus_force()
            return
        win = self._about = tk.Toplevel(self._root)
        win.title("About VoiceScribe")
        win.resizable(False, False)
        frm = ttk.Frame(win, padding=16)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"VoiceScribe {APP_VERSION}", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        ttk.Label(frm, text="Private, local dictation for Windows.").pack(anchor="w", pady=(0, 10))
        ttk.Label(frm, text="Privacy", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(frm, text=PRIVACY_TEXT, wraplength=420, justify="left").pack(anchor="w", pady=(0, 6))
        status = "On: no network connections" if offline else "Downloading a model"
        ttk.Label(frm, text=f"Offline mode: {status}\nModel: {model_label}").pack(anchor="w", pady=(0, 10))
        ttk.Label(frm, text="Models and licenses", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(frm, text=ATTRIBUTION_TEXT, wraplength=420, justify="left").pack(anchor="w", pady=(0, 10))
        row = ttk.Frame(frm)
        row.pack(fill="x")
        ttk.Button(row, text="Open data folder",
                   command=lambda: os.startfile(get_app_dir())).pack(side="left")
        ttk.Button(row, text="Close", command=win.destroy).pack(side="right")
        win.focus_force()

    def open_settings(self, config: dict, devices: list[str], downloaded: set[str],
                      on_save: Callable[[dict], None]) -> None:
        self.post(self._build_settings, config, devices, downloaded, on_save)

    def _build_settings(self, config: dict, devices: list[str], downloaded: set[str],
                        on_save: Callable[[dict], None]) -> None:
        if self._settings is not None and self._settings.winfo_exists():
            self._settings.lift()
            self._settings.focus_force()
            return
        win = self._settings = tk.Toplevel(self._root)
        win.title("VoiceScribe Settings")
        win.resizable(False, False)
        frm = ttk.Frame(win, padding=16)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        row = 0

        def label(text):
            ttk.Label(frm, text=text).grid(row=row, column=0, sticky="nw", padx=(0, 12), pady=4)

        # Model
        def model_text(m):
            suffix = "" if m["name"] in downloaded else f"  ({m['size_mb']} MB download)"
            return m["label"] + suffix
        model_labels = [model_text(m) for m in AVAILABLE_MODELS]
        model_var = tk.StringVar(value=next(
            (model_text(m) for m in AVAILABLE_MODELS if m["name"] == config["model"]), model_labels[0]))
        label("Model")
        ttk.Combobox(frm, textvariable=model_var, values=model_labels, state="readonly",
                     width=58).grid(row=row, column=1, sticky="ew", pady=4)
        row += 1

        # Language (Whisper only)
        lang_var = tk.StringVar(value=config.get("language") or "auto")
        label("Language")
        lang_box = ttk.Frame(frm)
        lang_box.grid(row=row, column=1, sticky="w", pady=4)
        ttk.Combobox(lang_box, textvariable=lang_var, values=LANGUAGES, width=8).pack(side="left")
        ttk.Label(lang_box, text="  Whisper only. Parakeet detects the language itself.",
                  foreground="#666").pack(side="left")
        row += 1

        # Hotkey
        hk_var = tk.StringVar(value=hotkey.describe(config.get("hotkey") or []))
        label("Hold to talk")
        hk_box = ttk.Frame(frm)
        hk_box.grid(row=row, column=1, sticky="w", pady=4)
        ttk.Combobox(hk_box, textvariable=hk_var, values=list(hotkey.PRESETS), width=24).pack(side="left")
        ttk.Label(hk_box, text="  Pick one, or type keys like  ctrl + shift + d",
                  foreground="#666").pack(side="left")
        row += 1

        # Microphone
        mic_options = ["System default"] + devices
        mic_var = tk.StringVar(value=config.get("microphone") or "System default")
        label("Microphone")
        ttk.Combobox(frm, textvariable=mic_var, values=mic_options, state="readonly",
                     width=58).grid(row=row, column=1, sticky="ew", pady=4)
        row += 1

        # Vocabulary
        label("Vocabulary")
        vocab_box = ttk.Frame(frm)
        vocab_box.grid(row=row, column=1, sticky="ew", pady=4)
        vocab_text = tk.Text(vocab_box, width=60, height=7, font=("Segoe UI", 9), wrap="none")
        vocab_text.insert("1.0", "\n".join(config.get("vocabulary") or []))
        vocab_text.pack(fill="x")
        ttk.Label(vocab_box, foreground="#666", justify="left", text=(
            "One per line. A name like  StrataBlue  also fixes \"strata blue\".\n"
            "For other fixes use  heard words => Correct Words")).pack(anchor="w")
        row += 1

        # Toggles
        overlay_var = tk.BooleanVar(value=config.get("show_overlay", True))
        startup_var = tk.BooleanVar(value=config.get("start_with_windows", False))
        ttk.Checkbutton(frm, text="Show recording overlay", variable=overlay_var).grid(
            row=row, column=1, sticky="w", pady=(8, 0))
        row += 1
        ttk.Checkbutton(frm, text="Start VoiceScribe when I sign in to Windows",
                        variable=startup_var).grid(row=row, column=1, sticky="w")
        row += 1

        def save():
            keys = _parse_hotkey(hk_var.get())
            if keys is None:
                messagebox.showerror("Hotkey", f"Couldn't read the hotkey \"{hk_var.get()}\".",
                                     parent=win)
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
                if not messagebox.askokcancel(
                        "Download model",
                        f"{info['label']} needs a one-time {info['size_mb']} MB download. "
                        "This is the only time VoiceScribe goes online. Continue?", parent=win):
                    return
            win.destroy()
            threading.Thread(target=on_save, args=(new,), daemon=True).start()

        btns = ttk.Frame(frm)
        btns.grid(row=row, column=0, columnspan=2, sticky="e", pady=(14, 0))
        ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right")
        ttk.Button(btns, text="Save", command=save).pack(side="right", padx=(0, 8))
        win.bind("<Escape>", lambda _e: win.destroy())
        win.focus_force()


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
