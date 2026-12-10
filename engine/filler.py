"""filler.py - turns (kit + copy) into a drawing plan with exact positions.

Every layout function returns a Plan: a list of ops (text lines made of coloured runs, bars, script words, quote
glyphs, paint lines, the signature), the text pieces in reading order (to prove no word was dropped or changed),
and the smallest text size used. If the copy does not fit the kit, the function raises NoFit with the reason, and
the caller tries the next kit. Nothing here guesses: a kit that cannot place the words cleanly refuses them.
"""
from __future__ import annotations

import math

from . import fonts
from .breaker import break_words, clean, find_span, hints_from_breaks

W, H = 1080, 1350
M = 0.08 * W          # side margin
BOXW = W - 2 * M      # text width
SIG_Y = 0.955 * H     # handle baseline
SMALL_FONT = "inter"


MIN_LETTER_PX = 49    # Instagram: the usual quote letter (cap height) must be 18 px or more on a 390 px phone (INSTA-6 VIS-M4)


class NoFit(Exception):
    pass


def is_ig(kit):
    return kit.get("platform", "instagram") == "instagram"


def size_for_cap(font_id, target, italic=False, weight=None):
    """the smallest whole font size whose cap height is at least target px."""
    s = max(8, int(target * 100 / max(1, cap(font_id, 100, italic, weight))))
    while cap(font_id, s, italic, weight) < target:
        s += 1
    return float(s)


def emph_style(kind, pal):
    """the look of the emphasised words. A palette marked emphasis_mark (an accent that cannot reach 4.5 to 1 on its
    own background, like cream on orange) puts the words in bar_text on a block of the bar colour instead."""
    if kind not in ("italic", "colour"):
        return None
    e = {"colour": pal["accent"]}
    if kind == "italic":
        e["italic"] = True
    if pal.get("emphasis_mark"):
        e.update(colour=pal["bar_text"], mark=pal["bar"])
    return e


# ----------------------------------------------------------------------------- helpers
def words_of(text):
    return [w for w in (text or "").replace("—", " — ").split() if w]


def upper(s):
    return s.upper()


def run_width(run):
    f = fonts.load(run["font"], run["size"], run.get("italic", False), run.get("weight"))
    return fonts.width(f, run["text"], run.get("tracking", 0) * run["size"])


def line_width(runs):
    if not runs:
        return 0.0
    total = sum(run_width(r) for r in runs)
    f = fonts.load(runs[0]["font"], runs[0]["size"], False, runs[0].get("weight"))
    return total + f.getlength(" ") * (len(runs) - 1)


def cap(font_id, size, italic=False, weight=None):
    return fonts.cap_height(fonts.load(font_id, size, italic, weight))


def make_runs(words, offset, span, base, emph):
    """one run per word; words inside the emphasis span get the emphasis style."""
    runs = []
    for k, w in enumerate(words):
        i = offset + k
        r = dict(base, text=w)
        if span and span[0] <= i < span[1] and emph:
            r.update(emph)
        runs.append(r)
    return runs


def fit_size_width(font_id, text, target_w, italic=False, weight=None, tracking=0.0, lo=8, hi=900):
    for _ in range(22):
        mid = (lo + hi) / 2
        f = fonts.load(font_id, mid, italic, weight)
        if fonts.width(f, text, tracking * mid) > target_w:
            hi = mid
        else:
            lo = mid
    return lo


def wrap_small(text, font_id, size, max_w, tracking=0.0, weight=None, max_lines=2):
    f = fonts.load(font_id, size, False, weight)
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if fonts.width(f, t, tracking * size) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        raise NoFit(f"small text needs {len(lines)} lines (max {max_lines})")
    return lines


def text_op(runs, x, baseline, role, size, bar=None):
    return {"type": "text", "runs": runs, "x": x, "y": baseline, "role": role, "size": size, "bar": bar}


def small_line(text, x, baseline, size, colour, role, tracking=0.0, weight=600, align="left", case=None):
    t = upper(text) if case == "upper" else text
    run = {"text": t, "font": SMALL_FONT, "size": size, "colour": colour, "tracking": tracking, "weight": weight}
    w = run_width(run)
    if align == "center":
        x = x - w / 2
    elif align == "right":
        x = x - w
    return text_op([run], x, baseline, role, size)


