"""Ricerca dei clienti per compilare i preventivi: anagrafica clienti e registri delle offerte, più i preventivi dell'app.

- Anagrafica: Z:/Registri/ANAGRAFE CLIENTI - NON SPOSTARE (i due Excel, ferma al 2022);
- registri offerte: quello aziendale (R-720-04, 2022-2026) e quello del Dott. Faggiana, con i clienti più recenti.
I file si leggono soltanto, mai modificati. L'indice si ricostruisce da solo quando uno dei file cambia (controllo al
massimo ogni 10 minuti); la prima lettura richiede qualche secondo e avviene in background all'avvio del server.
"""
import json
import re
import threading
import time
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"
ANAGRAFICA_DIR = "Z:/Registri/ANAGRAFE CLIENTI - NON SPOSTARE"
REGISTERS = ["Z:/Registri/R-720-04 REGISTRO OFFERTE SERVIZI.xlsx",
             "Z:/Contratti - Preventivi/SIMONE FAGGIANA/REGISTRO OFFERTE - DOTT. FAGGIANA.xlsx"]
CHECK_EVERY = 600
_index = {"records": [], "stamp": None, "checked": 0}
_lock = threading.Lock()


def _config():
    return json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}


def _sources():
    cfg = _config()
    folder = Path(cfg.get("anagrafica_dir") or ANAGRAFICA_DIR)
    ana = sorted([p for p in folder.glob("*") if p.suffix.lower() == ".xlsx"], key=lambda p: p.stat().st_mtime) \
        if folder.exists() else []
    regs = [Path(p) for p in cfg.get("registri_offerte", REGISTERS) if Path(p).exists()]
    return ana, regs


def _s(v):
    return re.sub(r"\s+", " ", str(v or "")).strip()


SMALL = {"di", "del", "della", "dei", "degli", "delle", "da", "dal", "dalla", "de", "e", "al", "alla", "ai", "in", "con", "sul"}


def _tc(s):
    """'VIA CAPRERA, 24' -> 'Via Caprera, 24'; i testi già scritti in minuscolo restano come sono."""
    if not s or s != s.upper():
        return s
    words = s.lower().split(" ")
    return " ".join(w if k and w in SMALL else w[:1].upper() + w[1:] for k, w in enumerate(words)).replace("D'", "d'")


def kind_of(name):
    """Tipologia del preventivo dalla ragione sociale."""
    n = name.upper()
    if re.search(r"\b(CONDOMINIO|COND\.|SUPERCONDOMINIO|RESIDENZA)\b", n):
        return "Condominio"
    if re.search(r"\b(COMUNE|PROVINCIA|REGIONE|PARROCCHIA|SCUOLA|ISTITUTO|ASST|ATS|PARCO)\b", n):
        return "Ente pubblico"
    if re.search(r"\b(S\.?R\.?L|S\.?P\.?A|S\.?N\.?C|S\.?A\.?S|SOCIET|COOP|STUDIO|IMMOBILIARE|SRLS)\b", n):
        return "Azienda"
    return "Privato"


def _anagrafica(path):
    out = []
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = wb.worksheets[0].iter_rows(values_only=True)
    head = None
    for r in rows:
        if head is None:
            if r and "Ragione sociale" in [_s(c) for c in r]:
                head = {_s(c): k for k, c in enumerate(r) if c}
            continue
        get = lambda k: _s(r[head[k]]) if k in head and head[k] < len(r) else ""  # noqa: E731
        name = get("Ragione sociale")
        if not name or get("Stato anagrafica").lower().startswith("non"):
            continue
        # nella colonna "Num. telefono" spesso c'è il nome del referente o dell'amministratore, non un numero
        tel = get("Num. telefono")
        phone = tel if re.fullmatch(r"[\d\s+/.()-]{6,}", tel) else ""
        out.append({"code": get("Codice"), "name": name, "address": _tc(get("Indirizzo")), "comune": _tc(get("Comune")),
                    "prov": get("Provincia")[:2].upper(), "phone": phone, "email": get("Indirizzo e-mail"),
                    "admin": get("AMMINISTRATORE") or (tel if not phone else ""), "type": kind_of(name),
                    "source": "anagrafica", "year": 2022})
    wb.close()
    return out


