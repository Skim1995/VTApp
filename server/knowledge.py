"""Base di conoscenze per l'IA: sezioni dei file knowledge/*.md e brani dei regolamenti PDF di comuni e parchi.

L'IA la usa solo per spiegare brevemente fatti già rilevati e per citare la norma pertinente, mai come fonte di dati.
Per ogni pianta vengono scelte le sezioni pertinenti (funghi rilevati, genere, classe, criticità ambientali,
abbattimenti); i regolamenti PDF si usano quando il comune del sito (o il parco indicato nei vincoli) corrisponde.
L'indice (knowledge/indice.json) si ricostruisce quando cambiano i file o dopo 7 giorni.
"""
import json
import re
import time
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parent.parent
KDIR = ROOT / "knowledge"
INDEX = KDIR / "indice.json"
CONFIG = ROOT / "config.json"
DEFAULT_SOURCE = "Z:/Documenti Clienti/RELAZIONI/Indagini di stabilità"
PDF_NAME = re.compile(r"regolament|normativa|reg_|norme|autocertific|taglio|procedur", re.I)
RELEVANT = re.compile(r"alber|abbatt|potatur|taglio|essenz|piantagion|compensaz|reimpiant|verde|distanz", re.I)


def _source():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    return Path(cfg.get("archivio_relazioni", DEFAULT_SOURCE))


def _md_entries():
    out = []
    for p in sorted(KDIR.glob("*.md")):
        text = re.sub(r"<!--.*?-->", "", p.read_text(encoding="utf-8"), flags=re.S)
        for part in re.split(r"^## ", text, flags=re.M)[1:]:
            title, _, body = part.partition("\n")
            out.append({"kind": "md", "source": p.stem, "title": title.strip(), "text": body.strip()})
    return out


# Regolamenti da cui attingere, in "DOCUMENTI COMUNI E PARCHI" dell'archivio delle relazioni:
#   COMUNI/<Comune>/…                       regolamenti del verde, edilizi, PGT, moduli del comune del sito
#   PARCHI E AREE PROTETTE/<Parco>/…         PTC, PIF, regolamenti dell'ente parco (scelto nei dati del parco)
#   NORMATIVA REGIONALE E NAZIONALE/…        valgono ovunque
# Le cartelle già presenti al primo livello (es. "VARESE AGGIORNATO AL …") restano valide: valgono per il comune o
# il parco con lo stesso nome.
RULES = "DOCUMENTI COMUNI E PARCHI"
COMUNI, PARCHI, GENERALI = "COMUNI", "PARCHI E AREE PROTETTE", "NORMATIVA REGIONALE E NAZIONALE"
README = """Regolamenti da cui attinge l'app VTA per le relazioni (si usano i PDF; quelli scansionati vengono trascritti).

COMUNI\\<Comune>                      regolamento del verde, regolamento edilizio, norme del PGT, moduli
PARCHI E AREE PROTETTE\\<Parco>       PTC, PIF, regolamenti e procedure dell'ente parco
NORMATIVA REGIONALE E NAZIONALE       leggi e regolamenti che valgono ovunque

La cartella del comune ha il nome del comune (es. "Cardano al Campo"); il parco si sceglie nei dati del parco,
nell'app. Un PDF aggiunto qui viene letto dall'app alla relazione successiva.
"""


def rules_base():
    return _source() / RULES


def _label(name):
    """'VARESE AGGIORNATO AL 30-09-2026' -> 'varese'."""
    return re.sub(r"\s+aggiornat[oa].*$", "", name.strip(), flags=re.I).strip().lower()


def ensure_rules():
    base = rules_base()
    for d in (COMUNI, PARCHI, GENERALI):
        (base / d).mkdir(parents=True, exist_ok=True)
    if not (base / "LEGGIMI.txt").exists():
        (base / "LEGGIMI.txt").write_text(README, encoding="utf-8")
    return base


