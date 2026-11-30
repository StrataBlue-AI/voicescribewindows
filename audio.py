import logging
import queue
import time

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000  # Both Parakeet and Whisper expect 16kHz
CHANNELS = 1
DTYPE = "float32"
# Keep recording briefly after the key is released so the last word isn't
# clipped (people often release while still finishing a word, and the audio
# driver holds ~100-200 ms in buffers that are dropped on stop).
TAIL_SECONDS = 0.25


def list_input_devices() -> list[str]:
    """Names of input devices on the default host API (no duplicates per API)."""
    try:
        default_api = sd.default.hostapi if isinstance(sd.default.hostapi, int) else 0
        names = []
        for dev in sd.query_devices():
            if dev["max_input_channels"] > 0 and dev["hostapi"] == default_api:
                if "Sound Mapper" in dev["name"] or "Primary Sound" in dev["name"]:
                    continue  # aliases for the default device
                if dev["name"] not in names:
                    names.append(dev["name"])
        return names
    except Exception:
        log.exception("Could not list input devices")
        return []


def _resolve_device(name: str | None):
    if not name:
        return None
    try:
        for idx, dev in enumerate(sd.query_devices()):
            if dev["max_input_channels"] > 0 and dev["name"] == name:
                return idx
    except Exception:
        pass
    log.warning("Microphone %r not found, using default", name)
    return None


class Recorder:
    """Microphone recorder using sounddevice callback pattern.

    Usage:
        recorder = Recorder()
        recorder.start()
        # ... user speaks ...
        audio = recorder.stop()  # np.ndarray of float32 samples at 16kHz

    Audio is held in memory only and never written to disk.
    """

    def __init__(self, sample_rate: int = SAMPLE_RATE, device: str | None = None):
        self.sample_rate = sample_rate
        self.device_name = device
        self._queue: queue.Queue[np.ndarray] = queue.Queue()
        self._stream: sd.InputStream | None = None
        self.level = 0.0  # 0..1, smoothed input level for the overlay meter

    def _callback(self, indata: np.ndarray, frames: int, time_info, status) -> None:
        # Dropped frames (status) are acceptable for speech.
        self._queue.put(indata.copy())
        rms = float(np.sqrt(np.mean(np.square(indata)))) if frames else 0.0
        # Map roughly -60..-10 dBFS to 0..1
        db = 20 * np.log10(max(rms, 1e-6))
        target = min(max((db + 60) / 50, 0.0), 1.0)
        self.level = target if target > self.level else self.level * 0.85 + target * 0.15

    def start(self) -> None:
        """Begin recording from the selected (or default) microphone."""
        while not self._queue.empty():
            self._queue.get_nowait()
        self.level = 0.0

        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=CHANNELS,
            dtype=DTYPE,
            device=_resolve_device(self.device_name),
            latency="low",
            callback=self._callback,
        )
        self._stream.start()

    def stop(self) -> np.ndarray:
        """Stop recording and return all captured audio as a 1-D float32 array."""
        if self._stream is not None:
            time.sleep(TAIL_SECONDS)
            self._stream.stop()
            self._stream.close()
            self._stream = None
        self.level = 0.0

        chunks = []
        while not self._queue.empty():
            chunks.append(self._queue.get_nowait())

        if not chunks:
            return np.array([], dtype=np.float32)

        return np.concatenate(chunks, axis=0).flatten()
