"""generate_kits.py - proposes new Instagram kits from the parts the bank already has, so the bank can grow towards
"no kit twice in 500 posts" (about 700 kits, see README) without hand-writing each one.

    python3 -m qa.generate_kits --count 120 [--write] [--seed 1]

How it picks:
  1. Shapes: every existing Instagram kit gives a shape (layout, alignment, zone, word limits, label, author, support,
     decor). New kits reuse a shape and change background, palette, hero font and emphasis.
  2. Every candidate must pass the kit rules R1 to R12 (qa/validate_kits.check_kit) and differ from every existing and
     every chosen kit in at least 2 of the 5 visible cues (R13).
  3. Greedy choice, best first: kits for quote lengths that have the fewest kits per expected post (the quote mix in
     qa/simulate.js), then parts that are used the least (spreads backgrounds, fonts, palettes).
  4. --write saves them to bank/kits/. They still have to pass the gate and Claude's review before dist/ ships them.
Nothing here judges looks: that is the gate's and the reviewer's job.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import glob
import random
from collections import Counter, defaultdict

from engine.poster import load_source_bank
from qa.eligibility import eligible
from qa.validate_kits import check_kit, cues

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# quote-length mix measured on 42 scraped quotes (Dec 2026), the same as qa/simulate.js
BUCKETS = [("1-3", 0.19, ["q01", "q02", "q03", "q04"]), ("4-8", 0.36, ["q05", "q06", "q07", "q08", "q09", "q10", "q11", "q12"]),
           ("9-12", 0.12, ["q13", "q14", "q15"]), ("13-16", 0.17, ["q16"]), ("17+", 0.16, ["q17", "q18", "q19", "q20", "q21"])]
RULES_PATH = os.path.join(ROOT, "bank", "atoms", "generator_rules.json")


def refused(k, rules):
    """the first learnt rule that refuses this kit, else None (bank/atoms/generator_rules.json)."""
    vals = {"layout": k["layout"], "hero": k["fonts"]["hero"], "emphasis": k["emphasis"], "palette": k["palette"],
            "background": k["background"], "align": k.get("align", "center")}
    for r in rules:
        ok = True
        for key, want in r["match"].items():
            if key == "palette_prefix":
                ok = k["palette"].startswith(want)
            else:
                ok = vals[key] in (want if isinstance(want, list) else [want])
            if not ok:
                break
        if ok:
            return r
    return None


SHAPE_KEYS = ("layout", "align", "zone", "anchor", "limits", "label", "default_label", "author", "support", "decor",
              "line_chars", "energy", "script_angle")


def family(kit, bank):
    tone = bank["backgrounds"][kit["background"]]["tone"]
    if kit["layout"] == "hero_support":
        return "H"
    if tone == "hot":
        return "M"
    if kit["layout"].startswith("editorial"):
        return "E" if kit["limits"]["hero_words"][0] >= 11 else "C"
    return "B" if tone == "dark" else "D"


def bucket_fit(kit, quotes):
    """share of each bucket's test quotes this kit takes (0 to 1 per bucket)."""
    return [sum(1 for q in qs if eligible(kit, quotes[q])[0]) / len(qs) for _, _, qs in BUCKETS]


