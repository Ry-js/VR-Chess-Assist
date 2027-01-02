# Changelog

## v1.1.3

- Chess Assist checks GitHub for a newer stable release when it starts, and from Check for updates.
- If a newer version is available, it asks before downloading.
- The downloaded installer is checked against the GitHub SHA256 before Setup starts.
- After a verified download, Chess Assist closes and Setup replaces the program folder. Settings are kept. A separate uninstall is not required.
- The window title shows version 1.1.3.
- This installer bundles Stockfish 19. Python is not required.
- Version 1.1.2 remains available as a fallback.

## v1.1.2

- Paste or type a FEN, then load it to set the board, side to move, and Stockfish analysis.
- Copy the current FEN to the clipboard.
- Flip the board view.
- Failed screenshot scans now say that the scan failed.
- The window title shows version 1.1.2.
- This installer bundles Stockfish 19. Python is not required.
- v1.1.1 remains available.

## v1.1.1

- This installer bundles Stockfish 19. Python is not required.
- Screenshot reading uses OpenCV board detection and warping, then local piece template matching.
- Queen color uses a square-center brightness cutoff of 75.
- After a screenshot, Stockfish analyzes the FEN produced from that screenshot.
- If Start Chess Assist when setup finishes is checked, Setup launches the app and closes. If it is unchecked, the finish message stays on top of other windows.

## v1.1.0

- This installer bundles Stockfish 19. Python is not required.
- Screenshot reading uses OpenCV board detection and warping, then local piece template matching.
- Queen color uses a square-center brightness cutoff of 75.
- After a screenshot, Stockfish analyzes the FEN produced from that screenshot.

## alpha-1.0.3

Prerelease. This was not the latest stable release at the time. v1.0.3 remained the latest stable release.

- Close-up 2D boards are found from the green and cream square colors, then read by matching each occupied square against `piece_templates_2d.npz`.
- If that 2D read does not contain both kings, the reader falls back to the older gold-border board finder.
- Hole-filling, sprite bounding-box checks, a luminance color split, and a full starting-position template bank were explored and are not integrated.

## v1.0.3

- With no piece selected on the Place bar, click a piece already on the board to select it, then click another square to move it. Click the selected square again to clear the selection. Placing a new piece and deleting still work.
- The window was shortened so the full status log stays visible.
- The chess king icon is on the app, the installer, and both shortcuts.

## v1.0.2

- The bottom of the window now shows a live status log, including waiting for a screenshot, finding the file, converting it, reading the board, the FEN, and analyzing.

## v1.0.1

- Screenshot folder watching now treats a newly added image as new even if its modified time is older.
- The app, installer, and shortcuts use a chess king icon.

## v1.0.0

First release.
