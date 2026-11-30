"""Tray and window icons drawn at runtime, one colour per app state.

The VoiceScribe mark from the brand kit (brand/svg/icon.svg): white sound bars
and a text cursor on a rounded square. Ready uses brand blue; the other states
only recolour the square, never the bars (a brand-kit rule). Colours are the
interface tokens from theme.py, the same ones the kit is built from.

The exe, installer and shortcut icon is brand/windows/voicescribe.ico, copied
into the build by build.ps1.
"""

from PIL import Image, ImageDraw

import theme

STATE_COLORS = {
    "loading": theme.rgb(theme.STEEL),       # model loading / downloading
    "idle": theme.rgb(theme.BLUE),           # ready
    "recording": theme.rgb(theme.DANGER),    # listening
    "transcribing": theme.rgb(theme.CYAN),   # working
    "error": (120, 40, 40),                  # dark red: something failed
}

# Geometry from brand/svg/icon.svg, on its 1024 x 1024 canvas.
_CORNER = 230
_BARS = [  # (x, y, width, height, corner radius)
    (196, 402, 84, 220, 42),
    (340, 292, 84, 440, 42),
    (484, 362, 84, 300, 42),
    (686, 264, 84, 496, 0),    # cursor stem
    (628, 232, 200, 64, 32),   # cursor top cap
    (628, 728, 200, 64, 32),   # cursor bottom cap
]

_SS = 4  # draw big, then downsample for smooth edges


def make_icon(state: str = "idle", size: int = 64) -> Image.Image:
    color = STATE_COLORS.get(state, STATE_COLORS["idle"])
    big = size * _SS
    k = big / 1024
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, big - 1, big - 1), radius=round(_CORNER * k), fill=(*color, 255))
    for x, y, w, h, r in _BARS:
        box = (round(x * k), round(y * k), round((x + w) * k) - 1, round((y + h) * k) - 1)
        d.rounded_rectangle(box, radius=round(r * k), fill=(255, 255, 255, 255))
    return img.resize((size, size), Image.LANCZOS)