def signature(pal, handle):
    size = 0.026 * W
    bar_w, bar_h = 0.045 * W, 0.006 * W
    ops = [{"type": "rect", "rect": [W / 2 - bar_w / 2, SIG_Y - 0.045 * H, W / 2 + bar_w / 2, SIG_Y - 0.045 * H + bar_h],
            "colour": pal["sig_bar"], "role": "sig_bar"}]
    ops.append(small_line(handle, W / 2, SIG_Y, size, pal["ink"], "handle", tracking=0.02, weight=600, align="center"))
    return ops


def zone_of(kit, bg):
    z = bg["calm_zones"][kit.get("zone", "full")]
    return z[0] * H, z[1] * H


def place_block(height, y0, y1, anchor):
    if height > (y1 - y0) + 0.5:
        raise NoFit("block taller than the calm zone even at the smallest allowed size")
    if anchor == "top":
        return y0
    if anchor == "bottom":
        return y1 - height
    return y0 + (y1 - y0 - height) / 2


def emphasis_span(words, copy):
    return find_span(words, copy.get("emphasis"))


# ----------------------------------------------------------------------------- layouts
def stack_caps(kit, copy, pal, bg, L):
    words = words_of(copy["hero"])
    span = emphasis_span(words, copy)
    if kit["emphasis"] in ("bar", "colour") and not span:
        raise NoFit("emphasis phrase not found in the hero")
    target = min(L["lines"][1], max(1, math.ceil(len(words) / 2)))
    lines = break_words(words, kit.get("line_chars", L["line_chars"]), L["lines"][0], L["lines"][1],
                        hints_from_breaks(words, copy.get("breaks")), span, target, own_line=True, even=0.08)
    if not lines:
        raise NoFit("no clean line breaks")
    font, weight = kit["fonts"]["hero"], fonts.ATOMS[kit["fonts"]["hero"]].get("weight")
    bar = kit["emphasis"] == "bar"
    rows, idx = [], 0
    for ln in lines:
        text = upper(" ".join(ln))
        in_span = bool(span) and any(span[0] <= idx + k < span[1] for k in range(len(ln)))
        share = 0.90 if (bar and in_span) else 1.0
        size = min(fit_size_width(font, text, BOXW * share, weight=weight), L["max_size"] * W)
        rows.append({"words": ln, "offset": idx, "size": size, "bar": bar and in_span})
        idx += len(ln)
    return _stack(kit, copy, pal, bg, L, rows, span, font, weight, upper_case=True)


def _gap(r, prev, c, pc):
    """space between two stacked caps lines; bars need room so they never touch."""
    if r["bar"] and prev["bar"]:
        return 0.10 * min(c, pc) + 0.26 * c + 0.26 * pc
    if r["bar"] or prev["bar"]:
        return 0.22 * min(c, pc) + 0.26 * (c if r["bar"] else pc)
    return 0.20 * min(c, pc)


