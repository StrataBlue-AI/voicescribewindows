"""Speech-to-text backends behind one Transcriber interface.

- Parakeet TDT 0.6B v3 via onnx-asr (default): onnxruntime, int8, no PyTorch.
- Whisper via faster-whisper: kept for languages Parakeet doesn't cover.

Models are downloaded explicitly (with progress) into
%APPDATA%/VoiceScribe/models/<name>/ and then loaded from that folder, so
loading and transcribing never touch the network.
"""

import fnmatch
import logging
import os
import threading
import time
from pathlib import Path
from typing import Callable

import numpy as np

import vocabulary
from config import get_model_info, get_models_dir

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000

# Files each backend needs from its Hugging Face repo.
_ALLOW_PATTERNS = {
    "parakeet": [
        "config.json",
        "vocab.txt",
        "encoder-model.int8.onnx*",
        "decoder_joint-model.int8.onnx*",
    ],
    "whisper": [
        "config.json",
        "preprocessor_config.json",
        "model.bin",
        "tokenizer.json",
        "vocabulary.*",
    ],
}
_COMPLETE_MARKER = ".voicescribe-complete"

ProgressCallback = Callable[[int, int], None]  # (bytes_done, bytes_total)


# -- Network gate -------------------------------------------------------------

def set_network_allowed(allowed: bool) -> None:
    """Flip huggingface_hub's offline switch at runtime.

    main.py sets HF_HUB_OFFLINE=1 before anything imports huggingface_hub, so
    the app makes no network calls unless a model download is in progress.
    """
    os.environ["HF_HUB_OFFLINE"] = "0" if allowed else "1"
    try:
        from huggingface_hub import constants
        constants.HF_HUB_OFFLINE = not allowed
    except ImportError:
        pass


def is_offline() -> bool:
    try:
        from huggingface_hub import constants
        return bool(constants.HF_HUB_OFFLINE)
    except ImportError:
        return True


# -- Model files --------------------------------------------------------------

def model_dir(name: str) -> Path:
    return get_models_dir() / name


def _legacy_whisper_dir(name: str) -> Path | None:
    """Models downloaded by earlier versions live in the HF cache layout."""
    info = get_model_info(name)
    if not info or info["backend"] != "whisper":
        return None
    snapshots = get_models_dir() / ("models--" + info["repo"].replace("/", "--")) / "snapshots"
    if snapshots.is_dir():
        for snap in snapshots.iterdir():
            if (snap / "model.bin").exists():
                return snap
    return None


def local_model_path(name: str) -> Path | None:
    path = model_dir(name)
    if (path / _COMPLETE_MARKER).exists():
        return path
    return _legacy_whisper_dir(name)


def is_model_downloaded(name: str) -> bool:
    return local_model_path(name) is not None


