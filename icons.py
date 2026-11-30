"""Tray icons drawn at runtime, one colour per app state."""

from PIL import Image, ImageDraw

STATE_COLORS = {
    "loading": (128, 128, 128),   # grey: model loading / downloading
    "idle": (50, 120, 220),       # blue: ready
    "recording": (220, 50, 50),   # red: listening
    "transcribing": (235, 160, 30),  # amber: working
    "error": (120, 40, 40),       # dark red: something failed
}


def make_icon(state: str = "idle", size: int = 64) -> Image.Image:
    color = STATE_COLORS.get(state, STATE_COLORS["idle"])
    scale = size / 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = lambda *v: [round(x * scale) for x in v]  # noqa: E731
    d.ellipse(s(2, 2, 62, 62), fill=(*color, 255))
    white = (255, 255, 255, 255)
    # Microphone: capsule, cradle, stem, base
    d.rounded_rectangle(s(24, 12, 40, 38), radius=round(8 * scale), fill=white)
    d.arc(s(17, 22, 47, 46), start=0, end=180, fill=white, width=max(2, round(3 * scale)))
    d.line(s(32, 46, 32, 52), fill=white, width=max(2, round(3 * scale)))
    d.line(s(24, 52, 40, 52), fill=white, width=max(2, round(3 * scale)))
    return img


def save_ico(path: str) -> None:
    """Write a multi-size .ico for the exe and installer."""
    make_icon("idle", 256).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