def _stack(kit, copy, pal, bg, L, rows, span, font, weight, upper_case, align=None, extra_bottom=None):
    align = align or kit.get("align", "center")
    y0, y1 = zone_of(kit, bg)
    label = (copy.get("label") or kit.get("default_label") or "RULE") if kit.get("label") else None
    author = copy.get("author") if kit.get("author") else None
    decor = kit.get("decor", [])

    def measure(scale):
        h, caps = 0.0, []
        for i, r in enumerate(rows):
            c = cap(font, r["size"] * scale, weight=weight)
            caps.append(c)
            if i:
                h += _gap(r, rows[i - 1], c, caps[i - 1])
            h += c
        if rows[0]["bar"]:
            h += 0.26 * caps[0]
        if rows[-1]["bar"]:
            h += 0.26 * caps[-1]
        extra = 0.0
        if label:
            extra += cap(SMALL_FONT, 0.023 * W, weight=700) + 0.028 * H
        if author:
            extra += 0.03 * H + cap(SMALL_FONT, 0.026 * W, weight=600)
        if "paint_line" in decor:
            extra += 0.045 * H
        if extra_bottom:
            extra += extra_bottom(scale)
        return h + extra, caps

    scale = 1.0
    total, caps = measure(scale)
    for _ in range(14):
        if total <= (y1 - y0):
            break
        scale *= max(0.85, (y1 - y0) / total * 0.99)
        total, caps = measure(scale)
    if min(r["size"] for r in rows) * scale < L["min_size"] * W:
        raise NoFit("text would be smaller than the kit's minimum")
    top = place_block(total, y0, y1, kit.get("anchor", "center"))
    ops, pieces = [], []
    y = top
    lx = M if align == "left" else None
    if label:
        lc = cap(SMALL_FONT, 0.023 * W, weight=700)
        ops.append(small_line(label, W / 2 if align == "center" else M, y + lc, 0.023 * W, pal.get("accent_small", pal["accent"]), "label",
                              tracking=0.32, weight=700, align=align, case="upper"))
        y += lc + 0.028 * H
    base = {"font": font, "colour": pal["ink"], "weight": weight}
    if rows and rows[0]["bar"]:
        y += 0.26 * caps[0]
    for i, r in enumerate(rows):
        size = r["size"] * scale
        c = caps[i]
        if i:
            y += _gap(r, rows[i - 1], c, caps[i - 1])
        ws = [upper(w) for w in r["words"]] if upper_case else list(r["words"])
        emph = emph_style("colour", pal) if kit["emphasis"] == "colour" else None
        runs = make_runs(ws, r["offset"], span, dict(base, size=size), emph)
        if r["bar"]:
            for run in runs:
                run["colour"] = pal["bar_text"]
        lw = line_width(runs)
        x = M + (BOXW - lw) / 2 if align == "center" else M
        bar = None
        if r["bar"]:
            px, py = 0.16 * c, 0.24 * c
            bar = {"rect": [x - px, y - py, x + lw + px, y + c + py], "colour": pal.get("bar", pal["accent"])}
        ops.append(text_op(runs, x, y + c, "hero", size, bar))
        pieces.extend(ws)
        y += c
    if rows and rows[-1]["bar"]:
        y += 0.26 * caps[-1]
    if "paint_line" in decor:
        y += 0.034 * H
        ops.append({"type": "paint_line", "box": [M, y, BOXW, 0.011 * H], "colour": pal["ink"], "role": "decor"})
        y += 0.011 * H
    if extra_bottom:
        y = extra_bottom(scale, y=y, ops=ops, pieces=pieces)
    if author:
        ac = cap(SMALL_FONT, 0.026 * W, weight=600)
        y += 0.03 * H
        ops.append(small_line("— " + author, W / 2 if align == "center" else M, y + ac, 0.026 * W, pal["quiet"],
                              "author", tracking=0.16, weight=600, align=align, case="upper"))
    return ops, pieces, min(r["size"] for r in rows) * scale


