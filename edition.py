"""Which edition this build is: the name people see and who publishes it.

build.ps1 -Edition <id> bundles editions/<id>.json into the exe as edition.json.
Run from source (or with nothing bundled), it's the default edition.

Editions differ only in what's displayed. The exe name, install folder,
%APPDATA%/VoiceScribe data folder, single-instance mutex and installer AppId
are shared, so installing one edition replaces the other and keeps settings.
"""

import json
import os
import sys

AUTHOR = "Sam VanMeter"

_DEFAULT = {"app_name": "VoiceScribe", "publisher": AUTHOR}


def _load() -> dict:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    try:
        with open(os.path.join(base, "edition.json"), encoding="utf-8") as f:
            return {**_DEFAULT, **json.load(f)}
    except (OSError, ValueError):
        return dict(_DEFAULT)


_edition = _load()
APP_NAME: str = _edition["app_name"]
PUBLISHER: str = _edition["publisher"]
