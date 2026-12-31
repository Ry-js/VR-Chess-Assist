"""Print the FEN read from one 2D chessboard screenshot."""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from chess_assist.recognizer import recognize_path


def main(argv):
    if len(argv) != 2:
        print("usage: screenshot_fen.py <screenshot>", file=sys.stderr)
        return 2
    result = recognize_path(argv[1])
    if result.ok and result.fen:
        print(result.fen)
        return 0
    print(result.message or "miss")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
