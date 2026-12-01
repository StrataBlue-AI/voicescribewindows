"""Rebuild the VoiceScribe brand kit from code.

Colours are the StrataBlue interface tokens in theme.py. The wordmark is Sora
SemiBold and the tagline Manrope Medium (the interface's brand fonts), outlined
into the SVGs so nobody needs the fonts installed to use them.

Every SVG master and every exported PNG / ICO in brand/ is written by this
script. Raster sizes are taken from the files already in the kit, so adding a
size means adding an entry below, not editing a file by hand.

Needs (dev only, not app dependencies):  pip install resvg-py fonttools pillow
Run from the repo root:                  .venv\\Scripts\\python.exe brand\\tools\\build_kit.py
"""

import io
import sys
from pathlib import Path

import resvg_py
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image, ImageFilter

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT.parent))
import theme  # noqa: E402  (the interface's design tokens are the source of truth)

# -- colours (all from theme.py) ----------------------------------------------

BLUE = theme.BLUE          # icon square, "Scribe" on light
CYAN = theme.CYAN          # "Scribe" on dark
INK = theme.BG             # "Voice" on light, dark backgrounds
PAPER = theme.FG           # "Voice" on dark, light backgrounds
STEEL = theme.STEEL        # tagline on light
CAPTION = theme.FG_3       # tagline on dark
SURFACE = theme.SURFACE    # the dark-square icon variant
WHITE = "#FFFFFF"

LIGHT = {"bg": PAPER, "voice": INK, "scribe": BLUE, "tag": STEEL}
DARK = {"bg": INK, "voice": PAPER, "scribe": CYAN, "tag": CAPTION}

# -- the mark (632 x 560) and icon (1024 x 1024) ------------------------------

MARK_W, MARK_H = 632, 560
MARK_BARS = [  # x, y, w, h, rx
    (0, 170, 84, 220, 42), (144, 60, 84, 440, 42), (288, 130, 84, 300, 42),
    (490, 32, 84, 496, 0), (432, 0, 200, 64, 32), (432, 496, 200, 64, 32),
]
ICON = 1024
ICON_RX = 230
MARK_IN_ICON = (196, 232)  # mark origin inside the icon

# Pixel-tuned icons for 16 and 24 px: (size, corner, bars)
PIXEL = {
    16: (3, [(2, 6, 2, 4), (5, 4, 2, 8), (8, 5, 2, 6), (12, 3, 1, 10), (11, 3, 3, 1), (11, 12, 3, 1)]),
    24: (5, [(3, 9, 3, 6), (8, 6, 3, 12), (13, 8, 3, 8), (18, 5, 3, 14), (17, 5, 5, 2), (17, 17, 5, 2)]),
}


def n(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def mark_rects(x: float, y: float, scale: float, fill: str) -> str:
    out = []
    for bx, by, bw, bh, rx in MARK_BARS:
        r = f' rx="{n(rx * scale)}"' if rx else ""
        out.append(f'<rect x="{n(x + bx * scale)}" y="{n(y + by * scale)}" width="{n(bw * scale)}" '
                   f'height="{n(bh * scale)}"{r} fill="{fill}"/>')
    return "\n  ".join(out)


def icon_shapes(x: float, y: float, size: float, square: str = BLUE, rounded: bool = True) -> str:
    k = size / ICON
    rx = f' rx="{n(ICON_RX * k)}"' if rounded else ""
    return (f'<rect x="{n(x)}" y="{n(y)}" width="{n(size)}" height="{n(size)}"{rx} fill="{square}"/>\n  '
            + mark_rects(x + MARK_IN_ICON[0] * k, y + MARK_IN_ICON[1] * k, k, WHITE))


def svg(w: float, h: float, body: str, bg: str | None = None, extra: str = "") -> str:
    back = f'<rect width="{n(w)}" height="{n(h)}" fill="{bg}"/>\n  ' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n(w)} {n(h)}" '
            f'width="{n(w)}" height="{n(h)}"{extra}>\n  {back}{body}\n</svg>\n')


def pixel_icon(size: int, square: str = BLUE) -> str:
    rx, bars = PIXEL[size]
    rects = "".join(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#fff"/>' for x, y, w, h in bars)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" '
            f'height="{size}" shape-rendering="crispEdges"><rect width="{size}" height="{size}" '
            f'rx="{rx}" fill="{square}"/>{rects}</svg>\n')


