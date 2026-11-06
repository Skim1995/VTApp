"""Banco di prova dell'IA sulle relazioni passate del tecnico.

Per ogni relazione di riferimento:
1. dal testo originale (Analisi e Risultati) il revisore ricava i dati come sarebbero stati inseriti nell'app, con
   appunti telegrafici; il risultato è salvato in data/banco_prova/casi/<caso>.json e si può correggere a mano;
2. con quei dati l'agente rigenera analisi e conclusioni, senza vedere la relazione originale tra gli esempi;
3. il revisore confronta testo generato e originale: punteggi 1-10 (fedeltà, completezza, stile, terminologia) e
   differenze principali.
Ogni esecuzione produce un Word di confronto e si aggiunge allo storico, per vedere se le modifiche migliorano.
"""
import json
import re
import time
from pathlib import Path

import docx

import ai
import corpus
import knowledge
import report
import report_text as rt
from learn import _plain

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "banco_prova"
CASES = OUT / "casi"
VOCAB = ROOT / "web" / "vocab.js"
# relazione di riferimento -> parola chiave degli esempi di stile da nascondere all'IA durante la prova.
# L'elenco sta in templates/banco_prova.json, fuori dal repository perché contiene i nomi dei clienti.
CASES_FILE = ROOT / "templates" / "banco_prova.json"
DEFAULT_CASES = json.loads(CASES_FILE.read_text(encoding="utf-8")) if CASES_FILE.exists() else {}
SCORES = ("fedelta", "completezza", "stile", "terminologia")
EXTRA = "interpretazione"  # voto a parte per l'interpretazione diagnostica proposta (non entra nel confronto storico)


def _vocab():
    """Voci rapide e sintesi dell'app (da web/vocab.js), da usare nell'estrazione dei dati."""
    js = VOCAB.read_text(encoding="utf-8")
    block = js[js.index("export const CHIPS"):js.index("};", js.index("export const CHIPS"))]
    chips = {k: re.findall(r"'([^']+)'", v) for k, v in re.findall(r"(\w+): \[(.*?)\]", block, re.S)}
    syn = re.findall(r"'([^']+)'", js[js.index("export const SYNTHESIS"):js.index("];", js.index("export const SYNTHESIS"))])
    crit = re.findall(r"^\s+'([^']+)': \{ zones", js, re.M) + ["Altro"]
    return chips, syn, crit


def _sections(path):
    """Testo originale: introduzione/descrizione, analisi, conclusioni (paragrafi e celle di tabella)."""
    d = docx.Document(path)
    parts, cur = {"descrizione": [], "analisi": [], "conclusioni": []}, None
    for p in d.paragraphs:
        t = p.text.strip()
        if p.style.name.startswith("Heading"):
            low = t.lower()
            cur = ("descrizione" if "descrizione" in low else "analisi" if low.startswith("analisi")
                   else "conclusioni" if low.startswith("risultati") else None if "materiali" in low or "bibliograf" in low else cur)
            continue
        if t.startswith("Auspicando"):
            cur = None
        if cur and t and p.style.name != "Caption":
            parts[cur].append(t)
    return {k: "\n\n".join(v) for k, v in parts.items()}


def _slug(rel):
    return re.sub(r"[^A-Za-z0-9]+", "_", Path(rel).stem).strip("_")[:60]