def keyword_spotlight(kit, copy, pal, bg, L):
    words = words_of(copy["hero"])
    span = emphasis_span(words, copy)
    if not span or span[1] - span[0] != 1:
        raise NoFit("needs a one-word emphasis inside the hero")
    key = words[span[0]]
    if not (3 <= len(clean(key)) <= 13):
        raise NoFit("keyword length outside 3 to 13 letters")
    pre, post = words[:span[0]], words[span[1]:]
    if len(pre) > 6 or len(post) > 6:
        raise NoFit("too many words around the keyword")
    font, weight = kit["fonts"]["hero"], fonts.ATOMS[kit["fonts"]["hero"]].get("weight")
    bar = kit["emphasis"] == "bar"
    ksize = min(fit_size_width(font, upper(key), BOXW * (0.88 if bar else 1.0), weight=weight), L["max_size"] * W)
    ssize, strack = 0.040 * W, 0.26
    if is_ig(kit):
        # the small lines hold most of the quote's words, so they set the usual letter size: 49 px caps or more
        ssize, strack = max(ssize, size_for_cap(SMALL_FONT, MIN_LETTER_PX + 0.5, weight=800)), 0.12
    pre_lines = wrap_small(upper(" ".join(pre)), SMALL_FONT, ssize, BOXW, strack, 800) if pre else []
    post_lines = wrap_small(upper(" ".join(post)), SMALL_FONT, ssize, BOXW, strack, 800) if post else []
    y0, y1 = zone_of(kit, bg)
    sc = cap(SMALL_FONT, ssize, weight=800)

    def heights(ks):
        kc = cap(font, ks, weight=weight)
        h = kc + (len(pre_lines) + len(post_lines)) * sc
        h += max(0, len(pre_lines) - 1) * 0.6 * sc + max(0, len(post_lines) - 1) * 0.6 * sc
        h += (0.36 * kc if pre_lines else 0) + (0.36 * kc if post_lines else 0)
        if bar:
            h += 0.5 * kc * ((1 if pre_lines else 0) + (1 if post_lines else 0)) * 0.5
        return h, kc

    total, kc = heights(ksize)
    for _ in range(14):
        if total <= (y1 - y0):
            break
        ksize *= max(0.85, (y1 - y0) / total * 0.99)
        total, kc = heights(ksize)
    if ksize < L["min_size"] * W:
        raise NoFit("keyword would be smaller than the kit's minimum")
    if kc < 1.8 * sc:
        raise NoFit("keyword would not stand out from the small lines")
    top = place_block(total, y0, y1, kit.get("anchor", "center"))
    ops, pieces, y = [], [], top
    for i, t in enumerate(pre_lines):
        if i:
            y += 0.6 * sc
        ops.append(small_line(t, W / 2, y + sc, ssize, pal["ink"], "support", tracking=strack, weight=800, align="center"))
        y += sc
    pieces.extend(upper(" ".join(pre)).split())
    if pre_lines:
        y += 0.36 * kc + (0.12 * kc if bar else 0)
    run = {"text": upper(key), "font": font, "size": ksize, "weight": weight,
           "colour": pal["bar_text"] if bar else pal["accent"]}
    lw = run_width(run)
    x = M + (BOXW - lw) / 2
    barop = {"rect": [x - 0.14 * kc, y - 0.22 * kc, x + lw + 0.14 * kc, y + kc + 0.22 * kc],
             "colour": pal.get("bar", pal["accent"])} if bar else None
    ops.append(text_op([run], x, y + kc, "hero", ksize, barop))
    pieces.append(upper(key))
    y += kc
    if post_lines:
        y += 0.36 * kc + (0.12 * kc if bar else 0)
    for i, t in enumerate(post_lines):
        if i:
            y += 0.6 * sc
        ops.append(small_line(t, W / 2, y + sc, ssize, pal["ink"], "support", tracking=strack, weight=800, align="center"))
        y += sc
    pieces.extend(upper(" ".join(post)).split())
    return ops, pieces, min(ksize, ssize)


def marker(kit, copy, pal, bg, L):
    words = words_of(copy["hero"])
    span = emphasis_span(words, copy)
    if not span or span[1] != len(words) or span[0] == 0:
        raise NoFit("marker needs the emphasis to be the last words of the hero")
    phrase = " ".join(words[span[0]:])
    if len(phrase) > 18 or span[1] - span[0] > 3:
        raise NoFit("script phrase too long")
    main = words[:span[0]]
    font, weight = kit["fonts"]["hero"], fonts.ATOMS[kit["fonts"]["hero"]].get("weight")
    target = min(L["lines"][1], max(1, math.ceil(len(main) / 2)))
    lines = break_words(main, kit.get("line_chars", L["line_chars"]), 1, L["lines"][1],
                        hints_from_breaks(main, copy.get("breaks")), None, target, even=0.08)
    if not lines:
        raise NoFit("no clean line breaks")
    rows, idx = [], 0
    for ln in lines:
        size = min(fit_size_width(font, upper(" ".join(ln)), BOXW, weight=weight), L["max_size"] * W)
        rows.append({"words": ln, "offset": idx, "size": size, "bar": False})
        idx += len(ln)
    sfont = kit["fonts"]["script"]
    ssize = min(fit_size_width(sfont, phrase, BOXW * 0.86), 0.13 * W)

    def extra(scale, y=None, ops=None, pieces=None):
        sh = cap(sfont, ssize * scale) * 1.9
        if y is None:
            return 0.05 * H + sh
        y += 0.05 * H
        ops.append({"type": "script", "text": phrase, "font": sfont, "size": ssize * scale, "colour": pal["script"],
                    "cx": W / 2, "cy": y + sh / 2, "angle": kit.get("script_angle", -5), "role": "hero_script"})
        pieces.extend(phrase.split())
        return y + sh

    k = dict(kit, emphasis="none")
    ops, pieces, mins = _stack(k, copy, pal, bg, L, rows, None, font, weight, True, extra_bottom=extra)
    return ops, pieces, mins


