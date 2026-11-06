"""Mappa satellitare indicativa per le relazioni, dai punti GPS delle piante o dall'indirizzo del sito.

Immagine di fondo, nell'ordine:
1. ortofoto AGEA della Regione Lombardia (pixel di 20 cm, servizio pubblico del Geoportale), se il sito è in Lombardia;
2. Esri World Imagery (fino allo zoom 19, circa 30 cm), altrove o se il servizio regionale non risponde.
L'inquadratura si stringe sulle piante (con un margine), così i punti non si sovrappongono; dove sono comunque vicini,
l'etichetta viene spostata accanto con una linea di richiamo. Geocodifica dell'indirizzo: Nominatim (OpenStreetMap),
usata solo se nessuna pianta ha la posizione. Le immagini scaricate restano in data/tiles.
"""
import hashlib
import io
import json
import math
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TILES = ROOT / "data" / "tiles"
TILE_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
RL_URL = "https://www.cartografia.servizirl.it/arcgis2/rest/services/BaseMap/{svc}/ImageServer/exportImage"
# servizi regionali in ordine di preferenza (il più recente per primo) e relativa attribuzione
RL_SERVICES = [("Ortofoto2021", "ortofoto AGEA 2021 – Regione Lombardia"),
               ("Ortofoto2018_2019", "ortofoto AGEA 2018-2019 – Regione Lombardia")]
RL_EXTENT = (939794, 5566168, 1283777, 5886253)  # EPSG:3857, copertura dei servizi regionali
_down = {}  # servizio regionale -> ora dell'ultimo fallimento completo (si salta per 6 ore)
ESRI = "Esri World Imagery"
UA = "VTA-Rilievi/1.0 (relazioni tecniche Dott. Agr. Simone Faggiana)"
CPC_COLORS = {"A": "#2e7d32", "B": "#7cb342", "C": "#f9a825", "C/D": "#ef6c00", "D": "#c62828"}
CPC_NAMES = {"A": "trascurabile", "B": "bassa", "C": "moderata", "C/D": "elevata", "D": "estrema"}
GREY = "#78909c"
R_EARTH = 6378137.0


def _font(size, bold=False):
    for name in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(f"C:/Windows/Fonts/{name}", size)
        except OSError:
            continue
    return ImageFont.load_default()