def _owner(rel):
    """Di chi è un documento di RULES: ("comune" | "parco" | "generale" | "cartella", nome in minuscolo)."""
    parts = re.split(r"[\\/]", rel)
    if parts[0] != RULES or len(parts) < 3:
        return None, ""
    if parts[1] == COMUNI:
        return ("comune", _label(parts[2])) if len(parts) > 3 else (None, "")
    if parts[1] == PARCHI:
        return ("parco", _label(parts[2])) if len(parts) > 3 else (None, "")
    if parts[1] == GENERALI:
        return "generale", ""
    return "cartella", _label(parts[1])


def _applies(rel, site):
    kind, name = _owner(rel)
    comune = (site.get("comune") or "").strip().lower()
    park = _label(site.get("park") or "")
    constraints = (site.get("constraints") or "").lower()
    if kind == "generale":
        return True
    if kind == "comune":
        return bool(comune) and name == comune
    if kind in ("parco", "cartella"):
        return bool(name) and (name in (comune, park) or name in constraints)
    return False


def site_rules(site):
    """Documenti che valgono per il sito, cartella del comune e parchi disponibili (per i dati del parco nell'app)."""
    try:
        base = ensure_rules()
    except OSError:
        return {"ok": False, "error": "archivio delle relazioni non raggiungibile"}
    docs = []
    for p in sorted(base.rglob("*.pdf")):
        if "_da_eliminare" in str(p) or p.parent == base:
            continue
        rel = str(p.relative_to(_source()))
        if _applies(rel, site):
            kind, name = _owner(rel)
            docs.append({"kind": kind, "body": name.title() if name else "Normativa generale", "name": p.name, "path": str(p)})
    comune = (site.get("comune") or "").strip()
    parks = sorted({_label(d.name).title() for d in (base / PARCHI).iterdir() if d.is_dir()}
                   | {_label(d.name).title() for d in base.iterdir()
                      if d.is_dir() and d.name not in (COMUNI, PARCHI, GENERALI) and not d.name.startswith("Claude")
                      and _label(d.name) != comune.lower()})
    folder = next((d for d in (base / COMUNI).iterdir() if d.is_dir() and _label(d.name) == comune.lower()), None)         if comune else None
    return {"ok": True, "base": str(base), "docs": docs, "parks": parks,
            "comune_folder": str(folder or (base / COMUNI / comune)) if comune else "", "comune_exists": bool(folder)}


def make_comune_folder(comune):
    from catalog import clean
    folder = ensure_rules() / COMUNI / clean(comune)
    folder.mkdir(exist_ok=True)
    return str(folder)


def _pdfs(src):
    found = []
    base = src / RULES
    if base.exists():
        found += [p for p in base.rglob("*.pdf") if "_da_eliminare" not in str(p)]
    found += [p for p in src.rglob("*.pdf") if PDF_NAME.search(p.name) and p not in found and "DOCUMENTI COMUNI" not in str(p)]
    return found


OCR_DIR = KDIR / "ocr"


def _ocr(p, d):
    """Testo delle pagine di un PDF scansionato, trascritto una volta dal modello revisore (legge le immagini)."""
    import hashlib
    import ai
    OCR_DIR.mkdir(exist_ok=True)
    cache = OCR_DIR / (hashlib.sha1(f"{p}{p.stat().st_mtime}".encode()).hexdigest()[:16] + ".txt")
    if cache.exists():
        return cache.read_text(encoding="utf-8").split("\f")
    if not ai.available() or len(d) > 40:
        return []
    pages = []
    for page in d:
        png = page.get_pixmap(dpi=150).tobytes("png")
        pages.append(ai.chat("Trascrivi fedelmente tutto il testo di questa pagina di un documento normativo italiano, "
                             "senza commenti né riassunti. Se una parola è illeggibile scrivi [illeggibile].",
                             model_id=ai.reviewer_model() or ai.model(), system="", images=[png], max_tokens=8000))
    cache.write_text(f"{p}\n" + "\f".join(pages), encoding="utf-8")
    return pages


