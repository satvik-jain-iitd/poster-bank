"""python3 -m qa.test_engine - proves the safety nets catch what they claim to catch (each test is a red case)."""
import copy
import hashlib
import sys

from engine import checks, filler
from engine.breaker import break_words, find_span
from engine.poster import load_source_bank, make_poster
from qa.validate_kits import check_kit, near_duplicates

bank = load_source_bank()
passed = 0


def ok(cond, msg):
    global passed
    if not cond:
        print("FAIL:", msg)
        sys.exit(1)
    passed += 1


# 1 a kit with a dark palette on a light background is refused (R1)
k = copy.deepcopy(bank["kits"]["C02"]); k["palette"] = "dark"
ok(any(e.startswith("R1") for e in check_kit(k, bank)), "R1 tone mismatch not caught")
# 2 italic emphasis on a font with no italic is refused (R4)
k = copy.deepcopy(bank["kits"]["C02"]); k["fonts"]["hero"] = "fraunces"
ok(any(e.startswith("R4") for e in check_kit(k, bank)), "R4 italic without italic file not caught")
# 3 a look-alike kit is refused (R13)
b2 = copy.deepcopy(bank); clone = copy.deepcopy(bank["kits"]["B01"]); clone["id"] = "B99"; clone["decor"] = []
b2["kits"]["B99"] = clone
ok(any("B99" in (a, b) for a, b, _ in near_duplicates(b2)), "R13 look-alike not caught")
# 4 a quote with a word the kit cannot place is refused, never silently cut
q = {"hero": "Discipline is a form of self-respect.", "support": "Stay focused. Even when it’s hard.",
     "emphasis_candidates": ["self-respect."]}
img, rep = make_poster(bank, "B01", q)
ok(img is None and "support" in " ".join(rep["errors"]), "support line silently dropped")
# 5 the word check catches a changed word
img, rep = make_poster(bank, "C07", {"hero": "Small steps every day.", "emphasis_candidates": ["every day."]})
ok(rep["ok"], "baseline C07 poster failed")
p = filler.plan(bank["kits"]["C07"], {"hero": "Small steps every day.", "emphasis": "every day."}, bank)
p["pieces"][1] = "stairs"
errs, _, _ = checks.run_all(bank["kits"]["C07"], {"hero": "Small steps every day."}, p, [], img)
ok(any("rendered words differ" in e for e in errs), "changed word not caught")
# 6 the contrast check catches dark text on a dark background
import numpy as np
from PIL import Image
dark = Image.new("RGB", (1080, 1350), (20, 20, 20))
item = {"role": "hero", "bbox": (100, 300, 900, 420), "size": 120,
        "runs": [{"bbox": (100, 300, 900, 420), "colour": "#333333", "size": 120, "font": "anton", "italic": False,
                  "text": "LOW", "bar": None}]}
errs, _, _ = checks.run_all(bank["kits"]["B01"], {"hero": "LOW"}, {"pieces": ["LOW"], "min_size": 120}, [item], dark)
ok(any(e.startswith("contrast") for e in errs), "low contrast not caught")
# 7 the breaker keeps the emphasis together and leaves no short orphan
w = "Discipline is a form of self-respect.".split()
lines = break_words(w, 16, 2, 6, span=find_span(w, "self-respect."))
ok(lines and len(lines[-1]) >= 1 and not (len(lines[-1]) == 1 and len(lines[-1][0]) <= 3), "orphan left")
# 8 same input, same poster (byte for byte)
a, _ = make_poster(bank, "B04", {"hero": "Stay hungry.", "emphasis_candidates": ["hungry."]}, 11)
b, _ = make_poster(bank, "B04", {"hero": "Stay hungry.", "emphasis_candidates": ["hungry."]}, 11)
ok(hashlib.md5(a.tobytes()).digest() == hashlib.md5(b.tobytes()).digest(), "render is not deterministic")
# 10 Instagram: cream emphasis on orange without the mark is refused (INSTA-6 wants 4.5:1 for every text, large too)
b3 = copy.deepcopy(bank); b3["palettes"]["hot"]["emphasis_mark"] = False
q = {"hero": "Success starts with self-discipline.", "emphasis_candidates": ["self-discipline."]}
img, rep = make_poster(b3, "M05", q)
ok(not rep["ok"] and any(e.startswith("contrast") for e in rep["errors"]), "cream on orange not caught on Instagram")
# 11 with the mark it passes, and the marked words are measured against the mark
img, rep = make_poster(bank, "M05", q)
ok(rep["ok"] and rep["metrics"]["min_contrast"] >= 4.5, "marked emphasis on M05 failed")
# 12 the design facts carry every key INSTA-6 requires, with honest numbers
d = rep["design"]
need = ["v", "background", "font_family", "quote_size_px", "block", "lines", "text_colour", "contrast_p5", "ruler"]
ok(d and all(d.get(k) not in (None, "") for k in need) and d["background"] in ("paper", "abstract")
   and d["contrast_p5"] == rep["metrics"]["min_contrast"] and d["letter_px"] >= filler.MIN_LETTER_PX
   and all(i["role"] in ("quote", "focal", "author", "handle", "credit") for i in d["items"]), "design facts incomplete")
# 13 small quote lines that are the median line are caught (letters under 18 px on a phone)
k = copy.deepcopy(bank["kits"]["H01"]); k["platform"] = "linkedin"   # LinkedIn skips the growth, so support stays small
items = [{"role": "hero", "runs": [{"font": "inter", "size": 140.0}]}] + \
        [{"role": "support", "runs": [{"font": "inter", "size": 43.2}]} for _ in range(2)]
ok(checks.quote_letter_px(items) < filler.MIN_LETTER_PX, "small median quote line not measured as small")

print(f"engine tests: {passed} checks passed")
