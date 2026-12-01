# VoiceScribe for Mac

Private push-to-talk dictation in the menu bar. Hold **Fn**, speak, let go, and the text is typed wherever your cursor is. Speech recognition runs entirely on your Mac.

This is the macOS sibling of the Windows app at the root of this repo. It started as [jpthor/voicescribe](https://github.com/jpthor/voicescribe) (Swift, WhisperKit), imported into `mac/` as a git subtree, and adds the Windows app's look, Parakeet, the recording overlay and custom vocabulary.

> **Status:** early. Builds pass in CI for Apple Silicon and Intel, but releases aren't signed yet (see [Signing](#signing)).

## Install

1. Download the DMG for your Mac from the newest **VoiceScribe for Mac** release on the [Releases](https://github.com/samvanme/voicescribe-desktop/releases) page (tags starting `mac-v`; "Latest" is the Windows app):
   - `VoiceScribe-<version>-silicon.dmg` for M1 and later
   - `VoiceScribe-<version>-intel.dmg` for Intel Macs
2. Open it and drag **VoiceScribe** to Applications.
3. Launch it. A setup window walks through the permissions below and starts the model download.

Needs **macOS 14 (Sonoma)** or later.

Unsigned builds: macOS will say the app "can't be opened". Right-click the app, choose **Open**, then **Open** again. You only need to do this once per version.

## Usage

**Hold Fn**, speak, release. A pill at the bottom of the screen shows a live waveform while you talk, then "Transcribing". The menu bar icon turns red while recording and amber while transcribing.

Spacebar can be the trigger instead (Settings → Input): hold it to talk, quick taps still type a space.

Click the menu bar icon for status, the model picker, your last transcription and **Settings**.

### Permissions

| Permission | Why |
|---|---|
| Microphone | Record your voice |
| Accessibility | Type the text into other apps |
| Input Monitoring | Notice when the trigger key is held and released (granting it restarts the app) |
| Files & Folders | Store downloaded models |

Settings → Permissions shows each one and has a **Fix** button that opens the right System Settings pane.

### Models

| Model | Download | Notes |
|---|---|---|
| Parakeet | ~650 MB | **Default on Apple Silicon.** Most accurate, punctuation built in, 25 European languages. Runs on the Neural Engine. |
| Whisper Tiny / Base / Small / Medium / Large v3 | 75 MB to 3 GB | Multilingual. On Apple Silicon via WhisperKit (Core ML); on Intel via whisper.cpp. |

Intel Macs don't have a Neural Engine, so they get Whisper only (Tiny by default).

The first time Parakeet loads after install, macOS compiles it for the Neural Engine, which takes about 15 seconds. After that it loads in about 2.

Models are stored outside the app, so updating VoiceScribe doesn't download them again:

- Parakeet: `~/Library/Application Support/FluidAudio/Models/`
- Whisper: `~/Library/Caches/WhisperKit/` (Apple Silicon), `~/Library/Caches/VoiceScribe/whisper-ggml/` (Intel)

### Custom vocabulary

In **Settings → Vocabulary**, add names and jargon, one per line:

```
StrataBlue
Kubernetes
open ai => OpenAI
```

Same rules as the Windows app: `StrataBlue` also fixes "strata blue", "Stratablue" and "strata-blue", and `heard => Correct` handles anything else. The fixes are applied after every transcription. (Unlike Windows, Whisper doesn't also get the list as a spelling hint yet.)

### Privacy

- Audio is held in memory, transcribed on-device and discarded.
- The app only goes online to download a model you picked.
- Text is inserted by pasting: VoiceScribe puts it on the clipboard, presses Cmd+V and restores what you had copied about 0.15 s later. Clipboard managers may still see it.

Settings live in the app's preferences domain, `com.voicescribe.stratablue`. **Settings → Permissions → Reset All** clears them and the granted permissions, then quits.

## Build from source

Needs a Mac with macOS 14+ and Xcode 16 or later (FluidAudio uses Swift tools 6.0).

```bash
cd mac
./build-app.sh                 # VoiceScribe.app for this Mac's architecture
./build-app.sh --universal     # Apple Silicon + Intel in one binary
swift test                     # unit tests (VoiceScribeCore)
```

`build-app.sh` ad-hoc signs the app unless you pass `--sign "Developer ID Application: …"`. It copies the app icon and the Sora / Manrope fonts from `../brand/`, so run it from `mac/` inside a full checkout. Without them the app still builds and falls back to the system font.

`./build-dmg.sh` wraps the app in a DMG locally.

### Where things are

```
mac/
  Package.swift                   SwiftPM: WhisperKit, SwiftWhisper (Intel), FluidAudio
  Resources/Info.plist            bundle ID, version, permission prompts
  Sources/VoiceScribe/
    App/                          entry point, AppState (record → transcribe → insert)
    Core/                         audio, Fn/space monitors, TranscriptionEngine,
                                  ParakeetBackend (FluidAudio), TextInserter
    Views/                        Theme (StrataBlue tokens and controls), menu bar,
                                  Settings, onboarding, recording pill, menu bar icon
  Sources/VoiceScribeCore/        platform-free logic: vocabulary, key state machine, models
  Tests/VoiceScribeTests/
```

The app icon (`brand/macos/AppIcon.icns`) is generated by `brand/tools/build_kit.py` along with the rest of the brand kit.

## Releases and CI

`.github/workflows/mac-release.yml` builds the Mac app on GitHub's macOS runners. It runs from `mac/`, separately from the Windows build.

| Trigger | What happens |
|---|---|
| Push or pull request that touches `mac/`, `brand/fonts/`, `brand/macos/` or the workflow | Builds both DMGs (Apple Silicon, Intel) and runs `swift test`. The DMGs are attached to the run as artifacts, so open the run on the Actions tab to download a test build. |
| Tag `mac-v<version>`, e.g. `mac-v1.0.0` | Same build, then publishes a GitHub Release named "VoiceScribe for Mac v1.0.0" with both DMGs and their SHA-256 checksums. It isn't marked "Latest", so the Windows release keeps that spot |
| **Run workflow** on the Actions tab, with a version | Same as a tag |

The version number goes into `Info.plist` from the tag at build time. Windows releases keep the plain `v<version>` tags, so the two apps version independently.

To cut a Mac release:

```bash
git tag mac-v1.0.0
git push origin mac-v1.0.0
```

### Signing

Without signing secrets, CI ad-hoc signs and skips notarization: the DMGs work, but users get the "can't be opened" warning above, and macOS asks for permissions again after every update.

To ship signed, notarized builds, add these repository secrets (Settings → Secrets and variables → Actions). It needs an [Apple Developer Program](https://developer.apple.com/programs/) membership.

| Secret | Value |
|---|---|
| `DEVELOPER_ID_CERT_BASE64` | Your "Developer ID Application" certificate exported as .p12, base64-encoded |
| `DEVELOPER_ID_CERT_PASSWORD` | The .p12 password |
| `APPLE_ID` | Apple ID email of the developer account |
| `APPLE_ID_PASSWORD` | An [app-specific password](https://support.apple.com/102654) for that Apple ID |
| `APPLE_TEAM_ID` | Your 10-character team ID |

Once `DEVELOPER_ID_CERT_BASE64` is set, every build is signed and notarized.

## Updating from upstream

`mac/` is a squashed git subtree of jpthor/voicescribe. To pull in later upstream fixes:

```bash
git subtree pull --prefix=mac https://github.com/jpthor/voicescribe main --squash
```

Always use `--squash`. Expect conflicts in files we've changed (views, `TranscriptionEngine.swift`, `Package.swift`). If upstream changes its `release.yml`, the pull recreates `mac/.github/workflows/release.yml`: delete it again (GitHub only runs workflows from the repo root) and copy anything useful into `mac-release.yml`.

## Credits

- [jpthor/voicescribe](https://github.com/jpthor/voicescribe) by JP Thorbjornsen, the original Mac app
- [WhisperKit](https://github.com/argmaxinc/WhisperKit) by Argmax (MIT) and [SwiftWhisper](https://github.com/exPHAT/SwiftWhisper) (whisper.cpp)
- [FluidAudio](https://github.com/FluidInference/FluidAudio) by Fluid Inference (Apache-2.0)
- [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) by NVIDIA (CC-BY-4.0), as [Parakeet Ultra](https://huggingface.co/moondream/parakeet-ultra) by Moondream
- [Whisper](https://github.com/openai/whisper) by OpenAI (MIT)
- Sora and Manrope fonts (SIL Open Font License), from `brand/fonts/`
