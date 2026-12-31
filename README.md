# Chess Assist 1.1.1

Chess Assist reads a new SteamVR screenshot of the VRChat 2D chess board, converts it to FEN, and shows Stockfish's two best moves.

This installer bundles Stockfish 19. Python is not required.

Screenshot reading uses OpenCV board detection and warping, then local piece template matching. Queen color uses a square-center brightness cutoff of 75. After a screenshot, Stockfish analyzes the FEN produced from that screenshot.

If **Start Chess Assist when setup finishes** is checked, Setup launches the app and closes. If it is unchecked, the finish message stays on top of other windows.

The latest release is [v1.1.1](https://github.com/Ry-js/VR-Chess-Assist/releases/tag/v1.1.1). Download `ChessAssist-Setup.exe` from that release. Install notes are in [INSTALL.txt](INSTALL.txt). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Install

1. Copy `ChessAssist-Setup.exe` to a Windows PC.
2. Double-click `ChessAssist-Setup.exe`.
3. If Windows SmartScreen appears, choose **More info**, then **Run anyway**.
4. Click **Install**. No administrator password is required.
5. Leave **Start Chess Assist when setup finishes** checked, or start it later from the Start menu or the desktop shortcut.

Chess Assist is installed for the current Windows account at:

`%LOCALAPPDATA%\Programs\ChessAssist`

## Run from this source folder

1. Install Python 3.12 from python.org. Enable the option that adds Python to PATH.
2. Copy this folder onto that PC. Do not copy another person's `ChessAssist` settings folder.
3. In the folder, run:

```bat
python run_app.py
```

On first run the app installs any missing Python packages and downloads the official Stockfish Windows engine. Later runs reuse the downloaded engine.

## Test

1. Start Chess Assist.
2. Confirm the board, the evaluation bar, and the **Analyze again** button.
3. Confirm the green and blue move arrows.
4. Confirm the status area at the bottom of the window.
5. Take a new screenshot after the app is running.

## Uninstall

1. Close Chess Assist.
2. Open Windows Settings, then Apps.
3. Select Chess Assist and choose Uninstall.