def _register(path):
    """Clienti dei registri offerte: una voce per ragione sociale, la più recente."""
    out = []
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    for ws in wb.worksheets:
        if not re.fullmatch(r"20\d\d", ws.title.strip()):
            continue
        head = None
        for r in ws.iter_rows(values_only=True):
            if head is None:
                if r and "Ragione Sociale" in [_s(c) for c in r]:
                    head = {_s(c).split("\n")[0]: k for k, c in enumerate(r) if c}
                continue
            get = lambda k: _s(r[head[k]]) if k in head and head[k] < len(r) else ""  # noqa: E731
            name = get("Ragione Sociale")
            if not name:
                continue
            city = get("Città")
            m = re.match(r"(.*?)\s*\((\w\w)\)\s*$", city)
            note = get("Note")
            admin = re.search(r"amministrat\w*\s*(?:da)?:?\s*(.+)", note, re.I)
            code = get("Codice Cliente")
            out.append({"code": code[:-2] if code.endswith(".0") else code, "name": name, "address": get("Sito Servizio (Via)") or
                        next((_s(r[k]) for h, k in head.items() if h.startswith("Sito Servizio") and k < len(r)), ""),
                        "comune": _tc(m.group(1) if m else city), "prov": (m.group(2).upper() if m else ""), "phone": "", "email": "",
                        "admin": admin.group(1)[:80] if admin else "",
                        "type": get("Tipologia Cliente") or kind_of(name), "source": "registro offerte", "year": int(ws.title)})
    wb.close()
    return out


def _stamp(files):
    return tuple((str(p), p.stat().st_mtime) for p in files)


def _rebuild():
    ana, regs = _sources()
    stamp = _stamp(ana + regs)
    if stamp == _index["stamp"]:
        return
    by = {}
    for path in ana:  # dal file più vecchio al più nuovo: a parità di codice vince il più recente
        for c in _anagrafica(path):
            by[("A", c["code"] or c["name"].upper())] = c
    for path in regs:
        for c in _register(path):
            key = ("R", c["name"].upper())
            if key not in by or by[key]["year"] <= c["year"]:
                by[key] = c
    _index.update(records=list(by.values()), stamp=stamp)


def refresh(force=False):
    """Aggiorna l'indice se i file sono cambiati (al massimo ogni CHECK_EVERY secondi, salvo force)."""
    with _lock:
        if not force and time.time() - _index["checked"] < CHECK_EVERY and _index["records"]:
            return
        _index["checked"] = time.time()
        try:
            _rebuild()
        except Exception as e:  # anagrafica non raggiungibile (NAS spento): resta l'ultimo indice
            print("Anagrafica clienti non letta:", e)


def _norm(s):
    return re.sub(r"[^a-z0-9 ]", " ", s.lower().replace("’", "'")).split()


TITLES = {"dott", "dottssa", "rag", "geom", "sig", "sigra", "arch", "ing", "avv", "p", "i", "per"}


def search(q, quotes=(), limit=12, names_only=False):
    """Clienti che contengono tutte le parole cercate (ragione sociale, codice, comune, indirizzo, amministratore).
    names_only: solo nella ragione sociale, senza titoli (per trovare lo studio di un amministratore)."""
    refresh()
    words = _norm(q)
    if names_only:
        words = [w for w in words if w not in TITLES]
    if not words:
        return []
    app = [{"code": d.get("client_code") or "", "name": d.get("client") or "", "address": "", "comune": "", "prov": "",
            "client_address": d.get("client_address") or "", "phone": "", "email": "", "admin": "",
            "type": d.get("client_type") or kind_of(d.get("client") or ""), "source": "preventivi dell'app",
            "year": int((d.get("date") or "0000")[:4] or 0)} for d in quotes if d.get("client")]
    hits = []
    for c in _index["records"] + app:
        hay = " ".join(_norm(" ".join([c["name"], c["code"], c["comune"], c["address"], c["admin"]])))
        if names_only:
            hay = " ".join(_norm(c["name"]))
        if all(w in hay for w in words):
            name = " ".join(_norm(c["name"]))
            in_name = all(w in name for w in words)  # prima chi ha le parole nel nome, poi per amministratore o indirizzo
            hits.append((not in_name, not name.startswith(" ".join(words)), -c["year"], c["name"], c))
    hits.sort(key=lambda h: h[:4])
    seen, out = set(), []
    for *_, c in hits:
        k = (c["name"].upper(), c["code"])
        if k not in seen:
            seen.add(k)
            out.append(c)
        if len(out) >= limit:
            break
    return out


threading.Thread(target=refresh, kwargs={"force": True}, daemon=True, name="anagrafica").start()
