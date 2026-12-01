# PyInstaller spec: one-folder, windowed build of VoiceScribe.
# Build with:  .\build.ps1   (or: pyinstaller voicescribe.spec --noconfirm)
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

datas = []
datas += collect_data_files("onnx_asr")        # feature-extraction ONNX graphs
datas += collect_data_files("faster_whisper")  # Silero VAD model
# These read their own version via importlib.metadata at import time.
for pkg in ("onnx-asr", "faster-whisper", "huggingface_hub", "tqdm"):
    datas += copy_metadata(pkg)
# Optional brand fonts (Sora / Manrope); theme.py falls back to Segoe UI.
import os
if os.path.isdir("fonts"):
    datas += [("fonts", "fonts")]
# Which edition this is (name, publisher). build.ps1 writes it; edition.py reads it.
if os.path.isfile("build/edition.json"):
    datas += [("build/edition.json", ".")]

hiddenimports = []
hiddenimports += collect_submodules("onnx_asr")
hiddenimports += ["pystray._win32", "PIL._tkinter_finder"]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # av (FFmpeg) is only used by faster-whisper to decode files; we pass raw
    # audio and stub it at runtime (see transcriber._import_whisper_model).
    excludes=["av", "torch", "tensorflow", "matplotlib", "pandas", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="VoiceScribe",
    console=False,
    icon="build/voicescribe.ico",
    version="build/version_info.txt",
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, name="VoiceScribe", upx=False)