def uniform_block(kit, copy, pal, bg, L, words, font, italic_ok, align, gap_ratio, max_chars, line_range,
                  max_size, min_size, weight=None, span=None):
    lines = break_words(words, max_chars, line_range[0], line_range[1], hints_from_breaks(words, copy.get("breaks")),
                        span, None, own_line=False, even=0.6)
    if not lines:
        raise NoFit("no clean line breaks")
    emph = emph_style(kit["emphasis"], pal)
    ref = 100.0
    base = {"font": font, "colour": pal["ink"], "weight": weight}
    widths, idx = [], 0
    for ln in lines:
        widths.append(line_width(make_runs(ln, idx, span, dict(base, size=ref), emph)))
        idx += len(ln)
    size = min(max_size * W, ref * BOXW / max(widths))
    return lines, size, emph, base


def editorial(kit, copy, pal, bg, L, align):
    words = words_of(copy["hero"])
    span = emphasis_span(words, copy)
    if kit["emphasis"] in ("italic", "colour") and not span:
        raise NoFit("emphasis phrase not found in the hero")
    font = kit["fonts"]["hero"]
    weight = fonts.ATOMS[font].get("weight")
    lines, size, emph, base = uniform_block(kit, copy, pal, bg, L, words, font, True, align, 0.45,
                                            kit.get("line_chars", L["line_chars"]), L["lines"], L["max_size"],
                                            L["min_size"], weight, span)
    support = copy.get("support") if kit.get("support") else None
    author = copy.get("author") if kit.get("author") else None
    glyph = "glyph" in kit.get("decor", [])
    y0, y1 = zone_of(kit, bg)
    ssize, strack = 0.029 * W, 0.14
    sup_lines = wrap_small(upper(support), SMALL_FONT, ssize, BOXW, strack, 600, 2) if support else []
    if is_ig(kit) and sup_lines and len(sup_lines) >= len(lines):
        # the support lines would set the usual letter size (the median line), so they grow to 49 px caps
        ssize, strack = size_for_cap(SMALL_FONT, MIN_LETTER_PX + 0.5, weight=600), 0.06
        sup_lines = wrap_small(upper(support), SMALL_FONT, ssize, BOXW, strack, 600, 3)
        if len(sup_lines) >= len(lines) and len(lines) + len(sup_lines) > 2 * len(lines) + 1:
            raise NoFit("support too long for phone-size letters")

    def measure(s):
        c = cap(font, s, weight=weight)
        h = len(lines) * c + (len(lines) - 1) * 0.50 * c
        g = 0.0
        if glyph:
            gf = fonts.load(font, s * 2.6)
            gb = gf.getbbox("“")
            g = (gb[3] - gb[1]) + 0.25 * c
        sh = 0.0
        if sup_lines:
            sc = cap(SMALL_FONT, ssize, weight=600)
            sh = 0.05 * H + (6 if align == "left" else 0) + (0.03 * H if align == "left" else 0) + len(sup_lines) * sc + (len(sup_lines) - 1) * 0.7 * sc
        ah = (0.035 * H + cap(SMALL_FONT, 0.026 * W, weight=600)) if author else 0.0
        return h + g + sh + ah, c, g

    total, c, g = measure(size)
    for _ in range(14):
        if total <= (y1 - y0):
            break
        size *= max(0.85, (y1 - y0) / total * 0.99)
        total, c, g = measure(size)
    if size < L["min_size"] * W:
        raise NoFit("text would be smaller than the kit's minimum")
    if sup_lines and size < 1.35 * ssize:
        raise NoFit("the hero would not stand out from the support")
    top = place_block(total, y0, y1, kit.get("anchor", "center"))
    ops, pieces, y = [], [], top
    if glyph:
        gf = fonts.load(font, size * 2.6)
        gb = gf.getbbox("“")
        gx = M - gb[0] if align == "left" else W / 2 - (gb[2] - gb[0]) / 2 - gb[0]
        ops.append({"type": "glyph", "text": "“", "font": font, "size": size * 2.6, "x": gx, "y": y - gb[1],
                    "colour": pal["accent"], "opacity": 0.22, "role": "decor"})
        y += g
    idx = 0
    for i, ln in enumerate(lines):
        if i:
            y += 0.50 * c
        runs = make_runs(ln, idx, span, dict(base, size=size), emph)
        lw = line_width(runs)
        x = M if align == "left" else M + (BOXW - lw) / 2
        ops.append(text_op(runs, x, y + c, "hero", size))
        pieces.extend(ln)
        idx += len(ln)
        y += c
    if sup_lines:
        sc = cap(SMALL_FONT, ssize, weight=600)
        y += 0.05 * H
        if align == "left":
            ops.append({"type": "rect", "rect": [M, y, M + 0.07 * W, y + 6], "colour": pal["ink"], "role": "decor"})
            y += 6 + 0.03 * H
        for i, t in enumerate(sup_lines):
            if i:
                y += 0.7 * sc
            ops.append(small_line(t, M if align == "left" else W / 2, y + sc, ssize, pal["ink"], "support",
                                  tracking=strack, weight=600, align=align))
            y += sc
        pieces.extend(upper(support).split())
    if author:
        ac = cap(SMALL_FONT, 0.026 * W, weight=600)
        y += 0.035 * H
        ops.append(small_line("— " + author, M if align == "left" else W / 2, y + ac, 0.026 * W, pal["quiet"],
                              "author", tracking=0.16, weight=600, align=align, case="upper"))
    return ops, pieces, min(size, ssize if sup_lines else size)