def extract(rel, src):
    """Dati strutturati ricavati dalla relazione originale (cache modificabile a mano)."""
    CASES.mkdir(parents=True, exist_ok=True)
    cache = CASES / f"{_slug(rel)}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    secs = _sections(src / rel)
    chips, syn, crit = _vocab()
    schema = {
        "alberi": [{"numero": "1", "specie": "Genere specie", "nome_comune": "",
                    "valutazione": {
                        "diam_130": "cm", "circ_colletto": "m", "circ_1m": "m", "height": "m", "height_class": "<6|6-12|12-16|16-23|>23",
                        "vigor": "Buono|Discreto|Scarso|Compromesso|Morto", "dieback": "%",
                        "chips": {z: f"elenco tra: {', '.join(chips.get(z, []))}" for z in
                                  ("radici", "colletto", "tronco", "chioma", "bersagli", "anamnesi", "limiti", "inclinazione")},
                        "radici": "appunti telegrafici", "colletto": "appunti telegrafici", "tronco": "appunti telegrafici",
                        "chioma": "appunti telegrafici",
                        "evidences": [{"zone": "radici|colletto|tronco|chioma|ambiente", "type": f"uno tra: {', '.join(crit)}",
                                       "fungus": "", "exposure": "N|NE|E|SE|S|SO|O|NO", "severity": "Lieve|Moderata|Grave",
                                       "notes": "appunti"}],
                        "acoustic": "Regolare|Positiva|Non eseguita", "instrumental": "Non necessaria|Necessaria|Eseguita",
                        "instrumental_result": "appunti", "cpc": "A|B|C|C/D|D", "impact": "1-10",
                        "first_intervention": "appunti", "priority": "annata es. 2024-25", "synthesis": f"uno tra: {', '.join(syn)}",
                        "further_interventions": "appunti", "cadence": "Annuale|Ogni 2 anni|Ogni 2-3 anni|Ogni 3 anni|//",
                        "next_check": "anno", "memo": "altri fatti rilevanti, in forma di appunti"}}]}
    out = ai.chat("Dalla relazione seguente ricava, per ogni albero valutato, i dati che il tecnico avrebbe inserito nella "
                  "scheda dell'app durante il sopralluogo. Regole: solo fatti presenti nel testo; campi testuali come APPUNTI "
                  "telegrafici (parole chiave, non frasi della relazione); voci rapide scelte solo dagli elenchi indicati; "
                  "campi non deducibili lasciati vuoti; i valori di Pericolo [P], Impatto [I] e Rischio [R] vanno in cpc e impact.\n\n"
                  f"SCHEMA JSON:\n{json.dumps(schema, ensure_ascii=False, indent=1)}\n\n"
                  f"DESCRIZIONE DEL SITO:\n{secs['descrizione']}\n\nANALISI:\n{secs['analisi']}\n\nRISULTATI E CONCLUSIONI:\n{secs['conclusioni']}"
                  "\n\nRispondi solo con il JSON.",
                  model_id=ai.reviewer_model() or None, system="")
    data = ai._json(out) or {"alberi": []}
    data["_fonte"] = rel
    data["_originale"] = secs
    cache.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data


def generate(case, folder):
    """Analisi e conclusioni rigenerate con l'agente a partire dai dati estratti."""
    trees = case.get("alberi", [])
    out = []
    for t in trees:
        td = {"number": t.get("numero"), "species": t.get("specie"), "common": t.get("nome_comune")}
        i = {k: v for k, v in (t.get("valutazione") or {}).items() if v not in ("", None, [], {})}
        i.setdefault("chips", {})
        i.setdefault("vta", "SI")
        for e in i.get("evidences", []):
            e.setdefault("id", f"e{id(e)}")
        blocks = report.tree_blocks(td, i, len(trees) > 1)
        ks = knowledge.for_tree(td, i, {})
        texts, reasons, checks = ai.rewrite(
            "analisi V.T.A. e conclusioni di una relazione su singola pianta", {"pianta": td, "valutazione": i}, blocks,
            "Blocchi: a1 = misure, contesto, anamnesi, radici e colletto; a2 = fusto, chioma e stato vegetativo; a3 = criticità, prove "
            "strumentali e limiti dell'ispezione; concl = conclusioni con classe di propensione, impatto, rischio e prescrizioni.",
            notes=i.get("memo", ""), examples=corpus.similar(td, i, exclude_folder=folder), knowledge=knowledge.as_text(ks))
        paras = [p for name in ("a1", "a2", "a3", "concl") for p in (texts.get(name) or blocks.get(name) or [])]
        interp = ""
        if report.needs_interpretation(i):
            try:
                memo = i.get("memo", "")
                interp = ai.interpretation({"pianta": td, "valutazione": i},
                                           "\n\n".join(paras) + (f"\n\nAPPUNTI DEL TECNICO: {memo}" if memo else ""),
                                           knowledge.as_text(ks))
            except Exception as e:
                ai.log(f"--- banco di prova, interpretazione non riuscita: {e}")
        out.append({"numero": td["number"], "specie": td["species"], "testo": paras, "interpretazione": interp,
                    "ai_blocchi": len(texts), "blocchi": len([b for b in blocks.values() if b])})
    return out


