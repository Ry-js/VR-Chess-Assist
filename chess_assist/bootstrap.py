"""First-run setup: Python packages and Stockfish."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

from chess_assist.paths import download_dir, engine_path

STOCKFISH_URL = (
    "https://github.com/official-stockfish/Stockfish/releases/download/"
    "sf_19/stockfish-windows-x86-64-universal.zip"
)
STOCKFISH_SHA256 = "3c8bf1f9ea66a09350a40df4f632288285ac206d99f33ab5842c408fc30b48a7"

REQUIRED_MODULES = (
    ("cv2", "opencv-python-headless"),
    ("numpy", "numpy"),
    ("PIL", "pillow"),
    ("chess", "chess"),
)


class SetupError(Exception):
    pass


def missing_packages():
    missing = []
    for module_name, package_name in REQUIRED_MODULES:
        try:
            __import__(module_name)
        except ImportError:
            missing.append(package_name)
    return missing


def install_packages(packages, progress=None):
    if not packages:
        return
    if getattr(sys, "frozen", False):
        raise SetupError(
            "This Chess Assist install is missing: " + ", ".join(packages)
        )
    if progress:
        progress("Installing Python packages: " + ", ".join(packages), 0.0)
    command = [sys.executable, "-m", "pip", "install", "--user", *packages]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise SetupError("Could not start pip: %s" % exc) from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise SetupError(
            "Could not install required Python packages.\n" + detail[-800:]
        )
    if progress:
        progress("Python packages installed.", 1.0)


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(1024 * 256)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _bundled_stockfish():
    """Stockfish shipped next to a frozen Chess Assist install."""
    if not getattr(sys, "frozen", False):
        return None
    folders = [os.path.dirname(sys.executable)]
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        folders.append(meipass)
    for folder in folders:
        candidate = os.path.join(folder, "stockfish.exe")
        if os.path.isfile(candidate) and os.path.getsize(candidate) > 1000000:
            return candidate
    return None


def download_stockfish(progress=None):
    target = engine_path()
    if os.path.isfile(target) and os.path.getsize(target) > 1000000:
        if progress:
            progress("Stockfish is already installed.", 1.0)
        return target
    bundled = _bundled_stockfish()
    if bundled:
        if progress:
            progress("Installing the included Stockfish...", 0.5)
        shutil.copy2(bundled, target)
        if progress:
            progress("Stockfish is ready.", 1.0)
        return target

    zip_path = os.path.join(download_dir(), "stockfish.zip")
    if progress:
        progress("Downloading Stockfish...", 0.0)
    try:
        request = urllib.request.Request(
            STOCKFISH_URL,
            headers={"User-Agent": "ChessAssist/1.1.0"},
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            total = response.headers.get("Content-Length")
            total_n = int(total) if total and total.isdigit() else 0
            done = 0
            with open(zip_path, "wb") as handle:
                while True:
                    chunk = response.read(1024 * 128)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if progress and total_n:
                        progress(
                            "Downloading Stockfish... %d%%" % int(done * 100 / total_n),
                            done / total_n,
                        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if os.path.exists(zip_path):
            os.remove(zip_path)
        raise SetupError(
            "Stockfish download failed. Check the internet connection and try again.\n%s"
            % exc
        ) from exc

    if not os.path.isfile(zip_path) or os.path.getsize(zip_path) < 1000000:
        raise SetupError("Stockfish download did not finish. The file is incomplete.")

    digest = _sha256(zip_path)
    if digest != STOCKFISH_SHA256:
        os.remove(zip_path)
        raise SetupError(
            "Stockfish download failed the integrity check and was discarded."
        )

    if progress:
        progress("Extracting Stockfish...", 0.95)
    extract_dir = os.path.join(download_dir(), "stockfish-extract")
    if os.path.isdir(extract_dir):
        shutil.rmtree(extract_dir)
    os.makedirs(extract_dir, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(extract_dir)
    except zipfile.BadZipFile as exc:
        raise SetupError("Stockfish download was not a valid zip file.") from exc

    found = None
    for root, _dirs, files in os.walk(extract_dir):
        for name in files:
            if name.lower() == "stockfish.exe" or (
                name.lower().startswith("stockfish") and name.lower().endswith(".exe")
            ):
                found = os.path.join(root, name)
                break
        if found:
            break
    if not found:
        raise SetupError("The Stockfish download did not contain stockfish.exe.")
    shutil.copy2(found, target)
    if progress:
        progress("Stockfish is ready.", 1.0)
    return target


def ensure_runtime(progress=None):
    missing = missing_packages()
    if missing:
        install_packages(missing, progress)
        still = missing_packages()
        if still:
            raise SetupError(
                "These packages are still missing after install: " + ", ".join(still)
            )
    return download_stockfish(progress)
