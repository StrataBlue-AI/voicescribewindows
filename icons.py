"""Tray icons drawn at runtime, one colour per app state.

A hexagon (the StrataBlue motif) holding a microphone, in brand colours.
"""

import math

from PIL import Image, ImageDraw

STATE_COLORS = {
    "loading": (109, 110, 113),     # brand-steel: model loading / downloading
    "idle": (19, 91, 176),          # brand-blue: ready
    "recording": (230, 68, 58),     # danger: listening
    "transcribing": (38, 182, 224),  # brand-cyan: working
    "error": (120, 40, 40),         # dark red: something failed
}

_SS = 4  # draw big, then downsample for smooth edges


def make_icon(state: str = "idle", size: int = 64) -> Image.Image:
    color = STATE_COLORS.get(state, STATE_COLORS["idle"])
    big = size * _SS
    scale = big / 64
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = lambda *v: [round(x * scale) for x in v]  # noqa: E731
    c, r = big / 2, 31.5 * scale
    hexagon = [(c + r * math.cos(math.radians(60 * i + 30)),
                c + r * math.sin(math.radians(60 * i + 30))) for i in range(6)]
    d.polygon(hexagon, fill=(*color, 255))
    white = (255, 255, 255, 255)
    w = max(2, round(3.5 * scale))
    # Microphone: capsule, cradle, stem, base
    d.rounded_rectangle(s(25, 13, 39, 37), radius=round(7 * scale), fill=white)
    d.arc(s(18, 22, 46, 45), start=0, end=180, fill=white, width=w)
    d.line(s(32, 45, 32, 51), fill=white, width=w)
    d.line(s(25, 51, 39, 51), fill=white, width=w)
    return img.resize((size, size), Image.LANCZOS)


def save_ico(path: str) -> None:
    """Write a multi-size .ico for the exe and installer."""
    make_icon("idle", 256).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
