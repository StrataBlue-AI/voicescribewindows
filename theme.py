"""StrataBlue look for VoiceScribe: tokens, fonts, a ttk theme, drawn controls.

Colours come from the StrataBlue Design System (its oklch tokens converted to
sRGB hex). Tk can't draw anti-aliased rounded shapes, so buttons, fields and
switches are drawn with Pillow at 4x and used as 9-slice ttk image elements.

Brand fonts are optional: drop Sora / Manrope .ttf files into a ``fonts``
folder next to the app and they're loaded privately for this process.
Otherwise the Segoe UI Variable family (Windows 11) or Segoe UI is used.
"""

import ctypes
import logging
import sys
from pathlib import Path

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFont, ImageTk

log = logging.getLogger(__name__)

# -- tokens -------------------------------------------------------------------

BG = "#0e1214"           # bg: dark canvas
SURFACE = "#161c1e"      # surface: fields, cards
SURFACE_2 = "#1e2529"    # surface-2: hover, lifted
BORDER = "#2c3439"       # border: 1px hairline
BORDER_SOFT = "#21282b"  # border-soft: dividers, tracks
FG = "#f6f9fb"           # fg: primary text
FG_2 = "#b1b9bd"         # fg-2: secondary text
FG_3 = "#798286"         # fg-3: captions on bg only
FG_MUTE = "#4f575b"      # fg-mute: disabled
CYAN = "#26b6e0"         # brand-cyan: accent, eyebrows, marks
BLUE = "#135bb0"         # brand-blue: primary action
BLUE_HOVER = "#2668b6"   # brand-blue + 8% white
BLUE_DEEP = "#0e4e99"    # brand-blue-deep: pressed
STEEL = "#6d6e71"        # brand-steel
SUCCESS = "#42c070"
WARN = "#e8ab3e"
DANGER = "#e6443a"

_SS = 4  # supersampling for drawn shapes
_keep: list = []  # PhotoImages must outlive the style that uses them


def rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


# -- fonts --------------------------------------------------------------------

def _resource_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent))


FONTS_DIR = _resource_dir() / "fonts"
_WIN_FONTS = Path(r"C:\Windows\Fonts")


def load_bundled_fonts() -> None:
    """Make any .ttf/.otf in fonts/ available to Tk, for this process only."""
    if not FONTS_DIR.is_dir():
        return
    for f in list(FONTS_DIR.glob("*.ttf")) + list(FONTS_DIR.glob("*.otf")):
        try:
            ctypes.windll.gdi32.AddFontResourceExW(str(f), 0x10, 0)  # FR_PRIVATE
        except Exception:
            log.debug("Could not load font %s", f, exc_info=True)


class Fonts:
    """Resolved Tk font tuples. Built once the Tk root exists."""

    def __init__(self, root: tk.Misc):
        fams = set(tkfont.families(root))

        def pick(*options):
            for family, weight in options:
                if family in fams:
                    return family, weight
            return "Segoe UI", options[-1][1]

        light = pick(("Sora Light", "normal"), ("Segoe UI Variable Display Light", "normal"),
                     ("Segoe UI Light", "normal"))
        strong = pick(("Sora", "bold"), ("Segoe UI Variable Display Semib", "normal"),
                      ("Segoe UI Semibold", "normal"))
        body = pick(("Manrope", "normal"), ("Segoe UI Variable Text", "normal"), ("Segoe UI", "normal"))
        semi = pick(("Manrope SemiBold", "normal"), ("Manrope", "bold"),
                    ("Segoe UI Variable Text Semibold", "normal"), ("Segoe UI Semibold", "normal"))
        small = pick(("Manrope SemiBold", "normal"), ("Segoe UI Variable Small Semibol", "normal"),
                     ("Segoe UI Semibold", "normal"))

        self.title_light = (light[0], 20, light[1])
        self.title_strong = (strong[0], 20, strong[1])
        self.heading = (strong[0], 12, strong[1])
        self.body = (body[0], 10, body[1])
        self.body_semi = (semi[0], 10, semi[1])
        self.caption = (body[0], 9, body[1])
        self.eyebrow = (small[0], 8, small[1])
        icon = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in fams), None)
        self.icon = (icon, 11) if icon else None
        self.icon_small = (icon, 9) if icon else None


