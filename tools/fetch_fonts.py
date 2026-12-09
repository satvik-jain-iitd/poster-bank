"""fetch_fonts.py - downloads the free font files listed in bank/atoms/fonts.json (and their licence files) from the
google/fonts repository into fonts/. Fonts are not committed; run this once on any machine that renders.
    python3 tools/fetch_fonts.py"""
import json
import os
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://raw.githubusercontent.com/google/fonts/main/"
OUT = os.environ.get("BANK_FONT_DIR", os.path.join(ROOT, "fonts"))


def get(src, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 1000:
        return "cached"
    with urllib.request.urlopen(BASE + src, timeout=60) as r:
        data = r.read()
    if len(data) < 1000:
        raise RuntimeError(f"too small: {src}")
    open(dest, "wb").write(data)
    return f"{len(data)} bytes"


def main():
    os.makedirs(OUT, exist_ok=True)
    fonts = {k: v for k, v in json.load(open(os.path.join(ROOT, "bank", "atoms", "fonts.json"))).items() if not k.startswith("_")}
    for fid, f in fonts.items():
        print(fid, f["file"], get(f["src"], os.path.join(OUT, f["file"])))
        if f.get("italic"):
            print(fid, f["italic"], get(f["src_italic"], os.path.join(OUT, f["italic"])))
        lic = f["src"].rsplit("/", 1)[0] + ("/LICENSE.txt" if f["license"].startswith("Apache") else "/OFL.txt")
        try:
            get(lic, os.path.join(OUT, f"{fid}-LICENSE.txt"))
        except Exception as e:  # licence file name differs in a few folders; the font is still usable
            print("  licence not fetched:", e)


if __name__ == "__main__":
    main()