def _pdf_entries(src):
    out = []
    for p in _pdfs(src):
        rel = str(p.relative_to(src))
        try:
            with fitz.open(p) as d:
                texts = [page.get_text() for page in d]
                if sum(len(t.strip()) for t in texts) < 50:  # scansione senza testo
                    texts = _ocr(p, d)
            for n, raw in enumerate(texts, 1):
                text = re.sub(r"\s+", " ", raw).strip()
                for k in range(0, len(text), 1400):
                    chunk = text[k:k + 1600]
                    if len(chunk) > 200 and RELEVANT.search(chunk):
                        out.append({"kind": "pdf", "source": rel, "title": f"{p.stem}, pag. {n}", "text": chunk})
        except Exception:
            continue
    return out


def build():
    src = _source()
    entries = _md_entries() + (_pdf_entries(src) if src.exists() else [])
    INDEX.write_text(json.dumps({"built": time.time(), "entries": entries}, ensure_ascii=False), encoding="utf-8")
    return len(entries)


def _load():
    newest_md = max((p.stat().st_mtime for p in KDIR.glob("*.md")), default=0)
    try:  # un regolamento appena aggiunto nelle cartelle si usa subito
        newest_md = max([newest_md] + [p.stat().st_mtime for p in rules_base().rglob("*.pdf")])
    except OSError:
        pass
    stale = (not INDEX.exists() or INDEX.stat().st_mtime < newest_md
             or time.time() - json.loads(INDEX.read_text(encoding="utf-8")).get("built", 0) > 7 * 86400)
    if stale:
        try:
            build()
        except Exception:
            if not INDEX.exists():
                return _md_entries()
    return json.loads(INDEX.read_text(encoding="utf-8"))["entries"]


def _md(entries, source, title_pred):
    return [e for e in entries if e["kind"] == "md" and e["source"] == source and title_pred(e["title"])]


def _local_rules(entries, site, query, k=2):
    """Brani dei regolamenti che valgono per il sito (comune, parco scelto o citato nei vincoli, normativa generale),
    i più pertinenti alla richiesta. I PDF fuori da RULES (allegati di vecchie relazioni) valgono se il loro percorso
    contiene il nome del comune ("Cardano al Campo" -> "cardano")."""
    comune = (site.get("comune") or "").lower()
    first = next((w for w in re.findall(r"[a-zà-ù]+", comune) if len(w) >= 4), "")

    def match(e):
        if e["source"].startswith(RULES):
            return _applies(e["source"], site)
        return bool(first) and first in e["source"].lower()

    mine = [e for e in entries if e["kind"] == "pdf" and match(e)]
    q = set(query.lower().split())
    return sorted(mine, key=lambda e: -sum(e["text"].lower().count(w) for w in q))[:k]


PRUNING = re.compile(r"potatur|tagli|diradament|innalzament|alleggeriment|rimonda|contenimento|capitozz", re.I)