def editorial_left(kit, copy, pal, bg, L):
    return editorial(kit, copy, pal, bg, L, "left")


def editorial_center(kit, copy, pal, bg, L):
    return editorial(kit, copy, pal, bg, L, "center")


def modern_label(kit, copy, pal, bg, L):
    words = words_of(copy["hero"])
    span = emphasis_span(words, copy)
    if not span:
        raise NoFit("emphasis phrase not found in the hero")
    font = kit["fonts"]["hero"]
    lines, size, emph, base = uniform_block(kit, copy, pal, bg, L, words, font, False, "left", 0.30,
                                            kit.get("line_chars", L["line_chars"]), L["lines"], L["max_size"],
                                            L["min_size"], None, span)
    label = copy.get("label") or kit.get("default_label", "NOTE TO SELF")
    author = copy.get("author") if kit.get("author") else None
    y0, y1 = zone_of(kit, bg)
    lsize = 0.024 * W

    def measure(s):
        c = cap(font, s)
        h = len(lines) * c + (len(lines) - 1) * 0.44 * c
        h += cap(SMALL_FONT, lsize, weight=700) + 0.035 * H
        if author:
            h += 0.035 * H + cap(SMALL_FONT, 0.026 * W, weight=600)
        return h, c

    total, c = measure(size)
    for _ in range(14):
        if total <= (y1 - y0):
            break
        size *= max(0.85, (y1 - y0) / total * 0.99)
        total, c = measure(size)
    if size < L["min_size"] * W:
        raise NoFit("text would be smaller than the kit's minimum")
    top = place_block(total, y0, y1, kit.get("anchor", "bottom"))
    ops, pieces, y = [], [], top
    lc = cap(SMALL_FONT, lsize, weight=700)
    ops.append(small_line(label, M, y + lc, lsize, pal["ink"], "label", tracking=0.28, weight=700, case="upper"))
    y += lc + 0.035 * H
    idx = 0
    for i, ln in enumerate(lines):
        if i:
            y += 0.44 * c
        runs = make_runs(ln, idx, span, dict(base, size=size), emph)
        ops.append(text_op(runs, M, y + c, "hero", size))
        pieces.extend(ln)
        idx += len(ln)
        y += c
    if author:
        ac = cap(SMALL_FONT, 0.026 * W, weight=600)
        y += 0.035 * H
        ops.append(small_line("— " + author, M, y + ac, 0.026 * W, pal["quiet"], "author", tracking=0.16,
                              weight=600, case="upper"))
    return ops, pieces, size