def _merc(lat, lng):
    """Coordinate Web Mercator (EPSG:3857) in metri."""
    return R_EARTH * math.radians(lng), R_EARTH * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def _tile(z, x, y):
    p = TILES / str(z) / str(x) / f"{y}.jpg"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(TILE_URL.format(z=z, x=x, y=y), headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            p.write_bytes(r.read())
    return Image.open(p).convert("RGB")


def _esri(bbox, W, H):
    """Fondo Esri per il riquadro bbox (EPSG:3857): tessere allo zoom adatto (max 19), ritagliate e ridimensionate."""
    xmin, ymin, xmax, ymax = bbox
    world = 2 * math.pi * R_EARTH
    z = 19
    while z > 3 and (xmax - xmin) / (world / (256 * 2 ** z)) > W * 1.6:  # non scaricare più del necessario
        z -= 1
    scale = 256 * 2 ** z / world
    px0, px1 = (xmin + world / 2) * scale, (xmax + world / 2) * scale
    py0, py1 = (world / 2 - ymax) * scale, (world / 2 - ymin) * scale
    img = Image.new("RGB", (int(px1 - px0) + 1, int(py1 - py0) + 1), "#dddddd")
    for tx in range(int(px0 // 256), int(px1 // 256) + 1):
        for ty in range(int(py0 // 256), int(py1 // 256) + 1):
            try:
                img.paste(_tile(z, tx, ty), (int(tx * 256 - px0), int(ty * 256 - py0)))
            except Exception:
                continue
    return img.resize((W, H), Image.LANCZOS)


def _regione(bbox, W, H):
    """Ortofoto della Regione Lombardia per il riquadro bbox; (immagine, attribuzione) oppure (None, None)."""
    xmin, ymin, xmax, ymax = bbox
    if not (RL_EXTENT[0] < xmin and xmax < RL_EXTENT[2] and RL_EXTENT[1] < ymin and ymax < RL_EXTENT[3]):
        return None, None
    for svc, label in RL_SERVICES:
        key = hashlib.sha1(f"{svc}|{bbox}|{W}x{H}".encode()).hexdigest()[:20]
        p = TILES / "regione" / f"{key}.jpg"
        if not p.exists():
            if time.time() - _down.get(svc, 0) < 6 * 3600:
                continue
            q = urllib.parse.urlencode({"bbox": ",".join(f"{v:.2f}" for v in bbox), "bboxSR": 3857, "imageSR": 3857,
                                        "size": f"{W},{H}", "format": "jpg", "f": "image"})
            data = b""
            for attempt in range(4):  # il servizio regionale a volte risponde con un errore: si riprova
                if attempt:
                    time.sleep(2 * attempt)
                try:
                    req = urllib.request.Request(f"{RL_URL.format(svc=svc)}?{q}", headers={"User-Agent": UA})
                    with urllib.request.urlopen(req, timeout=60) as r:
                        data = r.read()
                except Exception:
                    continue
                if data[:2] == b"\xff\xd8":
                    break
            if data[:2] != b"\xff\xd8":  # errore JSON anche dopo i tentativi: servizio successivo
                _down[svc] = time.time()
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        img = Image.open(p).convert("RGB")
        if img.getextrema()[1][1] < 15:  # immagine vuota (zona non coperta)
            continue
        return img, label
    return None, None


def geocode(address):
    q = urllib.parse.urlencode({"q": address, "format": "json", "limit": 1, "countrycodes": "it"})
    req = urllib.request.Request(f"https://nominatim.openstreetmap.org/search?{q}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.loads(r.read().decode("utf-8"))
    time.sleep(1)  # regole d'uso Nominatim: al massimo una richiesta al secondo
    return (float(res[0]["lat"]), float(res[0]["lon"])) if res else None


def _place_labels(anchors, r, W, H):
    """Posizione delle etichette numerate: sul punto se c'è spazio, altrimenti la posizione libera più vicina
    attorno al punto (si disegna poi una linea di richiamo). anchors: [(chiave, x, y)] -> {chiave: (x, y)}."""
    placed = {}
    gap = 2 * r + 6
    order = sorted(anchors, key=lambda a: (a[2], a[1]))

    def free(x, y):
        if not (r + 4 < x < W - r - 4 and r + 4 < y < H - r - 4):
            return False
        if any(math.hypot(x - px, y - py) < gap for px, py in placed.values()):
            return False
        # le etichette spostate non coprono gli altri punti
        return all(math.hypot(x - ax, y - ay) >= r + 10 for k, ax, ay in anchors)

    for k, x, y in order:
        if all(math.hypot(x - px, y - py) >= gap for px, py in placed.values()):
            placed[k] = (x, y)
            continue
        best = None
        for ring in (2.4, 3.2, 4.0, 5.0, 6.2):
            for a in range(24):
                ang = math.radians(a * 15 - 90)
                cx, cy = x + math.cos(ang) * r * ring, y + math.sin(ang) * r * ring
                if free(cx, cy):
                    best = (cx, cy)
                    break
            if best:
                break
        placed[k] = best or (x, y)
    return placed


def render(points, address=None, highlight=None, links=(), size=(2400, 1600), title=None):
    """points: [(numero, lat, lng, cpc)]; highlight: numeri da evidenziare (gli altri in grigio).

    Restituisce (stream PNG, descrizione dell'origine e della fonte dell'immagine) oppure (None, motivo).
    """
    W, H = size
    pts = [p for p in points if p[1] is not None and p[2] is not None]
    from_address = False
    if not pts:
        if not address:
            return None, "nessun punto GPS e nessun indirizzo"
        c = geocode(address)
        if not c:
            return None, f"indirizzo non trovato: {address}"
        pts_view, from_address = [("", c[0], c[1], None)], True
    else:
        pts_view = [p for p in pts if not highlight or str(p[0]) in highlight] or pts
    # riquadro: piante + margine; lato minimo 70 m al suolo (160 m per il solo indirizzo), proporzioni dell'immagine
    lat0 = sum(p[1] for p in pts_view) / len(pts_view)
    k = 1 / math.cos(math.radians(lat0))  # metri Mercator per metro al suolo
    ms = [_merc(p[1], p[2]) for p in pts_view]
    xs, ys = [m[0] for m in ms], [m[1] for m in ms]
    span = max(max(xs) - min(xs), (max(ys) - min(ys)) * W / H)
    width = max(span * 1.35 + 2 * 18 * k, (160 if from_address else 70) * k)
    height = width * H / W
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    bbox = (cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2)
    img, source = _regione(bbox, W, H)
    if img is None:
        img, source = _esri(bbox, W, H), ESRI
    img = img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)

    def to_px(lat, lng):
        mx, my = _merc(lat, lng)
        return (mx - bbox[0]) / width * W, (bbox[3] - my) / height * H

    pos = {str(num): to_px(lat, lng) for num, lat, lng, cpc in pts}
    # collegamenti della chioma a bosco
    for a, b in links:
        if a in pos and b in pos:
            (x1, y1), (x2, y2) = pos[a], pos[b]
            n = max(1, int(math.hypot(x2 - x1, y2 - y1) // 16))
            for s in range(0, n, 2):
                d.line([(x1 + (x2 - x1) * s / n, y1 + (y2 - y1) * s / n),
                        (x1 + (x2 - x1) * (s + 1) / n, y1 + (y2 - y1) * (s + 1) / n)], fill=(185, 246, 202, 230), width=6)
    if from_address:
        x, y = W / 2, H / 2
        d.ellipse([x - 90, y - 90, x + 90, y + 90], outline=(255, 235, 59, 255), width=9)
    r = 27
    on_pts = [(str(num), *pos[str(num)]) for num, lat, lng, cpc in pts if not highlight or str(num) in highlight]
    labels = _place_labels(on_pts, r, W, H)
    f_num = _font(28, True)
    f_small = _font(22, True)
    cpc_of = {str(num): cpc for num, lat, lng, cpc in pts}
    # piante non evidenziate (altri gruppi): piccole, grigie
    for num, lat, lng, cpc in pts:
        if highlight and str(num) not in highlight:
            x, y = pos[str(num)]
            d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=(120, 144, 156, 220), outline="white", width=3)
    for key, x, y in on_pts:
        lx, ly = labels[key]
        color = CPC_COLORS.get(cpc_of[key], "#546e7a")
        moved = math.hypot(lx - x, ly - y) > 1
        if moved:  # linea di richiamo e punto esatto della pianta
            d.line([(x, y), (lx, ly)], fill=(0, 0, 0, 160), width=7)
            d.line([(x, y), (lx, ly)], fill=(255, 255, 255, 255), width=3)
            d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=color, outline="white", width=3)
        d.ellipse([lx - r + 3, ly - r + 5, lx + r + 3, ly + r + 5], fill=(0, 0, 0, 90))  # ombra
        d.ellipse([lx - r, ly - r, lx + r, ly + r], fill=color, outline="white", width=4)
        txt_fill = "black" if cpc_of[key] in ("C",) else "white"
        d.text((lx, ly + 1), key, font=f_num if len(key) < 3 else f_small, fill=txt_fill, anchor="mm")
    box = (255, 255, 255, 225)
    # scala grafica a segmenti alterni
    mpp = width / k / W  # metri al suolo per pixel
    nice = next(v for v in (5, 10, 15, 20, 25, 50, 100, 200, 250, 500, 1000, 2000) if v / mpp >= 220)
    L = nice / mpp
    f_s = _font(24, True)
    d.rounded_rectangle([28, H - 112, 86 + L, H - 28], radius=12, fill=box)
    for s in range(4):
        x0 = 50 + L * s / 4
        d.rectangle([x0, H - 60, x0 + L / 4, H - 48], fill="black" if s % 2 == 0 else "white", outline="black", width=2)
    d.text((50, H - 68), "0", font=_font(20), fill="black", anchor="mb")
    d.text((50 + L, H - 68), f"{nice} m", font=f_s, fill="black", anchor="mb")
    # nord
    d.rounded_rectangle([W - 108, 24, W - 24, 136], radius=12, fill=box)
    d.polygon([(W - 66, 40), (W - 88, 104), (W - 66, 90)], fill="black")
    d.polygon([(W - 66, 40), (W - 44, 104), (W - 66, 90)], fill="#555555")
    d.text((W - 66, 130), "N", font=f_s, fill="black", anchor="mb")
    # legenda classi CPC
    if pts and not from_address:
        used = sorted({p[3] for p in pts if p[3] and (not highlight or str(p[0]) in highlight)},
                      key=lambda c: list(CPC_COLORS).index(c))
        if used:
            f_l = _font(22)
            h = 58 + 38 * len(used)
            d.rounded_rectangle([24, 24, 330, 24 + h], radius=12, fill=box)
            d.text((44, 38), "Classe di propensione (CPC)", font=_font(20, True), fill="black")
            for n, c in enumerate(used):
                y = 88 + 38 * n
                d.ellipse([44, y - 13, 70, y + 13], fill=CPC_COLORS[c], outline="white", width=2)
                d.text((84, y), f"{c} – {CPC_NAMES[c]}", font=f_l, fill="black", anchor="lm")
    if title:
        f_t = _font(30, True)
        tw = d.textlength(title, font=f_t)
        d.rounded_rectangle([W / 2 - tw / 2 - 24, 24, W / 2 + tw / 2 + 24, 80], radius=12, fill=box)
        d.text((W / 2, 52), title, font=f_t, fill="black", anchor="mm")
    attribution = f"Immagine indicativa – {source}"
    f_a = _font(19)
    aw = d.textlength(attribution, font=f_a)
    d.rectangle([W - aw - 32, H - 36, W, H], fill=(255, 255, 255, 210))
    d.text((W - 16, H - 18), attribution, font=f_a, fill="#333333", anchor="rm")
    img = Image.alpha_composite(img, overlay).convert("RGB")
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90)
    out.seek(0)
    src = "indirizzo del sito (posizione delle alberature non rilevata)" if from_address else f"{len(pts)} punti rilevati in campo"
    return out, f"{src}; immagine: {source}"
