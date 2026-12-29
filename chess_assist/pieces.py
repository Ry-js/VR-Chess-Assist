"""Piece art cut from the chess.com reference screenshot."""

from __future__ import annotations

import os

import numpy as np
from PIL import Image

_SHAPE_PATH = os.path.join(os.path.dirname(__file__), "piece_shapes.npz")
_SHAPES = None
_CACHE = {}


def _load_shapes():
    global _SHAPES
    if _SHAPES is None:
        if not os.path.isfile(_SHAPE_PATH):
            raise RuntimeError("Piece shapes are missing: " + _SHAPE_PATH)
        data = np.load(_SHAPE_PATH, allow_pickle=False)
        shapes = {}
        for i, name in enumerate(data["names"]):
            shapes[str(name)] = data["sprites"][i]
        _SHAPES = shapes
    return _SHAPES


def render_piece(symbol, size):
    """Return an RGBA image of one piece, sized to the square."""
    key = (symbol, int(size))
    cached = _CACHE.get(key)
    if cached is None:
        sprite = _load_shapes()[symbol]
        image = Image.fromarray(sprite, "RGBA")
        if image.size != (int(size), int(size)):
            image = image.resize((int(size), int(size)), Image.Resampling.LANCZOS)
        cached = image
        _CACHE[key] = cached
    return cached.copy()
