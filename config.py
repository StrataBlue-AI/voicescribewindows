import json
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULT_MODEL = "parakeet-tdt-0.6b-v3"

DEFAULT_CONFIG = {
    "model": DEFAULT_MODEL,
    # Whisper only. "auto" lets Whisper detect the language (slower).
    "language": "en",
    "hotkey": ["ctrl", "left windows"],
    # Input device name, or null for the system default microphone.
    "microphone": None,
    # Words and names the model should get right. One entry per item:
    #   "StrataBlue"                  -> also fixes "strata blue" / "Stratablue"
    #   "strata blue => StrataBlue"   -> explicit find-and-replace
    "vocabulary": [],
    "show_overlay": True,
    "start_with_windows": False,
}

# backend: "parakeet" (onnx-asr) or "whisper" (faster-whisper)
# repo: Hugging Face repo the files come from
AVAILABLE_MODELS = [
    {
        "name": "parakeet-tdt-0.6b-v3",
        "label": "Parakeet TDT 0.6B v3 (recommended, 25 European languages)",
        "short": "Parakeet v3",
        "backend": "parakeet",
        "repo": "istupakov/parakeet-tdt-0.6b-v3-onnx",
        "size_mb": 670,
    },
    {
        "name": "large-v3-turbo",
        "label": "Whisper Large v3 Turbo (multilingual)",
        "short": "Whisper Turbo",
        "backend": "whisper",
        "repo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
        "size_mb": 1620,
    },
    {
        "name": "small.en",
        "label": "Whisper Small (English)",
        "short": "Whisper Small",
        "backend": "whisper",
        "repo": "Systran/faster-whisper-small.en",
        "size_mb": 466,
    },
    {
        "name": "base.en",
        "label": "Whisper Base (English, smallest download)",
        "short": "Whisper Base",
        "backend": "whisper",
        "repo": "Systran/faster-whisper-base.en",
        "size_mb": 142,
    },
    {
        "name": "tiny.en",
        "label": "Whisper Tiny (English, fastest, least accurate)",
        "short": "Whisper Tiny",
        "backend": "whisper",
        "repo": "Systran/faster-whisper-tiny.en",
        "size_mb": 75,
    },
]

# Older configs may name models that are no longer offered.
_LEGACY_MODELS = {"medium.en": "large-v3-turbo", "large-v3": "large-v3-turbo"}


def get_model_info(name: str) -> dict | None:
    for m in AVAILABLE_MODELS:
        if m["name"] == name:
            return m
    return None


def get_app_dir() -> Path:
    """Return %APPDATA%/VoiceScribe, creating it if needed."""
    base = os.environ.get("APPDATA", os.path.expanduser("~"))
    app_dir = Path(base) / "VoiceScribe"
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def get_config_path() -> Path:
    return get_app_dir() / "config.json"


def get_models_dir() -> Path:
    models_dir = get_app_dir() / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    return models_dir


def load_config() -> dict:
    path = get_config_path()
    config = dict(DEFAULT_CONFIG)
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            # Merge with defaults so new keys are always present
            config.update(saved)
        except (json.JSONDecodeError, IOError):
            log.warning("Config file unreadable, using defaults")

    model = config.get("model")
    if model in _LEGACY_MODELS:
        config["model"] = _LEGACY_MODELS[model]
    elif get_model_info(model) is None:
        config["model"] = DEFAULT_MODEL
    return config


def save_config(config: dict) -> None:
    path = get_config_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
