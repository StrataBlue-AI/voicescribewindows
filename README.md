# VoiceScribe

Private push-to-talk dictation for **Windows** and **Mac**. Hold a hotkey, speak, release, and the text is typed wherever your cursor is.

Everything runs on your computer. Audio stays in memory and is never written to disk, and after the speech model is downloaded VoiceScribe makes no network calls at all.

This page covers the Windows app. The Mac app lives in [`mac/`](mac/) and has its own [README](mac/README.md).

Created by Sam VanMeter. StrataBlue also publishes it as **VoiceScribe by StrataBlue**.

## Install

### Windows

1. Open the [latest release](https://github.com/samvanme/voicescribe-desktop/releases/latest), download `VoiceScribe-Setup-<version>.exe` under **Assets**, and run it. No admin rights or Python needed. (The green **Code → Download ZIP** button and the release's "Source code" files are the source, not the app; see [Run from source](#run-from-source).)
2. VoiceScribe starts in the system tray (bottom-right of the taskbar; click `^` if you don't see it).
3. The first start downloads the speech model (~670 MB) with a progress bar near the bottom of the screen. This is the only time it goes online.

Options in the installer: start with Windows, desktop shortcut. Uninstall from **Settings → Apps**; it asks whether to delete downloaded models too.

> The installer isn't code-signed yet, so Windows SmartScreen may say "Windows protected your PC". Click **More info → Run anyway**.

### Mac

Needs macOS 14 (Sonoma) or later.

1. Download the DMG for your Mac from the newest **VoiceScribe for Mac** release on the [Releases](https://github.com/samvanme/voicescribe-desktop/releases) page (tags starting `mac-v`; "Latest" is the Windows app): `-silicon.dmg` for M1 and later, `-intel.dmg` for Intel Macs.
2. Open it and drag **VoiceScribe** to Applications.
3. Launch it. A setup window walks through the microphone, accessibility and input monitoring permissions and downloads the speech model.
4. **Hold Fn**, speak, release.

> Mac builds aren't signed yet: the first time, right-click the app, choose **Open**, then **Open** again.

See the [Mac README](mac/README.md) for models, settings, building from source and how Mac releases are made.

## Usage

**Hold Ctrl + Win**, speak, release. A small pill at the bottom of the screen shows a live mic level while you talk, then "Transcribing...". The tray icon changes colour too: blue ready, red recording, cyan transcribing, steel grey loading.

Click the tray icon for **Settings**, or right-click for the menu:

- Status line and an **Offline mode** indicator
- **Model**: switch speech models (downloads on first use)
- **Settings**: model, language, hotkey, microphone, vocabulary, overlay, start with Windows
- **About**: privacy details and model licenses

### Models

| Model | Download | Notes |
|-------|----------|-------|
| Parakeet TDT 0.6B v3 | ~670 MB | **Default.** Most accurate, very fast on CPU, punctuation built in. 25 European languages, detected automatically |
| Whisper Large v3 Turbo | ~1.6 GB | Multilingual (99 languages). Use for languages Parakeet doesn't cover |
| Whisper Small (English) | ~466 MB | |
| Whisper Base (English) | ~142 MB | Smallest download |
| Whisper Tiny (English) | ~75 MB | Fastest, least accurate |

Models are stored in `%APPDATA%\VoiceScribe\models\`. A compatible GPU is used automatically when available (CUDA for Whisper; CUDA or DirectML for Parakeet if the matching onnxruntime package is installed). Otherwise everything runs on the CPU.

### Custom vocabulary

In **Settings → Vocabulary**, add names and jargon, one per line:

```
StrataBlue
Kubernetes
open ai => OpenAI
```

A plain entry like `StrataBlue` also fixes "strata blue", "Stratablue" and "strata-blue". Use `heard => Correct` for anything else. Whisper models also get the list as a spelling hint.

## Privacy

- **Audio** is captured to memory, transcribed, and discarded. It never touches disk.
- **Text** is typed as keystrokes, so the clipboard isn't used. Very long dictations (over 1,500 characters) are pasted instead, using clipboard formats that tell Windows to keep them out of clipboard history and cloud sync; your previous clipboard text is restored afterward.
- **Network**: offline mode is on from launch (`HF_HUB_OFFLINE=1`, telemetry disabled). It's lifted only while a model you chose is downloading. The tray menu shows the current state.
- **Logs** (`%APPDATA%\VoiceScribe\voicescribe.log`) record timings and errors, never what you said.

## Configuration

Settings are saved in `%APPDATA%\VoiceScribe\config.json`:

```json
{
  "model": "parakeet-tdt-0.6b-v3",
  "language": "en",
  "hotkey": ["ctrl", "left windows"],
  "microphone": null,
  "vocabulary": ["StrataBlue"],
  "show_overlay": true,
  "start_with_windows": false
}
```

`language` applies to Whisper only (`"auto"` to detect). `hotkey` takes key names from the [keyboard](https://github.com/boppreh/keyboard) library, e.g. `["ctrl", "shift", "space"]` or `["f9"]`.

## Run from source

Needs Python 3.11+.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\pythonw main.py
```

No admin rights needed.

## Build the installer

```powershell
.\build.ps1
```

Produces `dist\VoiceScribe\VoiceScribe.exe` (PyInstaller, one folder) and, if [Inno Setup 6](https://jrsoftware.org/isinfo.php) is installed (`winget install JRSoftware.InnoSetup`), `dist\VoiceScribe-Setup-<version>.exe`. Use `-SkipInstaller` for just the exe folder.

### Editions

`.\build.ps1 -Edition stratablue` builds **VoiceScribe by StrataBlue** from `editions\stratablue.json`; with no `-Edition` it uses `editions\default.json`. An edition sets only the name people see and the publisher. Every edition shares the exe name, install folder, data folder and installer ID, so installing one replaces the other and keeps settings and models.

### Publish a release

Bump `APP_VERSION` in `ui.py`, merge to `main`, then push a matching tag:

```powershell
git tag v1.1.0
git push origin v1.1.0
```

The `Release` GitHub Actions workflow builds the installer on Windows and attaches it to a GitHub Release for that tag as `VoiceScribe-Setup-<version>.exe`. It fails if the tag doesn't match `APP_VERSION`. The repository variable `VOICESCRIBE_EDITION` picks the edition (default: `default`).

### Forks that follow this repo

`.github/workflows/sync-upstream.yml` lets a fork (such as StrataBlue's) pick up each new version automatically and publish its own edition. It's idle unless the fork sets it up; the steps are at the top of that file.

## Limitations

- This app is Windows only; the Mac app is a separate Swift app in [`mac/`](mac/).
- While an app running as administrator has focus, VoiceScribe (running as a normal user) can't see the hotkey or type into it. This is a Windows security rule. Run VoiceScribe as administrator only if you need to dictate into elevated apps.
- Only one VoiceScribe runs at a time; launching it again shows a notice.

## License and credits

VoiceScribe is © 2026 Sam VanMeter, released under the [MIT License](LICENSE).

- [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) by NVIDIA, CC-BY-4.0, run with [onnx-asr](https://github.com/istupakov/onnx-asr)
- [Whisper](https://github.com/openai/whisper) by OpenAI (MIT), run with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT)
