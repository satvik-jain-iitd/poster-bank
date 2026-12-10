"""review.py - records the visual review (done by looking at qa/out/review_page_*.jpg) with each kit's fingerprint.
A kit whose fingerprint changes later (kit, atoms or engine edited) drops out of dist/ until it is reviewed again.
    python3 -m qa.review"""
from __future__ import annotations

import json
import os
import time

from qa.build import engine_sha, fingerprint
from engine.poster import load_source_bank

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Claude's verdicts after looking at every contact sheet, 10 Dec 2026
VERDICTS = {
    "B01": ("approve", "Strong. Paint line now clears the bar."),
    "B02": ("approve", "Single words were too small at 0.25 of the width; raised the cap to 0.30."),
    "B03": ("approve", ""),
    "B04": ("approve", "Long keywords (UNCOMFORTABLE) still read; small lines tracked wide."),
    "B05": ("approve", "Marker phrase sits well under the caps."),
    "B06": ("approve", "Second look: switched to Oswald so it no longer looks like B01 (rule R13). A lone WHEN line on one 7-word quote; acceptable."),
    "B07": ("approve", "Limited to 10 words: 12-word quotes could not break cleanly."),
    "B08": ("approve", "Second look: moved to cream with a rust bar so it no longer looks like B03 (rule R13)."),
    "C01": ("approve", "Best calm kit. Accent on light deepened to #A3361A for the shadow stripes."),
    "C02": ("approve", ""),
    "C03": ("approve", ""),
    "C04": ("approve", ""),
    "C05": ("approve", "Hero cap raised to 0.13 of the width; second look: emphasis may now sit in the support line (Habit)."),
    "C06": ("approve", "Limited to 10 words: long quotes looked cramped above the orb."),
    "C07": ("approve", "Safe kit: handles 4 to 16 words, support and author."),
    "C08": ("approve", "Tally wall only for repetition and habit themes; support-line emphasis checked."),
    "C09": ("approve", ""),
    "C10": ("approve", "Thin serif, elegant; support-line emphasis checked."),
    "C11": ("approve", ""),
    "D01": ("approve", ""),
    "D02": ("approve", "Second look: Bricolage Grotesque replaces Archivo Black so it no longer looks like D01 (rule R13)."),
    "D03": ("approve", ""),
    "D04": ("approve", "Keywords up to 10 letters in Archivo Black."),
    "D05": ("approve", ""),
    "L01": ("approve", "Centred after review; a top-anchored hook left 60% empty."),
    "L02": ("approve", "Centred after review."),
    "M01": ("approve", "Black bar with cream text: cream on orange is only 3.3:1, so hot kits emphasise with a bar."),
    "M02": ("approve", ""),
    "M03": ("approve", "Texture made of light specks so black small text keeps 4.5:1."),
    "M04": ("approve", ""),
    "M05": ("approve", "Marked loud: the saturated colour carries it."),
    # 10 Dec 2026, round 3: hero_support opened to heavy and condensed-caps heroes (energy both). C05, C08, C10 re-checked:
    # unchanged renders, energy now set on the kit (calm).
    "H01": ("approve", "Archivo Black on grunge: strong, support line reads at phone size."),
    "H02": ("approve", "Anton on hot paper. Support emphasis is bold black (accent_small), hero emphasis cream."),
    "H03": ("approve", "Bricolage on hot grunge; close to H02 in colour, the typeface keeps them apart."),
    "H04": ("approve", "Text sits low, clear of the orb."),
    "H05": ("approve", "Text sits high, clear of the orb."),
    "E01": ("approve", "Long quotes (11 to 22 words) at 22 characters a line; 21 words still fit above the handle."),
    "E02": ("approve", "Centred long quote, text high, orb low."),
    "E03": ("approve", "Playfair italic emphasis on plaster; calm and readable at 21 words."),
    "E04": ("approve", "Cream emphasis on orange is large text only (3.3:1, passes the 3:1 large-text rule)."),
}


def main():
    bank = load_source_bank()
    esha = engine_sha()
    out = {"reviewer": "Claude", "date": time.strftime("%Y-%m-%d"), "engine_sha": esha[:16],
           "method": "looked at every contact sheet in qa/out (4 test quotes per kit) after the gate passed", "kits": {}}
    for kid, kit in bank["kits"].items():
        v, note = VERDICTS.get(kid, ("pending", "not reviewed"))
        out["kits"][kid] = {"verdict": v, "note": note, "fingerprint": fingerprint(kit, bank, esha)}
    n = len([f for f in os.listdir(os.path.join(ROOT, "reviews")) if f.endswith(".json")]) + 1
    path = os.path.join(ROOT, "reviews", f"{out['date']}_r{n}.json")
    json.dump(out, open(path, "w"), indent=1)
    print("review written:", path, sum(1 for k in out["kits"].values() if k["verdict"] == "approve"), "approved")


if __name__ == "__main__":
    main()