# -- type: outline text with kerning and tracking ------------------------------

class Face:
    def __init__(self, path: Path, weight: int):
        self.font = instancer.instantiateVariableFont(TTFont(path), {"wght": weight})
        self.upm = self.font["head"].unitsPerEm
        self.cap = self.font["OS/2"].sCapHeight
        self.cmap = self.font.getBestCmap()
        self.glyphs = self.font.getGlyphSet()
        self.hmtx = self.font["hmtx"]
        self._pairs = self._kern_lookups()

    def _kern_lookups(self):
        gpos = self.font["GPOS"].table
        idx = set()
        for fr in gpos.FeatureList.FeatureRecord:
            if fr.FeatureTag == "kern":
                idx.update(fr.Feature.LookupListIndex)
        subs = []
        for i in sorted(idx):
            lk = gpos.LookupList.Lookup[i]
            for st in lk.SubTable:
                if lk.LookupType == 9:
                    st = st.ExtSubTable
                if getattr(st, "LookupType", 2) == 2 or hasattr(st, "PairSet") or hasattr(st, "Class1Record"):
                    subs.append(st)
        return subs

    def kern(self, a: str, b: str) -> int:
        for st in self._pairs:
            if a not in st.Coverage.glyphs:
                continue
            if st.Format == 1:
                ps = st.PairSet[st.Coverage.glyphs.index(a)]
                for rec in ps.PairValueRecord:
                    if rec.SecondGlyph == b:
                        return getattr(rec.Value1, "XAdvance", 0) or 0
            else:
                c1 = st.ClassDef1.classDefs.get(a, 0)
                c2 = st.ClassDef2.classDefs.get(b, 0)
                v = st.Class1Record[c1].Class2Record[c2].Value1
                adv = getattr(v, "XAdvance", 0) if v else 0
                if adv:
                    return adv
        return 0

    def size_for_cap(self, cap_px: float) -> float:
        return cap_px * self.upm / self.cap

    def run(self, text: str, size: float, tracking: float = 0.0):
        """Return (svg path d at origin/baseline 0, advance width) for one line."""
        s = size / self.upm
        pen = SVGPathPen(self.glyphs, ntos=lambda v: n(v))
        x = 0.0
        names = [self.cmap[ord(c)] for c in text]
        for i, g in enumerate(names):
            self.glyphs[g].draw(TransformPen(pen, (s, 0, 0, -s, x, 0)))
            x += self.hmtx[g][0] * s
            if i + 1 < len(names):
                x += self.kern(g, names[i + 1]) * s + tracking * size
        return pen.getCommands(), x


SORA = Face(KIT / "fonts" / "Sora[wght].ttf", 600)
MANROPE = Face(KIT / "fonts" / "Manrope[wght].ttf", 500)

# Proportions kept from the original kit, measured against a 240px icon.
WORD_CAP = 107        # wordmark cap height
WORD_TRACK = -0.02
TAG_CAP = 24          # tagline cap height
TAG_TRACK = 0.14
TAGLINE = "PRIVATE OFFLINE DICTATION"
SENTENCE = "Private offline dictation for Windows"


def word(k: float):
    size = SORA.size_for_cap(WORD_CAP * k)
    voice, wv = SORA.run("Voice", size, WORD_TRACK)
    scribe, ws = SORA.run("Scribe", size, WORD_TRACK)
    gap = SORA.kern(SORA.cmap[ord("e")], SORA.cmap[ord("S")]) * size / SORA.upm + WORD_TRACK * size
    return voice, wv, scribe, ws, wv + gap


def path(d: str, x: float, y: float, fill: str) -> str:
    return f'<path transform="translate({n(x)},{n(y)})" d="{d}" fill="{fill}"/>'


def wordmark_svg(c: dict, with_bg: bool) -> str:
    voice, _, scribe, ws, sx = word(1)
    pad, base = 40, 146.5
    w = pad * 2 + sx + ws
    body = path(voice, pad, base, c["voice"]) + "\n  " + path(scribe, pad + sx, base, c["scribe"])
    return svg(w, 226, body, c["bg"] if with_bg else None)