# Segoe Fluent Icons / MDL2 glyphs (line icons, like the system's Lucide)
ICON_MIC = "\ue720"
ICON_KEYBOARD = "\ue765"
ICON_GLOBE = "\ue774"
ICON_LOCK = "\ue72e"
ICON_FOLDER = "\ue8b7"
ICON_SETTINGS = "\ue713"
ICON_BOOK = "\ue82d"
ICON_INFO = "\ue946"


def pil_font(size_px: int, weight: str = "semibold") -> ImageFont.FreeTypeFont:
    """A Pillow font for the overlay, preferring the brand font if bundled."""
    bundled = {"semibold": ["Manrope-SemiBold.ttf", "Manrope-VariableFont_wght.ttf"],
               "regular": ["Manrope-Regular.ttf", "Manrope-VariableFont_wght.ttf"]}
    system = {"semibold": ["seguisb.ttf", "segoeuib.ttf", "segoeui.ttf"],
              "regular": ["segoeui.ttf"]}
    for name in bundled.get(weight, []):
        p = FONTS_DIR / name
        if p.exists():
            try:
                font = ImageFont.truetype(str(p), size_px)
                if "Variable" in name:
                    font.set_variation_by_axes([600 if weight == "semibold" else 400])
                return font
            except Exception:
                pass
    for name in system.get(weight, []):
        p = _WIN_FONTS / name
        if p.exists():
            return ImageFont.truetype(str(p), size_px)
    return ImageFont.load_default()


# -- drawing ------------------------------------------------------------------

def rounded_image(w: int, h: int, r: int, fill: str, outline: str | None = None,
                  width: int = 1, bg: str = BG, inset: int = 0) -> Image.Image:
    """An anti-aliased rounded rectangle on a solid background."""
    big = Image.new("RGB", (w * _SS, h * _SS), bg)
    d = ImageDraw.Draw(big)
    o = inset * _SS
    d.rounded_rectangle((o, o, w * _SS - 1 - o, h * _SS - 1 - o), radius=r * _SS,
                        fill=fill, outline=outline, width=width * _SS if outline else 0)
    return big.resize((w, h), Image.LANCZOS)


def hexagon(cx: float, cy: float, r: float, rotation: float = 0.0) -> list[tuple[float, float]]:
    import math
    return [(cx + r * math.cos(math.radians(60 * i + 30 + rotation)),
             cy + r * math.sin(math.radians(60 * i + 30 + rotation))) for i in range(6)]


def _photo(img: Image.Image) -> ImageTk.PhotoImage:
    p = ImageTk.PhotoImage(img)
    _keep.append(p)
    return p


# -- window chrome ------------------------------------------------------------

def _colorref(hex_color: str) -> int:
    r, g, b = rgb(hex_color)
    return r | (g << 8) | (b << 16)


def style_titlebar(win: tk.Toplevel) -> None:
    """Dark title bar in the canvas colour (Windows 10 2004+ / 11)."""
    try:
        user32 = ctypes.windll.user32
        user32.GetAncestor.restype = ctypes.c_void_p
        user32.GetAncestor.argtypes = (ctypes.c_void_p, ctypes.c_uint)
        hwnd = user32.GetAncestor(win.winfo_id(), 2)  # GA_ROOT
        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint)

        def set_attr(attr, value):
            v = ctypes.c_int(value)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))

        set_attr(20, 1)                    # DWMWA_USE_IMMERSIVE_DARK_MODE
        set_attr(35, _colorref(BG))        # DWMWA_CAPTION_COLOR (Win 11)
        set_attr(36, _colorref(FG_2))      # DWMWA_TEXT_COLOR
        set_attr(34, _colorref(BORDER))    # DWMWA_BORDER_COLOR
    except Exception:
        log.debug("Title bar styling unavailable", exc_info=True)


