"""poster.py - the single entry point: make_poster(bank, kit_id, copy, seed) -> (image, report).

The QA gate calls this for every kit and test quote; the Poster Studio calls the same function at runtime.
Because both use the same code and the same bank file, a kit that passed the gate draws the same way live.
"""
from __future__ import annotations

import functools
import json
import os

from PIL import ImageFilter

from . import ENGINE_VERSION, bg, checks, draw, filler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_source_bank(root: str = ROOT) -> dict:
    a = os.path.join(root, "bank", "atoms")
    rd = lambda n: {k: v for k, v in json.load(open(os.path.join(a, n))).items() if not k.startswith("_")}
    kits = {}
    kdir = os.path.join(root, "bank", "kits")
    for f in sorted(os.listdir(kdir)):
        if f.endswith(".json"):
            k = json.load(open(os.path.join(kdir, f)))
            kits[k["id"]] = k
    return {"brand": json.load(open(os.path.join(root, "bank", "brand.json"))), "fonts": rd("fonts.json"),
            "palettes": rd("palettes.json"), "backgrounds": rd("backgrounds.json"), "layouts": rd("layouts.json"),
            "vocab": rd("vocab.json"), "kits": kits}


def load_dist_bank(path: str) -> dict:
    return json.load(open(path))


@functools.lru_cache(maxsize=64)
def _background(recipe_json: str, seed: int):
    return bg.make_background(json.loads(recipe_json), seed)


def make_poster(bank: dict, kit_id: str, copy: dict, seed: int | None = None):
    kit = bank["kits"][kit_id]
    platform = kit.get("platform", "instagram")
    seeds = kit.get("seeds", [1])
    seed = seed if seed in seeds else seeds[0]
    report = {"kit": kit_id, "seed": seed, "engine": ENGINE_VERSION, "bank": bank.get("version", "source"),
              "ok": False, "errors": [], "warnings": []}
    # try the emphasis candidates in order: the first one this kit can use wins
    cands = [c for c in ([copy.get("emphasis")] + list(copy.get("emphasis_candidates") or [])) if c]
    p, reasons = None, []
    for cand in cands or [None]:
        c2 = dict(copy, emphasis=cand)
        try:
            p = filler.plan(kit, c2, bank)
            copy = c2
            break
        except filler.NoFit as e:
            reasons.append(f"{cand!r}: {e}")
    if p is None:
        report["errors"].append("nofit: " + " | ".join(reasons))
        return None, report
    report["emphasis"] = copy.get("emphasis")
    recipe = bank["backgrounds"][kit["background"]]
    base = _background(json.dumps(recipe, sort_keys=True), seed)
    grade = recipe.get("grade", {})
    decor_only = {"ops": [o for o in p["ops"] if o["type"] in ("paint_line", "glyph")], "pieces": []}
    behind, _ = draw.render(base, decor_only, seed)
    behind = bg.apply_grade(behind, grade, seed)
    # contrast is judged against the background colour, not single grain pixels: smooth the grain away first
    behind = behind.filter(ImageFilter.GaussianBlur(2.5))
    img, items = draw.render(base, p, seed)
    img = bg.apply_grade(img, grade, seed)
    errors, warnings, metrics = checks.run_all(kit, copy, p, items, behind, platform)
    report.update(errors=errors, warnings=warnings, metrics=metrics, ok=not errors)
    if platform == "instagram":
        report["design"] = checks.design_facts(kit, items, bank, metrics.get("letter_px"))
    return img, report
