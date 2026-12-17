"""serve.py - the bank's own tiny HTTP service, next to (not inside) the Poster Studio.

    BANK_PORT=8776 python3 -m integration.serve        # binds 127.0.0.1 only

GET  /health            -> {"ok": true, "bank_version", "kits", "engine"}
POST /bank/poster_any   {"bank_version", "copy", "candidates": [{"kit_id", "seed"}], "exclude": [kit ids]}
     Tries the candidates in order and returns the first poster that passes every check, in the same shape as the
     Poster Studio's /recreate answer, so INSTA-3's later nodes work unchanged:
     {"ok", "image_base64", "spec_used", "font_used": {"family"}, "palette", "contrast_ratio",
      "background": {"id": kit_id, "source": "bank", "credit_text": ""}, "legibility", "warnings"}
POST /bank/poster       {"bank_version", "kit_id", "seed", "copy"}  -> same shape, one kit only

Renders run one at a time (a lock), so a busy box is never flooded. The bank file is reloaded when it changes on
disk (after a git pull), so a new bank version needs no restart; new engine code does (ensure_service.sh does it).
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from engine import ENGINE_VERSION  # noqa: E402
from engine.poster import load_dist_bank, make_poster  # noqa: E402

BANK_PATH = os.path.join(ROOT, "dist", "bank.json")
LOCK = threading.Lock()
_bank = {"mtime": 0, "data": None}


def bank():
    m = os.path.getmtime(BANK_PATH)
    if m != _bank["mtime"]:
        _bank["data"], _bank["mtime"] = load_dist_bank(BANK_PATH), m
    return _bank["data"]


def render_one(b, kit_id, seed, copy):
    if kit_id not in b["kits"]:
        return None, {"ok": False, "errors": [f"unknown kit {kit_id}"]}
    try:
        with LOCK:
            img, rep = make_poster(b, kit_id, copy, seed)
    except Exception as e:  # one kit that cannot draw (say, its picture file is missing) must not stop the next candidate
        return None, {"ok": False, "errors": [f"{type(e).__name__}: {e}"[:200]]}
    return img, rep


def studio_shape(b, kit_id, img, rep, warnings):
    kit = b["kits"][kit_id]
    pal = b["palettes"][kit["palette"]]
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    m = rep.get("metrics", {})
    return {
        "ok": True,
        "image_base64": base64.b64encode(buf.getvalue()).decode(),
        "spec_used": {"engine": "poster-bank", "engine_version": ENGINE_VERSION, "bank_version": b["version"],
                      "kit_id": kit_id, "kit_name": kit["name"], "seed": rep.get("seed"),
                      "emphasis": rep.get("emphasis"), "layout": kit["layout"], "background": kit["background"]},
        "font_used": {"family": b["fonts"][kit["fonts"]["hero"]]["name"]},
        "palette": [pal["base"], pal["ink"], pal["accent"]],
        "contrast_ratio": m.get("min_contrast"),
        "background": {"id": kit_id, "source": "bank", "credit_text": ""},
        "legibility": {"checks": "PASS", "min_contrast": m.get("min_contrast"), "min_size_px": m.get("min_size_px"),
                       "letter_px": m.get("letter_px")},
        "design": rep.get("design"),    # the drawer's facts for INSTA-6 (its input "design", audit plan A13)
        "warnings": warnings,
    }


def poster_any(body):
    b = bank()
    warnings = []
    if body.get("bank_version") and body["bank_version"] != b["version"]:
        warnings.append(f"n8n asked for bank {body['bank_version']}, serving {b['version']}")
    exclude = set(body.get("exclude") or [])
    copy = body.get("copy") or {}
    tried = 0
    for c in body.get("candidates") or []:
        kid = c.get("kit_id")
        if not kid or kid in exclude:
            continue
        tried += 1
        img, rep = render_one(b, kid, c.get("seed"), copy)
        if img is not None and rep.get("ok"):
            return studio_shape(b, kid, img, rep, warnings)
        warnings.append(f"{kid}: {'; '.join(rep.get('errors', []))[:200]}")
    return {"ok": False, "error": f"no candidate passed ({tried} tried)", "warnings": warnings}


class Handler(BaseHTTPRequestHandler):
    server_version = "poster-bank/" + ENGINE_VERSION

    def _send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):  # one short line per request
        sys.stderr.write("%s %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def do_GET(self):
        if self.path.startswith("/health"):
            b = bank()
            return self._send(200, {"ok": True, "bank_version": b["version"], "kits": len(b["kits"]),
                                    "engine": ENGINE_VERSION})
        self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception as e:
            return self._send(400, {"ok": False, "error": f"bad json: {e}"})
        try:
            if self.path.startswith("/bank/poster_any"):
                return self._send(200, poster_any(body))
            if self.path.startswith("/bank/poster"):
                return self._send(200, poster_any({**body, "candidates": [{"kit_id": body.get("kit_id"),
                                                                            "seed": body.get("seed")}]}))
        except Exception as e:  # never crash the service on one bad request
            return self._send(200, {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]})
        self._send(404, {"ok": False, "error": "not found"})


def main():
    port = int(os.environ.get("BANK_PORT", "8776"))
    bank()
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    sys.stderr.write(f"poster-bank {ENGINE_VERSION} serving bank {bank()['version']} on 127.0.0.1:{port}\n")
    srv.serve_forever()


if __name__ == "__main__":
    main()
