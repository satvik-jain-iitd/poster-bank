"""fetch_fonts.py - downloads the free font files listed in bank/atoms/fonts.json (and their licence files) from the
google/fonts repository into fonts/. Fonts are not committed; run this once on any machine that renders.
    python3 tools/fetch_fonts.py
A font with an "instance" entry (Bodoni Moda) is a fixed instance of a variable font: the variable file is downloaded
under its own name and the fixed file is made from it with fontTools. A fixed file that is still variable (an older
version of this script saved the variable font under the fixed name) is made again. Found on 11 Dec 2026: CI and the
n8n box rendered Bodoni with the variable font, so CI's dist check failed for bank 1.9.0."""
import json
import os
import urllib.parse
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


def is_variable(path):
    from fontTools.ttLib import TTFont
    return "fvar" in TTFont(path, lazy=True)


def make_instance(src, dest, axes):
    """download the variable font in src and save its fixed instance at axes (for example opsz 11, wght 600) as dest."""
    var = os.path.join(OUT, urllib.parse.unquote(src.rsplit("/", 1)[1]))
    got = get(src, var)
    if os.path.exists(dest) and os.path.getsize(dest) > 1000 and not is_variable(dest):
        return "cached"
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    font = instancer.instantiateVariableFont(TTFont(var, recalcTimestamp=False), dict(axes))
    font.save(dest)
    return f"instance {axes} made from {os.path.basename(var)} ({got})"


def main():
    os.makedirs(OUT, exist_ok=True)
    fonts = {k: v for k, v in json.load(open(os.path.join(ROOT, "bank", "atoms", "fonts.json"))).items() if not k.startswith("_")}
    for fid, f in fonts.items():
        fetch = (lambda src, dest: make_instance(src, dest, f["instance"])) if f.get("instance") else get
        print(fid, f["file"], fetch(f["src"], os.path.join(OUT, f["file"])))
        if f.get("italic"):
            print(fid, f["italic"], fetch(f["src_italic"], os.path.join(OUT, f["italic"])))
        lic = f["src"].rsplit("/", 1)[0] + ("/LICENSE.txt" if f["license"].startswith("Apache") else "/OFL.txt")
        try:
            get(lic, os.path.join(OUT, f"{fid}-LICENSE.txt"))
        except Exception as e:  # licence file name differs in a few folders; the font is still usable
            print("  licence not fetched:", e)


if __name__ == "__main__":
    main()
