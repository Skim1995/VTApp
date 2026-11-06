"""Apprendimento dalle correzioni del tecnico.

1. Per ogni relazione generata si salva un'istantanea dei testi prodotti (data/snapshots).
2. Quando nella cartella del parco c'è un Word modificato dopo la generazione (lo stesso file o una versione successiva,
   es. "… V1 DEF.docx"), ogni paragrafo generato viene abbinato al paragrafo corrispondente del Word corretto.
   Le coppie modificate diventano correzioni (templates/correzioni.json).
3. Le correzioni servono in due modi: le più simili vengono mostrate all'IA mentre scrive; periodicamente l'IA le
   riassume in preferenze di stile (templates/preferenze.md, sezione automatica), che entrano nelle sue regole.
   La sezione "Preferenze scritte da te" dello stesso file non viene mai toccata.
"""
import difflib
import hashlib
import json
import re
import time
from pathlib import Path

import docx

ROOT = Path(__file__).resolve().parent.parent
SNAP = ROOT / "data" / "snapshots"
CORR = ROOT / "templates" / "correzioni.json"
PREFS = ROOT / "templates" / "preferenze.md"
STATE = ROOT / "data" / "learn_state.json"
AUTO_HEAD = "## Preferenze ricavate dalle correzioni (automatiche)"
MANUAL_HEAD = "## Preferenze scritte da te"


