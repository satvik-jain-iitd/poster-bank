"""bg.py - backgrounds. Same recipe + same seed = the same picture, always.
Recipes live in bank/atoms/backgrounds.json. Most kinds are drawn by code. The kind "image" (15 Dec 2026) loads a
stored picture from bank/images. Nothing is generated at run time: no AI call, no network, no cost."""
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


# ------------------------------------------------------------------ added in engine 1.2.0 (11 Dec 2026)
# Three more kinds, still drawn by code: a colour gradient, painted brush strokes, and geometric shapes.
# Shapes or strokes that sit behind the words are kept close to the base colour (tonal); strong colour stays at the
# edges, so every word still meets the contrast check against the worst pixels behind it.

def bg_gradient(w, h, b, rng):
    """smooth colour field. mode linear (angle in degrees: 0 = top to bottom, 90 = left to right) or radial (from
    x, y). Optional blobs: soft colour clouds on top (a mesh gradient). Low-frequency noise ("wobble") stops banding."""
    stops = b.get("stops", [[0.0, "#1B2540"], [1.0, "#3A1F3D"]])
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    if b.get("mode", "linear") == "radial":
        cx, cy, r = b.get("x", 0.5) * w, b.get("y", 0.0) * h, b.get("r", 1.2) * max(w, h)
        t = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
    else:
        a = math.radians(b.get("angle", 0))
        dx, dy = math.sin(a), math.cos(a)
        span = abs(w * dx) / 2 + abs(h * dy) / 2
        t = ((xx - w / 2) * dx + (yy - h / 2) * dy + span) / (2 * span)
    t = np.clip(t + (fbm(w, h, [520, 220], rng) - 0.5) * b.get("wobble", 0.06), 0, 1)
    pos = np.array([s[0] for s in stops], np.float32)
    cols = np.array([hexrgb(s[1]) for s in stops], np.float32)
    arr = np.stack([np.interp(t, pos, cols[:, i]) for i in range(3)], -1)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    if b.get("blobs"):
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for o in b["blobs"]:
            r = o["r"] * w
            d.ellipse([o["x"] * w - r, o["y"] * h - r, o["x"] * w + r, o["y"] * h + r], fill=hexrgb(o["colour"], o.get("alpha", 120)))
        layer = layer.filter(ImageFilter.GaussianBlur(b.get("blur", 170)))
        img.paste(layer, (0, 0), layer)
    return img


def shade(rgb, amount):
    """amount > 0 lightens toward white, < 0 darkens toward black."""
    c = np.array(rgb, np.float32)
    c = c + (255 - c) * amount if amount > 0 else c * (1 + amount)
    return tuple(int(round(v)) for v in np.clip(c, 0, 255))


def brush(d, pts, width, colour, alpha, rng, bristles=40):
    """one brush stroke along a path: thin bristle lines side by side, each with its own pressure and its own start
    and end (a dry brush), so the edges are ragged and the inside shows streaks."""
    n = len(pts)
    normals = []
    for i in range(n):
        (x0, y0), (x1, y1) = pts[max(0, i - 1)], pts[min(n - 1, i + 1)]
        L = math.hypot(x1 - x0, y1 - y0) or 1.0
        normals.append((-(y1 - y0) / L, (x1 - x0) / L))
    lw = max(1, int(round(width / bristles * 2.6)))
    for j in range(bristles):
        off = (j / max(1, bristles - 1) - 0.5) * width
        a = int(alpha * rng.uniform(0.35, 1.0))
        s, e = int(rng.uniform(0, 0.14) * n), n - int(rng.uniform(0, 0.18) * n)
        line = [(pts[i][0] + normals[i][0] * (off + rng.normal(0, 1.0)), pts[i][1] + normals[i][1] * (off + rng.normal(0, 1.0)))
                for i in range(s, e)]
        if len(line) > 1:
            d.line(line, fill=(*colour, a), width=lw)


def stroke_path(x0, y0, x1, y1, bend, n=70):
    """a gently curved path from (x0, y0) to (x1, y1); bend moves the middle sideways (share of the length)."""
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    L = math.hypot(x1 - x0, y1 - y0) or 1.0
    cx, cy = mx - (y1 - y0) / L * bend * L, my + (x1 - x0) / L * bend * L
    return [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1)
            for t in (i / (n - 1) for i in range(n))]