def horizontal_content(c: dict, icon: float, tagline: str, tag_cap: float, tag_track: float):
    """Icon + wordmark + tagline laid out from (0, 0). Returns (body, width, height)."""
    k = icon / 240
    voice, _, scribe, ws, sx = word(k)
    tx = icon + 64 * k
    tsize = MANROPE.size_for_cap(tag_cap * k)
    tag, tw = MANROPE.run(tagline, tsize, tag_track)
    body = "\n  ".join([
        icon_shapes(0, 0, icon),
        path(voice, tx, 144.18 * k, c["voice"]),
        path(scribe, tx + sx, 144.18 * k, c["scribe"]),
        path(tag, tx + 4 * k, 202.32 * k, c["tag"]),
    ])
    return body, max(tx + sx + ws, tx + 4 * k + tw), icon


def lockup_horizontal(c: dict, with_bg: bool) -> str:
    body, w, _ = horizontal_content(c, 240, TAGLINE, TAG_CAP, TAG_TRACK)
    return svg(w + 120, 360, f'<g transform="translate(60,60)">\n  {body}\n  </g>', c["bg"] if with_bg else None)


def lockup_stacked(c: dict, with_bg: bool) -> str:
    voice, _, scribe, ws, sx = word(1)
    tsize = MANROPE.size_for_cap(TAG_CAP)
    tag, tw = MANROPE.run(TAGLINE, tsize, TAG_TRACK)
    ww = sx + ws
    w = max(ww, tw, 320) + 160
    body = "\n  ".join([
        icon_shapes((w - 320) / 2, 80, 320),
        path(voice, (w - ww) / 2, 576.5, c["voice"]),
        path(scribe, (w - ww) / 2 + sx, 576.5, c["scribe"]),
        path(tag, (w - tw) / 2, 640.64, c["tag"]),
    ])
    return svg(w, 721, body, c["bg"] if with_bg else None)


def banner(c: dict, w: int, h: int) -> str:
    """Directory / social image: lockup with the sentence-case tagline, centred."""
    _, cw240, _ = horizontal_content(c, 240, SENTENCE, 30, 0.0)
    icon = min(h * 0.34, 240 * 0.76 * w / cw240)  # content fills at most 76% of the width
    body, cw, _ = horizontal_content(c, icon, SENTENCE, 30, 0.0)
    return svg(w, h, f'<g transform="translate({n((w - cw) / 2)},{n((h - icon) / 2)})">\n  {body}\n  </g>', c["bg"])


def tile(w: int, h: int, mark_h: float) -> str:
    """Full-bleed blue tile with the white mark centred (Store and MSIX assets)."""
    k = mark_h / MARK_H
    return svg(w, h, mark_rects((w - MARK_W * k) / 2, (h - mark_h) / 2, k, WHITE), BLUE)


# -- rendering -----------------------------------------------------------------

def render(svg_text: str, width: int, height: int | None = None) -> Image.Image:
    png = resvg_py.svg_to_bytes(svg_string=svg_text, width=width, height=height,
                                skip_system_fonts=True)
    return Image.open(io.BytesIO(bytes(png))).convert("RGBA")


def icon_png(size: int, square: str = BLUE) -> Image.Image:
    if size in PIXEL:
        return render(pixel_icon(size, square), size, size)
    return render(svg(ICON, ICON, icon_shapes(0, 0, ICON, square)), size, size)


def save(img: Image.Image, rel: str, opaque: bool = False) -> None:
    p = KIT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    (img.convert("RGB") if opaque else img).save(p, optimize=True)


def write(rel: str, text: str) -> None:
    (KIT / rel).write_text(text, encoding="utf-8", newline="\n")


def save_ico(rel: str, sizes: list[int]) -> None:
    imgs = [icon_png(s) for s in sizes]
    imgs[-1].save(KIT / rel, format="ICO", sizes=[(s, s) for s in sizes], append_images=imgs[:-1])


def macos_icon() -> Image.Image:
    """The icon on Apple's macOS app icon grid.

    macOS icons aren't full-bleed: the rounded square is 824px inside a 1024px
    canvas (100px margin) with a soft drop shadow, so it sits at the same size
    as other Dock icons. Our corner radius (230/1024) is already Apple's 22.4%.
    """
    body, margin = 824, 100
    shape = render(svg(ICON, ICON, icon_shapes(margin, margin, body)), ICON, ICON)
    shadow = Image.new("RGBA", (ICON, ICON), (0, 0, 0, 0))
    shadow.putalpha(shape.getchannel("A").point(lambda a: round(a * 0.30)))
    shifted = Image.new("RGBA", (ICON, ICON), (0, 0, 0, 0))
    shifted.alpha_composite(shadow, (0, 12))
    out = shifted.filter(ImageFilter.GaussianBlur(14))
    out.alpha_composite(shape)
    return out


