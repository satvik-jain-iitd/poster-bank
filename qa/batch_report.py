"""batch_report.py - the quality scorecard of one generated batch, so the next batch can be made better.

    python3 -m qa.batch_report 1            (reads reviews/batches/batch_01.json, writes batch_01_report.json)

It measures four things:
  1. yield: proposed kits that passed the gate, and that passed Claude's review;
  2. the audit: two renders of every approved kit go through INSTA-6's own checks (a local copy of the auditor, found
     through the AUDITOR_DIR environment variable; the copy is not part of this repo), with the design facts and a
     plain caption, so only the picture can fail. Picture faults and picture tips are counted;
  3. design numbers: letter height, share of the poster covered by words, weakest contrast;
  4. part reliability: for every font, background, palette and layout, the share of its proposed kits that survived.
     qa/generate_kits.py reads it and favours the parts that work.
A batch is good when the yield is at least 85%, no approved kit has a picture fault, and at most 60% of the renders
get the "small letters" tip (the hand-made kits score 0.625). When a batch misses that, add a rule to bank/atoms/generator_rules.json before the next.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import defaultdict
from statistics import median

from engine.poster import load_source_bank, make_poster
from qa.eligibility import eligible

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# small_letter_tip_share: renders whose letters fall under INSTA-6's phone tip line (24 px on a 390 px phone).
# Hand-made kits (batch 0): 0.0. Until batch 5 this counted every VIS-C12 tip (0.625 for batch 0), which mostly
# means a short quote in a small block of big letters - now reported apart as small_block_tip_share.
TARGET = {"yield": 0.85, "picture_faults": 0, "small_letter_tip_share": 0.05}


def caption_for(quote):
    """a plain caption that passes INSTA-6's caption rules, so the audit judges the picture only."""
    words = [w.strip(".,!?;:'\"’").lower() for w in quote.split()]
    key = next((w for w in words if len(w) >= 4), words[0] if words else "habit")
    return (f"I come back to this one on slow days.\nWe can start with 10 minutes before work, one {key} at a time.\n"
            "Send this to a friend who is working on the same habit we are.\n\n#discipline #habits #mindset")


def small_letters(r):
    """True when INSTA-6's VIS-C12 tip is about the letters (under the phone tip line), not a small block."""
    return "VIS-C12" in r["tips"] and bool((r.get("c12") or {}).get("letters_small"))


def audit(kits, bank, quotes, out_dir):
    adir = os.environ.get("AUDITOR_DIR", "")
    if not adir or not os.path.exists(os.path.join(adir, "audit.js")):
        return None
    jobs = []
    for k in kits:
        inr = [q for q in quotes if eligible(bank["kits"][k], q)[0]]
        # the two ends of the kit's range: the shortest quote (small block) and the longest (small letters).
        # Until batch 5 the second render was the middle quote, which never showed the long-quote shrink.
        for q in [inr[0], inr[-1]] if len(inr) > 1 else inr:
            img, rep = make_poster(bank, k, q, 11)
            if img is None or not rep.get("ok"):
                continue
            base = os.path.join(out_dir, f"{k}_{q['id']}")
            img.save(base + ".jpg", quality=92)
            json.dump(rep["design"], open(base + ".design.json", "w"))
            text = q["hero"] + (" " + q["support"] if q.get("support") else "")
            jobs.append({"kit": k, "q": q["id"], "jpg": base + ".jpg", "design": base + ".design.json", "quote": text,
                         "caption": caption_for(text), "emph": q.get("emphasis_candidates", [])})
    jf = os.path.join(out_dir, "jobs.json")
    json.dump(jobs, open(jf, "w"))
    runner = os.path.join(ROOT, "tools", "audit_renders.js")
    res = subprocess.run(["node", runner, jf], capture_output=True, text=True, env=dict(os.environ, AUDITOR_DIR=adir))
    if res.returncode:
        print(res.stderr[-800:], file=sys.stderr)
        return None
    return json.loads(res.stdout)


