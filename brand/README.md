# VoiceScribe brand kit

Built on the same StrataBlue design system tokens as the app's interface (`theme.py`). All SVG text is outlined, so no font install is needed to use the files.

## Colors

| Role | Token | Hex |
|---|---|---|
| Icon square, "Scribe" on light | brand-blue | #135BB0 |
| "Scribe" on dark | brand-cyan | #26B6E0 |
| "Voice" on light, dark background | bg | #0E1214 |
| "Voice" on dark, light background | fg | #F6F9FB |
| Tagline on light | brand-steel | #6D6E71 |
| Tagline on dark | fg-3 | #798286 |
| Dark-square icon variant (`icon-navy.svg`) | surface | #161C1E |

## Type

- **Wordmark:** Sora SemiBold, -2% tracking
- **Tagline:** Manrope Medium, all caps, +14% tracking (sentence case on the social and directory banners)

Sora and Manrope are in `fonts/` with their SIL Open Font Licences. They're the interface's brand fonts too.

## Folders

- **svg/** master files.
- **png/** icon at 16 to 1024px, plus lockups and wordmarks at 1600px wide.
- **macos/AppIcon.icns** Mac app icon, on Apple's grid (824px square inside 1024 with a drop shadow); the Mac build copies it into the app bundle. `AppIcon-1024.png` is the same art as a PNG.
- **windows/voicescribe.ico** app, installer and shortcut icon (16 to 256px, 16 and 24 are pixel-tuned).
- **windows/msix-assets/** drop into the MSIX / Store package Assets folder. Names match Visual Studio defaults.
- **store-listing/** Microsoft Store listing images (300px tile icon, 1:1 box art, 2:3 poster art).
- **directories/** icons, OG images, GitHub social preview, Product Hunt gallery.
- **web/** favicon.ico, favicon.svg, apple-touch-icon, Android/PWA icons.
- **fonts/** Sora and Manrope, used to outline the wordmark and tagline.
- **tools/build_kit.py** rebuilds every file above.

## Rebuilding

Everything in the kit is generated. To change a colour, edit the token in `theme.py`; to change a layout, edit `tools/build_kit.py`. Then run, from the repo root:

```powershell
.venv\Scripts\python.exe -m pip install resvg-py fonttools
.venv\Scripts\python.exe brand\tools\build_kit.py
```

## Rules

- Keep the mark white on the blue square. Don't recolor the bars.
- Use the light lockups on white or light gray, the dark lockups on #0E1214.
- Minimum padding around a lockup is half the icon's width.
