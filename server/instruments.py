"""Prove strumentali consegnate in formati diversi: si mettono nella cartella del parco e il PC le abbina alle piante.

Cartella: <archivio foto>/<Parco>/Prove strumentali/ (anche con sottocartelle, es. "Pianta 12/").
Abbinamento: numero della pianta nel nome del file o della sottocartella ("P12_R1.pdf", "albero 12.csv",
"Pianta 012/scan.jpg"), altrimenti nella prima pagina del PDF ("Albero: 12", "ID 12"). "R1", "R2"… diventano la
didascalia. Formati:
- PDF, JPG, PNG: allegati così come sono (referti), vanno nell'allegato strumentale della relazione;
- CSV, TXT, RGP/JSON, XLSX con una serie di misure (profilo resistografico): si ricava il grafico ampiezza/profondità
  e si allega come immagine;
- altro: segnalato come non riconosciuto (il file resta nella cartella).
Ogni file si importa una sola volta (si ricorda percorso e data di modifica); il file originale non viene toccato.
"""
import csv
import io
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ATTACH = {".pdf": ("pdf", "pdf"), ".jpg": ("jpg", "photo"), ".jpeg": ("jpg", "photo"), ".png": ("png", "photo")}
SERIES = {".csv", ".txt", ".rgp", ".json", ".xlsx", ".dat"}
FOLDER = "Prove strumentali"


def folder_of(archive, site_name):
    from catalog import clean
    return archive / clean(site_name or "Senza nome") / FOLDER


def _tree_number(rel, numbers):
    """Numero di pianta nel percorso (sottocartelle comprese), tra quelli esistenti nel parco."""
    for part in reversed(Path(rel).parts):
        stem = Path(part).stem
        stem = re.sub(r"(?i)\bR\s*\d+\b", " ", stem)  # R1, R2: numero della misura, non della pianta
        stem = re.sub(r"\b(19|20)\d\d[-_.]?\d\d[-_.]?\d\d\b|\b\d\d[-_.]\d\d[-_.](19|20)?\d\d\b", " ", stem)  # date
        labelled = re.search(r"(?i)(?:pianta|albero|tree|n[°º.]?|p|id|#)\s*[-_ ]?0*(\d{1,4})\b", stem)
        cands = [labelled.group(1)] if labelled else re.findall(r"(?<![\d.,])0*(\d{1,4})(?![\d.,])", stem)
        for c in cands:
            if c in numbers:
                return c
    return None


def _pdf_number(path, numbers):
    try:
        import fitz
        with fitz.open(path) as d:
            text = d[0].get_text() if len(d) else ""
    except Exception:
        return None
    for m in re.finditer(r"(?i)(?:albero|pianta|tree|esemplare|id|n[°º.])\s*[:=]?\s*0*(\d{1,4})\b", text):
        if m.group(1) in numbers:
            return m.group(1)
    return None


def _measure(rel):
    m = re.search(r"(?i)\bR\s*(\d+)\b", Path(rel).stem)
    return f"R{m.group(1)}" if m else ""


def _numbers(text):
    return [float(x.replace(",", ".")) for x in re.findall(r"-?\d+(?:[.,]\d+)?", text)]


def series(path):
    """Profilo di misure dal formato che si riesce a leggere: (ampiezze, profondità o None); None se non c'è.
    La profondità c'è solo se il file ha una colonna crescente accanto alle ampiezze (unità come nel file)."""
    suf = path.suffix.lower()
    raw = path.read_bytes()
    if suf == ".xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        rows = [[c for c in r] for r in wb.worksheets[0].iter_rows(values_only=True)]
        cols = list(zip(*rows)) if rows else []
        best = max(([v for v in col if isinstance(v, (int, float))] for col in cols), key=len, default=[])
        return (best, None) if len(best) >= 50 else None
    text = raw.decode("utf-8", "replace") if raw[:1] != b"\x00" else ""
    if not text:
        return None
    if text.lstrip().startswith(("{", "[")):  # RGP recenti e JSON: elenco di valori più lungo
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        best = []

        def walk(x):
            nonlocal best
            if isinstance(x, list) and len(x) > len(best) and all(isinstance(v, (int, float)) for v in x[:50]):
                best = x
            for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else []):
                walk(v)
        walk(data)
        if len(best) >= 50:
            return [float(v) for v in best], None
    # CSV / testo: la colonna numerica più lunga (con l'ultima colonna come ampiezza se ce ne sono due)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    try:
        dialect = csv.Sniffer().sniff("\n".join(lines[:20]), delimiters=";,\t ")
        rows = list(csv.reader(lines, dialect))
    except csv.Error:
        rows = [re.split(r"[;\t ]+", ln.strip()) for ln in lines]
    numeric = [r for r in rows if r and all(re.fullmatch(r"-?\d+(?:[.,]\d+)?", c.strip()) for c in r if c.strip())]
    if len(numeric) >= 50:
        rows = [_numbers(" ".join(c for c in r if c.strip())) for r in numeric]
        amp = [r[-1] for r in rows]
        depth = [r[0] for r in rows] if all(len(r) >= 2 for r in rows) else None
        if depth and not all(b > a for a, b in zip(depth, depth[1:])):
            depth = None
        return amp, depth
    vals = _numbers(text)
    return (vals, None) if len(vals) >= 50 else None


