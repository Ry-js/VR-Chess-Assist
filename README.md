# Chess Assist 1.1.3

Chess Assist reads a new SteamVR screenshot of the VRChat 2D chess board, converts it to FEN, and shows Stockfish's two best moves.

This installer bundles Stockfish 19. Python is not required.

When Chess Assist starts, and when you choose **Check for updates**, it checks GitHub for a newer stable release. If a newer version is available, it asks before downloading. The downloaded installer is checked against the GitHub SHA256 before Setup starts. After a verified download, Chess Assist closes and Setup replaces the program folder. Settings are kept. A separate uninstall is not required.

The latest release is [v1.1.3](https://github.com/Ry-js/VR-Chess-Assist/releases/tag/v1.1.3). Download `ChessAssist-Setup.exe` from that release. [v1.1.2](https://github.com/Ry-js/VR-Chess-Assist/releases/tag/v1.1.2) remains available as a fallback.

Install notes are in [INSTALL.txt](INSTALL.txt). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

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

## During play

- Paste or type a FEN, then load it to set the board, side to move, and Stockfish analysis.
- Copy the current FEN to the clipboard.
- Flip the board view.
- Use **Check for updates** to look for a newer stable release.

## Test

1. Start Chess Assist.
2. Confirm the board, the evaluation bar, and the **Analyze again** button.
3. Confirm the green and blue move arrows.
4. Confirm the window title shows version 1.1.3.
5. Take a new screenshot after the app is running.

## Uninstall

1. Close Chess Assist.
2. Open Windows Settings, then Apps.
3. Select Chess Assist and choose Uninstall.