def _read(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _write(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def save_snapshot(docx_path, site_id, used):
    SNAP.mkdir(parents=True, exist_ok=True)
    paras = [{"text": t, "block": u["block"], "species": u["species"], "ai": u["ai"]}
             for u in used for t in u["paras"] if len(t) >= 60]
    name = hashlib.sha1(str(docx_path).encode()).hexdigest()[:16]
    _write(SNAP / f"{name}.json", {"path": str(docx_path), "site_id": site_id, "generated": time.time(), "paragraphs": paras})


def _plain(text):
    return re.sub(r"\*+|\[\[|\]\]", "", text).strip()


def _candidates(snap):
    """Word corretti: lo stesso file modificato dopo la generazione, o versioni successive nella stessa cartella."""
    p = Path(snap["path"])
    if not p.parent.exists():
        return []
    base = re.sub(r"\s+V\d+$", "", p.stem)
    out = []
    for f in p.parent.glob("*.docx"):
        if "registro di revisione" in f.name or f.name.startswith("~$"):
            continue
        newer = f.stat().st_mtime > snap["generated"] + 5  # l'istantanea si salva subito dopo il Word generato
        if newer and (f == p or f.stem.startswith(base) or f.stem.startswith(p.stem)):
            out.append(f)
    return out


def _pairs(generated, final_paras):
    """Coppie (generato, corretto) per i paragrafi modificati ma riconoscibili."""
    pairs = []
    for g in generated:
        orig = _plain(g["text"])
        best, score = None, 0.0
        for f in final_paras:
            sm = difflib.SequenceMatcher(None, orig, f, autojunk=False)
            if sm.real_quick_ratio() < 0.5 or sm.quick_ratio() < 0.5:
                continue
            r = sm.ratio()
            if r > score:
                best, score = f, r
        if best and 0.55 <= score < 0.985:
            pairs.append({**g, "orig": orig, "final": best, "similarity": round(score, 3)})
    return pairs


def scan():
    """Cerca Word corretti per tutte le relazioni generate; restituisce il numero di nuove correzioni."""
    state = _read(STATE, {})
    corrections = _read(CORR, [])
    known = {hashlib.sha1((c["orig"] + c["final"]).encode()).hexdigest() for c in corrections}
    added = 0
    for sp in SNAP.glob("*.json"):
        snap = _read(sp, {})
        for f in _candidates(snap):
            key = f"{sp.name}|{f}|{f.stat().st_mtime}"
            if key in state:
                continue
            try:
                final = [p.text.strip() for p in docx.Document(f).paragraphs if len(p.text.strip()) >= 40]
            except Exception:
                continue
            for pr in _pairs(snap["paragraphs"], final):
                h = hashlib.sha1((pr["orig"] + pr["final"]).encode()).hexdigest()
                if h in known:
                    continue
                known.add(h)
                corrections.append({"block": pr["block"], "species": pr["species"], "orig": pr["orig"], "final": pr["final"],
                                    "ai": pr["ai"], "source": f.name, "date": time.strftime("%Y-%m-%d")})
                added += 1
            state[key] = time.time()
    _write(CORR, corrections)
    _write(STATE, state)
    # regole generali solo con abbastanza materiale: almeno 8 correzioni da almeno 2 relazioni diverse
    if added and len(corrections) >= 8 and len({c["source"] for c in corrections}) >= 2:
        try:
            derive_preferences(corrections)
        except Exception as e:
            print("Preferenze non aggiornate:", e)
    return added


def _diff(orig, final):
    """Solo le modifiche, parola per parola: '- tolto' / '+ aggiunto'."""
    a, b = orig.split(), final.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op in ("replace", "delete"):
            out.append("- " + " ".join(a[i1:i2]))
        if op in ("replace", "insert"):
            out.append("+ " + " ".join(b[j1:j2]))
    return "; ".join(out)


def derive_preferences(corrections):
    """Riassume le correzioni più recenti in preferenze di stile (sezione automatica di preferenze.md)."""
    import ai
    if not ai.available():
        return
    sample = corrections[-60:]
    pairs = "\n".join(f"[{c['source']} · {c['block']}] {_diff(c['orig'], c['final'])}" for c in sample)
    text = ai.chat("Queste sono le modifiche (parola per parola: '-' testo tolto, '+' testo aggiunto) che un dottore agronomo "
                   "ha apportato ai testi generati per le sue relazioni di valutazione della stabilità degli alberi. Ricava "
                   "solo le preferenze che emergono dalle MODIFICHE ricorrenti (cosa toglie, aggiunge o riformula), non dal "
                   "contenuto dei testi. Ogni regola deve essere osservata in almeno tre modifiche di almeno due relazioni "
                   "diverse; se non ce ne sono, rispondi soltanto 'NESSUNA'. Al massimo 12 regole brevi e verificabili, una per "
                   "riga che inizia con '- '.\n\n" + pairs,
                   system="", model_id=ai.reviewer_model() or None)
    rules = "\n".join(l for l in text.splitlines() if l.strip().startswith("- "))
    if not rules:
        return
    current = PREFS.read_text(encoding="utf-8") if PREFS.exists() else ""
    manual = current.split(AUTO_HEAD)[0].strip() or (
        f"# Preferenze di scrittura\n\n{MANUAL_HEAD}\n<!-- Scrivi qui le tue regole (una per riga, iniziando con '- '): "
        "l'IA le seguirà sempre. Questa sezione non viene mai modificata dal programma. -->\n")
    PREFS.write_text(f"{manual}\n\n{AUTO_HEAD}\n<!-- Aggiornata il {time.strftime('%d/%m/%Y')} da {len(corrections)} "
                     f"correzioni. Viene riscritta a ogni aggiornamento: per renderne una permanente, copiala sopra. -->\n"
                     f"{rules}\n", encoding="utf-8")


def preferences():
    """Testo delle preferenze (scritte e ricavate) da aggiungere alle regole dell'IA."""
    if not PREFS.exists():
        return ""
    text = re.sub(r"<!--.*?-->", "", PREFS.read_text(encoding="utf-8"), flags=re.S)
    rules = [l for l in text.splitlines() if l.strip().startswith("- ")]
    return "\n".join(rules)


def similar(block, text, k=4):
    """Correzioni passate più simili per tipo di blocco e contenuto, come esempi per l'IA."""
    corrections = _read(CORR, [])
    if not corrections:
        return ""
    words = set(re.findall(r"[a-zà-ù]{5,}", text.lower()))

    def score(c):
        return (3 if c["block"] == block else 0) + len(words & set(re.findall(r"[a-zà-ù]{5,}", c["orig"].lower()))) * 0.3

    best = [c for c in sorted(corrections, key=score, reverse=True)[:k] if score(c) > 1]
    return "\n\n".join(f"TESTO GENERATO: {c['orig']}\nCOME L'HA CORRETTO IL TECNICO: {c['final']}\nMODIFICHE: {_diff(c['orig'], c['final'])}"
                       for c in best)


def stats():
    corrections = _read(CORR, [])
    return {"corrections": len(corrections), "preferences": len(preferences().splitlines()) if preferences() else 0,
            "snapshots": len(list(SNAP.glob("*.json"))) if SNAP.exists() else 0}
