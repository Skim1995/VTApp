"""Posizione e data di scatto nelle copie dell'Archivio foto (come web/exif.js sul telefono).

Le foto arrivano dal telefono senza GPS né data (Safari li toglie): nella copia d'archivio si riscrive il blocco EXIF
con la posizione registrata dall'app allo scatto e l'ora dello scatto, senza ricomprimere l'immagine. L'originale in
data/files non viene toccato. Le foto scelte dalla galleria (from_gallery) e quelle che hanno già un GPS restano come sono.
"""
import struct
from datetime import datetime

BYTE, ASCII, SHORT, LONG, RATIONAL = 1, 2, 3, 4, 5


def _raw(typ, v):
    if typ == ASCII:
        return (v + "\0").encode("ascii")
    if typ == BYTE:
        return bytes(v)
    if typ == SHORT:
        return b"".join(struct.pack("<H", x) for x in v)
    if typ == LONG:
        return b"".join(struct.pack("<I", x) for x in v)
    return b"".join(struct.pack("<II", n, d) for n, d in v)  # RATIONAL


def _dms(deg):
    a = abs(deg)
    d = int(a)
    m = int((a - d) * 60)
    s = round(((a - d) * 60 - m) * 60 * 10000)
    return [(d, 1), (m, 1), (s, 10000)]


def _tiff(orientation, when, lat, lng, acc):
    t = when.strftime("%Y:%m:%d %H:%M:%S")
    ifd0 = ([(0x0112, SHORT, [orientation])] if orientation else []) + [(0x0132, ASCII, t), (0x8769, LONG, [0]), (0x8825, LONG, [0])]
    exif = [(0x9003, ASCII, t), (0x9004, ASCII, t)]
    gps = [(0x0000, BYTE, [2, 3, 0, 0]), (0x0001, ASCII, "N" if lat >= 0 else "S"), (0x0002, RATIONAL, _dms(lat)),
           (0x0003, ASCII, "E" if lng >= 0 else "W"), (0x0004, RATIONAL, _dms(lng))]
    if acc:
        gps.append((0x001F, RATIONAL, [(round(acc * 10), 10)]))
    blocks = [[[tag, typ, _raw(typ, v), len(_raw(typ, v)) if typ == ASCII else len(v)] for tag, typ, v in es] for es in (ifd0, exif, gps)]
    at, off = [], 8
    for es in blocks:
        at.append(off)
        off += 2 + 12 * len(es) + 4 + sum(len(e[2]) + len(e[2]) % 2 for e in es if len(e[2]) > 4)
    for e in blocks[0]:
        if e[0] == 0x8769:
            e[2] = _raw(LONG, [at[1]])
        if e[0] == 0x8825:
            e[2] = _raw(LONG, [at[2]])
    out = bytearray(b"II*\x00\x08\x00\x00\x00")
    for b, es in enumerate(blocks):
        data_off = at[b] + 2 + 12 * len(es) + 4
        tail = bytearray()
        out += struct.pack("<H", len(es))
        for tag, typ, raw, count in es:
            out += struct.pack("<HHI", tag, typ, count)
            if len(raw) <= 4:
                out += raw + b"\0" * (4 - len(raw))
            else:
                out += struct.pack("<I", data_off)
                tail += raw + (b"\0" if len(raw) % 2 else b"")
                data_off += len(raw) + len(raw) % 2
        out += b"\0\0\0\0" + tail
    return bytes(out)


def _read(b, start, length):
    """Orientamento e presenza del GPS nel blocco EXIF esistente."""
    t = start + 10
    end = "<" if b[t:t + 2] == b"II" else ">"
    u16 = lambda o: struct.unpack(end + "H", b[o:o + 2])[0]
    u32 = lambda o: struct.unpack(end + "I", b[o:o + 4])[0]
    ifd = t + u32(t + 4)
    out = {}
    if ifd + 2 > start + length:
        return out
    for k in range(u16(ifd)):
        e = ifd + 2 + 12 * k
        tag = u16(e)
        if tag == 0x0112:
            out["orientation"] = u16(e + 8)
        if tag == 0x8825:
            out["gps"] = True
    return out


def with_place(data: bytes, lat, lng, acc=None, when=None):
    """JPEG -> JPEG con posizione e data di scatto; se non è un JPEG o ha già il GPS, i byte restano uguali."""
    if lat is None or lng is None or data[:2] != b"\xff\xd8":
        return data
    p, insert_at, old = 2, 2, None
    while p + 4 <= len(data) and data[p] == 0xFF:
        marker = data[p + 1]
        if marker in (0xDA, 0xD9):
            break
        length = struct.unpack(">H", data[p + 2:p + 4])[0]
        if marker == 0xE1 and data[p + 4:p + 8] == b"Exif":
            old = (p, length + 2)
        if marker == 0xE0:
            insert_at = p + 2 + length
        p += 2 + length
    prev = _read(data, *old) if old else {}
    if prev.get("gps"):
        return data
    body = _tiff(prev.get("orientation"), when or datetime.now(), float(lat), float(lng), float(acc) if acc else None)
    seg = b"\xff\xe1" + struct.pack(">H", len(body) + 8) + b"Exif\0\0" + body
    if old:
        return data[:old[0]] + seg + data[old[0] + old[1]:]
    return data[:insert_at] + seg + data[insert_at:]


def archive_copy(src, dst, meta):
    """Copia per l'archivio: con posizione e data se è una foto scattata dall'app, altrimenti identica."""
    data = src.read_bytes()
    if meta.get("lat") is not None and not meta.get("from_gallery") and src.suffix.lower() in (".jpg", ".jpeg"):
        when = datetime.fromtimestamp(meta["created_at"] / 1000) if meta.get("created_at") else None
        try:
            data = with_place(data, meta["lat"], meta["lng"], meta.get("gps_acc"), when)
        except Exception:
            pass  # JPEG insolito: copia identica
    dst.write_bytes(data)
