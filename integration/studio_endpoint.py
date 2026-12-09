"""studio_endpoint.py - how the Poster Studio serves bank posters. Add one route to poster_studio/server.py:

    POST /bank/poster  {"bank_version": "1.0.0", "kit_id": "C07", "seed": 11, "copy": {...copy_check output...}}
      -> {"ok": true, "image_base64": "...", "report": {...}}      poster passed every check
      -> {"ok": false, "report": {"errors": [...]}}                 n8n tries the next candidate

The studio keeps a clone of the bank repo (git pull on a schedule, or download dist/bank.json for the version n8n
asks for). It uses engine/ from the same clone, so the code that drew a kit in the QA gate draws it live.
"""
from __future__ import annotations

import base64
import io
import os
import sys

BANK_ROOT = os.environ.get("POSTER_BANK_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, BANK_ROOT)

from engine.poster import load_dist_bank, make_poster  # noqa: E402

_cache = {}


def bank_for(version: str):
    if version not in _cache:
        b = load_dist_bank(os.path.join(BANK_ROOT, "dist", "bank.json"))
        if b["version"] != version:
            raise ValueError(f"bank {b['version']} on disk, n8n asked for {version}: pull the repo")
        _cache.clear()
        _cache[version] = b
    return _cache[version]


def handle_poster(body: dict) -> dict:
    bank = bank_for(body["bank_version"])
    if body["kit_id"] not in bank["kits"]:
        return {"ok": False, "report": {"errors": [f"unknown kit {body['kit_id']}"]}}
    img, report = make_poster(bank, body["kit_id"], body["copy"], body.get("seed"))
    if img is None or not report["ok"]:
        return {"ok": False, "report": report}
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    return {"ok": True, "image_base64": base64.b64encode(buf.getvalue()).decode(), "report": report}


if __name__ == "__main__":  # smoke test: python3 integration/studio_endpoint.py
    r = handle_poster({"bank_version": "1.0.0", "kit_id": "C07", "seed": 11,
                       "copy": {"hero": "Small steps every day.", "emphasis_candidates": ["every day."]}})
    print(r["ok"], r["report"].get("metrics"), len(r.get("image_base64", "")), "base64 chars")
