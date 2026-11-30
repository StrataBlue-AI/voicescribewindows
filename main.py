"""VoiceScribe — private push-to-talk dictation for Windows.

Hold the hotkey (default Ctrl + Win) to record, release to transcribe and type.
Runs as a system-tray application. Nothing leaves the machine.
"""

import os
import sys

# The windowed exe (and pythonw) has no console: sys.stdout/stderr are None,
# and any library that prints (tqdm progress bars, warnings) would crash.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
_HAS_CONSOLE = sys.stderr is not None
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# Offline by default: set before anything imports huggingface_hub. The only
# network use is an explicit model download (see transcriber.download_model).
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"  # the app shows its own
os.environ["DO_NOT_TRACK"] = "1"

import logging  # noqa: E402
import logging.handlers  # noqa: E402
import threading  # noqa: E402

import winsys  # noqa: E402
from edition import APP_NAME  # noqa: E402

winsys.enable_dpi_awareness()

import pystray  # noqa: E402

import transcriber as tx  # noqa: E402
from audio import Recorder, list_input_devices, SAMPLE_RATE  # noqa: E402
from config import AVAILABLE_MODELS, get_app_dir, get_model_info, load_config, save_config  # noqa: E402
from hotkey import HotkeyMonitor, describe  # noqa: E402
from icons import make_icon  # noqa: E402
from sounds import play_start, play_stop  # noqa: E402
from text_inserter import insert_text  # noqa: E402
from ui import UI  # noqa: E402

MIN_RECORDING_SECONDS = 0.3  # shorter than this is an accidental tap