def _font(size):
    for name in ("segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def chart(values, title, depth=None):
    """Grafico del profilo: ampiezza in funzione della profondità (PNG). Senza la colonna della profondità l'asse
    riporta il numero della misura: il passo di campionamento cambia da strumento a strumento."""
    w, h, l, r, t, b = 1800, 700, 110, 40, 80, 90
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    d.text((l, 20), title, fill="#1b3a1f", font=_font(34))
    top = max(values) or 1
    low = min(0, min(values))
    x0, x1 = (depth[0], depth[-1]) if depth else (1, len(values))
    d.rectangle([l, t, w - r, h - b], outline="#90a4ae")
    for k in range(0, 11):
        x = l + (w - l - r) * k / 10
        d.line([x, t, x, h - b], fill="#eceff1")
        v = x0 + (x1 - x0) * k / 10
        d.text((x - 20, h - b + 10), f"{v:.1f}".replace(".", ",") if x1 - x0 < 100 else f"{v:.0f}", fill="#455a64", font=_font(24))
    axis = "profondità (unità del file)" if depth else "n° della misura lungo il foro"
    d.text(((w - l - r) / 2 + l - 120, h - 45), axis, fill="#455a64", font=_font(26))
    d.text((10, t + (h - t - b) / 2 - 15), "ampiezza", fill="#455a64", font=_font(24))
    pts = [(l + (w - l - r) * n / max(1, len(values) - 1), h - b - (h - t - b) * (v - low) / (top - low or 1))
           for n, v in enumerate(values)]
    d.line(pts, fill="#2e7d32", width=3)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def scan(folder, trees, imported):
    """Cosa importare dalla cartella.

    trees: {numero: (tree, ultima valutazione o None)}; imported: {(percorso relativo, mtime)} già importati.
    Ritorna (azioni, non_abbinati, non_riconosciuti); azione = dict con tree, insp, rel, mtime, ext, kind, caption,
    content (bytes) e name.
    """
    actions, unmatched, unknown = [], [], []
    if not folder.exists():
        return actions, unmatched, unknown
    numbers = set(trees)
    for p in sorted(folder.rglob("*")):
        if not p.is_file() or p.name.startswith(("~$", ".")):
            continue
        rel = str(p.relative_to(folder))
        mtime = int(p.stat().st_mtime)
        if (rel, mtime) in imported:
            continue
        suf = p.suffix.lower()
        if suf not in ATTACH and suf not in SERIES:
            unknown.append(rel)
            continue
        n = _tree_number(rel, numbers) or (_pdf_number(p, numbers) if suf == ".pdf" else None)
        if not n:
            unmatched.append(rel)
            continue
        tree, insp = trees[n]
        meas = _measure(rel)
        if suf in ATTACH:
            ext, kind = ATTACH[suf]
            actions.append({"tree": tree, "insp": insp, "rel": rel, "mtime": mtime, "ext": ext, "kind": kind,
                            "content": p.read_bytes(), "name": p.name,
                            "caption": " ".join(x for x in (meas, p.stem) if x)})
            continue
        try:
            got = series(p)
        except Exception:
            got = None
        if not got:
            unknown.append(rel)
            continue
        vals, depth = got
        title = f"Pianta {n}{f' – {meas}' if meas else ''} – profilo resistografico ({p.name})"
        actions.append({"tree": tree, "insp": insp, "rel": rel, "mtime": mtime, "ext": "png", "kind": "photo",
                        "content": chart(vals, title, depth), "name": f"{p.stem}.png",
                        "caption": f"{meas + ' – ' if meas else ''}profilo da {p.name}"})
    return actions, unmatched, unknown