def judge(original, generated):
    nl = "\n"
    gen = "\n\n".join(f"[Pianta N° {g['numero']} – {g['specie']}]{nl}" + "\n\n".join(g["testo"]) for g in generated)
    interp = "\n\n".join(f"[Pianta N° {g['numero']}] {g['interpretazione']}" for g in generated if g.get("interpretazione"))
    out = ai.chat("Confronta il TESTO GENERATO con il TESTO ORIGINALE scritto dal dottore agronomo per le stesse piante "
                  "(analisi e conclusioni). Valuta da 1 a 10: fedelta (i fatti del generato sono presenti e corretti "
                  "nell'originale, nessuna invenzione), completezza (il generato contiene i fatti e le prescrizioni "
                  "dell'originale), stile (vicinanza allo stile e alla struttura dell'originale), terminologia (correttezza "
                  "tecnica arboricolturale). Elenca le differenze principali e gli eventuali errori del generato. "
                  "I fatti presenti nel CONTESTO DELL'ORIGINALE (descrizione del sito: luogo, date, frequentazione, "
                  "bersagli) sono fatti dell'originale, non invenzioni. Le parti tra [[ e ]] sono segnaposto voluti per dati mancanti "
                  "nella scheda: penalizzale solo se il dato è scritto nel testo originale."
                  + (" Valuta a parte, da 1 a 10, anche l'INTERPRETAZIONE DIAGNOSTICA PROPOSTA (interpretazione): è una "
                     "proposta evidenziata che il tecnico conferma o elimina, quindi non entra negli altri punteggi; giudica "
                     "se è corretta, prudente e coerente con il ragionamento dell'originale." if interp else "")
                  + f"\n\nCONTESTO DELL'ORIGINALE (descrizione del sito):\n{original.get('descrizione', '')}\n\n"
                  f"TESTO ORIGINALE:\n{original['analisi']}\n\n{original['conclusioni']}\n\nTESTO GENERATO:\n{gen}\n\n"
                  + (f"INTERPRETAZIONE DIAGNOSTICA PROPOSTA:\n{interp}\n\n" if interp else "")
                  + 'Rispondi solo con JSON: {"fedelta": n, "completezza": n, "stile": n, "terminologia": n, '
                  + ('"interpretazione": n, "note_interpretazione": "...", ' if interp else "")
                  + '"differenze": ["..."], "errori": ["..."]}',
                  model_id=ai.reviewer_model() or None, system="")
    return ai._json(out) or {}


