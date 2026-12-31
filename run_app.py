"""Start Chess Assist. First run downloads Stockfish and any missing packages."""

from __future__ import annotations

import os
import sys
import traceback
import tkinter as tk
from tkinter import ttk

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _progress_window():
    root = tk.Tk()
    root.title("Chess Assist setup 1.1.1")
    root.configure(bg="#241e19")
    root.geometry("460x150")
    root.resizable(False, False)
    label = tk.Label(
        root,
        text="Preparing Chess Assist...",
        bg="#241e19",
        fg="#f3eadf",
        font=("Segoe UI", 11),
        wraplength=420,
        justify="left",
    )
    label.pack(anchor="w", padx=16, pady=(18, 8))
    bar = ttk.Progressbar(root, length=420, mode="determinate", maximum=100)
    bar.pack(padx=16, pady=8)
    root.update_idletasks()
    return root, label, bar


def main():
    root, label, bar = _progress_window()

    def progress(message, fraction):
        label.configure(text=message)
        bar["value"] = max(0, min(100, int(float(fraction) * 100)))
        root.update_idletasks()
        root.update()

    try:
        from chess_assist.bootstrap import SetupError, ensure_runtime

        engine_file = ensure_runtime(progress)
    except Exception as exc:
        root.destroy()
        fail = tk.Tk()
        fail.withdraw()
        from tkinter import messagebox

        messagebox.showerror("Chess Assist setup failed", str(exc))
        fail.destroy()
        return 1

    root.destroy()
    from chess_assist.gui import run_app

    run_app(engine_file)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
