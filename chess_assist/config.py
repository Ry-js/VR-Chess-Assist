"""Saved settings and the default SteamVR screenshot folder."""

from __future__ import annotations

import json
import os

from chess_assist.paths import settings_path

DEFAULT_THINK_SECONDS = 3.0
DEFAULT_SIDE = "w"


def _steam_roots():
    roots = []
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            value, _ = winreg.QueryValueEx(key, "SteamPath")
            if value:
                roots.append(os.path.normpath(value))
    except OSError:
        pass
    for env_name in ("PROGRAMFILES(X86)", "PROGRAMFILES"):
        base = os.environ.get(env_name)
        if base:
            roots.append(os.path.join(base, "Steam"))
    seen = []
    for root in roots:
        if root and root not in seen and os.path.isdir(root):
            seen.append(root)
    return seen


def find_steamvr_screenshot_dirs():
    found = []
    for root in _steam_roots():
        userdata = os.path.join(root, "userdata")
        if not os.path.isdir(userdata):
            continue
        try:
            user_ids = os.listdir(userdata)
        except OSError:
            continue
        for user_id in user_ids:
            remote = os.path.join(userdata, user_id, "760", "remote")
            if not os.path.isdir(remote):
                continue
            try:
                apps = os.listdir(remote)
            except OSError:
                continue
            for app_id in apps:
                shots = os.path.join(remote, app_id, "screenshots")
                if os.path.isdir(shots) and shots not in found:
                    found.append(shots)
    found.sort(key=lambda path: os.path.getmtime(path), reverse=True)
    return found


def default_screenshot_dir():
    found = find_steamvr_screenshot_dirs()
    if found:
        return found[0]
    pictures = os.path.join(os.path.expanduser("~"), "Pictures")
    if os.path.isdir(pictures):
        return pictures
    return os.path.expanduser("~")


def load_settings():
    data = {
        "screenshot_dir": default_screenshot_dir(),
        "think_seconds": DEFAULT_THINK_SECONDS,
        "side_to_move": DEFAULT_SIDE,
    }
    path = settings_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                saved = json.load(handle)
            if isinstance(saved, dict):
                data.update(saved)
        except (OSError, json.JSONDecodeError):
            pass
    if data.get("side_to_move") not in ("w", "b"):
        data["side_to_move"] = DEFAULT_SIDE
    try:
        data["think_seconds"] = float(data.get("think_seconds", DEFAULT_THINK_SECONDS))
    except (TypeError, ValueError):
        data["think_seconds"] = DEFAULT_THINK_SECONDS
    if data["think_seconds"] < 1:
        data["think_seconds"] = 1.0
    folder = data.get("screenshot_dir") or ""
    if not folder or not os.path.isdir(folder):
        data["screenshot_dir"] = default_screenshot_dir()
    return data


def save_settings(data):
    path = settings_path()
    payload = {
        "screenshot_dir": data.get("screenshot_dir", ""),
        "think_seconds": float(data.get("think_seconds", DEFAULT_THINK_SECONDS)),
        "side_to_move": data.get("side_to_move", DEFAULT_SIDE),
    }
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
    os.replace(tmp, path)
    return payload
