"""Per-user locations. No machine-specific username or install path."""

from __future__ import annotations

import os


def user_data_dir():
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = os.path.join(os.path.expanduser("~"), "AppData", "Local")
    path = os.path.join(base, "ChessAssist")
    os.makedirs(path, exist_ok=True)
    return path


def settings_path():
    return os.path.join(user_data_dir(), "settings.json")


def engine_dir():
    path = os.path.join(user_data_dir(), "bin")
    os.makedirs(path, exist_ok=True)
    return path


def engine_path():
    return os.path.join(engine_dir(), "stockfish.exe")


def download_dir():
    path = os.path.join(user_data_dir(), "downloads")
    os.makedirs(path, exist_ok=True)
    return path
