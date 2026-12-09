"""checks.py - the rules a script can prove. Same code in the QA gate and at runtime in the Poster Studio.
A poster that fails any check is never shown or posted; the caller tries the next kit."""
from __future__ import annotations

import re

import numpy as np

from . import fonts
from .bg import hexrgb
from .breaker import clean

W, H = 1080, 1350


def _lum_arr(a):
    a = a / 255.0
    a = np.where(a <= 0.03928, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def lum(hex_or_rgb):
    rgb = hexrgb(hex_or_rgb) if isinstance(hex_or_rgb, str) else hex_or_rgb
    return float(_lum_arr(np.array(rgb, np.float64)))


def ratio(l1, l2):
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def norm_words(text):
    t = text.replace("’", "'").replace("‘", "'").replace("—", " ")
    return [w for w in (clean(x) for x in re.split(r"\s+", t)) if w]


def run_all(kit, copy, plan, items, behind, platform="instagram"):
    """behind = the graded background with decor but without text. Returns (errors, warnings, metrics)."""
    errors, warnings = [], []
    arr = np.asarray(behind, np.float64)
    min_ratio = 99.0
    texts = [it for it in items if it["runs"]]
    # 1 safe zone and canvas
    for it in texts:
        x0, y0, x1, y1 = it["bbox"]
        if x0 < 0.05 * W or x1 > 0.95 * W or y0 < 0.04 * H or y1 > 0.985 * H:
            errors.append(f"{it['role']} outside the safe zone {it['bbox']}")
        if platform == "instagram" and it["role"] not in ("handle",) and y1 > 0.90 * H:
            errors.append(f"{it['role']} inside the handle zone (bottom 10%)")
    # 2 overlap between separate text items
    boxes = [(it["role"], it["bbox"], it.get("size", 0)) for it in texts]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i][1], boxes[j][1]
            if a[0] < b[2] - 2 and b[0] < a[2] - 2 and a[1] < b[3] - 2 and b[1] < a[3] - 2:
                overlap_y = min(a[3], b[3]) - max(a[1], b[1])
                # consecutive lines of one text block may share descender/ascender space; real collisions are deeper
                same_block = boxes[i][0] == boxes[j][0] and boxes[i][0] in ("hero", "support") and j == i + 1
                if same_block and overlap_y <= 0.16 * min(boxes[i][2], boxes[j][2]):
                    continue
                errors.append(f"{boxes[i][0]} overlaps {boxes[j][0]} by {overlap_y}px")
    # 3 contrast of every run against what is really behind it
    for it in texts:
        for r in it["runs"]:
            tl = lum(r["colour"])
            if r["bar"]:
                bl = lum(r["bar"])
            else:
                x0, y0, x1, y1 = [int(v) for v in r["bbox"]]
                x0, y0 = max(0, x0), max(0, y0)
                x1, y1 = min(W, max(x0 + 1, x1)), min(H, max(y0 + 1, y1))
                reg = arr[y0:y1, x0:x1].reshape(-1, 3)
                if len(reg) == 0:
                    continue
                ls = _lum_arr(reg[:: max(1, len(reg) // 3000)])
                bl = float(np.quantile(ls, 0.95 if tl > 0.5 else 0.05))
            cr = ratio(tl, bl)
            large = r.get("large") or r["size"] >= 0.05 * W
            need = 3.0 if large else 4.5
            min_ratio = min(min_ratio, cr)
            if cr < need:
                errors.append(f"contrast {cr:.1f} < {need} for '{r['text']}' ({it['role']})")
    # 4 glyph coverage
    for it in texts:
        for r in it["runs"]:
            miss = fonts.missing_glyphs(r["font"], r["text"], r.get("italic", False))
            if miss:
                errors.append(f"font {r['font']} has no glyph for {''.join(miss)}")
    # 5 minimum sizes
    for it in texts:
        s = it.get("size") or max(r["size"] for r in it["runs"])
        if it["role"] in ("label", "author", "support", "handle", "footer") and s < 0.022 * W - 0.5:
            errors.append(f"{it['role']} text too small ({s:.0f}px)")
    # 6 every word kept, in order (case-insensitive)
    if platform == "linkedin":
        source = " ".join([copy.get("hook", ""), copy.get("subline", "")])
    else:
        source = " ".join([copy.get("hero", ""), copy.get("support", "") or ""])
    if norm_words(" ".join(plan["pieces"])) != norm_words(source):
        errors.append("rendered words differ from the copy (a word was dropped, added or changed)")
    # 7 hero orphan
    hero_lines = [it for it in texts if it["role"] == "hero"]
    if len(hero_lines) > 1:
        last = " ".join(r["text"] for r in hero_lines[-1]["runs"]).split()
        if len(last) == 1 and len(clean(last[0])) <= 3:
            errors.append("one short word alone on the last line")
    # 8 handle present on Instagram
    if platform == "instagram" and not any(it["role"] == "handle" for it in texts):
        errors.append("signature handle missing")
    return errors, warnings, {"min_contrast": round(min_ratio, 2), "text_items": len(texts),
                              "min_size_px": round(plan["min_size"], 1)}
