"""trim_limits.py - fit a kit's word limits to the letter size it really gives.

The gate refuses a kit when any quote it promises comes out under 49 px letters (18 px on a phone: a fault).
It passes kits whose long quotes come out at 50 to 65 px, which INSTA-6 then marks with a small-letter tip
(VIS-C12, under 24 px on a 390 px phone, which is 67 px on the 1080 px poster). Batch 5 showed where that
happens: on a background with a half-height calm zone (the orbs), long quotes shrink. Editorial center fell to
52 px at 15 words where the same kit on a full background keeps 80 px.

So, for each kit: render every test quote it may take (first seed), read the letter height, and lower
limits.hero_words[1] to the longest quote length where every quote up to it keeps letters of SOFT_FLOOR px
or more. A kit left with fewer than 3 test quotes is reported as "drop".

    python3 -m qa.trim_limits C254 H158            # report only
    python3 -m qa.trim_limits --write C254 H158    # also rewrite bank/kits/<id>.json
"""
from __future__ import annotations

import json
import math
import os
import sys

from engine.poster import load_source_bank, make_poster
from qa.eligibility import eligible, words

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTER_W, PHONE_W, TIP_PHONE_PX = 1080, 390, 24          # INSTA-6 insta6_config.json tip_phone_letter_px
SOFT_FLOOR = math.ceil(TIP_PHONE_PX * POSTER_W / PHONE_W)  # 67 px on the poster
MIN_QUOTES = 3


# Layouts whose small text is small on purpose: keyword spotlight sets the words around its big keyword at about
# 50 px (engine 1.1.0 grows them to the 49 px floor), so "letter_px" (the median line) measures those, not the
# keyword. Fitting them would remove every such kit. Whether to grow those lines to 67 px is the owner's call.
SKIP_LAYOUTS = {"keyword_spotlight"}


def fit(bank, kid, quotes):
    kit = bank["kits"][kid]
    lo, hi = kit["limits"]["hero_words"]
    if kit["layout"] in SKIP_LAYOUTS:
        return {"kit": kid, "action": "keep", "hero_words": [lo, hi], "was": [lo, hi], "sizes": [],
                "why": f"{kit['layout']}: small words are small by design, not fitted"}
    sizes = []
    for q in quotes:
        if not eligible(kit, q)[0]:
            continue
        _, rep = make_poster(bank, kid, q, kit["seeds"][0])
        px = (rep.get("design") or {}).get("letter_px")
        if rep["ok"] and px:
            sizes.append((len(words(q.get("hero") or q.get("hook"))), px))
    sizes.sort()
    best = None
    for n in sorted({n for n, _ in sizes}):
        if all(px >= SOFT_FLOOR for m, px in sizes if m <= n):
            best = n
        else:
            break
    if best is None:
        return {"kit": kid, "action": "drop", "why": "the shortest test quote is already under the floor", "sizes": sizes}
    new_hi = hi if best >= max(n for n, _ in sizes) else max(lo, best)
    trimmed = dict(kit, limits=dict(kit["limits"], hero_words=[lo, new_hi]))
    held = sum(1 for q in quotes if eligible(trimmed, q)[0])
    if held < MIN_QUOTES or best < lo:
        return {"kit": kid, "action": "drop", "why": f"only {held} test quotes keep {SOFT_FLOOR} px letters", "sizes": sizes}
    return {"kit": kid, "action": "trim" if new_hi < hi else "keep", "hero_words": [lo, new_hi], "was": [lo, hi],
            "sizes": sizes}


def main(argv):
    write = "--write" in argv
    ids = [a for a in argv if not a.startswith("--")]
    bank = load_source_bank()
    quotes = json.load(open(os.path.join(ROOT, "qa", "stress_quotes.json")))["instagram"]
    out = []
    for kid in ids:
        r = fit(bank, kid, quotes)
        out.append(r)
        print(f"{r['action']:5} {kid:5} {r.get('was', '')} -> {r.get('hero_words', '')}  {r.get('why', '')}", flush=True)
        if write and r["action"] == "trim":
            path = os.path.join(ROOT, "bank", "kits", f"{kid}.json")
            k = json.load(open(path))
            k["limits"]["hero_words"] = r["hero_words"]
            with open(path, "w") as f:
                json.dump(k, f, indent=1, ensure_ascii=False)
                f.write("\n")
    json.dump(out, open(os.path.join(ROOT, "qa", "out", "trim_limits.json"), "w"), indent=1)
    print(f"floor {SOFT_FLOOR} px: {sum(r['action'] == 'trim' for r in out)} trimmed, "
          f"{sum(r['action'] == 'drop' for r in out)} to drop, {sum(r['action'] == 'keep' for r in out)} kept")


if __name__ == "__main__":
    main(sys.argv[1:])