def _dir_bytes(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def download_model(name: str, progress: ProgressCallback | None = None) -> Path:
    """Download a model's files, reporting byte progress. Returns its folder."""
    existing = local_model_path(name)
    if existing:
        return existing

    info = get_model_info(name)
    if info is None:
        raise ValueError(f"Unknown model {name}")
    patterns = _ALLOW_PATTERNS[info["backend"]]
    target = model_dir(name)
    target.mkdir(parents=True, exist_ok=True)

    set_network_allowed(True)
    try:
        from huggingface_hub import HfApi, snapshot_download

        total = info["size_mb"] * 1024 * 1024
        try:
            meta = HfApi().model_info(info["repo"], files_metadata=True)
            sizes = [
                s.size or 0 for s in meta.siblings
                if any(fnmatch.fnmatch(s.rfilename, p) for p in patterns)
            ]
            if sum(sizes):
                total = sum(sizes)
        except Exception:
            log.debug("Could not read file sizes, using estimate", exc_info=True)

        done = threading.Event()
        if progress:
            def _poll():
                while not done.wait(0.25):
                    progress(min(_dir_bytes(target), total), total)
            threading.Thread(target=_poll, daemon=True).start()

        try:
            log.info("Downloading %s from %s", name, info["repo"])
            snapshot_download(info["repo"], local_dir=target, allow_patterns=patterns)
        finally:
            done.set()
        if progress:
            progress(total, total)
        (target / _COMPLETE_MARKER).write_text(time.strftime("%Y-%m-%d %H:%M:%S"))
        log.info("Downloaded %s", name)
        return target
    finally:
        set_network_allowed(False)


# -- Backends -----------------------------------------------------------------

class _ParakeetBackend:
    def __init__(self, path: Path):
        import onnx_asr
        import onnxruntime as ort

        available = ort.get_available_providers()
        preferred = [p for p in ("CUDAExecutionProvider", "DmlExecutionProvider") if p in available]
        self.device = "cpu"
        self._model = None
        for providers in ([*preferred, "CPUExecutionProvider"], ["CPUExecutionProvider"]):
            try:
                self._model = onnx_asr.load_model(
                    "nemo-parakeet-tdt-0.6b-v3", str(path),
                    quantization="int8", providers=providers,
                )
                self.device = "gpu" if providers[0] != "CPUExecutionProvider" else "cpu"
                break
            except Exception:
                if providers == ["CPUExecutionProvider"]:
                    raise
                log.warning("GPU provider failed, falling back to CPU", exc_info=True)

    def transcribe(self, audio: np.ndarray, language: str | None, prompt: str | None) -> str:
        return (self._model.recognize(audio, sample_rate=SAMPLE_RATE) or "").strip()


def _import_whisper_model():
    """Import faster-whisper without requiring PyAV.

    faster-whisper imports PyAV (FFmpeg) only to decode audio files; we pass
    raw arrays. PyAV's unsigned DLLs are blocked under Windows Smart App
    Control, and leaving it out shrinks the installer, so stub it if needed.
    """
    import sys
    import types
    try:
        import av  # noqa: F401
    except ImportError:
        sys.modules["av"] = types.ModuleType("av")
    from faster_whisper import WhisperModel
    return WhisperModel


class _WhisperBackend:
    def __init__(self, path: Path, name: str):
        WhisperModel = _import_whisper_model()

        self.english_only = name.endswith(".en")
        self.device = "cpu"
        compute_type = "int8"
        try:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                self.device, compute_type = "cuda", "float16"
        except Exception:
            pass
        log.info("Whisper on %s (%s)", self.device, compute_type)
        self._path = path
        self._model = WhisperModel(str(path), device=self.device, compute_type=compute_type)

    def fall_back_to_cpu(self) -> None:
        WhisperModel = _import_whisper_model()
        log.warning("CUDA failed, reloading Whisper on CPU")
        self.device = "cpu"
        self._model = WhisperModel(str(self._path), device="cpu", compute_type="int8")

    def transcribe(self, audio: np.ndarray, language: str | None, prompt: str | None,
                   vad: bool = True) -> str:
        if self.english_only:
            language = "en"
        segments, _info = self._model.transcribe(
            audio,
            language=language,          # skips language detection when set
            beam_size=1,                # greedy: much lower latency on short clips
            initial_prompt=prompt,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=vad,
            vad_parameters=dict(min_silence_duration_ms=500),
        )
        return " ".join(seg.text.strip() for seg in segments).strip()


# -- Public interface ---------------------------------------------------------

class Transcriber:
    """Loads one model at a time and turns 16 kHz float32 audio into text."""

    def __init__(self):
        self._backend = None
        self._model_name: str | None = None
        self._lock = threading.Lock()
        self._language: str | None = "en"
        self._terms: list[str] = []
        self._rules: list = []

    def configure(self, language: str | None = None, vocab: list[str] | None = None) -> None:
        if language is not None:
            self._language = None if language in ("", "auto") else language
        if vocab is not None:
            self._terms, self._rules = vocabulary.parse(vocab)

    def load_model(self, name: str, progress: ProgressCallback | None = None) -> None:
        """Download if needed, load, and warm up a model."""
        info = get_model_info(name)
        if info is None:
            raise ValueError(f"Unknown model {name}")
        with self._lock:
            if self._model_name == name and self._backend is not None:
                return

        path = download_model(name, progress)
        log.info("Loading %s from %s", name, path)
        started = time.perf_counter()
        if info["backend"] == "parakeet":
            backend = _ParakeetBackend(path)
        else:
            backend = _WhisperBackend(path, name)
        self._warm_up(backend)

        with self._lock:
            self._backend = backend
            self._model_name = name
        log.info("Model %s ready on %s in %.1fs", name, backend.device,
                 time.perf_counter() - started)

    @staticmethod
    def _warm_up(backend) -> None:
        """Run one second of near-silence so the first real dictation is fast."""
        noise = (np.random.default_rng(0).standard_normal(SAMPLE_RATE) * 1e-4).astype(np.float32)
        try:
            if isinstance(backend, _WhisperBackend):
                backend.transcribe(noise, "en", None, vad=False)
            else:
                backend.transcribe(noise, None, None)
        except Exception:
            if isinstance(backend, _WhisperBackend) and backend.device == "cuda":
                backend.fall_back_to_cpu()
                backend.transcribe(noise, "en", None, vad=False)
            else:
                raise

    def transcribe(self, audio: np.ndarray) -> str:
        """Transcribe a float32 16kHz audio array to text."""
        with self._lock:
            backend = self._backend
        if backend is None:
            raise RuntimeError("No model loaded — call load_model() first")
        if audio.size == 0:
            return ""
        prompt = vocabulary.build_prompt(self._terms)
        text = backend.transcribe(audio, self._language, prompt)
        return vocabulary.apply(text, self._rules)

    @property
    def current_model(self) -> str | None:
        return self._model_name

    @property
    def device(self) -> str | None:
        return self._backend.device if self._backend else None

    @staticmethod
    def is_model_downloaded(name: str) -> bool:
        return is_model_downloaded(name)