def _setup_logging() -> None:
    # Logs never contain transcript text or audio.
    handlers: list[logging.Handler] = [
        logging.handlers.RotatingFileHandler(
            get_app_dir() / "voicescribe.log", maxBytes=512_000, backupCount=1, encoding="utf-8")
    ]
    if _HAS_CONSOLE:  # no console under pythonw / the windowed exe
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        handlers=handlers,
    )
    for noisy in ("httpx", "httpx2", "huggingface_hub", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


log = logging.getLogger("voicescribe")


class App:
    def __init__(self):
        self.config = load_config()
        self.config["start_with_windows"] = winsys.is_start_with_windows()
        self.recorder = Recorder(device=self.config.get("microphone"))
        self.transcriber = tx.Transcriber()
        self.transcriber.configure(self.config.get("language"), self.config.get("vocabulary"))
        self.hotkey_monitor = HotkeyMonitor(
            on_start=self._on_record_start,
            on_stop=self._on_record_stop,
            keys=self.config.get("hotkey"),
        )
        self.ui = UI(level_source=lambda: self.recorder.level)
        self.ui.overlay_enabled = self.config.get("show_overlay", True)

        self._icon: pystray.Icon | None = None
        self._lock = threading.Lock()
        self._transcribe_lock = threading.Lock()  # keeps outputs in order
        self._loading: str | None = "Starting..."  # text while a model loads
        self._error: str | None = None
        self._recording = False
        self._pending = 0  # transcriptions queued or running

    # -- State ----------------------------------------------------------------

    def _state(self) -> str:
        if self._recording:
            return "recording"
        if self._pending:
            return "transcribing"
        if self._loading:
            return "loading"
        if self._error:
            return "error"
        return "idle"

    def _status_text(self) -> str:
        state = self._state()
        if state == "recording":
            return "Recording..."
        if state == "transcribing":
            return "Transcribing..."
        if state == "loading":
            return self._loading or "Loading..."
        if state == "error":
            return self._error or "Error"
        info = get_model_info(self.transcriber.current_model or "")
        name = info["short"] if info else "model"
        return f"Ready ({name}, {self.transcriber.device or 'cpu'}). Hold {describe(self.config['hotkey'])}"

    def _refresh(self) -> None:
        if self._icon is None:
            return
        try:
            self._icon.icon = make_icon(self._state())
            self._icon.title = f"{APP_NAME}: " + self._status_text()[:100]
            self._icon.update_menu()
        except Exception:
            log.debug("Tray refresh failed", exc_info=True)

    # -- Recording callbacks --------------------------------------------------

    def _on_record_start(self) -> None:
        with self._lock:
            if self._recording or self._loading or self.transcriber.current_model is None:
                return
            self._recording = True
        try:
            self.recorder.start()
        except Exception:
            log.exception("Could not open microphone")
            with self._lock:
                self._recording = False
            self.ui.show_error("Microphone", f"{APP_NAME} couldn't open the microphone. "
                               "Check the microphone in Settings and Windows privacy settings.")
            return
        play_start()
        self.ui.show_recording()
        self._refresh()

    def _on_record_stop(self) -> None:
        with self._lock:
            if not self._recording:
                return
            self._recording = False
            self._pending += 1
        audio = self.recorder.stop()
        play_stop()
        self.ui.show_transcribing()
        self._refresh()

        try:
            if audio.size < SAMPLE_RATE * MIN_RECORDING_SECONDS:
                log.debug("Recording too short, ignored")
                return
            with self._transcribe_lock:
                text = self.transcriber.transcribe(audio)
                log.info("Transcribed %.1fs of audio into %d characters",
                         audio.size / SAMPLE_RATE, len(text))
                if text:
                    insert_text(text)
        except Exception:
            log.exception("Transcription failed")
        finally:
            with self._lock:
                self._pending -= 1
                idle = not self._recording and not self._pending
            if idle:
                self.ui.hide_pill()
            self._refresh()

    # -- Model management -----------------------------------------------------

    def _load_model(self, model_name: str) -> None:
        info = get_model_info(model_name)
        short = info["short"] if info else model_name
        downloading = not tx.is_model_downloaded(model_name)
        self._loading = f"Downloading {short}..." if downloading else f"Loading {short}..."
        self._error = None
        self._refresh()
        if downloading:
            self.ui.show_progress(f"Downloading {short}", 0.0)

        last_pct = [-1]

        def progress(done: int, total: int) -> None:
            pct = int(done * 100 / total) if total else 0
            if pct == last_pct[0]:
                return
            last_pct[0] = pct
            self._loading = f"Downloading {short}... {pct}% of {total // 1_000_000} MB"
            self.ui.show_progress(f"Downloading {short}  {pct}%", done / total if total else 0)
            self._refresh()

        def loading_message() -> None:
            self._loading = f"Loading {short}..."
            self.ui.show_progress(f"Loading {short}", 1.0)
            self._refresh()

        try:
            if downloading:
                tx.download_model(model_name, progress)
                loading_message()
            self.transcriber.load_model(model_name)
            self.config["model"] = model_name
            save_config(self.config)
        except Exception:
            log.exception("Failed to load model %s", model_name)
            self._error = f"Couldn't load {short}. See the log in the data folder."
            self.ui.show_error(APP_NAME, self._error + (
                "\n\nA first-time download needs an internet connection." if downloading else ""))
        finally:
            self._loading = None
            self.ui.hide_pill()
            self._refresh()

    def _load_model_async(self, model_name: str) -> None:
        threading.Thread(target=self._load_model, args=(model_name,), daemon=True).start()

    # -- Settings -------------------------------------------------------------

    def _apply_settings(self, new: dict) -> None:
        old = self.config
        if new.get("hotkey") != old.get("hotkey"):
            self.hotkey_monitor.set_keys(new["hotkey"])
        if new.get("microphone") != old.get("microphone"):
            self.recorder.device_name = new.get("microphone")
        self.transcriber.configure(new.get("language"), new.get("vocabulary"))
        self.ui.overlay_enabled = new.get("show_overlay", True)
        if new.get("start_with_windows") != winsys.is_start_with_windows():
            winsys.set_start_with_windows(new.get("start_with_windows", False))

        model_changed = new["model"] != self.transcriber.current_model
        self.config = {**new, "model": self.transcriber.current_model or new["model"]}
        save_config(self.config)
        log.info("Settings saved")
        if model_changed:
            self._load_model(new["model"])
        self._refresh()

    # -- Tray menu ------------------------------------------------------------

    def _on_model_select(self, model_name: str):
        def _callback(icon, item):
            if model_name != self.transcriber.current_model and not self._loading:
                self._load_model_async(model_name)
        return _callback

    def _model_item(self, m: dict) -> pystray.MenuItem:
        name = m["name"]

        def text(item) -> str:
            suffix = "" if tx.is_model_downloaded(name) else f"  ({m['size_mb']} MB download)"
            return m["label"] + suffix

        return pystray.MenuItem(
            text,
            self._on_model_select(name),
            checked=lambda item: self.transcriber.current_model == name,
            radio=True,
        )

    def _open_settings(self, icon=None, item=None) -> None:
        downloaded = {m["name"] for m in AVAILABLE_MODELS if tx.is_model_downloaded(m["name"])}
        self.ui.open_settings(dict(self.config), list_input_devices(), downloaded,
                              self._apply_settings)

    def _open_about(self, icon=None, item=None) -> None:
        info = get_model_info(self.transcriber.current_model or "")
        self.ui.open_about(tx.is_offline(), info["label"] if info else "none loaded")

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(lambda item: self._status_text(), None, enabled=False),
            pystray.MenuItem(
                lambda item: "Offline mode: on (no network)" if tx.is_offline()
                else "Offline mode: paused while downloading",
                None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Model", pystray.Menu(*(self._model_item(m) for m in AVAILABLE_MODELS))),
            pystray.MenuItem("Settings...", self._open_settings, default=True),
            pystray.MenuItem("About...", self._open_about),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", self._on_quit),
        )

    # -- Lifecycle ------------------------------------------------------------

    def _on_quit(self, icon, item) -> None:
        log.info("Quitting")
        self.hotkey_monitor.stop()
        self.ui.stop()
        icon.stop()

    def run(self) -> None:
        log.info("%s starting", APP_NAME)
        self.ui.start()
        self.hotkey_monitor.start()

        self._icon = pystray.Icon(
            "VoiceScribe", make_icon("loading"), APP_NAME, menu=self._build_menu())

        def _setup(icon):
            icon.visible = True
            self._load_model_async(self.config["model"])

        self._icon.run(setup=_setup)


def main():
    if not winsys.acquire_single_instance():
        winsys.message_box(f"{APP_NAME} is already running. Look for its icon in the "
                           "system tray (click ^ on the taskbar).")
        return
    _setup_logging()
    try:
        App().run()
    except Exception:
        log.exception("Fatal error")
        winsys.message_box(f"{APP_NAME} hit an unexpected error and has to close. "
                           f"Details are in {get_app_dir() / 'voicescribe.log'}", icon=0x10)
        raise


if __name__ == "__main__":
    main()
