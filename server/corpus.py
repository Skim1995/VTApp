"""Archivio dei testi del tecnico: per ogni pianta, i passaggi più simili delle relazioni passate (stile e lessico).

Fonti (cartella "archivio_relazioni" in config.json, di default la cartella delle relazioni sul NAS):
- paragrafi tecnici delle relazioni .docx (analisi, conclusioni, gruppi), esclusi i testi fissi del metodo;
- righe del censimento più recente (file con "Censimento" nel nome): radici, colletto, tronco, chioma, interventi.
L'archivio viene ricostruito in templates/corpus_stile.json se manca o ha più di 7 giorni.
"""
import json
import re
import time
from collections import Counter
from pathlib import Path

import docx
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "templates" / "corpus_stile.json"
CONFIG = ROOT / "config.json"
DEFAULT_SOURCE = "Z:/Documenti Clienti/RELAZIONI/Indagini di stabilità"
SKIP_FILES = re.compile(r"~\$|etichette|schede unite|bozza|carta intestata|modulo|sede legale|tabelle|elenco|strumentale", re.I)
SKIP_DIRS = re.compile(r"(^|[\\/])(OLD|oldVer|PROVE|DOCUMENTI COMUNI)", re.I)
BOILERPLATE = ("La metodologia", "La procedura V.T.A.", "Gli alberi appartenenti", "Terminata l", "La classe di propensione",
               "L’impatto (I)", "L'impatto (I)", "Di seguito", "Auspicando", "Il presente studio non si sofferma", "A corredo",
               "Gli alberi possono quindi", "La valutazione del rischio, quindi", "La terza fase", "Rimanendo", "Porgo",
               "In conclusione, si auspica", "Da un lato, le alberature", "L'equilibrio, pertanto", "Questo approccio",
               "Oggetto", "L’incarico", "L'incarico")
TECH = re.compile(r"colletto|fusto|chioma|radic|carie|potatur|propensione|capitozz|branc|ricacc|secco|carpofor|cavit|"
                  r"ferit|legno|inclinaz|disseccam|abbattim", re.I)
GENERA = ("Acer Aesculus Ailanthus Albizia Alnus Betula Calocedrus Carpinus Castanea Catalpa Cedrus Celtis Chamaecyparis "
          "Chamaercyparis Cupressus Eriobotrya Fagus Fraxinus Ginkgo Gleditsia Juglans Lagerstroemia Larix Liquidambar "
          "Liriodendron Magnolia Morus Paulownia Picea Pinus Platanus Populus Prunus Quercus Robinia Salix Sequoia Sophora "
          "Taxus Thuja Tilia Ulmus Zelkova").split()
SPECIES_RE = re.compile(r"\b(" + "|".join(GENERA) + r")\s+([a-z][a-z\-]+|x\s+[a-z]+)")
STOP = set("della delle degli dello nella nelle sono come anche alla alle dalla dalle presente risulta risultano presenta "
           "presentano essere viene vengono stato stata questa questo quelle quello mediante circa".split())


def _source():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    return Path(cfg.get("archivio_relazioni", DEFAULT_SOURCE))


def _species_in(text):
    return [f"{g} {s}".replace("Chamaercyparis", "Chamaecyparis") for g, s in SPECIES_RE.findall(text)]


def _from_docx(path):
    d = docx.Document(path)
    paras = [p.text.strip() for p in d.paragraphs if p.style.name in ("Normal", "Normal (Web)", "No Spacing")]
    main = Counter(sp for p in paras for sp in _species_in(p)).most_common(1)
    main = main[0][0] if main else ""
    out = []
    for t in paras:
        if not (150 <= len(t) <= 1500) or t.startswith(BOILERPLATE) or not TECH.search(t):
            continue
        sp = _species_in(t)
        out.append({"text": t, "species": sp[0] if sp else main, "source": path.name, "folder": path.parent.name})
    return out