def candidates(bank):
    global RULES
    global ZONE_CAPS
    RULES = json.load(open(RULES_PATH))["rules"]
    ZONE_CAPS = {k: v for k, v in json.load(open(RULES_PATH)).get("zone_caps", {}).items() if not k.startswith("_")}
    ig = [k for k in bank["kits"].values() if k.get("platform", "instagram") == "instagram"]
    shapes, seen = [], set()
    for k in ig:
        s = {key: copy.deepcopy(k[key]) for key in SHAPE_KEYS if key in k}
        s["support_font"] = k["fonts"].get("support")
        s["script_font"] = k["fonts"].get("script")
        sig = json.dumps(s, sort_keys=True)
        if sig not in seen:
            seen.add(sig)
            shapes.append(s)
    F, B, P, L = bank["fonts"], bank["backgrounds"], bank["palettes"], bank["layouts"]
    scripts = [f for f, v in F.items() if v["class"] == "script"]
    out = {}
    for s in shapes:
        lay = L[s["layout"]]
        for bid, bg in B.items():
            zones = list(bg["calm_zones"])
            zone = s.get("zone", "full") if s.get("zone", "full") in zones else zones[0]
            for pid, pal in P.items():
                if pal["tone"] != bg["tone"]:
                    continue
                for fid, f in F.items():
                    if f["class"] not in lay["font_classes"]:
                        continue
                    for em in lay["emphasis"]:
                        k = {key: copy.deepcopy(v) for key, v in s.items() if key not in ("support_font", "script_font")}
                        k.update(platform="instagram", background=bid, palette=pid, zone=zone, emphasis=em,
                                 themes=list(bg["themes"]) if bg.get("themes") else ["universal"], seeds=[11, 23, 37])
                        if zone != s.get("zone", "full"):
                            k["anchor"] = "top" if zone == "top" else "bottom" if zone == "bottom" else "center"
                        k["fonts"] = {"hero": fid}
                        if s["layout"] == "hero_support":
                            k["fonts"]["support"] = s.get("support_font") or "inter"
                        if em == "script":
                            k["fonts"]["script"] = s.get("script_font") or scripts[0]
                        if lay["energy"] == "loud" or em == "bar":
                            k["decor"] = [d for d in k.get("decor", []) if d != "glyph"]
                        if "paint_line" in k.get("decor", []) and bg["tone"] == "light":
                            k["decor"] = [d for d in k["decor"] if d != "paint_line"]
                        cap = ZONE_CAPS.get(k["layout"]) if k.get("zone", "full") in ("top", "bottom") else None
                        if cap is not None:
                            lo, hi = k["limits"]["hero_words"]
                            if lo > cap:
                                continue
                            k["limits"] = dict(k["limits"], hero_words=[lo, min(hi, cap)])
                        if check_kit(k, bank) or refused(k, RULES):
                            continue
                        out.setdefault(cues(k), k)
    return list(out.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=100)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--backgrounds", default="", help="comma list: only make kits on these backgrounds (a new batch of backgrounds)")
    a = ap.parse_args()
    bank = load_source_bank()
    quotes = {q["id"]: q for q in json.load(open(os.path.join(ROOT, "qa", "stress_quotes.json")))["instagram"]}
    ig = [k for k in bank["kits"].values() if k.get("platform", "instagram") == "instagram"]
    # R13 index: two kits look alike when they share 4 or 5 of the 5 cues, so a candidate is blocked when one of its
    # five 4-cue projections is already taken.
    taken = [set() for _ in range(5)]
    proj = lambda c: [tuple(x for j, x in enumerate(c) if j != i) for i in range(5)]

    def take(c):
        for i, t in enumerate(proj(c)):
            taken[i].add(t)

    def blocked(c):
        return any(t in taken[i] for i, t in enumerate(proj(c)))

    for k in ig:
        take(cues(k))
    supply = [0.0] * len(BUCKETS)
    for k in ig:
        for i, x in enumerate(bucket_fit(k, quotes)):
            supply[i] += x
    use = Counter()
    for k in ig:
        use.update([("bg", k["background"]), ("font", k["fonts"]["hero"]), ("pal", k["palette"]), ("lay", k["layout"])])
    # What earlier batches taught (reviews/batches/batch_*_report.json): a part whose kits failed the gate or the
    # review, or whose renders often got INSTA-6's small-letter tip, is chosen less. Laplace-smoothed, so a part with
    # no history counts as fine.
    hist = defaultdict(lambda: [0, 0, 0, 0])
    for f in sorted(glob.glob(os.path.join(ROOT, "reviews", "batches", "batch_*_report.json"))):
        for part, v in json.load(open(f))["parts"].items():
            h = hist[part]
            h[0] += v["proposed"]; h[1] += v["approved"]; h[2] += v.get("renders", 0); h[3] += v.get("small_letters", 0)

    def quality(k):
        q = 1.0
        for key, val in (("layout", k["layout"]), ("background", k["background"]), ("palette", k["palette"]),
                         ("hero", k["fonts"]["hero"])):
            h = hist[f"{key}:{val}"]
            q *= (h[1] + 1) / (h[0] + 1)                      # survival through gate and review
            q *= 1 - 0.5 * (h[3] / h[2] if h[2] else 0.0)     # small letters on a phone
        return q

    cands = candidates(bank)
    if a.backgrounds:
        only_bg = set(a.backgrounds.split(","))
        assert only_bg <= set(bank["backgrounds"]), f"unknown backgrounds: {only_bg - set(bank['backgrounds'])}"
        cands = [k for k in cands if k["background"] in only_bg]
    random.Random(a.seed).shuffle(cands)
    fits = {id(k): bucket_fit(k, quotes) for k in cands}
    qual = {id(k): quality(k) for k in cands}
    print(f"{len(cands)} valid candidates; supply per bucket now: " + ", ".join(f"{n} {s:.1f}" for (n, _, _), s in zip(BUCKETS, supply)))
    picked = []
    next_no = Counter()
    used_ids = [k["id"] for k in bank["kits"].values()]
    for f in glob.glob(os.path.join(ROOT, "reviews", "batches", "batch_*.json")):   # ids of refused kits stay retired
        used_ids += [r["id"] for r in json.load(open(f)).get("kits", [])]
    for kid in used_ids:
        letter, num = kid[0], kid[1:]
        if num.isdigit():
            next_no[letter] = max(next_no[letter], int(num))
    batch_layouts = Counter()
    while len(picked) < a.count:
        need = [p / max(0.5, s) for (_, p, _), s in zip(BUCKETS, supply)]   # demand per kit that can take it
        best, best_score = None, -1.0
        for k in cands:
            if blocked(cues(k)):
                continue
            if batch_layouts[k["layout"]] >= max(10, 0.3 * a.count):   # batch 2 review: too many marker kits look alike
                continue
            f = fits[id(k)]
            if not any(f):
                continue
            score = sum(x * n for x, n in zip(f, need)) * qual[id(k)]
            score /= 1 + 0.15 * (use[("bg", k["background"])] + use[("font", k["fonts"]["hero"])]
                                  + use[("pal", k["palette"])] + 0.5 * use[("lay", k["layout"])])
            if score > best_score:
                best, best_score = k, score
        if best is None:
            break
        orig = best
        fam = family(best, bank)
        next_no[fam] += 1
        best = dict(best, id=f"{fam}{next_no[fam]:02d}", family=fam,
                    name=f"{best['layout'].replace('_', ' ')}, {best['background'].replace('_', ' ')}, "
                         f"{bank['fonts'][best['fonts']['hero']]['name']}, {best['palette'].replace('_', ' ')}")
        picked.append(best)
        take(cues(best))
        batch_layouts[best["layout"]] += 1
        for i, x in enumerate(fits[id(orig)]):
            supply[i] += x
        use.update([("bg", best["background"]), ("font", best["fonts"]["hero"]), ("pal", best["palette"]), ("lay", best["layout"])])
        cands = [k for k in cands if not blocked(cues(k))]
    print(f"picked {len(picked)}; supply per bucket after: " + ", ".join(f"{n} {s:.1f}" for (n, _, _), s in zip(BUCKETS, supply)))
    print("by family:", dict(Counter(k["family"] for k in picked)), "| layouts:", dict(Counter(k["layout"] for k in picked)))
    if a.write:
        order = ["id", "name", "family", "energy", "platform", "layout", "background", "zone", "anchor", "palette", "fonts",
                 "emphasis", "decor", "label", "default_label", "author", "support", "themes", "seeds", "align",
                 "line_chars", "script_angle", "limits"]
        for k in picked:
            k = {key: k[key] for key in order if key in k}
            with open(os.path.join(ROOT, "bank", "kits", f"{k['id']}.json"), "w") as fh:
                json.dump(k, fh, indent=1, ensure_ascii=False)
                fh.write("\n")
        print("written:", " ".join(k["id"] for k in picked))
        # Fit each new kit's word limit to the letter size it really gives (qa/trim_limits.py, learnt in batch 5):
        # a kit whose long quotes fall under INSTA-6's small-letter tip line takes only shorter quotes; a kit that
        # keeps fewer than 3 test quotes is removed before the gate.
        from qa.trim_limits import fit, SOFT_FLOOR
        bank = load_source_bank()
        qlist = list(quotes.values())
        trimmed, dropped = [], []
        for k in picked:
            r = fit(bank, k["id"], qlist)
            path = os.path.join(ROOT, "bank", "kits", f"{k['id']}.json")
            if r["action"] == "drop":
                os.remove(path)
                dropped.append(k["id"])
            elif r["action"] == "trim":
                kk = json.load(open(path))
                kk["limits"]["hero_words"] = r["hero_words"]
                with open(path, "w") as fh:
                    json.dump(kk, fh, indent=1, ensure_ascii=False)
                    fh.write("\n")
                trimmed.append(f"{k['id']} {r['was'][1]}->{r['hero_words'][1]}")
        print(f"fitted to {SOFT_FLOOR} px letters: {len(trimmed)} trimmed ({', '.join(trimmed)}); "
              f"{len(dropped)} removed ({' '.join(dropped)})")


if __name__ == "__main__":
    main()