def for_tree(td, i, site):
    """Sezioni pertinenti alla pianta: [(fonte, titolo, testo)]."""
    entries = _load()
    sel = []
    evs = i.get("evidences", [])
    fungi = [e.get("fungus") for e in evs if e.get("fungus") and e["fungus"] != "Da determinare"]
    if fungi or any(e.get("type") in ("Carpoforo (fungo)", "Carie / legno degradato") for e in evs):
        sel += _md(entries, "patogeni", lambda t: t == "Tipi di carie")
    for f in fungi:
        genus = f.split(" ")[0]
        sel += _md(entries, "patogeni", lambda t, g=genus: t.startswith(g))
    genus = (td.get("species") or "").split(" ")[0]
    if genus:
        sel += _md(entries, "specie", lambda t, g=genus: t.split(" ")[0] == g)
    # difetti strutturali selezionati nella scheda o registrati come criticità
    noted = " ".join(" ".join(v) for v in i.get("chips", {}).values()).lower() + " " + \
        " ".join((e.get("type") or "") for e in evs).lower()
    for e in entries:
        if e["kind"] == "md" and e["source"] == "difetti":
            words = [w for w in re.findall(r"[a-zà-ù]{5,}", e["title"].lower())]
            if any(w[:7] in noted for w in words):  # radice comune: "capitozzatura" ~ "capitozzato", "codominanza" ~ "codominanti"
                sel.append(e)
    cpc = i.get("cpc")
    chips = i.get("chips", {})
    text_all = json.dumps(i, ensure_ascii=False).lower()
    if cpc in ("C/D", "D") or i.get("next_check"):
        sel += _md(entries, "protocollo_sia", lambda t: t.startswith("Classi"))
    if "capitozz" in text_all:
        sel += _md(entries, "protocollo_sia", lambda t: "capitozzatura" in t.lower())
    if chips.get("limiti"):
        sel += _md(entries, "protocollo_sia", lambda t: t.startswith("Limiti"))
    if i.get("instrumental") == "Eseguita":
        sel += _md(entries, "protocollo_sia", lambda t: t.startswith("Analisi visiva"))
    env = " ".join(e.get("type") or "" for e in evs if e.get("zone") == "ambiente").lower()
    if "confine" in env or (i.get("confine_dist") and float(str(i["confine_dist"]).replace(",", ".") or 9) < 3):
        sel += _md(entries, "normativa", lambda t: "892" in t or "894" in t)
    if "proprietà confinante" in env or "rami su" in env:
        sel += _md(entries, "normativa", lambda t: "896" in t)
    if "visibilità" in env or "segnaletica" in env:
        sel += _md(entries, "normativa", lambda t: "Codice della strada" in t)
    if genus == "Platanus" or any(x in text_all for x in ("popillia", "anoplophora")):
        sel += _md(entries, "normativa", lambda t: t.startswith("Organismi"))
    if cpc == "D" or "abbatt" in text_all:
        sel += _md(entries, "normativa", lambda t: t.startswith("Autorizzazioni"))
        sel += _local_rules(entries, site, "abbattimento alberi autorizzazione taglio compensazione sostituzione")
    if PRUNING.search(" ".join(chips.get("int1", []) + chips.get("int2", []))):
        sel += _local_rules(entries, site, "potatura periodo tagli diametro capitozzatura nidificazione autorizzazione", k=1)
    seen, out = set(), []
    for e in sel:
        if e["title"] not in seen:
            seen.add(e["title"])
            out.append(e)
    return out


def for_park(site, insps):
    entries = _load()
    sel = _md(entries, "protocollo_sia", lambda t: t.startswith(("Classi", "Limiti")))
    sel += _md(entries, "normativa", lambda t: "2051" in t)
    if any(i.get("cpc") == "D" or "abbatt" in json.dumps(i, ensure_ascii=False).lower() for i in insps):
        sel += _md(entries, "normativa", lambda t: t.startswith("Autorizzazioni"))
        sel += _local_rules(entries, site, "abbattimento alberi autorizzazione taglio compensazione sostituzione")
    if any(PRUNING.search(" ".join((i.get("chips") or {}).get("int1", []))) for i in insps):
        sel += _local_rules(entries, site, "potatura periodo tagli diametro capitozzatura nidificazione autorizzazione", k=1)
    return sel


def as_text(entries, max_chars=7000):
    out, size = [], 0
    for e in entries:
        piece = f"[Fonte: {e['source']} – {e['title']}] {e['text']}"
        if size + len(piece) > max_chars:
            piece = piece[:max(0, max_chars - size)]
        if not piece:
            break
        out.append(piece)
        size += len(piece)
    return "\n\n".join(out)


def sources(entries):
    return [f"{e['source']} – {e['title']}" for e in entries]
