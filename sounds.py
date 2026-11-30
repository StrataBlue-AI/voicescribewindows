"""Start/stop chimes.

The tones are synthesized once into in-memory WAV data and played with
winsound.PlaySound. That replaces winsound.Beep, which plays a raw tone with no
fade in or out, so it clicks, and on many machines it stutters through the audio
driver.

Each chime starts with a short stretch of silence: an output device that has been
idle can take a few milliseconds to wake up and would otherwise clip the start of
the sound.
"""
import io
import math
import struct
import threading
import wave

_RATE = 44100
_LEAD_IN_S = 0.04      # silence so a sleeping output device wakes before the tone
_VOLUME = 0.30         # 0..1, kept gentle; this plays on every dictation


def _note(freq: float, length_s: float, decay: float) -> list[float]:
    """One soft, bell-like note: sine plus a quiet octave, quick fade-in, exponential decay."""
    n = int(_RATE * length_s)
    attack = int(_RATE * 0.006)
    release = int(_RATE * 0.02)
    out = []
    for i in range(n):
        t = i / _RATE
        env = math.exp(-decay * t)
        if i < attack:
            env *= i / attack
        if i > n - release:
            env *= (n - i) / release
        s = math.sin(2 * math.pi * freq * t) + 0.18 * math.sin(2 * math.pi * 2 * freq * t)
        out.append(s * env / 1.18)
    return out


def _chime(notes: list[tuple[float, float]], gap_s: float, decay: float) -> bytes:
    """Overlapping notes (freq, length) offset by gap_s, rendered to a 16-bit mono WAV."""
    lead = int(_RATE * _LEAD_IN_S)
    gap = int(_RATE * gap_s)
    rendered = [_note(f, length, decay) for f, length in notes]
    total = lead + max(k * gap + len(r) for k, r in enumerate(rendered))
    mix = [0.0] * total
    for k, r in enumerate(rendered):
        start = lead + k * gap
        for i, s in enumerate(r):
            mix[start + i] += s
    peak = max(abs(s) for s in mix) or 1.0
    frames = struct.pack(f"<{total}h", *(int(s / peak * _VOLUME * 32767) for s in mix))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(_RATE)
        w.writeframes(frames)
    return buf.getvalue()


# Rising pair (E5 -> A5) to start, the same pair falling to stop.
_START = _chime([(659.25, 0.22), (880.00, 0.30)], gap_s=0.075, decay=14)
_STOP = _chime([(880.00, 0.22), (659.25, 0.30)], gap_s=0.075, decay=14)


def _play(data: bytes) -> None:
    """Play WAV bytes on a background thread. No-op off Windows or without an audio device."""
    def _run():
        try:
            import winsound
            # SND_MEMORY can't be combined with SND_ASYNC, so block on this thread instead.
            winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except (ImportError, RuntimeError):
            pass
    threading.Thread(target=_run, daemon=True).start()


def play_start() -> None:
    """Rising chime indicating recording started."""
    _play(_START)


def play_stop() -> None:
    """Falling chime indicating recording stopped."""
    _play(_STOP)