def hero_support(kit, copy, pal, bg, L):
    words = words_of(copy["hero"])
    support = copy.get("support") or ""
    swords = words_of(support)
    if not (3 <= len(words) <= 10) or not (4 <= len(swords) <= 22):
        raise NoFit("needs a hero of 3 to 10 words and a support of 4 to 22 words")
    font = kit["fonts"]["hero"]
    weight = fonts.ATOMS[font].get("weight")
    hspan = emphasis_span(words, copy)
    sspan = emphasis_span(swords, copy)
    if not (hspan or sspan):
        raise NoFit("emphasis phrase not found")
    lines, size, emph, base = uniform_block(kit, copy, pal, bg, L, words, font, False, "left", 0.42,
                                            kit.get("line_chars", L["line_chars"]), L["lines"], L["max_size"],
                                            L["min_size"], weight, hspan)
    sfont = kit["fonts"]["support"]
    maxw = 0.76 * W
    semph = {"colour": pal.get("accent_small", pal["accent"]), "weight": 700}

    def wrap_support(ssize):
        sbase = {"font": sfont, "size": ssize, "colour": pal["ink"], "weight": 500}
        out, cur = [], []
        for k, w in enumerate(swords):    # wrap by measured width, keeping one run per word
            trial = make_runs(cur + [w], k - len(cur), sspan, sbase, semph)
            if cur and line_width(trial) > maxw:
                out.append((cur, k - len(cur)))
                cur = [w]
            else:
                cur.append(w)
        if cur:
            out.append((cur, len(swords) - len(cur)))
        return sbase, out

    ssize = 0.040 * W
    sbase, slines = wrap_support(ssize)
    # Instagram: the usual quote letter is the median line. Small support lines set it when they are at least as many
    # as the hero lines. First try the hero on one more line than the support (most lines stay big); if the hero
    # cannot break that way, the support grows to 49 px caps.
    if is_ig(kit) and len(slines) >= len(lines):
        want = len(slines) + 1
        try_hero = None
        if want <= L["lines"][1] and len(words) >= want:
            try:
                try_hero = uniform_block(kit, copy, pal, bg, L, words, font, False, "left", 0.42,
                                         kit.get("line_chars", L["line_chars"]), (want, L["lines"][1]), L["max_size"],
                                         L["min_size"], weight, hspan)
            except NoFit:
                try_hero = None
        if try_hero and len(try_hero[0]) > len(slines):
            lines, size, emph, base = try_hero
        else:
            ssize = max(ssize, size_for_cap(sfont, MIN_LETTER_PX + 0.5, weight=500))
            sbase, slines = wrap_support(ssize)
    if len(slines) > 5:
        raise NoFit("support needs more than 5 lines")
    y0, y1 = zone_of(kit, bg)
    sc = cap(sfont, ssize, weight=500)

    def measure(s):
        c = cap(font, s, weight=weight)
        h = len(lines) * c + (len(lines) - 1) * 0.42 * c
        h += 0.055 * H + len(slines) * sc + (len(slines) - 1) * 0.62 * sc
        return h, c

    total, c = measure(size)
    for _ in range(14):
        if total <= (y1 - y0):
            break
        size *= max(0.85, (y1 - y0) / total * 0.99)
        total, c = measure(size)
    if size < L["min_size"] * W:
        raise NoFit("text would be smaller than the kit's minimum")
    if size < 1.35 * ssize:
        raise NoFit("the hero would not stand out from the support")
    top = place_block(total, y0, y1, kit.get("anchor", "top"))
    ops, pieces, y, idx = [], [], top, 0
    for i, ln in enumerate(lines):
        if i:
            y += 0.42 * c
        runs = make_runs(ln, idx, hspan, dict(base, size=size), emph)
        ops.append(text_op(runs, M, y + c, "hero", size))
        pieces.extend(ln)
        idx += len(ln)
        y += c
    y += 0.055 * H
    for i, (ln, off) in enumerate(slines):
        if i:
            y += 0.62 * sc
        ops.append(text_op(make_runs(ln, off, sspan, sbase, semph), M, y + sc, "support", ssize))
        pieces.extend(ln)
        y += sc
    return ops, pieces, min(size, ssize)