def main():
    n = int(sys.argv[1])
    rec = json.load(open(os.path.join(ROOT, "reviews", "batches", f"batch_{n:02d}.json")))
    bank = load_source_bank()
    quotes = json.load(open(os.path.join(ROOT, "qa", "stress_quotes.json")))["instagram"]
    kits = rec["kits"]
    approved = [r["id"] for r in kits if r["outcome"] == "approved" and r["id"] in bank["kits"]]
    gate_pass = sum(r["outcome"] != "gate_fail" for r in kits)
    report = {"batch": n, "proposed": len(kits), "gate_pass": gate_pass, "approved": len(approved),
              "yield": round(len(approved) / max(1, len(kits)), 3)}
    # design numbers on one render each
    letters, cover, weakest = [], [], []
    for k in approved:
        q = next((q for q in quotes if eligible(bank["kits"][k], q)[0]), None)
        if not q:
            continue
        _, rep = make_poster(bank, k, q, 11)
        d = rep.get("design") or {}
        if d:
            letters.append(d["letter_px"])
            cover.append(d["block"][2] * d["block"][3] / (1080 * 1350))
            weakest.append(d["contrast_p5"])
    report["design"] = {"letter_px_median": median(letters) if letters else None,
                        "text_cover_median": round(median(cover), 3) if cover else None,
                        "contrast_p5_min": min(weakest) if weakest else None}
    out_dir = os.path.join("/tmp", f"batch_{n:02d}_audit")
    os.makedirs(out_dir, exist_ok=True)
    au = audit(approved, bank, quotes, out_dir)
    if au is not None:
        faults = [r for r in au if r["picture_fails"]]
        # VIS-C12 fires for two reasons; only letters under INSTA-6's phone tip line count as small letters.
        # (Since batch 5. Batches 1-4 were scored on all VIS-C12 tips, which also counts short quotes in a small
        # block with big letters - the auditor calls that "a low tip only".)
        small = [r for r in au if small_letters(r)]
        small_block = [r for r in au if "VIS-C12" in r["tips"] and r not in small]
        report["audit"] = {"renders": len(au), "verdict_ok": sum(r["verdict"] == "ok" for r in au),
                           "picture_faults": len(faults), "fault_kits": sorted({r["kit"] for r in faults}),
                           "small_letter_tip_share": round(len(small) / max(1, len(au)), 3),
                           "small_letter_kits": sorted({r["kit"] for r in small}),
                           "small_block_tip_share": round(len(small_block) / max(1, len(au)), 3),
                           "any_c12_tip_share": round((len(small) + len(small_block)) / max(1, len(au)), 3),
                           "tips": dict(sorted(((t, sum(t in r["tips"] for r in au)) for t in {t for r in au for t in r["tips"]}),
                                               key=lambda x: -x[1]))}
    parts = defaultdict(lambda: [0, 0, 0, 0])   # proposed, approved, audited renders, renders with the small-letter tip
    small_by_kit = defaultdict(lambda: [0, 0])
    for r in au or []:
        small_by_kit[r["kit"]][0] += 1
        small_by_kit[r["kit"]][1] += small_letters(r)
    for r in kits:
        for key in ("layout", "background", "palette", "hero"):
            p = parts[f"{key}:{r[key]}"]
            p[0] += 1
            p[1] += r["outcome"] == "approved"
            p[2] += small_by_kit[r["id"]][0]
            p[3] += small_by_kit[r["id"]][1]
    report["parts"] = {k: {"proposed": v[0], "approved": v[1], "renders": v[2], "small_letters": v[3]}
                       for k, v in sorted(parts.items())}
    report["weak_parts"] = sorted(k for k, v in parts.items() if v[0] >= 3 and v[1] / v[0] < 0.6)
    a = report.get("audit", {})
    report["good"] = (report["yield"] >= TARGET["yield"] and a.get("picture_faults", 0) <= TARGET["picture_faults"]
                      and a.get("small_letter_tip_share", 0) <= TARGET["small_letter_tip_share"])
    report["target"] = TARGET
    json.dump(report, open(os.path.join(ROOT, "reviews", "batches", f"batch_{n:02d}_report.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in report.items() if k != "parts"}, indent=1))


if __name__ == "__main__":
    main()
