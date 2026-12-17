"""add_pictures.py - bring approved picture backgrounds into the bank (kind `image`).

    python3 tools/add_pictures.py <list.json> [--write]

<list.json> is a list of {"id", "src", "tone", "calm_zone", "audit_kind"}:
  src        the 4K browser capture, already proven pixels-only (qa/clean_image.py)
  calm_zone  "top 0.12-0.58" or "bottom 0.44-0.88": the space for the words, measured or set by eye
What it does for each: fits the capture to 1080 x 1350 (LANCZOS, centre crop), saves bank/images/<id>.jpg
(JPEG quality 92, 4:4:4, optimised; the same settings as the first 20, which this reproduces byte for byte), and
adds one recipe to bank/atoms/backgrounds.json. A top space never starts above 12% (the first 20 use the same line).
The space is moved GAP (3% of the height) away from the picture's object: a top space ends 3% earlier, a bottom
space starts 3% later. Learnt in batch 9: a space measured row by row ends right at the object's edge, and words
placed at that edge touch it (the rocket trail, the seaweed tips, the sand plate). Pass the space as measured.
Without --write it only prints what it would do. It never changes an existing recipe or picture.
"""
import json
import os
import sys

from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from qa.clean_image import extras  # noqa: E402

GAP = 0.03


def main():
    items = json.load(open(sys.argv[1]))
    write = "--write" in sys.argv
    path = os.path.join(ROOT, "bank", "atoms", "backgrounds.json")
    recipes = json.load(open(path))
    added = []
    for it in items:
        pid = it["id"]
        assert pid not in recipes, f"{pid}: a recipe with this name exists"
        dst = os.path.join(ROOT, "bank", "images", pid + ".jpg")
        assert not os.path.exists(dst), f"{pid}: a picture with this name exists"
        assert not extras(it["src"]), f"{pid}: the capture is not pixels-only"
        side, span = it["calm_zone"].split(" ")
        a, b = [round(float(v), 2) for v in span.split("-")]
        if side == "top":
            a, b = max(a, 0.12), round(b - GAP, 2)
        else:
            a = round(a + GAP, 2)
        assert side in ("top", "bottom") and 0.08 <= a < b <= 0.90 and b - a >= 0.30, f"{pid}: bad space {it['calm_zone']}"
        assert it["tone"] in ("dark", "light") and it["audit_kind"] in ("photo", "painting", "paper"), pid
        recipe = {"kind": "image", "tone": it["tone"], "energy": "both", "params": {"file": pid + ".jpg"},
                  "grade": {"vignette": 0, "grain": 0}, "calm_zones": {side: [a, b]}, "audit_kind": it["audit_kind"]}
        if write:
            im = ImageOps.fit(Image.open(it["src"]).convert("RGB"), (1080, 1350), Image.LANCZOS)
            im.save(dst, "JPEG", quality=92, subsampling=0, optimize=True)
            assert not extras(dst), f"{pid}: the bank picture is not pixels-only"
            recipes[pid] = recipe
        added.append((pid, side, a, b, it["tone"], it["audit_kind"]))
    if write:
        with open(path, "w") as fh:
            json.dump(recipes, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
    for row in added:
        print(*row)
    print(("written" if write else "would write") + f": {len(added)} pictures")


if __name__ == "__main__":
    main()