def li_cover(kit, copy, pal, bg, L):
    words = words_of(copy["hook"])
    span = emphasis_span(words, copy)
    if not span:
        raise NoFit("emphasis phrase not found in the hook")
    font = kit["fonts"]["hero"]
    weight = fonts.ATOMS[font].get("weight")
    lines, size, emph, base = uniform_block(kit, copy, pal, bg, L, words, font, True, "left", 0.42,
                                            kit.get("line_chars", L["line_chars"]), L["lines"], L["max_size"],
                                            L["min_size"], weight, span)
    sub = copy.get("subline") or ""
    subsize = 0.034 * W
    sub_lines = wrap_small(sub, SMALL_FONT, subsize, BOXW, 0.0, 500, 2) if sub else []
    y0, y1 = zone_of(kit, bg)
    csize = 0.026 * W

    def measure(s):
        c = cap(font, s, weight=weight)
        h = cap(SMALL_FONT, csize, weight=700) + 0.04 * H
        h += len(lines) * c + (len(lines) - 1) * 0.42 * c
        if sub_lines:
            sc = cap(SMALL_FONT, subsize, weight=500)
            h += 0.045 * H + len(sub_lines) * sc + (len(sub_lines) - 1) * 0.6 * sc
        return h, c

    total, c = measure(size)
    for _ in range(14):
        if total <= (y1 - y0):
            break
        size *= max(0.85, (y1 - y0) / total * 0.99)
        total, c = measure(size)
    if size < L["min_size"] * W:
        raise NoFit("text would be smaller than the kit's minimum")
    top = place_block(total, y0, y1, kit.get("anchor", "center"))
    ops, pieces, y = [], [], top
    cc = cap(SMALL_FONT, csize, weight=700)
    ops.append(small_line(f"1 / {int(copy.get('slides', 6))}", M, y + cc, csize, pal.get("accent_small", pal["accent"]), "label",
                          tracking=0.2, weight=700))
    y += cc + 0.04 * H
    idx = 0
    for i, ln in enumerate(lines):
        if i:
            y += 0.42 * c
        ops.append(text_op(make_runs(ln, idx, span, dict(base, size=size), emph), M, y + c, "hero", size))
        pieces.extend(ln)
        idx += len(ln)
        y += c
    if sub_lines:
        sc = cap(SMALL_FONT, subsize, weight=500)
        y += 0.045 * H
        for i, t in enumerate(sub_lines):
            if i:
                y += 0.6 * sc
            ops.append(small_line(t, M, y + sc, subsize, pal["ink"], "support", weight=500))
            y += sc
        pieces.extend(sub.split())
    ops.append(small_line(copy.get("name", ""), M, SIG_Y, 0.026 * W, pal["ink"], "footer", weight=600))
    ops.append(small_line("Swipe  →", W - M, SIG_Y, 0.028 * W, pal["ink"], "footer", tracking=0.06, weight=700, align="right"))
    return ops, pieces, min(size, subsize)


LAYOUTS = {"stack_caps": stack_caps, "keyword_spotlight": keyword_spotlight, "marker": marker,
           "modern_label": modern_label, "editorial_left": editorial_left, "editorial_center": editorial_center,
           "hero_support": hero_support, "li_cover": li_cover}


def plan(kit, copy, bank):
    """main entry: returns {ops, pieces, min_size}. Raises NoFit."""
    platform = kit.get("platform", "instagram")
    if platform == "instagram" and (copy.get("support") or "").strip() and not (
            kit.get("support") or kit["layout"] == "hero_support"):
        raise NoFit("kit has no place for the support line")
    if copy.get("author") and not kit.get("author"):
        raise NoFit("kit has no place for the author")
    pal = bank["palettes"][kit["palette"]]
    bg = bank["backgrounds"][kit["background"]]
    L = bank["layouts"][kit["layout"]]
    ops, pieces, min_size = LAYOUTS[kit["layout"]](kit, copy, pal, bg, L)
    if kit.get("platform", "instagram") == "instagram":
        ops += signature(pal, bank["brand"]["handle"])
    return {"ops": ops, "pieces": pieces, "min_size": min_size}
