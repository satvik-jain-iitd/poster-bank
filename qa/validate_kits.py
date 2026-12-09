"""validate_kits.py - refuses any kit that breaks a compatibility rule (bank/atoms/rules.json), before rendering.
    python3 -m qa.validate_kits"""
from __future__ import annotations

import sys

from engine.poster import load_source_bank


def check_kit(k, bank):
    F, P, B, L = bank["fonts"], bank["palettes"], bank["backgrounds"], bank["layouts"]
    errs = []
    lay, bg, pal = L[k["layout"]], B[k["background"]], P[k["palette"]]
    hero = F[k["fonts"]["hero"]]
    if pal["tone"] != bg["tone"]:
        errs.append("R1 palette tone differs from background tone")
    if hero["class"] not in lay["font_classes"]:
        errs.append(f"R2 hero font class {hero['class']} not allowed in {k['layout']}")
    if k["emphasis"] not in lay["emphasis"]:
        errs.append(f"R3 emphasis {k['emphasis']} not allowed in {k['layout']}")
    if k["emphasis"] == "italic" and not hero.get("italic"):
        errs.append("R4 italic emphasis but the hero font has no italic")
    if k["emphasis"] == "script":
        sf = k["fonts"].get("script")
        if not sf or F[sf]["class"] != "script" or k["layout"] != "marker":
            errs.append("R5 script emphasis needs a script font and the marker layout")
    elif k["fonts"].get("script"):
        errs.append("R5 script font without script emphasis")
    if lay["energy"] != "both" and bg["energy"] not in (lay["energy"], "both"):
        errs.append(f"R6 background energy {bg['energy']} vs layout energy {lay['energy']}")
    fams = {F[f]["name"] for f in k["fonts"].values()} - {"Inter"}
    if len(fams) > 2:
        errs.append(f"R7 {len(fams)} families besides the signature font")
    if "glyph" in k["decor"] and (lay["energy"] == "loud" or k["emphasis"] == "bar"):
        errs.append("R8 quote glyph on a loud layout or with a bar")
    if bg.get("themes") and not set(k["themes"]) <= set(bg["themes"]) | set():
        errs.append("R9 themed background used by a kit with other themes")
    if bg.get("themes") and "universal" in k["themes"]:
        errs.append("R9 themed background in a universal kit")
    if k.get("zone", "full") not in bg["calm_zones"]:
        errs.append(f"R10 zone {k.get('zone')} not a calm zone of {k['background']}")
    if "paint_line" in k["decor"] and (lay["energy"] != "loud" or bg["tone"] == "light"):
        errs.append("R11 paint line only on loud layouts on dark or hot backgrounds")
    sup = k["fonts"].get("support")
    if sup and (F[sup]["class"] != "sans" or sup == k["fonts"]["hero"]):
        errs.append("R12 support font must be a different sans")
    for t in k["themes"]:
        if t not in bank["vocab"]["themes"]:
            errs.append(f"theme {t} not in vocab")
    return errs


CUES = ("background", "hero font", "layout", "palette", "emphasis")


def cues(k):
    return (k["background"], k["fonts"]["hero"], k["layout"] + "/" + k.get("align", "center"), k["palette"], k["emphasis"])


def near_duplicates(bank, min_diff=2):
    """R13: every kit differs from every other kit of its platform in at least 2 of the 5 visible cues,
    so a follower never sees the 'same template' twice under a new id."""
    ks = list(bank["kits"].values())
    out = []
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            a, b = ks[i], ks[j]
            if a.get("platform", "instagram") != b.get("platform", "instagram"):
                continue
            same = [c for c, x, y in zip(CUES, cues(a), cues(b)) if x == y]
            if len(CUES) - len(same) < min_diff:
                out.append((a["id"], b["id"], same))
    return out


def main():
    bank = load_source_bank()
    bad = 0
    for a, b, same in near_duplicates(bank):
        bad += 1
        print(f"REFUSED R13 {a} and {b} look alike: same {', '.join(same)}")
    for kid, k in bank["kits"].items():
        e = check_kit(k, bank)
        if e:
            bad += 1
            print("REFUSED", kid, "; ".join(e))
    print(f"{len(bank['kits']) - bad} of {len(bank['kits'])} kits follow every rule")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
