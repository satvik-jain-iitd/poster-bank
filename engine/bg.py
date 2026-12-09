"""bg.py - procedural backgrounds. Same recipe + same seed = the same picture, always.
Recipes live in bank/atoms/backgrounds.json. No AI image, no network, no cost."""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# ------------------------------------------------------------------ helpers
def hexrgb(h, a=None):
    h = h.lstrip("#")
    rgb = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return rgb if a is None else (*rgb, a)


def value_noise(w, h, scale, rng):
    gw, gh = max(2, int(w / scale) + 2), max(2, int(h / scale) + 2)
    small = (rng.random((gh, gw)) * 255).astype(np.uint8)
    return np.asarray(Image.fromarray(small).resize((w, h), Image.BICUBIC), np.float32) / 255.0


def fbm(w, h, scales, rng, weights=None):
    weights = weights or [1.0 / (i + 1) for i in range(len(scales))]
    acc = sum(value_noise(w, h, s, rng) * wt for s, wt in zip(scales, weights))
    acc = (acc - acc.min()) / max(1e-6, acc.max() - acc.min())
    return acc


def add_grain(img, amount, rng):
    if amount <= 0:
        return img
    arr = np.asarray(img, np.float32)
    n = rng.normal(0, 255 * amount, arr.shape[:2])[..., None]
    return Image.fromarray(np.clip(arr + n, 0, 255).astype(np.uint8), "RGB")


def vignette(img, amount):
    if amount <= 0:
        return img
    w, h = img.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / math.sqrt(2)
    m = 1 - amount * np.clip(d, 0, 1) ** 1.8
    arr = np.asarray(img, np.float32) * m[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def tint(base_rgb, field, dark, light):
    """field 0..1 -> darken or lighten the base colour by up to dark/light."""
    arr = np.ones((*field.shape, 3), np.float32) * np.array(base_rgb, np.float32)
    up = np.clip(field - 0.5, 0, 0.5) * 2
    down = np.clip(0.5 - field, 0, 0.5) * 2
    arr = arr + (255 - arr) * up[..., None] * light - arr * down[..., None] * dark
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


# ------------------------------------------------------------------ backgrounds
def bg_grunge(w, h, b, rng):
    img = tint(hexrgb(b.get("colour", "#111111")), fbm(w, h, [420, 160, 60, 18], rng), b.get("dark", 0.55), b.get("lift", 0.10))
    d = ImageDraw.Draw(img, "RGBA")
    light = hexrgb(b.get("scratch_colour", "#F5F1E8"))
    for _ in range(int(b.get("scratches", 140))):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        L, a = rng.uniform(20, 220), rng.uniform(-0.6, 0.6) + (math.pi / 2 if rng.random() < 0.3 else 0)
        d.line([(x, y), (x + L * math.cos(a), y + L * math.sin(a))], fill=(*light, int(rng.uniform(6, 26))), width=1)
    for _ in range(int(b.get("dust", 900))):
        x, y, r = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(0.4, 2.2)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(*light, int(rng.uniform(10, 50))))
    if b.get("tally"):
        tally(img, b["tally"], rng)
    return img


def tally(img, t, rng):
    """hand-scratched tally marks: the picture of repetition. Groups vary in size, tilt and pressure;
    alpha can grow down the wall (the count builds up); the last stroke can be the accent colour (today's mark)."""
    w, h = img.size
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = hexrgb(t.get("colour", "#F5F1E8"))
    a0, a1 = int(t.get("alpha", 30)), int(t.get("alpha_end", t.get("alpha", 30)))
    mark_h = h * t.get("mark_h", 0.05)
    gap_x = mark_h * t.get("group_w", 1.55)
    row_h = mark_h * t.get("row_gap", 1.55)
    width = int(t.get("stroke", 3))
    top, bottom = h * t.get("top", 0.06), h * t.get("bottom", 0.95)
    left, right = w * t.get("left", 0.05), w * t.get("right", 0.95)
    rows = max(1, int((bottom - top) / row_h))
    last = None
    for r in range(rows):
        y = top + r * row_h + rng.uniform(-mark_h * 0.08, mark_h * 0.08)
        alpha = int(a0 + (a1 - a0) * (r / max(1, rows - 1)))
        x = left + rng.uniform(0, gap_x * 0.4)
        while x < right - gap_x * 0.6:
            if rng.random() < t.get("density", 0.85):
                tilt = rng.uniform(-0.10, 0.10)
                n = 4
                for i in range(n):
                    xi = x + i * gap_x * 0.17 + rng.uniform(-mark_h * 0.03, mark_h * 0.03)
                    hh = mark_h * rng.uniform(0.86, 1.05)
                    for _ in range(2):
                        d.line([(xi + rng.uniform(-1.5, 1.5), y + rng.uniform(-3, 3)),
                                (xi + hh * tilt + rng.uniform(-2, 2), y + hh + rng.uniform(-3, 3))],
                               fill=(*col, int(alpha * rng.uniform(0.7, 1.0))), width=width)
                cross = [(x - gap_x * 0.08, y + mark_h * rng.uniform(0.62, 0.8)), (x + gap_x * 0.62, y + mark_h * rng.uniform(0.18, 0.34))]
                for _ in range(2):
                    d.line([(cross[0][0] + rng.uniform(-2, 2), cross[0][1] + rng.uniform(-3, 3)),
                            (cross[1][0] + rng.uniform(-2, 2), cross[1][1] + rng.uniform(-3, 3))], fill=(*col, alpha), width=width)
                last = (x, y)
            x += gap_x
    layer = layer.filter(ImageFilter.GaussianBlur(t.get("blur", 0.6)))
    img.paste(layer, (0, 0), layer)
    acc = t.get("accent")
    if acc and last:
        # one fresh stroke after the last group: today's mark, in the accent colour, full strength
        x, y = last
        x += gap_x * acc.get("dx", 0.95)
        d2 = ImageDraw.Draw(img)
        for _ in range(3):
            d2.line([(x + rng.uniform(-1.5, 1.5), y + rng.uniform(-2, 2)), (x + rng.uniform(-2, 2) + mark_h * 0.04, y + mark_h + rng.uniform(-2, 2))],
                    fill=hexrgb(acc.get("colour", "#E4572E")), width=int(width * acc.get("weight", 1.6)))


