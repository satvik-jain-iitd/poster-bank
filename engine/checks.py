"""checks.py - the rules a script can prove. Same code in the QA gate and at runtime in the Poster Studio.
A poster that fails any check is never shown or posted; the caller tries the next kit."""
from __future__ import annotations

import re

import numpy as np

from . import fonts
from .filler import MIN_LETTER_PX
from . import ENGINE_VERSION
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
                # the worst case: the brightest bit behind a word that is lighter than its background, the darkest bit
                # behind a word that is darker (an orange word on a dark wall is the lighter one, though under 0.5)
                bl = float(np.quantile(ls, 0.95 if tl > float(np.median(ls)) else 0.05))
            cr = ratio(tl, bl)
            r["contrast"] = round(cr, 2)
            large = r.get("large") or r["size"] >= 0.05 * W
            # Instagram posts pass INSTA-6's audit, whose rule is 4.5 to 1 for every text (VIS-M4, VIS-C11), large or not.
            need = 4.5 if platform == "instagram" else (3.0 if large else 4.5)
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
    # 9 quote letters big enough on a phone (INSTA-6 VIS-M4 and VIS-C12): the median cap height of the quote lines,
    # hero and support, scaled to a 390 px phone, must be at least 18 px, so at least 49 px on the 1080 px poster.
    letter = quote_letter_px(texts)
    if platform == "instagram" and letter is not None and letter < MIN_LETTER_PX:
        errors.append(f"quote letters {letter}px high (median line) < {MIN_LETTER_PX}px: under 18 px on a phone")
    return errors, warnings, {"min_contrast": round(min_ratio, 2), "text_items": len(texts),
                              "min_size_px": round(plan["min_size"], 1), "letter_px": letter}


QUOTE_ROLES = ("hero", "support", "hero_script")


def _line_cap(it):
    """cap height in px of one drawn line: its largest run, measured on the font it was drawn with."""
    r = max(it["runs"], key=lambda x: x["size"])
    return fonts.cap_height(fonts.load(r["font"], r["size"], r.get("italic", False), r.get("weight")))


def quote_letter_px(texts):
    """the usual letter height of the quote: the median cap height of its lines (the lower middle one when the
    count is even). INSTA-6 measures the median line too; this is the drawer's own measure of it."""
    caps = sorted(_line_cap(it) for it in texts if it["role"] in QUOTE_ROLES and it["runs"])
    if not caps:
        return None
    return int(round(caps[(len(caps) - 1) // 2]))


AUDIT_ROLE = {"hero": "quote", "support": "quote", "hero_script": "focal", "author": "author", "handle": "handle"}


def design_facts(kit, items, bank, letter):
    """the drawer's facts for INSTA-6 (its input "design", audit plan A13): where the words are, how many lines,
    the letter size, the fonts, the colours and the weakest contrast. Every number is measured on this render."""
    texts = [it for it in items if it["runs"] and it["role"] in QUOTE_ROLES + ("author",)]
    if not texts:
        return None
    x0 = min(it["bbox"][0] for it in texts); y0 = min(it["bbox"][1] for it in texts)
    x1 = max(it["bbox"][2] for it in texts); y1 = max(it["bbox"][3] for it in texts)
    every = [it for it in items if it["runs"]]
    runs = [r for it in every for r in it["runs"] if "contrast" in r]
    hero_runs = [r for it in texts if it["role"] == "hero" for r in it["runs"]] or [r for it in texts for r in it["runs"]]
    names = {fid: bank["fonts"][fid]["name"] for fid in {r["font"] for r in runs}}
    plain = [r for r in hero_runs if r["colour"] == max({x["colour"] for x in hero_runs}, key=[x["colour"] for x in hero_runs].count)]
    out_items = []
    for it in every:
        role = AUDIT_ROLE.get(it["role"])
        if not role:
            continue
        r = max(it["runs"], key=lambda x: x["size"])
        bx = it["bbox"]
        out_items.append({"role": role, "box": [int(bx[0]), int(bx[1]), int(bx[2] - bx[0]), int(bx[3] - bx[1])],
                          "font_family": names[r["font"]], "size_px": round(float(r["size"]), 1), "colour": r["colour"].upper(),
                          "worst": min(x.get("contrast", 99) for x in it["runs"])})
    return {
        "v": 1,
        "background": bank["backgrounds"][kit["background"]].get("audit_kind", "abstract"),
        "style_id": kit["id"],
        "font_family": names[hero_runs[0]["font"]],
        "fonts": sorted(set(names.values())),
        "quote_size_px": round(float(max(r["size"] for r in hero_runs)), 1),
        "letter_px": letter,
        "block": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)],
        "lines": sum(1 for it in texts if it["role"] in QUOTE_ROLES),
        "text_colour": plain[0]["colour"].upper(),
        "contrast_p5": round(min(r["contrast"] for r in runs), 2) if runs else 0,
        "ruler": f"poster-bank {ENGINE_VERSION}: WCAG contrast per word vs the blurred background",
        "items": out_items[:12],
    }