def run(src, cases=None, progress=None):
    progress = progress or (lambda msg: None)
    cases = cases or DEFAULT_CASES
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for n, (rel, hide) in enumerate(cases.items(), 1):
        if not (src / rel).exists():
            continue
        progress(f"Banco di prova: caso {n} di {len(cases)} – estrazione dati")
        case = extract(rel, src)
        progress(f"Banco di prova: caso {n} di {len(cases)} – rigenerazione")
        ai.STYLE_EXCLUDE = {hide}
        try:
            gen = generate(case, Path(rel).parent.name)
        finally:
            ai.STYLE_EXCLUDE = set()
        progress(f"Banco di prova: caso {n} di {len(cases)} – confronto con l'originale")
        verdict = judge(case["_originale"], gen)
        results.append({"caso": Path(rel).stem, "generato": gen, "giudizio": verdict, "originale": case["_originale"]})
    avg = {s: round(sum(float(r["giudizio"].get(s) or 0) for r in results) / max(1, len(results)), 1) for s in SCORES}
    hist_path = OUT / "storico.json"
    history = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else []
    run_info = {"data": time.strftime("%Y-%m-%d %H:%M"), "modello": ai.model(), "revisore": ai.reviewer_model(),
                "medie": avg, "casi": {r["caso"]: {s: r["giudizio"].get(s) for s in SCORES + (EXTRA,)} for r in results}}
    prev = None
    if history:  # confronto sugli stessi casi: i casi esclusi o aggiunti non falsano le medie
        last = history[-1]
        common = [c for c in run_info["casi"] if c in last.get("casi", {})]
        if common:
            prev = {**last, "casi_comuni": len(common),
                    "medie": {s: round(sum(float(last["casi"][c].get(s) or 0) for c in common) / len(common), 1) for s in SCORES}}
    history.append(run_info)
    hist_path.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")
    path = OUT / f"Banco di prova {time.strftime('%Y-%m-%d %H%M')}.docx"
    _write_doc(path, results, run_info, prev)
    return {"ok": True, "name": path.name, "path": str(path), "medie": avg,
            "precedente": prev["medie"] if prev else None, "casi": len(results)}


def _write_doc(path, results, info, prev):
    from docx.enum.section import WD_ORIENT
    from docx.shared import Cm, Pt
    d = docx.Document()
    sec = d.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(1.5))
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(10)
    d.add_heading("Banco di prova dell'IA", 0)
    d.add_paragraph(f"{info['data']} · scrittura: {info['modello']} · revisione: {info['revisore'] or 'nessuna'}\n"
                    "Ogni relazione passata viene ridotta ai dati di scheda e riscritta dall'agente; il revisore confronta il "
                    "risultato con il testo originale (punteggi da 1 a 10).")
    t = d.add_table(rows=1, cols=5)
    t.style = "Table Grid"
    for k, h in enumerate(["Caso", "Fedeltà", "Completezza", "Stile", "Terminologia"]):
        t.rows[0].cells[k].text = h
    for r in results:
        row = t.add_row().cells
        row[0].text = r["caso"]
        for k, s in enumerate(SCORES, 1):
            row[k].text = str(r["giudizio"].get(s, "–"))
    row = t.add_row().cells
    row[0].text = "MEDIA" + (f" (precedente, sugli stessi {prev['casi_comuni']} casi)" if prev else "")
    for k, s in enumerate(SCORES, 1):
        row[k].text = f"{info['medie'][s]}" + (f" ({prev['medie'].get(s)})" if prev else "")
    for r in results:
        d.add_page_break()
        d.add_heading(r["caso"], 1)
        g = r["giudizio"]
        if g.get(EXTRA) is not None:
            d.add_heading(f"Interpretazione diagnostica proposta: {g.get(EXTRA)}/10", 2)
            for x in r["generato"]:
                if x.get("interpretazione"):
                    d.add_paragraph(f"N° {x['numero']}: {x['interpretazione']}")
            if g.get("note_interpretazione"):
                d.add_paragraph(f"Giudizio: {g['note_interpretazione']}")
        for title, key in (("Differenze principali", "differenze"), ("Errori del testo generato", "errori")):
            if g.get(key):
                d.add_heading(title, 2)
                for x in g[key]:
                    d.add_paragraph(str(x), style="List Bullet")
        d.add_heading("Confronto", 2)
        tt = d.add_table(rows=2, cols=2)
        tt.style = "Table Grid"
        tt.rows[0].cells[0].text, tt.rows[0].cells[1].text = "Originale del tecnico", "Generato dall'agente"
        tt.rows[1].cells[0].text = (r["originale"]["analisi"] + "\n\n" + r["originale"]["conclusioni"]).strip()
        tt.rows[1].cells[1].text = "\n\n".join(f"[N° {x['numero']} – {x['specie']}]\n" + "\n\n".join(_plain(p) for p in x["testo"])
                                               for x in r["generato"])
    d.save(path)
