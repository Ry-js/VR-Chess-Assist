# Chess Assist

Chess Assist reads a new SteamVR screenshot of the VRChat 2D chess board, converts it to FEN, and shows Stockfish's two best moves.

This installer bundles Stockfish 19. Python is not required.

Screenshot reading uses OpenCV board detection and warping, then local piece template matching. Queen color uses a square-center brightness cutoff of 75. After a screenshot, Stockfish analyzes the FEN produced from that screenshot.

The app, installer, and both shortcuts use a chess king icon. While Chess Assist is running, the watched folder picks up new screenshots. The bottom of the window shows a live status log.

With no piece selected on the Place bar, click a piece already on the board to select it, then click another square to move it.

The latest release is [v1.1.0](https://github.com/Ry-js/VR-Chess-Assist/releases/tag/v1.1.0). Download `ChessAssist-Setup.exe` from that release. Install notes are in [INSTALL.txt](INSTALL.txt). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Install

1. Copy `ChessAssist-Setup.exe` to a Windows PC.
2. Double-click `ChessAssist-Setup.exe`.
3. If Windows SmartScreen appears, choose **More info**, then **Run anyway**.
4. Click **Install**. No administrator password is required.
5. Start Chess Assist from the Start menu or the desktop shortcut.

Chess Assist is installed for the current Windows account at:

`%LOCALAPPDATA%\Programs\ChessAssist`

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