def bg_paint(w, h, b, rng):
    """a painted surface: paper, then wide tonal brush strokes in nearly the same colour (texture behind the words),
    then optional accent strokes placed by the recipe away from the text zone."""
    base = hexrgb(b.get("colour", "#EFE7DA"))
    img = bg_paper(w, h, {"colour": b.get("colour", "#EFE7DA")}, rng)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    tn = b.get("tonal", {})
    for _ in range(int(tn.get("count", 9))):
        y0 = rng.uniform(-0.05, 1.05) * h
        x0, x1 = rng.uniform(-0.25, 0.1) * w, rng.uniform(0.9, 1.25) * w
        y1 = y0 + rng.uniform(-0.18, 0.18) * h
        width = rng.uniform(*tn.get("width", [0.10, 0.22])) * w
        amt = rng.uniform(-1, 1) * tn.get("shift", 0.06)
        brush(d, stroke_path(x0, y0, x1, y1, rng.uniform(-0.08, 0.08)), width, shade(base, amt), int(tn.get("alpha", 90)), rng)
    for s in b.get("strokes", []):
        brush(d, stroke_path(s["from"][0] * w, s["from"][1] * h, s["to"][0] * w, s["to"][1] * h, s.get("bend", 0.05)),
              s.get("width", 0.12) * w, hexrgb(s["colour"]), int(s.get("alpha", 230)), rng, int(s.get("bristles", 48)))
    layer = layer.filter(ImageFilter.GaussianBlur(b.get("soft", 0.8)))
    img.paste(layer, (0, 0), layer)
    return img


def bg_geo(w, h, b, rng):
    """flat-print geometry on paper: circles, rings, arcs, stripes, dots, bands. Drawn at twice the size and scaled
    down, so edges are smooth. Positions and sizes are shares of the width (x, r) and height (y)."""
    img = bg_paper(w, h, {"colour": b.get("colour", "#F1E9DC")}, rng)
    S = 2
    layer = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    W, H = w * S, h * S
    for s in b.get("shapes", []):
        t, col = s["type"], hexrgb(s.get("colour", "#000000"), int(s.get("alpha", 40)))
        if t in ("circle", "ring", "arc"):
            for i in range(int(s.get("count", 1))):
                r = (s["r"] + i * s.get("step", 0.05)) * W
                box = [s["x"] * W - r, s["y"] * H - r, s["x"] * W + r, s["y"] * H + r]
                lw = max(1, int(s.get("width", 0.006) * W))
                if t == "circle":
                    d.ellipse(box, fill=col)
                elif t == "ring":
                    d.ellipse(box, outline=col, width=lw)
                else:
                    d.arc(box, s.get("start", 180), s.get("end", 360), fill=col, width=lw)
        elif t == "band":
            d.rectangle([s.get("x0", 0) * W, s["y0"] * H, s.get("x1", 1) * W, s["y1"] * H], fill=col)
        elif t == "dots":
            x0, y0, x1, y1 = s.get("region", [0, 0, 1, 1])
            gap, r = s.get("gap", 0.04) * W, s.get("r", 0.004) * W
            y = y0 * H + gap / 2
            while y < y1 * H:
                x = x0 * W + gap / 2
                while x < x1 * W:
                    d.ellipse([x - r, y - r, x + r, y + r], fill=col)
                    x += gap
                y += gap
        elif t == "stripes":
            big = int(max(W, H) * 1.6)
            st = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            sd = ImageDraw.Draw(st)
            gap, lw = s.get("gap", 0.05) * W, max(1, s.get("width", 0.012) * W)
            x = 0.0
            while x < big:
                sd.rectangle([x, 0, x + lw, big], fill=col)
                x += gap
            st = st.rotate(s.get("angle", 30), resample=Image.BICUBIC)
            st = st.crop(((big - W) // 2, (big - H) // 2, (big - W) // 2 + W, (big - H) // 2 + H))
            x0, y0, x1, y1 = s.get("region", [0, 0, 1, 1])
            mask = Image.new("L", (W, H), 0)
            ImageDraw.Draw(mask).rectangle([x0 * W, y0 * H, x1 * W, y1 * H], fill=255)
            st.putalpha(Image.fromarray(np.minimum(np.asarray(st.split()[3]), np.asarray(mask))))
            layer.alpha_composite(st)
    layer = layer.resize((w, h), Image.LANCZOS)
    if b.get("blur"):
        layer = layer.filter(ImageFilter.GaussianBlur(b["blur"]))
    img.paste(layer, (0, 0), layer)
    return img


def bg_image(w, h, b, rng):
    """A stored picture from bank/images (made once, approved by the owner, checked for contrast before it came in).
    It is the same picture for every seed. Scaled to cover the canvas, cut from the centre."""
    import os
    from PIL import ImageOps
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    name = os.path.basename(str(b["file"]))            # a file name only, never a path
    with Image.open(os.path.join(root, "bank", "images", name)) as im:
        return ImageOps.fit(im.convert("RGB"), (w, h), Image.LANCZOS, centering=(0.5, 0.5))


BACKGROUNDS = {"grunge": bg_grunge, "paper": bg_paper, "light_wall": bg_light_wall, "orb": bg_orb,
               "gradient": bg_gradient, "paint": bg_paint, "geo": bg_geo, "image": bg_image}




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
