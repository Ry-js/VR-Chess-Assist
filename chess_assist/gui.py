"""Windows desktop window for the chess screenshot assistant."""

from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import math

import chess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageTk

from chess_assist import VERSION
from chess_assist.pieces import render_piece

from chess_assist.config import load_settings, save_settings
from chess_assist.engine import (
    EngineError,
    StockfishEngine,
    eval_fraction,
    format_moves,
    terminal_eval,
    white_eval_text,
)
from chess_assist.position import Position
from chess_assist.recognizer import recognize_bgr
from chess_assist.updates import (
    UpdateError,
    download_setup,
    fetch_latest_release,
)
from chess_assist.watcher import ScreenshotWatcher

BG = "#241e19"
PANEL = "#2e2721"
INK = "#f3eadf"
MUTED = "#cbbba8"
LINE = "#4a3d32"
WOOD_LIGHT = "#c6a36a"
WOOD_DARK = "#7a5334"
WOOD_EDGE = "#3a2a1e"
SELECT = "#d8c39a"
ACCENT = "#b08958"
BUTTON = "#3c322a"
BUTTON_ON = "#6a4e34"
BEST_ARROW = (46, 168, 74, 168)
SECOND_ARROW = (52, 122, 214, 150)

PALETTE = ["K", "Q", "R", "B", "N", "P", "k", "q", "r", "b", "n", "p", ""]


def _icon_path():
    folders = [os.path.dirname(__file__)]
    meipass = getattr(__import__("sys"), "_MEIPASS", "")
    if meipass:
        folders.append(os.path.join(meipass, "chess_assist"))
    for folder in folders:
        path = os.path.join(folder, "chess_king.ico")
        if os.path.isfile(path):
            return path
    return ""


