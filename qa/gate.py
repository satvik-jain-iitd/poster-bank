"""gate.py - the QA gate. Nothing reaches dist/ without passing it.

For every kit: refuse it if it breaks a rule; render it with every test quote it promises to handle, on every
background seed it may use; run every check; it passes only if ALL of them pass (and it handled at least 3 quotes).
Writes a contact sheet per kit and review pages for the visual review, plus qa/out/gate_report.json.

    python3 -m qa.gate            # full gate
    python3 -m qa.gate B01 C08    # some kits only
"""
from __future__ import annotations

import json
import os
import sys
import time

from PIL import Image, ImageDraw

from engine import fonts
from engine.poster import load_source_bank, make_poster
from qa.eligibility import eligible, words
from qa.validate_kits import check_kit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "qa", "out")
MIN_QUOTES = 3


def thumb(img, w=300):
    return img.resize((w, int(w * img.height / img.width)), Image.LANCZOS)


def sheet(kit, renders):
    tw, th = 300, 375
    s = Image.new("RGB", (tw * 4 + 50, th + 46), (34, 34, 34))
    d = ImageDraw.Draw(s)
    f = fonts.load("inter", 20, weight=600)
    d.text((10, 10), f"{kit['id']}  {kit['name']}  ·  {kit['layout']} / {kit['background']} / "
                     f"{'+'.join(kit['fonts'].values())} / {kit['emphasis']}", font=f, fill=(235, 235, 235))
    for i, (qid, img) in enumerate(renders[:4]):
        s.paste(thumb(img, tw), (10 + i * (tw + 10), 40))
    return s


def main(only=None):
    os.makedirs(os.path.join(OUT, "sheets"), exist_ok=True)
    bank = load_source_bank()
    quotes = json.load(open(os.path.join(ROOT, "qa", "stress_quotes.json")))
    from qa.build import engine_sha, fingerprint   # here, not at the top: qa.build imports this module
    esha = engine_sha()
    report, t0 = {"kits": {}, "built": time.strftime("%Y-%m-%d %H:%M")}, time.time()
    old_path = os.path.join(OUT, "gate_report.json")
    if only and os.path.exists(old_path):
        # a partial run updates the last report; each entry carries the kit's fingerprint, so a stale one is visible
        old = json.load(open(old_path))
        report["kits"] = {k: v for k, v in old.get("kits", {}).items() if k in bank["kits"] and k not in only}
    for kid, kit in bank["kits"].items():
        if only and kid not in only:
            continue
        r = {"rules": check_kit(kit, bank), "in_range": [], "failures": [], "renders": 0, "min_contrast": 99,
             "fingerprint": fingerprint(kit, bank, esha)}
        qs = quotes["linkedin" if kit.get("platform") == "linkedin" else "instagram"]
        sample = []
        if not r["rules"]:
            for q in qs:
                ok, why = eligible(kit, q)
                if not ok:
                    continue
                r["in_range"].append(q["id"])
                for seed in kit["seeds"]:
                    img, rep = make_poster(bank, kid, q, seed)
                    r["renders"] += 1
                    if not rep["ok"]:
                        r["failures"].append({"quote": q["id"], "seed": seed, "errors": rep["errors"]})
                    else:
                        r["min_contrast"] = min(r["min_contrast"], rep["metrics"]["min_contrast"])
                        if seed == kit["seeds"][0]:
                            sample.append((q["id"], img, len(words(q.get("hero") or q.get("hook")))))
        r["pass"] = not r["rules"] and not r["failures"] and len(r["in_range"]) >= MIN_QUOTES
        if sample:
            sample.sort(key=lambda x: x[2])
            pick = [sample[0], sample[-1]] + [x for x in sample[1:-1]][:: max(1, len(sample) // 3)]
            seen, chosen = set(), []
            for x in pick:
                if x[0] not in seen:
                    seen.add(x[0])
                    chosen.append((x[0], x[1]))
            sheet(kit, chosen[:4]).save(os.path.join(OUT, "sheets", f"{kid}.jpg"), quality=86)
            r["sheet_quotes"] = [c[0] for c in chosen[:4]]
        report["kits"][kid] = r
        print(f"{'PASS' if r['pass'] else 'FAIL'} {kid:4} quotes {len(r['in_range']):2} renders {r['renders']:3}"
              + (f"  first failure: {r['failures'][0]['quote']} {r['failures'][0]['errors'][:1]}" if r["failures"] else "")
              + (f"  rules: {r['rules']}" if r["rules"] else ""))
    report["seconds"] = round(time.time() - t0, 1)
    report["passed"] = sorted(k for k, v in report["kits"].items() if v["pass"])
    json.dump(report, open(os.path.join(OUT, "gate_report.json"), "w"), indent=1)
    # review pages: 5 kits per page
    ids = [k for k in report["kits"] if (not only or k in only) and os.path.exists(os.path.join(OUT, "sheets", f"{k}.jpg"))]
    for p in range(0, len(ids), 5):
        imgs = [Image.open(os.path.join(OUT, "sheets", f"{k}.jpg")) for k in ids[p:p + 5]]
        page = Image.new("RGB", (imgs[0].width, sum(i.height for i in imgs)), (20, 20, 20))
        y = 0
        for im in imgs:
            page.paste(im, (0, y))
            y += im.height
        page.save(os.path.join(OUT, f"review_page_{p // 5 + 1}.jpg"), quality=84)
    print(f"{len(report['passed'])} of {len(report['kits'])} kits pass, {report['seconds']} s")
    return report


if __name__ == "__main__":
    main(set(sys.argv[1:]) or None)
