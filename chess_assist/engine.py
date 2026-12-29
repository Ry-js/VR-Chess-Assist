"""Stockfish analysis for the two best moves."""

from __future__ import annotations

import os
import subprocess
import threading
import time

import chess

from chess_assist.paths import engine_path


class EngineError(Exception):
    pass


class StockfishEngine:
    def __init__(self, path=None):
        self.path = path or engine_path()
        self._proc = None
        self._lock = threading.Lock()
        self._io = threading.Lock()

    def start(self):
        with self._lock:
            self._ensure_started()

    def _ensure_started(self):
        if self._proc and self._proc.poll() is None:
            return
        if not os.path.isfile(self.path):
            raise EngineError("Stockfish was not found at %s" % self.path)
        flags = 0
        if os.name == "nt":
            flags = subprocess.CREATE_NO_WINDOW
        try:
            self._proc = subprocess.Popen(
                [self.path],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
                creationflags=flags,
            )
        except OSError as exc:
            raise EngineError("Could not start Stockfish: %s" % exc) from exc
        threads = max(1, min(3, (os.cpu_count() or 2) - 1))
        self._send("uci")
        self._wait_for("uciok", 8)
        self._send("setoption name Threads value %d" % threads)
        self._send("setoption name Hash value 32")
        self._send("isready")
        self._wait_for("readyok", 8)

    def request_stop(self):
        """Ask a search in progress to finish so the next position can start."""
        proc = self._proc
        if not proc or not proc.stdin or proc.poll() is not None:
            return
        try:
            with self._io:
                proc.stdin.write("stop\n")
                proc.stdin.flush()
        except Exception:
            pass

    def close(self):
        proc = self._proc
        if not proc:
            return
        try:
            if proc.stdin:
                proc.stdin.write("quit\n")
                proc.stdin.flush()
        except Exception:
            pass
        try:
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        for stream in (proc.stdin, proc.stdout):
            try:
                if stream:
                    stream.close()
            except Exception:
                pass
        self._proc = None

    def _send(self, line):
        if not self._proc or not self._proc.stdin:
            raise EngineError("Stockfish is not running.")
        with self._io:
            self._proc.stdin.write(line + "\n")
            self._proc.stdin.flush()

    def _readline(self):
        if not self._proc or not self._proc.stdout:
            raise EngineError("Stockfish is not running.")
        line = self._proc.stdout.readline()
        if line == "":
            raise EngineError("Stockfish stopped unexpectedly.")
        return line.strip()

    def _wait_for(self, token, timeout_s):
        import time

        deadline = time.time() + timeout_s
        while time.time() < deadline:
            line = self._readline()
            if line == token or line.startswith(token):
                return
        raise EngineError("Stockfish did not answer %s." % token)

    def analyse(self, fen, think_seconds, on_progress=None):
        with self._lock:
            self._ensure_started()
            board = chess.Board(fen)
            if board.is_game_over():
                return []
            think_ms = max(200, int(float(think_seconds) * 1000))
            self._send("setoption name MultiPV value 2")
            self._send("position fen %s" % board.fen())
            self._send("go movetime %d" % think_ms)
            latest = {}
            last_emit = 0.0
            while True:
                line = self._readline()
                if line.startswith("info ") and " multipv " in line and " pv " in line:
                    parsed = _parse_info(line)
                    if parsed:
                        latest[parsed["multipv"]] = parsed
                        if on_progress and 1 in latest:
                            now = time.time()
                            if now - last_emit >= 0.12:
                                last_emit = now
                                on_progress(_results_from(board, latest))
                if line.startswith("bestmove"):
                    break
            return _results_from(board, latest)


def _results_from(board, latest):
    results = []
    for index in (1, 2):
        info = latest.get(index)
        if not info or not info["pv"]:
            continue
        move = chess.Move.from_uci(info["pv"][0])
        if move not in board.legal_moves:
            continue
        san = board.san(move)
        white_cp, white_mate = _white_score(board, info.get("kind"), info.get("value"))
        results.append(
            {
                "san": san,
                "uci": move.uci(),
                "score": info["score"],
                "pv": info["pv"][:6],
                "white_cp": white_cp,
                "white_mate": white_mate,
            }
        )
    return results


def _parse_info(line):
    parts = line.split()
    try:
        multipv = int(parts[parts.index("multipv") + 1])
    except (ValueError, IndexError):
        return None
    score = ""
    kind = None
    value = None
    if "score" in parts:
        kind = parts[parts.index("score") + 1]
        raw = parts[parts.index("score") + 2]
        try:
            value = int(raw)
        except ValueError:
            value = None
        if kind == "cp" and value is not None:
            score = "%+.2f" % (value / 100.0)
        elif kind == "mate":
            score = "mate %s" % raw
    pv = parts[parts.index("pv") + 1 :]
    return {"multipv": multipv, "score": score, "pv": pv, "kind": kind, "value": value}


def _white_score(board, kind, value):
    """Convert a side-to-move score into White's point of view."""
    if value is None or kind not in ("cp", "mate"):
        return None, None
    signed = value if board.turn == chess.WHITE else -value
    if kind == "cp":
        return signed, None
    return None, signed


def white_eval_text(white_cp, white_mate):
    if white_mate is not None:
        if white_mate > 0:
            return "M%d" % white_mate
        if white_mate < 0:
            return "-M%d" % abs(white_mate)
        return "M0"
    if white_cp is None:
        return "0.0"
    return "%+.1f" % (white_cp / 100.0)


def eval_fraction(white_cp, white_mate):
    """Share of the bar that belongs to White, from 0 to 1."""
    if white_mate is not None:
        if white_mate > 0:
            return 1.0
        if white_mate < 0:
            return 0.0
        return 0.5
    if white_cp is None:
        return 0.5
    # A pawn is a clear lean; a queen is nearly the whole bar.
    clamped = max(-1200, min(1200, int(white_cp)))
    return 1.0 / (1.0 + 10 ** (-clamped / 400.0))


def terminal_eval(fen):
    """Eval for a finished game, or None while moves remain."""
    board = chess.Board(fen)
    if not board.is_game_over():
        return None
    if board.is_checkmate():
        # Side to move is checkmated.
        if board.turn == chess.WHITE:
            return {"white_cp": None, "white_mate": -1, "text": "-M0", "fraction": 0.0}
        return {"white_cp": None, "white_mate": 1, "text": "M0", "fraction": 1.0}
    return {"white_cp": 0, "white_mate": None, "text": "0.0", "fraction": 0.5}


def format_moves(board_fen, results):
    if not results:
        return "No legal move to show."
    lines = []
    board = chess.Board(board_fen)
    for index, item in enumerate(results, start=1):
        move = chess.Move.from_uci(item["uci"])
        piece = board.piece_at(move.from_square)
        piece_name = chess.piece_name(piece.piece_type) if piece else "piece"
        lines.append(
            "%d. %s    %s from %s to %s    %s"
            % (
                index,
                item["san"],
                piece_name,
                chess.square_name(move.from_square),
                chess.square_name(move.to_square),
                item["score"],
            )
        )
    return "\n".join(lines)