def present(win: tk.Toplevel, parent_center: bool = True) -> None:
    """Show a built window centred, with a dark title bar and a short fade-in."""
    win.update_idletasks()
    w, h = win.winfo_reqwidth(), win.winfo_reqheight()
    x = (win.winfo_screenwidth() - w) // 2
    y = (win.winfo_screenheight() - h) // 2 - h // 8
    win.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    win.attributes("-alpha", 0.0)
    win.deiconify()
    win.update_idletasks()
    style_titlebar(win)
    win.withdraw()  # repaint the caption with the new colours
    win.deiconify()
    steps = 8

    def fade(i=1):
        if not win.winfo_exists():
            return
        t = i / steps
        win.attributes("-alpha", 1 - (1 - t) ** 4)  # ease-out-quart
        if i < steps:
            win.after(16, fade, i + 1)

    fade()
    win.focus_force()


# -- ttk theme ----------------------------------------------------------------

def install(root: tk.Tk) -> Fonts:
    """Register the StrataBlue ttk theme and return the resolved fonts."""
    s = max(root.winfo_fpixels("1i") / 96.0, 1.0)
    px = lambda v: max(1, round(v * s))  # noqa: E731
    fonts = Fonts(root)
    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure(".", background=BG, foreground=FG, font=fonts.body,
                    bordercolor=BORDER, lightcolor=BG, darkcolor=BG, troughcolor=SURFACE,
                    focuscolor=CYAN, selectbackground=BLUE, selectforeground=FG,
                    insertcolor=FG, fieldbackground=SURFACE, relief="flat")
    style.configure("TFrame", background=BG)
    style.configure("TLabel", background=BG, foreground=FG)

    # Buttons: 8px radius, primary blue and ghost hairline
    bw, bh, br = px(40), px(36), px(8)
    border = br + px(2)

    def button_element(name, normal, hover, press, outline=None, outline_hover=None):
        imgs = [_photo(rounded_image(bw, bh, br, fill, line, bg=BG))
                for fill, line in ((normal, outline), (hover, outline_hover or outline),
                                   (press, outline))]
        style.element_create(name, "image", imgs[0], ("pressed", imgs[2]), ("active", imgs[1]),
                             border=border, padding=0, sticky="nsew")

    button_element("SB.primary.bg", BLUE, BLUE_HOVER, BLUE_DEEP)
    button_element("SB.ghost.bg", BG, SURFACE, SURFACE_2, BORDER, "#3b454b")
    for kind in ("primary", "ghost"):
        name = f"{kind.capitalize()}.TButton"
        style.layout(name, [(f"SB.{kind}.bg", {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [
                ("Button.label", {"sticky": "nsew"})]})]})])
        style.configure(name, padding=(px(18), px(8)), font=fonts.body_semi, anchor="center",
                        foreground=FG, background=BG, width=-8)
    style.map("Primary.TButton", foreground=[("disabled", FG_2)])
    style.map("Ghost.TButton", foreground=[("disabled", FG_MUTE)])

    # Fields: 6px radius, surface fill, cyan ring on focus
    fw, fh, fr = px(32), px(32), px(6)
    field = _photo(rounded_image(fw, fh, fr, SURFACE, BORDER))
    field_hover = _photo(rounded_image(fw, fh, fr, SURFACE, "#3b454b"))
    field_focus = _photo(rounded_image(fw, fh, fr, SURFACE, CYAN))
    style.element_create("SB.field", "image", field, ("focus", field_focus),
                         ("hover", field_hover), border=fr + px(2), padding=0, sticky="nsew")

    # Chevron for combobox
    cw, ch = px(26), px(16)
    chev = Image.new("RGBA", (cw * _SS, ch * _SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(chev)
    mx, my, a = cw * _SS // 2 - px(4) * _SS, ch * _SS // 2, px(4) * _SS
    d.line([(mx - a, my - a // 2), (mx, my + a // 2), (mx + a, my - a // 2)],
           fill=rgb(FG_2) + (255,), width=max(1, round(1.6 * s * _SS)), joint="curve")
    chev_img = _photo(chev.resize((cw, ch), Image.LANCZOS))
    style.element_create("SB.chevron", "image", chev_img, sticky="")

    style.layout("SB.TCombobox", [("SB.field", {"sticky": "nsew", "children": [
        ("SB.chevron", {"side": "right", "sticky": ""}),
        ("Combobox.padding", {"expand": "1", "sticky": "nsew", "children": [
            ("Combobox.textarea", {"sticky": "nsew"})]})]})])
    style.configure("SB.TCombobox", padding=(px(10), px(6), px(6), px(6)), foreground=FG,
                    fieldbackground=SURFACE, background=SURFACE, arrowcolor=FG_2)
    style.map("SB.TCombobox",
              foreground=[("disabled", FG_MUTE), ("readonly", FG)],
              fieldbackground=[("readonly", SURFACE)],
              selectbackground=[("readonly", SURFACE), ("!readonly", BLUE)],
              selectforeground=[("readonly", FG), ("!readonly", FG)])

    # Combobox drop-down list
    root.option_add("*TCombobox*Listbox.background", SURFACE_2)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", BLUE)
    root.option_add("*TCombobox*Listbox.selectForeground", FG)
    root.option_add("*TCombobox*Listbox.font", fonts.body)
    root.option_add("*TCombobox*Listbox.borderWidth", 0)
    root.option_add("*TCombobox*Listbox.highlightThickness", 0)
    root.option_add("*TCombobox*Listbox.activeStyle", "none")
    style.configure("ComboboxPopdownFrame", background=SURFACE_2, bordercolor=BORDER,
                    relief="solid", borderwidth=1)
    style.configure("Vertical.TScrollbar", background=BORDER, troughcolor=SURFACE_2,
                    bordercolor=SURFACE_2, lightcolor=BORDER, darkcolor=BORDER,
                    arrowcolor=FG_2, gripcount=0, arrowsize=px(12))
    style.map("Vertical.TScrollbar", background=[("active", "#3b454b")])

    # Framed text area (vocabulary): a TFrame wearing the field image
    style.element_create("SB.box", "image", field, border=fr + px(2), padding=0, sticky="nsew")
    style.element_create("SB.box.focus", "image", field_focus, border=fr + px(2), padding=0,
                         sticky="nsew")
    style.layout("Field.TFrame", [("SB.box", {"sticky": "nsew"})])
    style.layout("FieldFocus.TFrame", [("SB.box.focus", {"sticky": "nsew"})])
    style.configure("Field.TFrame", padding=px(2))
    style.configure("FieldFocus.TFrame", padding=px(2))

    # Switch: a toggle in place of the check box
    tw, th = px(36), px(20)
    gap = px(12)

    def switch(on: bool, hover: bool) -> ImageTk.PhotoImage:
        W, H = (tw + gap) * _SS, th * _SS
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        track = (BLUE_HOVER if hover else BLUE) if on else (SURFACE_2 if hover else SURFACE)
        d.rounded_rectangle((0, 0, tw * _SS - 1, H - 1), radius=H // 2, fill=track,
                            outline=None if on else BORDER, width=0 if on else _SS)
        kr = (th - px(8)) * _SS // 2
        kx = (tw - px(10)) * _SS if on else px(10) * _SS
        d.ellipse((kx - kr, H // 2 - kr, kx + kr, H // 2 + kr), fill=FG if on else FG_2)
        return _photo(img.resize((tw + gap, th), Image.LANCZOS))

    style.element_create("SB.switch", "image", switch(False, False),
                         ("selected", "active", switch(True, True)), ("selected", switch(True, False)),
                         ("active", switch(False, True)), sticky="")
    style.layout("Switch.TCheckbutton", [("Checkbutton.padding", {"sticky": "nsew", "children": [
        ("SB.switch", {"side": "left", "sticky": ""}),
        ("Checkbutton.label", {"side": "left", "sticky": "nsew"})]})])
    style.configure("Switch.TCheckbutton", background=BG, foreground=FG, padding=(0, px(4)),
                    font=fonts.body)
    style.map("Switch.TCheckbutton", background=[("active", BG)], foreground=[("disabled", FG_MUTE)])

    return fonts


def chip(text: str, fonts: Fonts, s: float, fill: str = SURFACE_2, outline: str = BORDER,
         bg: str = BG) -> ImageTk.PhotoImage:
    """A pill-shaped background sized for ``text`` (use as a compound label image)."""
    f = tkfont.Font(font=fonts.caption)
    w = f.measure(text) + round(20 * s)
    h = f.metrics("linespace") + round(8 * s)
    return _photo(rounded_image(w, h, h // 2, fill, outline, bg=bg))
