"""Check GitHub for a newer stable Chess Assist release and download Setup."""

from __future__ import annotations

import hashlib
import json
import os
import ssl
import tempfile
import urllib.error
import urllib.request

from chess_assist import VERSION

LATEST_URL = "https://api.github.com/repos/Ry-js/VR-Chess-Assist/releases/latest"
SETUP_NAME = "ChessAssist-Setup.exe"
USER_AGENT = "ChessAssist/%s" % VERSION
DOWNLOAD_TIMEOUT = 1800


class UpdateError(Exception):
    pass


def normalize_version(value):
    text = str(value or "").strip()
    if text[:1] in ("v", "V"):
        text = text[1:]
    return text


def version_tuple(value):
    parts = []
    for piece in normalize_version(value).split("."):
        digits = ""
        for char in piece:
            if char.isdigit():
                digits += char
            else:
                break
        parts.append(int(digits or 0))
    return tuple(parts or (0,))


def is_newer(remote, local):
    return version_tuple(remote) > version_tuple(local)


def install_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.abspath(os.path.join(base, "Programs", "ChessAssist"))


def download_dir():
    path = os.path.abspath(os.path.join(tempfile.gettempdir(), "ChessAssist-update"))
    install = install_dir()
    if path == install or path.startswith(install + os.sep):
        raise UpdateError("The update download folder must stay outside the install folder.")
    os.makedirs(path, exist_ok=True)
    return path


def download_path():
    return os.path.join(download_dir(), SETUP_NAME)


def _request(url):
    return urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )


def _ssl_context():
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    loaded = False
    try:
        import certifi

        context.load_verify_locations(cafile=certifi.where())
        loaded = True
    except Exception:
        pass
    try:
        context.load_default_certs()
        loaded = True
    except Exception:
        pass
    if not loaded:
        return ssl.create_default_context()
    return context


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 256)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def parse_digest(value):
    text = str(value or "").strip().lower()
    if text.startswith("sha256:"):
        text = text.split(":", 1)[1].strip()
    if len(text) != 64 or any(char not in "0123456789abcdef" for char in text):
        return ""
    return text


def fetch_latest_release():
    try:
        with urllib.request.urlopen(_request(LATEST_URL), timeout=20, context=_ssl_context()) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        raise UpdateError("The update check failed.") from exc
    if not isinstance(payload, dict):
        raise UpdateError("The update check failed.")
    if payload.get("draft") or payload.get("prerelease"):
        raise UpdateError("The update check failed.")
    tag = payload.get("tag_name") or ""
    if not normalize_version(tag):
        raise UpdateError("The update check failed.")
    asset = None
    for item in payload.get("assets") or []:
        if isinstance(item, dict) and item.get("name") == SETUP_NAME:
            asset = item
            break
    if asset is None:
        raise UpdateError("The latest release has no ChessAssist-Setup.exe.")
    url = asset.get("browser_download_url") or ""
    digest = parse_digest(asset.get("digest"))
    if not url:
        raise UpdateError("The latest release has no ChessAssist-Setup.exe.")
    return {
        "tag": tag,
        "version": normalize_version(tag),
        "url": url,
        "digest": digest,
        "newer": is_newer(tag, VERSION),
    }


def verify_download(path, expected_digest):
    expected = parse_digest(expected_digest)
    if not expected:
        return False
    if not os.path.isfile(path):
        return False
    return sha256_file(path) == expected


def download_setup(url, expected_digest, dest=None):
    dest = dest or download_path()
    folder = os.path.dirname(dest)
    install = install_dir()
    dest_abs = os.path.abspath(dest)
    if dest_abs == install or dest_abs.startswith(install + os.sep):
        raise UpdateError("The update download folder must stay outside the install folder.")
    os.makedirs(folder, exist_ok=True)
    partial = dest_abs + ".part"
    try:
        with urllib.request.urlopen(_request(url), timeout=DOWNLOAD_TIMEOUT, context=_ssl_context()) as response, open(partial, "wb") as handle:
            while True:
                chunk = response.read(1024 * 256)
                if not chunk:
                    break
                handle.write(chunk)
        os.replace(partial, dest_abs)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        try:
            os.remove(partial)
        except OSError:
            pass
        raise UpdateError("The update download failed.") from exc
    if not verify_download(dest_abs, expected_digest):
        try:
            os.remove(dest_abs)
        except OSError:
            pass
        raise UpdateError("The download failed the checksum.")
    return dest_abs