def _from_census(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = []
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        head = next(rows, None)
        if not head or "Radici" not in head:
            continue
        col = {str(h).strip(): k for k, h in enumerate(head) if h}
        sp_col = next((col[c] for c in ("Genere e Specie", "Gen_specie") if c in col), None)
        cpc_col = col.get("CPC")
        parts = [c for c in ("Radici", "Colletto", "Tronco", "Chioma") if c in col]
        inter = next((col[c] for c in col if c.startswith(("Primo intervento", "Intervento Sulla"))), None)
        for r in rows:
            sp = r[sp_col] if sp_col is not None else ""
            bits = [f"{p}: {r[col[p]]}" for p in parts if r[col[p]] and str(r[col[p]]).strip() not in ("//", "")]
            if not bits:
                continue
            if inter is not None and r[inter] and str(r[inter]).strip() != "//":
                bits.append(f"Intervento: {r[inter]}")
            out.append({"text": "; ".join(bits), "species": str(sp or "").replace("Chamaercyparis", "Chamaecyparis"),
                        "cpc": r[cpc_col] if cpc_col is not None else "", "source": path.name, "folder": path.parent.name})
        break
    return out


def build():
    src = _source()
    entries, seen = [], set()
    if src.exists():
        for p in sorted(src.rglob("*.docx")):
            if SKIP_FILES.search(p.name) or SKIP_DIRS.search(str(p.relative_to(src))):
                continue
            try:
                for e in _from_docx(p):
                    key = e["text"][:80]
                    if key not in seen:  # più versioni della stessa relazione: una sola volta
                        seen.add(key)
                        entries.append(e)
            except Exception:
                continue
        census = sorted((p for p in src.rglob("*Censimento*.xls*") if not SKIP_DIRS.search(str(p.relative_to(src)))
                         and not p.name.startswith("~$")), key=lambda p: p.stat().st_mtime)
        if census:
            try:
                entries += _from_census(census[-1])
            except Exception:
                pass
    CACHE.write_text(json.dumps({"built": time.time(), "source": str(src), "entries": entries}, ensure_ascii=False, indent=0),
                     encoding="utf-8")
    return len(entries)


def _load():
    if not CACHE.exists() or time.time() - json.loads(CACHE.read_text(encoding="utf-8")).get("built", 0) > 7 * 86400:
        try:
            build()
        except Exception:
            if not CACHE.exists():
                return []
    return json.loads(CACHE.read_text(encoding="utf-8"))["entries"]


def _words(text):
    return {w for w in re.findall(r"[a-zàèéìòù]{5,}", (text or "").lower()) if w not in STOP}


def similar(td, i, k=6, max_chars=6000, exclude_folder=""):
    """Passaggi dell'archivio più simili alla pianta (specie, difetti, classe), come testo per il prompt.

    exclude_folder: cartella cliente da escludere (banco di prova: non mostrare all'IA la relazione da riprodurre).
    """
    entries = [e for e in _load() if not exclude_folder or e.get("folder") != exclude_folder]
    if not entries:
        return ""
    sp = (td.get("species") or "").replace("'", "")
    genus = sp.split(" ")[0] if sp else ""
    chips = i.get("chips", {})
    words = _words(" ".join([" ".join(v) for v in chips.values()] + [str(i.get(z) or "") for z in ("radici", "colletto", "tronco", "chioma")]
                            + [e.get("type") or "" for e in i.get("evidences", [])]))

    def score(e):
        s = 0.0
        esp = (e.get("species") or "").replace("'", "")
        if genus and esp.startswith(genus):
            s += 3 + (2 if sp and esp.startswith(sp.split(" '")[0]) else 0)
        if i.get("cpc") and e.get("cpc") == i.get("cpc"):
            s += 1
        s += min(4, 0.5 * len(words & _words(e["text"])))
        if e["source"].lower().endswith(".docx"):
            s += 0.5  # le relazioni sono prosa compiuta: preferibili alle righe del censimento
        return s

    best = sorted(entries, key=score, reverse=True)[:k]
    out, size = [], 0
    for e in best:
        piece = f"[{e.get('species') or 'specie n.d.'} – {e['source']}] {e['text']}"
        if size + len(piece) > max_chars:
            break
        out.append(piece)
        size += len(piece)
    return "\n\n".join(out)
