"""clean_image.py : prove that an image file holds pixels only (no EXIF, XMP, IPTC, ICC, C2PA/JUMBF, comments).
Usage: python3 clean_image.py <file or folder> [...]      exit 1 if any file is not clean
A JPEG is clean when it has only: SOI, APP0 "JFIF", DQT, SOF, DHT, DRI, SOS (+ scan data, RST), EOI.
A PNG is clean when it has only: IHDR, PLTE, tRNS, IDAT, IEND, and the colour-space chunks sRGB, gAMA, cHRM, pHYs.
"""
import os, struct, sys

JPEG_OK = {0xD8, 0xDB, 0xC0, 0xC1, 0xC2, 0xC4, 0xDD, 0xDA, 0xD9}
PNG_OK = {b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND", b"sRGB", b"gAMA", b"cHRM", b"pHYs"}

def jpeg_extras(b):
    out, i = [], 2
    if b[:2] != b"\xff\xd8": return ["not a JPEG"]
    while i + 4 <= len(b):
        if b[i] != 0xFF: return out + ["broken marker at %d" % i]
        m = b[i + 1]
        if m == 0xD9: break
        if m == 0xFF: i += 1; continue
        n = struct.unpack(">H", b[i + 2:i + 4])[0]; body = b[i + 4:i + 2 + n]
        if m == 0xE0 and body[:4] in (b"JFIF", b"JFXX"): pass
        elif m in JPEG_OK: pass
        else:
            tag = body[:30].split(b"\x00")[0].decode("latin1", "replace")
            name = {0xE1: "APP1", 0xE2: "APP2", 0xEB: "APP11", 0xED: "APP13", 0xEE: "APP14", 0xFE: "COM"}.get(m, "marker %02X" % m)
            out.append(f"{name} {tag[:28]!r} {n}b")
        if m == 0xDA:   # scan data: skip to the next real marker
            j = i + 2 + n
            while j + 1 < len(b):
                if b[j] == 0xFF and b[j + 1] not in (0x00, 0xFF) and not (0xD0 <= b[j + 1] <= 0xD7): break
                j += 1
            i = j; continue
        i += 2 + n
    tail = b.rfind(b"\xff\xd9")
    if tail != -1 and len(b) - tail - 2 > 0: out.append("data after the end: %d bytes" % (len(b) - tail - 2))
    return out

def png_extras(b):
    out, i = [], 8
    while i + 8 <= len(b):
        n, t = struct.unpack(">I", b[i:i + 4])[0], b[i + 4:i + 8]
        if t not in PNG_OK:
            key = b[i + 8:i + 8 + min(n, 40)].split(b"\x00")[0].decode("latin1", "replace")
            out.append(f"{t.decode('latin1')} {key[:30]!r} {n}b")
        i += 12 + n
    return out

def strip_jpeg(b):
    """Return the same JPEG with every non-pixel block cut out. Nothing is re-encoded: the picture data is copied byte for byte."""
    assert b[:2] == b"\xff\xd8", "not a JPEG"
    out, i = [b"\xff\xd8"], 2
    while i + 4 <= len(b):
        assert b[i] == 0xFF, "broken marker at %d" % i
        m = b[i + 1]
        if m == 0xFF: i += 1; continue
        if m == 0xD9: break
        n = struct.unpack(">H", b[i + 2:i + 4])[0]; seg = b[i:i + 2 + n]; body = b[i + 4:i + 2 + n]
        keep = (m == 0xE0 and body[:4] in (b"JFIF", b"JFXX")) or m in JPEG_OK
        if m == 0xDA:            # the scan: copy it and everything up to the end mark
            j = b.rfind(b"\xff\xd9")
            out.append(b[i:j + 2]); break
        if keep: out.append(seg)
        i += 2 + n
    return b"".join(out)

def extras(path):
    b = open(path, "rb").read()
    if b[:8] == b"\x89PNG\r\n\x1a\n": return png_extras(b)
    return jpeg_extras(b)

if __name__ == "__main__":
    bad = 0
    for arg in sys.argv[1:]:
        files = [arg] if os.path.isfile(arg) else sorted(os.path.join(r, f) for r, _, fs in os.walk(arg) for f in fs if f.lower().endswith((".jpg", ".jpeg", ".png")))
        nb = 0; kinds = {}
        for f in files:
            e = extras(f)
            if e:
                nb += 1
                for x in e: kinds[x.split(" ")[0] + " " + x.split("'")[1][:22] if "'" in x else x] = kinds.get(x.split(" ")[0] + " " + x.split("'")[1][:22] if "'" in x else x, 0) + 1
        bad += nb
        print(f"{arg}: {len(files)} files, {len(files) - nb} clean, {nb} NOT clean", ("| " + "; ".join(f"{k} x{v}" for k, v in sorted(kinds.items()))) if kinds else "")
    sys.exit(1 if bad else 0)
