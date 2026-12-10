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
    "B04": ("approve", "Engine 1.1.0: small lines grown to 49 px caps (they hold most words), tracking 0.12; keyword still dominant."),
    "B05": ("approve", "Marker phrase sits well under the caps."),
    "B06": ("approve", "Second look: switched to Oswald so it no longer looks like B01 (rule R13). A lone WHEN line on one 7-word quote; acceptable."),
    "B07": ("approve", "Limited to 10 words: 12-word quotes could not break cleanly."),
    "B08": ("approve", "Cream with a rust bar (R13). Engine 1.1.0: small lines at 49 px caps."),
    "C01": ("approve", "Best calm kit. Light accent now #7A2410: the 4.5:1 rule holds on the darkest shadow stripe."),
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
    "D04": ("approve", "Keywords up to 10 letters in Archivo Black; small lines at 49 px caps."),
    "D05": ("approve", ""),
    "L01": ("approve", "Centred after review; a top-anchored hook left 60% empty."),
    "L02": ("approve", "Centred after review."),
    "M01": ("approve", "Black bar with cream text: cream on orange is only 3.3:1, so hot kits emphasise with a bar."),
    "M02": ("approve", "Script word now black: cream script on orange was 3.5:1."),
    "M03": ("approve", "Light-speck texture keeps black small text at 4.5:1; small lines at 49 px caps."),
    "M04": ("approve", "Emphasis in a black mark with cream words (4.5:1 rule)."),
    "M05": ("approve", "Marked loud. Emphasis in a black mark; the mark covers descenders and keeps clear of the next line."),
    # 10 Dec 2026, round 3: hero_support opened to heavy and condensed-caps heroes (energy both). C05, C08, C10 re-checked:
    # unchanged renders, energy now set on the kit (calm).
    "H01": ("approve", "Archivo Black on grunge: strong, support line reads at phone size."),
    "H02": ("approve", "Anton on hot paper. Support emphasis bold black, hero emphasis in a black mark."),
    "H03": ("approve", "Bricolage on hot grunge; close to H02 in colour, the typeface keeps them apart."),
    "H04": ("approve", "Text sits low, clear of the orb."),
    "H05": ("approve", "Text sits high, clear of the orb."),
    # 10 Dec 2026, round 4, engine 1.1.0 (INSTA-6 picture rules): 4.5:1 for every word, quote letters 49 px caps (median
    # line), design facts in the report. Light accent #7A2410, dark accent #FF8A4C, hot emphasis in a black mark.
    # Looked at all 8 contact sheets again: every kit approved; hero_support takes one more hero line before growing
    # the support, keyword_spotlight's small lines are bigger, marks checked close up.
    # 10 Dec 2026, round 5: four new backgrounds made from existing kinds (params only, engine unchanged): navy_grunge,
    # orb_ember_dark, window_dusk, stone_paper. Six kits on them, each sheet looked at: all approved.
    "B09": ("approve", "Navy grunge with the orange bar: same energy as B01, new colour; Bebas keeps it apart from B03."),
    "B10": ("approve", "Ember orb low right on near-black; text high and clear of the glow."),
    "C12": ("approve", "Fraunces centred on navy; orange accent reads well."),
    "C13": ("approve", "Dusk window light behind Playfair italic; stripes stay soft behind the words."),
    "D06": ("approve", "Cool stone paper with a rust Anton keyword; small lines at 49 px caps."),
    "H07": ("approve", "DM Serif hero and support on stone; universal themes, calm."),
    "E01": ("approve", "Long quotes (11 to 22 words) at 22 characters a line; 21 words still fit above the handle."),
    "E02": ("approve", "Centred long quote, text high, orb low."),
    "E03": ("approve", "Playfair italic emphasis on plaster; calm and readable at 21 words."),
    "E04": ("approve", "Emphasis in a black mark: cream on orange is 3.5:1 and INSTA-6 wants 4.5:1 for every text."),
}


def generated_verdicts():
    """verdicts for kits made by qa/generate_kits.py, kept in reviews/verdicts_generated.json (one line per kit)."""
    path = os.path.join(ROOT, "reviews", "verdicts_generated.json")
    if not os.path.exists(path):
        return {}
    return {k: tuple(v) for k, v in json.load(open(path))["verdicts"].items()}


def main():
    VERDICTS.update({k: v for k, v in generated_verdicts().items() if k not in VERDICTS})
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
