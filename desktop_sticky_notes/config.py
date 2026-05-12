from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


APP_NAME = "DesktopStickyNotes"


@dataclass(frozen=True)
class AppSettings:
    save_dir: str
    note_color: str
    note_size: tuple[int, int]
    opacity: float
    new_note_hotkey: str

    @classmethod
    def defaults(cls) -> "AppSettings":
        return cls(
            save_dir=str(Path.home() / "Documents" / APP_NAME),
            note_color="#fff4a3",
            note_size=(360, 260),
            opacity=0.92,
            new_note_hotkey="F2",
        )

    def to_json_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["note_size"] = list(self.note_size)
        return payload


def config_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / APP_NAME
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP_NAME


def settings_path() -> Path:
    return config_dir() / "settings.json"


def load_settings() -> AppSettings:
    path = settings_path()
    if not path.exists():
        return AppSettings.defaults()

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return AppSettings.defaults()

    return normalize_settings(data)


def save_settings(settings: AppSettings) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(settings.to_json_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def normalize_settings(data: dict[str, Any]) -> AppSettings:
    defaults = AppSettings.defaults()

    save_dir = _clean_str(data.get("save_dir"), defaults.save_dir)
    note_color = _clean_color(data.get("note_color"), defaults.note_color)
    note_size = _clean_size(data.get("note_size"), defaults.note_size)
    opacity = _clean_opacity(data.get("opacity"), defaults.opacity)
    hotkey = _clean_str(data.get("new_note_hotkey"), defaults.new_note_hotkey)

    return AppSettings(
        save_dir=save_dir,
        note_color=note_color,
        note_size=note_size,
        opacity=opacity,
        new_note_hotkey=hotkey,
    )


def reset_settings() -> AppSettings:
    settings = AppSettings.defaults()
    save_settings(settings)
    return settings


def ensure_save_dir(settings: AppSettings) -> Path:
    path = Path(settings.save_dir).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _clean_str(value: Any, default: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default


def _clean_color(value: Any, default: str) -> str:
    if not isinstance(value, str):
        return default
    value = value.strip()
    if len(value) == 7 and value.startswith("#"):
        try:
            int(value[1:], 16)
        except ValueError:
            return default
        return value
    return default


def _clean_size(value: Any, default: tuple[int, int]) -> tuple[int, int]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return default

    try:
        width = int(value[0])
        height = int(value[1])
    except (TypeError, ValueError):
        return default

    return (max(240, min(width, 1400)), max(160, min(height, 1000)))


def _clean_opacity(value: Any, default: float) -> float:
    try:
        opacity = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.2, min(opacity, 1.0))