def bg_paper(w, h, b, rng):
    base = hexrgb(b.get("colour", "#F5F1E8"))
    img = tint(base, fbm(w, h, [380, 120, 30], rng), 0.07, 0.05)
    fib = (rng.random((h // 3 + 1, w // 40 + 2)) * 255).astype(np.uint8)
    fib = np.asarray(Image.fromarray(fib).resize((w, h), Image.BICUBIC), np.float32) / 255.0
    arr = np.asarray(img, np.float32) * (1 - 0.035 * (fib - 0.5))[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def bg_light_wall(w, h, b, rng):
    """plaster wall with warm window light and blind shadows (repetition, calm)."""
    img = bg_paper(w, h, {"colour": b.get("colour", "#EFE6D8")}, rng)
    W2 = int(w * 1.8)
    light = Image.new("L", (W2, W2), 0)
    d = ImageDraw.Draw(light)
    x0 = W2 * 0.18
    for i in range(int(b.get("slats", 7))):
        y = W2 * 0.18 + i * W2 * b.get("slat_gap", 0.075)
        d.rectangle([x0, y, x0 + W2 * 0.62, y + W2 * b.get("slat_h", 0.045)], fill=255)
    light = light.rotate(b.get("angle", -28), resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(b.get("softness", 16)))
    light = light.crop(((W2 - w) // 2 + int(w * b.get("dx", 0.18)), (W2 - h) // 2 + int(h * b.get("dy", -0.12)),
                        (W2 - w) // 2 + int(w * b.get("dx", 0.18)) + w, (W2 - h) // 2 + int(h * b.get("dy", -0.12)) + h))
    m = np.asarray(light, np.float32)[..., None] / 255.0
    arr = np.asarray(img, np.float32)
    warm = np.array(hexrgb(b.get("light_colour", "#FFE9C6")), np.float32)
    shade = b.get("shade_min", 0.80) + (1 - b.get("shade_min", 0.80)) * m
    arr = arr * shade + (warm - arr) * m * 0.28
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def bg_orb(w, h, b, rng):
    img = bg_paper(w, h, {"colour": b.get("colour", "#F5F1E8")}, rng)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for o in b.get("orbs", [{"x": 0.78, "y": 0.2, "r": 0.34, "colour": "#E4572E", "alpha": 200}]):
        r = o["r"] * w
        d.ellipse([o["x"] * w - r, o["y"] * h - r, o["x"] * w + r, o["y"] * h + r], fill=hexrgb(o["colour"], o.get("alpha", 200)))
    layer = layer.filter(ImageFilter.GaussianBlur(b.get("blur", 120)))
    img.paste(layer, (0, 0), layer)
    return img


BACKGROUNDS = {"grunge": bg_grunge, "paper": bg_paper, "light_wall": bg_light_wall, "orb": bg_orb}




def make_background(recipe: dict, seed: int, w: int = 1080, h: int = 1350) -> Image.Image:
    """recipe = one entry of backgrounds.json. Returns the background before the grade (grade is applied last,
    after the text, so grain and vignette sit over everything like a print)."""
    b = dict(recipe["params"])
    rng = np.random.default_rng(seed)
    kind = recipe["kind"]
    if kind not in BACKGROUNDS:
        raise ValueError(f"unknown background kind {kind}")
    return BACKGROUNDS[kind](w, h, b, rng)


def apply_grade(img: Image.Image, grade: dict, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed + 991)
    img = vignette(img, float(grade.get("vignette", 0)))
    return add_grain(img, float(grade.get("grain", 0)), rng)
