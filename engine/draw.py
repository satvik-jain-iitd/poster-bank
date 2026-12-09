"""draw.py - draws a plan on a background and reports where every piece of text landed."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import fonts
from .bg import fbm, hexrgb


def _draw_run(d, x, y, run):
    f = fonts.load(run["font"], run["size"], run.get("italic", False), run.get("weight"))
    tr = run.get("tracking", 0) * run["size"]
    col = hexrgb(run["colour"])
    if tr == 0:
        d.text((x, y), run["text"], font=f, fill=(*col, 255), anchor="ls")
        bb = d.textbbox((x, y), run["text"], font=f, anchor="ls")
        return bb, x + f.getlength(run["text"])
    x0 = x
    boxes = []
    for ch in run["text"]:
        d.text((x, y), ch, font=f, fill=(*col, 255), anchor="ls")
        if not ch.isspace():
            boxes.append(d.textbbox((x, y), ch, font=f, anchor="ls"))
        x += f.getlength(ch) + tr
    if boxes:
        bb = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    else:
        bb = (x0, y, x0, y)
    return bb, x - tr


def _paint_line(img, op, seed):
    w, h = img.size
    x, y, lw, lh = op["box"]
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).rectangle([x, y, x + lw, y + lh], fill=255)
    n = fbm(w, h, [5, 2, 14], np.random.default_rng(seed + 7), [0.6, 0.3, 0.5])
    a = np.asarray(m, np.float32) * (n > op.get("wear", 0.2))
    mask = Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.7))
    img.paste(Image.new("RGB", img.size, hexrgb(op["colour"])), (0, 0), mask)
    return (int(x), int(y), int(x + lw), int(y + lh))


def render(background: Image.Image, plan: dict, seed: int):
    """returns (image, items). items = one entry per drawn piece: role, bbox, runs with their own bbox/colour/size,
    bar colour, so checks can test each word against what is really behind it."""
    img = background.copy()
    items = []
    for op in plan["ops"]:
        t = op["type"]
        if t == "rect":
            ImageDraw.Draw(img).rectangle(op["rect"], fill=hexrgb(op["colour"]))
            items.append({"role": op["role"], "bbox": tuple(int(v) for v in op["rect"]), "runs": []})
        elif t == "paint_line":
            items.append({"role": "decor", "bbox": _paint_line(img, op, seed), "runs": []})
        elif t == "glyph":
            layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            f = fonts.load(op["font"], op["size"])
            dl = ImageDraw.Draw(layer)
            dl.text((op["x"], op["y"]), op["text"], font=f, fill=(*hexrgb(op["colour"]), int(255 * op["opacity"])))
            img.paste(layer, (0, 0), layer)
            items.append({"role": "decor", "bbox": layer.getbbox(), "runs": []})
        elif t == "script":
            f = fonts.load(op["font"], op["size"])
            bb = f.getbbox(op["text"])
            pad = int(op["size"] * 0.5)
            layer = Image.new("RGBA", (bb[2] - bb[0] + 2 * pad, bb[3] - bb[1] + 2 * pad), (0, 0, 0, 0))
            ImageDraw.Draw(layer).text((pad - bb[0], pad - bb[1]), op["text"], font=f, fill=(*hexrgb(op["colour"]), 255))
            layer = layer.rotate(op.get("angle", -5), resample=Image.BICUBIC, expand=True)
            px, py = int(op["cx"] - layer.width / 2), int(op["cy"] - layer.height / 2)
            img.paste(layer, (px, py), layer)
            lb = layer.getbbox()
            box = (px + lb[0], py + lb[1], px + lb[2], py + lb[3])
            items.append({"role": op["role"], "bbox": box,
                          "runs": [{"bbox": box, "colour": op["colour"], "size": op["size"], "font": op["font"],
                                    "italic": False, "text": op["text"], "bar": None, "large": True}]})
        elif t == "text":
            d = ImageDraw.Draw(img, "RGBA")
            if op.get("bar"):
                d.rectangle(op["bar"]["rect"], fill=hexrgb(op["bar"]["colour"]))
            x = op["x"]
            runs_out = []
            space = fonts.load(op["runs"][0]["font"], op["runs"][0]["size"], False, op["runs"][0].get("weight")).getlength(" ")
            for k, run in enumerate(op["runs"]):
                bb, x = _draw_run(d, x, op["y"], run)
                runs_out.append({"bbox": bb, "colour": run["colour"], "size": run["size"], "font": run["font"],
                                 "italic": run.get("italic", False), "text": run["text"],
                                 "bar": op["bar"]["colour"] if op.get("bar") else None})
                if k < len(op["runs"]) - 1:
                    x += space
            box = (min(r["bbox"][0] for r in runs_out), min(r["bbox"][1] for r in runs_out),
                   max(r["bbox"][2] for r in runs_out), max(r["bbox"][3] for r in runs_out))
            if op.get("bar"):
                br = op["bar"]["rect"]
                box = (min(box[0], br[0]), min(box[1], br[1]), max(box[2], br[2]), max(box[3], br[3]))
            items.append({"role": op["role"], "bbox": tuple(int(v) for v in box), "runs": runs_out, "size": op["size"]})
    return img, items