def build_macos() -> None:
    """macos/AppIcon.icns for the Mac app (mac/ copies it into the bundle)."""
    img = macos_icon()
    save(img, "macos/AppIcon-1024.png")
    img.save(KIT / "macos" / "AppIcon.icns", format="ICNS")


def size_of(rel: str) -> tuple[int, int]:
    with Image.open(KIT / rel) as im:
        return im.size


def main() -> None:
    # SVG masters
    icon_svg = svg(ICON, ICON, icon_shapes(0, 0, ICON))
    write("svg/icon.svg", icon_svg)
    write("web/favicon.svg", icon_svg)
    write("svg/icon-navy.svg", svg(ICON, ICON, icon_shapes(0, 0, ICON, SURFACE)))
    write("svg/icon-16-pixel.svg", pixel_icon(16))
    write("svg/icon-24-pixel.svg", pixel_icon(24))
    for name, fill in (("black", "#000000"), ("blue", BLUE), ("white", WHITE)):
        write(f"svg/mark-{name}.svg", svg(MARK_W, MARK_H, mark_rects(0, 0, 1, fill)))
    masters = {}
    for theme_name, c in (("dark", DARK), ("light", LIGHT)):
        dark = theme_name == "dark"
        masters[f"lockup-horizontal-{theme_name}"] = lockup_horizontal(c, dark)
        masters[f"lockup-stacked-{theme_name}"] = lockup_stacked(c, dark)
        masters[f"wordmark-{theme_name}"] = wordmark_svg(c, dark)
    for name, text in masters.items():
        write(f"svg/{name}.svg", text)
        save(render(text, 1600), f"png/{name}.png")

    # Icons
    for s in (16, 24, 32, 48, 64, 128, 256, 512, 1024):
        save(icon_png(s), f"png/icon-{s}.png")
    save_ico("windows/voicescribe.ico", [16, 24, 32, 48, 64, 128, 256])
    save_ico("web/favicon.ico", [16, 32, 48])
    for s in (192, 512):
        save(icon_png(s), f"web/android-chrome-{s}.png")
    save(render(svg(ICON, ICON, icon_shapes(0, 0, ICON, rounded=False)), 180, 180), "web/apple-touch-icon.png", True)
    for s in (240, 400, 512):
        save(icon_png(s), f"directories/icon-{s}.png")
    on_white = Image.new("RGBA", (512, 512), "#FFFFFF")
    on_white.alpha_composite(icon_png(512))
    save(on_white, "directories/icon-512-white-bg.png", True)
    save(icon_png(300), "store-listing/store-tile-icon-300.png")
    build_macos()

    # Social and directory banners
    for name, (w, h) in {"og-image": (1200, 630), "github-social": (1280, 640),
                         "producthunt-gallery": (1270, 760)}.items():
        for theme_name, c in (("dark", DARK), ("light", LIGHT)):
            save(render(banner(c, w, h), w, h), f"directories/{name}-{w}x{h}-{theme_name}.png", True)

    # Store listing art (full-bleed)
    for rel, frac in (("store-listing/box-art-1x1-1080.png", 0.4185), ("store-listing/box-art-1x1-2160.png", 0.4185),
                      ("store-listing/poster-art-2x3-1440x2160.png", 0.2796)):
        w, h = size_of(rel)
        save(render(tile(w, h, h * frac), w, h), rel)

    # MSIX assets: same names and sizes as before
    msix = KIT / "windows" / "msix-assets"
    fractions = {"Square44x44Logo.scale": 0.66, "StoreLogo": 0.66, "SplashScreen": 0.33,
                 "Square71x71Logo": 0.5, "Square150x150Logo": 0.5, "Square310x310Logo": 0.5,
                 "Wide310x150Logo": 0.5}
    for f in sorted(msix.glob("*.png")):
        rel = f"windows/msix-assets/{f.name}"
        w, h = size_of(rel)
        if ".targetsize-" in f.name:
            save(icon_png(w), rel)
            continue
        frac = next(v for k, v in fractions.items() if f.name.startswith(k))
        save(render(tile(w, h, h * frac), w, h), rel)
    print("Brand kit rebuilt in", KIT)


if __name__ == "__main__":
    main()
