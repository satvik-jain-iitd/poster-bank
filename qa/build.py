"""build.py - builds dist/ from the source bank. Refuses to ship anything the gate or the review did not approve.

    python3 -m qa.build            # run the gate, then build dist/
    python3 -m qa.build --check    # CI: rebuild in memory and fail if dist/bank.json differs from what is committed

A kit reaches dist/ only if (1) it follows every rule, (2) it passed the gate on every quote and seed it promises,
and (3) the latest review approved it with the same fingerprint (kit + its atoms + engine code). Change any of
those and the kit drops out until it is reviewed again.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import os
import shutil
import sys
import time

from engine import ENGINE_VERSION
from engine.poster import load_source_bank
from qa import gate
from qa.eligibility import eligible

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
BANK_VERSION = "1.10.0"
ROTATION = {"no_repeat_kit_posts": 14, "no_font_in_last_posts": 3, "max_family_in_7_days": 3, "no_background_in_last_posts": 3,
            "never_calm_in_a_row": 2, "never_loud_in_a_row": 3}
SAFE_KITS = {"instagram": ["C07", "C01", "B02"], "linkedin": ["L01"]}


def sha(data) -> str:
    return hashlib.sha256(data if isinstance(data, bytes) else json.dumps(data, sort_keys=True).encode()).hexdigest()


def engine_sha() -> str:
    h = hashlib.sha256()
    edir = os.path.join(ROOT, "engine")
    for f in sorted(os.listdir(edir)):
        if f.endswith(".py"):
            h.update(open(os.path.join(edir, f), "rb").read())
    return h.hexdigest()


def fingerprint(kit, bank, esha) -> str:
    """everything that changes how a kit looks: the kit, its background, palette, layout, fonts, and the engine."""
    parts = {"kit": kit, "bg": bank["backgrounds"][kit["background"]], "palette": bank["palettes"][kit["palette"]],
             "layout": bank["layouts"][kit["layout"]], "fonts": {f: bank["fonts"][f] for f in kit["fonts"].values()},
             "engine": esha}
    return sha(parts)[:16]


def latest_review():
    rdir = os.path.join(ROOT, "reviews")
    # dated review rounds only (2026-12-10_r7.json); verdicts_generated.json is merged into them by qa/review.py
    # sort by date, then by round number as a number (r10 comes after r9, not before r2)
    def order(f):
        m = re.match(r"(\d{4}-\d{2}-\d{2})_r(\d+)\.json$", f)
        return (m.group(1), int(m.group(2))) if m else (f[:10], 0)
    files = sorted((f for f in os.listdir(rdir) if f.endswith(".json") and f[:4].isdigit()), key=order)
    if not files:
        return None, {}
    return files[-1], json.load(open(os.path.join(rdir, files[-1])))


def assemble(report, bank):
    esha = engine_sha()
    review_file, review = latest_review()
    kits, excluded = {}, {}
    for kid, kit in bank["kits"].items():
        g = report["kits"].get(kid)
        rv = (review.get("kits") or {}).get(kid)
        fp = fingerprint(kit, bank, esha)
        if not g or not g["pass"]:
            excluded[kid] = "did not pass the gate"
            continue
        if not rv or rv.get("verdict") != "approve":
            excluded[kid] = "not approved in review"
            continue
        if rv.get("fingerprint") != fp:
            excluded[kid] = "changed since review: needs a new look"
            continue
        k = dict(kit)
        k["energy"] = kit.get("energy") or bank["layouts"][kit["layout"]]["energy"]
        k["tone"] = bank["palettes"][kit["palette"]]["tone"]
        k["verified"] = {"test_quotes": len(g["in_range"]), "renders": g["renders"],
                         "min_contrast": g["min_contrast"], "fingerprint": fp}
        k["preview"] = f"previews/{kid}.jpg"
        kits[kid] = k
    fonts = {fid: dict(f, url="https://raw.githubusercontent.com/google/fonts/main/" + f["src"],
                       url_italic=("https://raw.githubusercontent.com/google/fonts/main/" + f["src_italic"]) if f.get("src_italic") else None)
             for fid, f in bank["fonts"].items()}
    out = {"schema": 1, "version": BANK_VERSION, "engine_version": ENGINE_VERSION, "engine_sha": esha[:16],
           "brand": bank["brand"], "rotation": ROTATION,
           "safe_kits": {p: [k for k in v if k in kits] for p, v in SAFE_KITS.items()},
           "vocab": bank["vocab"], "fonts": fonts, "palettes": bank["palettes"], "backgrounds": bank["backgrounds"],
           "layouts": bank["layouts"], "kits": kits, "review": review_file}
    return out, excluded


def kits_csv(out) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "name", "platform", "family", "energy", "tone", "layout", "background", "palette", "hero_font",
                "other_fonts", "emphasis", "themes", "hero_words_min", "hero_words_max", "support_words", "author",
                "emphasis_need", "seeds", "test_quotes", "min_contrast", "preview"])
    for k in out["kits"].values():
        lim = k["limits"]
        w.writerow([k["id"], k["name"], k.get("platform", "instagram"), k["family"], k["energy"], k["tone"], k["layout"],
                    k["background"], k["palette"], k["fonts"]["hero"],
                    "+".join(v for r, v in k["fonts"].items() if r != "hero"), k["emphasis"], "|".join(k["themes"]),
                    lim["hero_words"][0], lim["hero_words"][1],
                    "-".join(map(str, lim["support_words"])) if lim.get("support_words") else "",
                    "yes" if lim.get("author") else "no", lim.get("emphasis", "phrase"),
                    "|".join(map(str, k["seeds"])), k["verified"]["test_quotes"], k["verified"]["min_contrast"],
                    k["preview"]])
    return buf.getvalue()


def eligibility_fixture(bank):
    quotes = json.load(open(os.path.join(ROOT, "qa", "stress_quotes.json")))
    rows = []
    for kid, kit in bank["kits"].items():
        qs = quotes["linkedin" if kit.get("platform") == "linkedin" else "instagram"]
        for q in qs:
            ok, why = eligible(kit, q)
            rows.append({"kit": kid, "quote": q["id"], "eligible": ok, "why": why})
    return rows


def stable(out):
    return {k: v for k, v in out.items()}


def fresh_gate_report(bank):
    """the last gate report, with the gate rerun only for kits whose fingerprint changed or that it does not hold.
    The test quotes are not in the fingerprint: when qa/stress_quotes.json is newer than the report, rerun all."""
    path = os.path.join(ROOT, "qa", "out", "gate_report.json")
    if not os.path.exists(path) or os.path.getmtime(os.path.join(ROOT, "qa", "stress_quotes.json")) > os.path.getmtime(path):
        return None
    rep, esha = json.load(open(path)), engine_sha()
    stale = [k for k, kit in bank["kits"].items()
             if rep["kits"].get(k, {}).get("fingerprint") != fingerprint(kit, bank, esha)]
    return gate.main(set(stale)) if stale else rep


def main(check=False, reuse=False):
    bank = load_source_bank()
    report = (fresh_gate_report(bank) if reuse else None) or gate.main()
    out, excluded = assemble(report, bank)
    text = json.dumps(stable(out), indent=1, ensure_ascii=False, sort_keys=True)
    if check:
        committed = open(os.path.join(DIST, "bank.json")).read()
        if committed != text:
            print("FAIL: dist/bank.json is not what the source + gate + review produce. Run python3 -m qa.build")
            # say where, so a difference between machines (fonts, library versions) can be found from the CI log
            old, new = json.loads(committed), json.loads(text)
            top = sorted(k for k in set(old) | set(new) if k != "kits" and old.get(k) != new.get(k))
            kits = sorted(k for k in set(old["kits"]) | set(new["kits"]) if old["kits"].get(k) != new["kits"].get(k))
            print("differs at:", top, f"and {len(kits)} kits:", kits[:30])
            for k in kits[:5]:
                a, b = old["kits"].get(k) or {}, new["kits"].get(k) or {}
                print(" ", k, {f: (a.get(f), b.get(f)) for f in set(a) | set(b) if a.get(f) != b.get(f)})
            return 1
        print("dist/bank.json matches the source, the gate and the review")
        return 0
    if excluded:
        print("excluded:", json.dumps(excluded, indent=1))
    if os.path.exists(DIST):
        shutil.rmtree(DIST)
    os.makedirs(os.path.join(DIST, "previews"))
    open(os.path.join(DIST, "bank.json"), "w").write(text)
    open(os.path.join(DIST, "kits.csv"), "w").write(kits_csv(out))
    for kid in out["kits"]:
        shutil.copy(os.path.join(ROOT, "qa", "out", "sheets", f"{kid}.jpg"), os.path.join(DIST, "previews", f"{kid}.jpg"))
    shutil.copy(os.path.join(ROOT, "selector", "selector.js"), os.path.join(DIST, "selector.js"))
    shutil.copy(os.path.join(ROOT, "selector", "copy_check.js"), os.path.join(DIST, "copy_check.js"))
    json.dump(eligibility_fixture(bank), open(os.path.join(ROOT, "selector", "eligibility_fixture.json"), "w"), indent=0)
    manifest = {"version": out["version"], "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "gate": "PASS", "kits": len(out["kits"]),
                "kits_by_platform": {p: sum(1 for k in out["kits"].values() if k.get("platform", "instagram") == p)
                                     for p in ("instagram", "linkedin")},
                "renders_checked": report and sum(v["renders"] for v in report["kits"].values()),
                "excluded": excluded, "engine_version": out["engine_version"], "engine_sha": out["engine_sha"],
                "review": out["review"], "bank_sha256": sha(text.encode())}
    json.dump(manifest, open(os.path.join(DIST, "manifest.json"), "w"), indent=1)
    print(f"dist built: {len(out['kits'])} kits, version {out['version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(check="--check" in sys.argv, reuse="--reuse-gate" in sys.argv))