class ChessApp:
    def __init__(self, root, engine_file):
        self.root = root
        self.engine = StockfishEngine(engine_file)
        self.settings = load_settings()
        self.position = Position(side=self.settings.get("side_to_move", "w"))
        self.square_px = 58
        self.margin = 18
        self._analysis_id = 0
        self._palette_images = {}
        self._eval = {"white_cp": 0, "white_mate": None, "text": "0.0", "fraction": 0.5}
        self._arrows = []
        self._board_photo = None
        self.flipped = False

        root.title("Chess Assist %s" % VERSION)
        root.configure(bg=BG)
        icon = _icon_path()
        if icon:
            try:
                root.iconbitmap(icon)
            except tk.TclError:
                pass
        root.minsize(980, 680)
        root.geometry("1020x720")
        self._build()
        self._draw_board()
        self._refresh_side()
        self.watcher = ScreenshotWatcher(
            self.settings["screenshot_dir"],
            self._on_screenshot,
            on_status=self._note_from_thread,
        )
        self.watcher.start()
        self._note("Waiting for a screenshot in %s." % self.settings["screenshot_dir"])
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        threading.Thread(target=self._warm_engine, name="engine-warm", daemon=True).start()
        self._analyse()
        self.root.after(600, lambda: self._check_updates(manual=False))

    def _build(self):
        status_bar = tk.Frame(self.root, bg=PANEL)
        status_bar.pack(side="bottom", fill="x")
        tk.Label(
            status_bar,
            text="Status",
            bg=PANEL,
            fg=MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=12, pady=(6, 0))
        self.activity = tk.Text(
            status_bar,
            height=3,
            bg=PANEL,
            fg=INK,
            relief="flat",
            font=("Segoe UI", 9),
            wrap="word",
            padx=12,
            pady=4,
        )
        self.activity.pack(fill="x", padx=0, pady=(0, 6))
        self.activity.configure(state="disabled")

        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True, padx=16, pady=(10, 8))

        left = tk.Frame(outer, bg=BG)
        left.pack(side="left", fill="y")
        board_size = self.square_px * 8
        board_row = tk.Frame(left, bg=BG)
        board_row.pack()
        self.canvas = tk.Canvas(
            board_row,
            width=board_size + self.margin,
            height=board_size + self.margin,
            bg=BG,
            highlightthickness=0,
        )
        self.canvas.pack(side="left")
        self.canvas.bind("<Button-1>", self._on_board_click)

        eval_col = tk.Frame(board_row, bg=BG)
        eval_col.pack(side="left", padx=(12, 0), anchor="n")
        self.eval_bar = tk.Canvas(
            eval_col,
            width=24,
            height=board_size,
            bg=BG,
            highlightthickness=0,
        )
        self.eval_bar.pack()
        self.eval_text = tk.StringVar(value="0.0")
        tk.Label(
            eval_col,
            textvariable=self.eval_text,
            bg=BG,
            fg=INK,
            font=("Segoe UI", 10, "bold"),
        ).pack(pady=(6, 0))
        self._draw_eval_bar()

        palette = tk.Frame(left, bg=BG)
        palette.pack(fill="x", pady=(10, 0))
        tk.Label(palette, text="Place", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
        self.palette_buttons = {}
        for symbol in PALETTE:
            if symbol:
                image = ImageTk.PhotoImage(render_piece(symbol, 28))
                self._palette_images[symbol] = image
                btn = tk.Button(
                    palette,
                    image=image,
                    command=lambda s=symbol: self._choose_brush(s),
                    bg=BUTTON,
                    activebackground=BUTTON_ON,
                    relief="flat",
                    bd=0,
                    padx=1,
                    pady=1,
                )
            else:
                btn = tk.Button(
                    palette,
                    text="·",
                    width=2,
                    command=lambda s=symbol: self._choose_brush(s),
                    bg=BUTTON,
                    fg=INK,
                    activebackground=BUTTON_ON,
                    activeforeground=INK,
                    relief="flat",
                    font=("Segoe UI", 12),
                )
            btn.pack(side="left", padx=1)
            self.palette_buttons[symbol] = btn
        self._held_square = None
        self.position.brush = None
        self._refresh_palette()

        legend = tk.Frame(left, bg=BG)
        legend.pack(fill="x", pady=(8, 0))
        tk.Label(legend, text="Best move", bg=BG, fg="#6dca84", font=("Segoe UI", 9)).pack(side="left")
        tk.Label(legend, text="Second move", bg=BG, fg="#7eaff0", font=("Segoe UI", 9)).pack(
            side="left", padx=(14, 0)
        )

        right = tk.Frame(outer, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(18, 0))

        tk.Label(
            right,
            text="Chess Assist %s" % VERSION,
            bg=BG,
            fg=INK,
            font=("Segoe UI", 18),
        ).pack(anchor="w", pady=(0, 10))

        side_row = tk.Frame(right, bg=BG)
        side_row.pack(fill="x", pady=4)
        tk.Label(side_row, text="Side to move", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(side="left")
        self.side_btn = tk.Button(
            side_row,
            command=self._toggle_side,
            bg=BUTTON_ON,
            fg=INK,
            activebackground=ACCENT,
            activeforeground=INK,
            relief="flat",
            font=("Segoe UI", 10),
            padx=10,
            pady=3,
        )
        self.side_btn.pack(side="left", padx=10)
        tk.Button(
            side_row,
            text="Flip board",
            command=self._flip_board,
            bg=BUTTON,
            fg=INK,
            activebackground=BUTTON_ON,
            activeforeground=INK,
            relief="flat",
            font=("Segoe UI", 10),
            padx=10,
            pady=3,
        ).pack(side="left")

        think_row = tk.Frame(right, bg=BG)
        think_row.pack(fill="x", pady=4)
        tk.Label(think_row, text="Think time", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(side="left")
        self.think_var = tk.StringVar(value=str(int(self.settings.get("think_seconds", 3))))
        think = tk.Spinbox(
            think_row,
            from_=1,
            to=15,
            width=4,
            textvariable=self.think_var,
            command=self._save_think,
            bg=PANEL,
            fg=INK,
            buttonbackground=BUTTON,
            relief="flat",
            font=("Segoe UI", 10),
        )
        think.pack(side="left", padx=10)
        think.bind("<FocusOut>", lambda _e: self._save_think())
        tk.Label(think_row, text="seconds", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(side="left")

        folder_row = tk.Frame(right, bg=BG)
        folder_row.pack(fill="x", pady=4)
        tk.Label(folder_row, text="Screenshots", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w")
        self.folder_var = tk.StringVar(value=self.settings["screenshot_dir"])
        tk.Label(
            folder_row,
            textvariable=self.folder_var,
            bg=BG,
            fg=INK,
            font=("Segoe UI", 9),
            wraplength=360,
            justify="left",
        ).pack(anchor="w")
        tk.Button(
            folder_row,
            text="Change folder",
            command=self._change_folder,
            bg=BUTTON,
            fg=INK,
            activebackground=BUTTON_ON,
            activeforeground=INK,
            relief="flat",
            font=("Segoe UI", 9),
            padx=8,
            pady=2,
        ).pack(anchor="w", pady=(4, 0))

        tk.Label(right, text="Best moves", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(12, 2))
        self.moves = tk.Text(
            right,
            height=5,
            bg=PANEL,
            fg=INK,
            relief="flat",
            font=("Segoe UI", 12),
            wrap="word",
            padx=8,
            pady=8,
        )
        self.moves.pack(fill="x")
        self.moves.configure(state="disabled")

        tk.Label(right, text="FEN", bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(10, 2))
        self.fen_var = tk.StringVar(value=self.position.fen())
        tk.Label(
            right,
            textvariable=self.fen_var,
            bg=PANEL,
            fg=INK,
            font=("Consolas", 9),
            wraplength=380,
            justify="left",
            padx=8,
            pady=6,
        ).pack(fill="x")
        self.fen_entry = tk.Entry(
            right,
            bg=PANEL,
            fg=INK,
            insertbackground=INK,
            relief="flat",
            font=("Consolas", 9),
        )
        self.fen_entry.pack(fill="x", pady=(6, 0), ipady=4)
        self.fen_entry.insert(0, self.position.fen())
        fen_btns = tk.Frame(right, bg=BG)
        fen_btns.pack(fill="x", pady=(6, 0))
        tk.Button(
            fen_btns,
            text="Load FEN",
            command=self._load_fen,
            bg=BUTTON,
            fg=INK,
            activebackground=BUTTON_ON,
            activeforeground=INK,
            relief="flat",
            font=("Segoe UI", 9),
            padx=8,
            pady=3,
        ).pack(side="left")
        tk.Button(
            fen_btns,
            text="Copy FEN",
            command=self._copy_fen,
            bg=BUTTON,
            fg=INK,
            activebackground=BUTTON_ON,
            activeforeground=INK,
            relief="flat",
            font=("Segoe UI", 9),
            padx=8,
            pady=3,
        ).pack(side="left", padx=(8, 0))
        self.fen_entry.bind("<Return>", lambda _e: self._load_fen())

        self.status = tk.StringVar(value="")
        tk.Label(
            right,
            textvariable=self.status,
            bg=BG,
            fg=MUTED,
            font=("Segoe UI", 9),
            wraplength=380,
            justify="left",
        ).pack(anchor="w", pady=(10, 0))

        tk.Button(
            right,
            text="Analyze again",
            command=self._analyse,
            bg=BUTTON,
            fg=INK,
            activebackground=BUTTON_ON,
            activeforeground=INK,
            relief="flat",
            font=("Segoe UI", 9),
            padx=8,
            pady=3,
        ).pack(anchor="w", pady=(8, 0))
        tk.Button(
            right,
            text="Check for updates",
            command=lambda: self._check_updates(manual=True),
            bg=BUTTON,
            fg=INK,
            activebackground=BUTTON_ON,
            activeforeground=INK,
            relief="flat",
            font=("Segoe UI", 9),
            padx=8,
            pady=3,
        ).pack(anchor="w", pady=(6, 0))

    def _refresh_palette(self):
        for key, btn in self.palette_buttons.items():
            btn.configure(bg=BUTTON_ON if key == self.position.brush else BUTTON)

    def _choose_brush(self, symbol):
        # Clicking the active hotbar piece again clears it, which turns on move mode.
        if self.position.brush == symbol:
            self.position.brush = None
            self._note("No hotbar piece selected. Click a board piece, then click its new square.")
        else:
            self.position.brush = symbol
            self._held_square = None
            if symbol:
                self._note("Placing %s. Click a square to put that piece there." % symbol)
            else:
                self._note("Delete selected. Click a square to clear it.")
        self._refresh_palette()

    def _refresh_side(self):
        label = "White to move" if self.position.side == "w" else "Black to move"
        self.side_btn.configure(text=label)
        self.fen_var.set(self.position.fen())

    def _toggle_side(self):
        self.position.toggle_side()
        self.settings["side_to_move"] = self.position.side
        save_settings(self.settings)
        self._refresh_side()
        self._draw_board()
        self._analyse()

    def _flip_board(self):
        self.flipped = not self.flipped
        self._held_square = None
        self.position.selected = None
        self._draw_board()
        self._note("Board flipped." if self.flipped else "Board restored to White at the bottom.")

    def _copy_fen(self):
        fen = self.position.fen()
        self.root.clipboard_clear()
        self.root.clipboard_append(fen)
        self.root.update_idletasks()
        self._note("Copied the current FEN.")

    def _load_fen(self):
        text = self.fen_entry.get().strip()
        if not text:
            self._note("Paste a FEN to load.")
            return
        try:
            board = chess.Board(text)
        except ValueError as exc:
            self._note("That FEN is not valid: %s" % exc)
            return
        if not board.is_valid():
            self._note("That FEN is not a legal chess position.")
            return
        self.position.set_placement(board.board_fen())
        self.position.set_side("w" if board.turn == chess.WHITE else "b")
        self.settings["side_to_move"] = self.position.side
        save_settings(self.settings)
        self._held_square = None
        self.position.selected = None
        self._refresh_side()
        self._draw_board()
        self.fen_entry.delete(0, "end")
        self.fen_entry.insert(0, self.position.fen())
        self._note("Loaded FEN. Analyzing.")
        self._analyse()

    def _save_think(self):
        try:
            seconds = float(self.think_var.get())
        except ValueError:
            seconds = 3.0
        seconds = min(15.0, max(1.0, seconds))
        self.think_var.set(str(int(seconds)))
        self.settings["think_seconds"] = seconds
        save_settings(self.settings)

    def _change_folder(self):
        chosen = filedialog.askdirectory(
            title="Screenshot folder",
            initialdir=self.settings.get("screenshot_dir") or None,
        )
        if not chosen:
            return
        self.settings["screenshot_dir"] = chosen
        save_settings(self.settings)
        self.folder_var.set(chosen)
        self.watcher.set_folder(chosen)
        self._note("Watching %s. Files already there are ignored." % chosen)

    def _square_from_event(self, event):
        col = (event.x - self.margin) // self.square_px
        row = event.y // self.square_px
        if event.x < self.margin or not (0 <= col < 8 and 0 <= row < 8):
            return None
        if self.flipped:
            file_index = 7 - col
            rank_index = row
        else:
            file_index = col
            rank_index = 7 - row
        return chess.square_name(chess.square(file_index, rank_index))

    def _on_board_click(self, event):
        square = self._square_from_event(event)
        if not square:
            return
        if self.position.brush is None:
            self._move_or_select(square)
            return
        self.position.set_square(square, self.position.brush)
        self.position.selected = square
        self._held_square = None
        self._draw_board()
        self._refresh_side()
        self._note("Board edited. Analyzing the corrected position.")
        self._analyse()

    def _move_or_select(self, square):
        held = self._held_square
        if held is None:
            piece = self.position.piece_at(square)
            if not piece:
                self._note("Click a piece on the board to select it.")
                return
            self._held_square = square
            self.position.selected = square
            self._draw_board()
            self._note("Selected %s on %s. Click the square to move it to." % (piece, square))
            return
        if held == square:
            self._held_square = None
            self.position.selected = None
            self._draw_board()
            self._note("Selection cleared.")
            return
        piece = self.position.piece_at(held)
        self.position.set_square(held, "")
        self.position.set_square(square, piece)
        self._held_square = None
        self.position.selected = square
        self._draw_board()
        self._refresh_side()
        self._note("Moved %s from %s to %s. Analyzing." % (piece, held, square))
        self._analyse()

    def _warm_engine(self):
        try:
            self.engine.start()
        except EngineError:
            pass

    def _draw_eval_bar(self):
        self.eval_bar.delete("all")
        height = self.square_px * 8
        width = 24
        fraction = float(self._eval.get("fraction", 0.5))
        fraction = max(0.0, min(1.0, fraction))
        white_h = int(round(height * fraction))
        # White sits on the same side as White's pieces on the board.
        self.eval_bar.create_rectangle(0, 0, width, height, fill="#1b1b1b", outline="#3a2a1e")
        if white_h > 0:
            if self.flipped:
                self.eval_bar.create_rectangle(
                    1, 1, width - 1, white_h, fill="#f4f1ea", outline=""
                )
            else:
                self.eval_bar.create_rectangle(
                    1, height - white_h, width - 1, height - 1, fill="#f4f1ea", outline=""
                )
        self.eval_text.set(self._eval.get("text") or "0.0")

    def _set_eval(self, white_cp, white_mate):
        self._eval = {
            "white_cp": white_cp,
            "white_mate": white_mate,
            "text": white_eval_text(white_cp, white_mate),
            "fraction": eval_fraction(white_cp, white_mate),
        }
        self._draw_eval_bar()

    def _square_center(self, square):
        size = self.square_px
        col = chess.square_file(square)
        row = 7 - chess.square_rank(square)
        if self.flipped:
            col = 7 - col
            row = 7 - row
        return (
            self.margin + col * size + size / 2,
            row * size + size / 2,
        )

    def _paint_arrow(self, overlay, start, end, color):
        x1, y1 = start
        x2, y2 = end
        dx = x2 - x1
        dy = y2 - y1
        length = math.hypot(dx, dy) or 1.0
        ux, uy = dx / length, dy / length
        inset = self.square_px * 0.28
        x1 += ux * inset
        y1 += uy * inset
        x2 -= ux * inset
        y2 -= uy * inset
        head = self.square_px * 0.28
        wing = self.square_px * 0.16
        shaft_x = x2 - ux * head
        shaft_y = y2 - uy * head
        draw = ImageDraw.Draw(overlay)
        draw.line((x1, y1, shaft_x, shaft_y), fill=color, width=max(6, self.square_px // 7))
        px, py = -uy, ux
        draw.polygon(
            [
                (shaft_x + px * wing, shaft_y + py * wing),
                (shaft_x - px * wing, shaft_y - py * wing),
                (x2, y2),
            ],
            fill=color,
        )

    def _draw_board(self):
        self.canvas.delete("all")
        board = chess.Board(None)
        board.set_board_fen(self.position.placement)
        size = self.square_px
        origin_x = self.margin
        origin_y = 0
        canvas_w = size * 8 + self.margin
        canvas_h = size * 8 + self.margin
        image = Image.new("RGBA", (canvas_w, canvas_h), BG)
        draw = ImageDraw.Draw(image)
        for row in range(8):
            for col in range(8):
                x0 = origin_x + col * size
                y0 = origin_y + row * size
                if self.flipped:
                    file_index = 7 - col
                    rank_index = row
                else:
                    file_index = col
                    rank_index = 7 - row
                dark = (file_index + rank_index) % 2 == 0
                fill = WOOD_DARK if dark else WOOD_LIGHT
                square_name = chess.square_name(chess.square(file_index, rank_index))
                if self.position.selected == square_name:
                    fill = SELECT
                draw.rectangle((x0, y0, x0 + size - 1, y0 + size - 1), fill=fill, outline=WOOD_EDGE)
                square = chess.square(file_index, rank_index)
                piece = board.piece_at(square)
                if piece:
                    sprite = render_piece(piece.symbol(), size)
                    image.paste(sprite, (int(x0), int(y0)), sprite)
        if self._arrows:
            overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
            # Second move first so the best-move arrow stays on top where they cross.
            for uci, color in reversed(self._arrows):
                move = chess.Move.from_uci(uci)
                self._paint_arrow(
                    overlay,
                    self._square_center(move.from_square),
                    self._square_center(move.to_square),
                    color,
                )
            image = Image.alpha_composite(image, overlay)
        label_draw = ImageDraw.Draw(image)
        try:
            from PIL import ImageFont

            label_font = ImageFont.truetype("segoeui.ttf", 14)
        except OSError:
            label_font = ImageFont.load_default()
        files = "hgfedcba" if self.flipped else "abcdefgh"
        for i, file_name in enumerate(files):
            label_draw.text(
                (origin_x + i * size + size / 2, origin_y + 8 * size + self.margin / 2),
                file_name,
                fill=INK,
                font=label_font,
                anchor="mm",
            )
        for row in range(8):
            rank_label = str(row + 1) if self.flipped else str(8 - row)
            label_draw.text(
                (self.margin / 2, origin_y + row * size + size / 2),
                rank_label,
                fill=INK,
                font=label_font,
                anchor="mm",
            )
        # Tk on this Windows build paints some RGBA photos as a blank tile.
        shown = image.convert("RGB")
        self._board_image = shown
        self._board_photo = ImageTk.PhotoImage(shown)
        self.canvas.create_image(0, 0, image=self._board_photo, anchor="nw")

    def _note_from_thread(self, message):
        try:
            self.root.after(0, lambda: self._note(message))
        except tk.TclError:
            pass

    def _note(self, message):
        self.status.set(message)
        if not hasattr(self, "activity"):
            return
        self.activity.configure(state="normal")
        self.activity.insert("end", message + "\n")
        # Keep the log short so the latest step stays visible.
        lines = int(self.activity.index("end-1c").split(".")[0])
        if lines > 40:
            self.activity.delete("1.0", "%d.0" % (lines - 40))
        self.activity.see("end")
        self.activity.configure(state="disabled")

    def _on_screenshot(self, path, data):
        # The watcher deletes the file only after this returns, so finish on the UI thread.
        done = threading.Event()
        failure = []

        def work():
            try:
                name = os.path.basename(path)
                self._note("Converting %s to a board image." % name)
                array = np.frombuffer(data, dtype=np.uint8)
                image = cv2.imdecode(array, cv2.IMREAD_COLOR)
                if image is None:
                    self._note("Scan failed: %s could not be read as an image." % name)
                    return
                self._note("Reading the board.")
                result = recognize_bgr(image, self.position.side)
                if result.ok:
                    self._note("Board read. FEN %s." % result.placement)
                self._apply_recognition(path, result)
            except Exception as exc:
                failure.append(exc)
                self._note("Scan failed: %s" % exc)
            finally:
                done.set()

        try:
            self.root.after(0, work)
        except tk.TclError as exc:
            raise RuntimeError("The window closed before the screenshot was processed.") from exc
        if not done.wait(120):
            raise TimeoutError("Screenshot processing timed out: " + path)
        if failure:
            raise failure[0]

    def _apply_recognition(self, path, result):
        name = os.path.basename(path)
        if not result.ok:
            self._note("Scan failed: %s" % (result.message or name))
            return
        # Side to move stays on the user's switch. Recognition does not flip it.
        self.position.set_placement(result.placement)
        self._draw_board()
        self._refresh_side()
        side = "black" if result.black_side else "white"
        self._note("Read %s from the %s side. Analyzing." % (name, side))
        self._analyse()

    def _set_moves(self, text):
        self.moves.configure(state="normal")
        self.moves.delete("1.0", "end")
        self.moves.insert("1.0", text)
        self.moves.tag_configure("best", foreground="#8ee0a0")
        self.moves.tag_configure("second", foreground="#9cc4f5")
        if text.startswith("1."):
            self.moves.tag_add("best", "1.0", "1.end")
        if "\n2." in text or text.startswith("2."):
            self.moves.tag_add("second", "2.0", "2.end")
        self.moves.configure(state="disabled")

    def _show_results(self, fen, results, finished_status):
        finished = terminal_eval(fen)
        if finished:
            self._set_eval(finished["white_cp"], finished["white_mate"])
        elif results:
            self._set_eval(results[0].get("white_cp"), results[0].get("white_mate"))
        else:
            self._set_eval(0, None)
        arrows = []
        if results:
            arrows.append((results[0]["uci"], BEST_ARROW))
        if len(results) > 1:
            arrows.append((results[1]["uci"], SECOND_ARROW))
        self._arrows = arrows
        self._draw_board()
        self._set_moves(format_moves(fen, results) if results else "Thinking...")
        if finished_status and finished_status != "Analyzing...":
            self._note(finished_status)
        elif finished_status:
            self.status.set(finished_status)

    def _analyse(self):
        self._save_think()
        fen = self.position.fen()
        self.fen_var.set(fen)
        think = float(self.settings.get("think_seconds", 3))
        self._analysis_id += 1
        token = self._analysis_id
        self.engine.request_stop()
        self._arrows = []
        self._draw_board()
        self._set_moves("Thinking...")
        self._note("Analyzing with Stockfish.")
        finished = terminal_eval(fen)
        if finished:
            self._set_eval(finished["white_cp"], finished["white_mate"])
        thread = threading.Thread(
            target=self._analyse_worker,
            args=(token, fen, think),
            daemon=True,
        )
        thread.start()

    def _analyse_worker(self, token, fen, think):
        def progress(results):
            try:
                self.root.after(0, lambda r=results: self._partial_analysis(token, fen, r))
            except tk.TclError:
                pass

        try:
            results = self.engine.analyse(fen, think, on_progress=progress)
            error = ""
        except (EngineError, ValueError) as exc:
            results = []
            error = str(exc)
        try:
            self.root.after(0, lambda: self._finish_analysis(token, error, results, fen))
        except tk.TclError:
            pass

    def _partial_analysis(self, token, fen, results):
        if token != self._analysis_id or not results:
            return
        self._show_results(fen, results, "Analyzing...")

    def _finish_analysis(self, token, error, results, fen):
        if token != self._analysis_id:
            return
        if error:
            self._set_moves("Analysis failed.")
            self._note(error)
            return
        if not results and not terminal_eval(fen):
            self._set_moves("No legal move to show.")
            self._note("Analysis finished.")
            return
        self._show_results(fen, results, "Analysis finished.")
        self._note("Waiting for a screenshot in %s." % self.settings["screenshot_dir"])

    def _check_updates(self, manual=False):
        self._note("Checking for updates." if manual else "Checking for a newer Chess Assist.")
        threading.Thread(
            target=self._check_updates_worker,
            args=(manual,),
            name="update-check",
            daemon=True,
        ).start()

    def _check_updates_worker(self, manual):
        try:
            release = fetch_latest_release()
            error = ""
        except UpdateError as exc:
            release = None
            error = str(exc)
        try:
            self.root.after(0, lambda: self._finish_update_check(manual, release, error))
        except tk.TclError:
            pass

    def _finish_update_check(self, manual, release, error):
        if error or not release:
            if manual:
                messagebox.showinfo("Chess Assist", error or "The update check failed.")
                self._note(error or "The update check failed.")
            return
        if not release.get("newer"):
            if manual:
                messagebox.showinfo("Chess Assist", "Chess Assist is up to date.")
                self._note("Chess Assist is up to date.")
            return
        version = release.get("version") or release.get("tag")
        agreed = messagebox.askyesno(
            "Chess Assist update",
            "Chess Assist %s is available. Download and install it now?" % version,
        )
        if not agreed:
            self._note("Update postponed.")
            return
        self._note("Downloading Chess Assist %s." % version)
        threading.Thread(
            target=self._download_update_worker,
            args=(release,),
            name="update-download",
            daemon=True,
        ).start()

    def _download_update_worker(self, release):
        try:
            setup = download_setup(release["url"], release.get("digest"))
            error = ""
        except UpdateError as exc:
            setup = ""
            error = str(exc)
        try:
            self.root.after(0, lambda: self._finish_update_download(setup, error))
        except tk.TclError:
            pass

    def _finish_update_download(self, setup, error):
        if error or not setup:
            message = error or "The update download failed."
            messagebox.showerror("Chess Assist update", message)
            self._note(message)
            return
        try:
            import subprocess

            subprocess.Popen([setup], cwd=os.path.dirname(setup))
        except OSError as exc:
            messagebox.showerror("Chess Assist update", "Could not start Setup: %s" % exc)
            self._note("Could not start Setup.")
            return
        self._close()

    def _close(self):
        self.watcher.stop()
        self.engine.request_stop()
        self.engine.close()
        self.root.destroy()


def run_app(engine_file):
    root = tk.Tk()
    ChessApp(root, engine_file)
    root.mainloop()
