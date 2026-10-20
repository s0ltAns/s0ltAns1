"""Small JSON settings file in the user's home folder (e.g. the Claude API key)."""

import json
import os
from pathlib import Path

PATH = Path(os.environ.get("PDFSTUDIO_CONFIG", Path.home() / ".pdfstudio" / "config.json"))


def load():
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(key, default=None):
    return load().get(key, default)


def update(values):
    data = load()
    for k, v in values.items():
        if v in (None, ""):
            data.pop(k, None)
        else:
            data[k] = v
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
    try:
        PATH.chmod(0o600)
    except OSError:
        pass
    return data
