"""fonts.py - the font library: load by bank id, set weight on variable fonts, check glyph coverage."""
from __future__ import annotations

import functools
import json
import os

from fontTools.ttLib import TTFont
from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FONT_DIR = os.environ.get("BANK_FONT_DIR", os.path.join(ROOT, "fonts"))
ATOMS = json.load(open(os.path.join(ROOT, "bank", "atoms", "fonts.json")))


def path(font_id: str, italic: bool = False) -> str:
    f = ATOMS[font_id]
    name = f.get("italic") if italic and f.get("italic") else f["file"]
    return os.path.join(FONT_DIR, name)


@functools.lru_cache(maxsize=512)
def _load(p: str, size: int, weight: int | None) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(p, size)
    if weight is not None:
        try:
            axes = font.get_variation_axes()
            vals = []
            for ax in axes:
                n = ax["name"].decode() if isinstance(ax["name"], bytes) else ax["name"]
                n = n.lower()
                if n.startswith("weight"):
                    vals.append(max(ax["minimum"], min(ax["maximum"], weight)))
                elif n.startswith("optical"):
                    vals.append(max(ax["minimum"], min(ax["maximum"], size / 4)))
                else:
                    vals.append(ax["default"])
            font.set_variation_by_axes(vals)
        except Exception:
            pass
    return font


def load(font_id: str, size: float, italic: bool = False, weight: int | None = None) -> ImageFont.FreeTypeFont:
    w = weight if weight is not None else ATOMS[font_id].get("weight")
    return _load(path(font_id, italic), max(6, int(round(size))), w)


@functools.lru_cache(maxsize=64)
def _cmap(p: str) -> frozenset:
    return frozenset(TTFont(p, lazy=True).getBestCmap().keys())


def missing_glyphs(font_id: str, text: str, italic: bool = False) -> list[str]:
    cm = _cmap(path(font_id, italic))
    return sorted({c for c in text if not c.isspace() and ord(c) not in cm})


def width(font: ImageFont.FreeTypeFont, text: str, tracking_px: float = 0.0) -> float:
    if not text:
        return 0.0
    if tracking_px == 0:
        return font.getlength(text)
    return sum(font.getlength(c) for c in text) + tracking_px * (len(text) - 1)


def cap_height(font: ImageFont.FreeTypeFont) -> float:
    b = font.getbbox("H")
    return b[3] - b[1]
