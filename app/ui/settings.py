"""QSettings factory (isolated by ULT_CONFIG_DIR) and recent-folder helpers.
Keys: last_folder, recent, output_mode, output_dir, skip_errors, overwrite, geometry, state, zoom (int pt), chip."""
import os
from pathlib import Path

from PySide6.QtCore import QSettings

MAX_RECENT = 10


def make_settings() -> QSettings:
    d = os.environ.get("ULT_CONFIG_DIR")
    if d:
        Path(d).mkdir(parents=True, exist_ok=True)
        return QSettings(str(Path(d) / "settings.ini"), QSettings.IniFormat)
    return QSettings("unreal-loc-tool", "app")


def get_recent(s) -> list:
    v = s.value("recent", [])
    if isinstance(v, str):
        v = [v] if v else []
    return [str(x) for x in (v or [])][:MAX_RECENT]


def push_recent(s, path):
    path = str(path)
    s.setValue("recent", [path] + [p for p in get_recent(s) if p != path][:MAX_RECENT - 1])


def clear_recent(s):
    s.remove("recent")
