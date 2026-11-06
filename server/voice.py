"""Note vocali della scheda pianta: il PC trascrive la registrazione e propone in quali campi mettere ogni informazione.

1. trascrizione: Microsoft MAI-Transcribe 2 via OpenRouter (ai.audio_model, configurabile con "ai_audio_model");
2. smistamento: il modello revisore legge la trascrizione e propone i valori, scelti solo tra le voci dell'app
   (l'elenco delle voci ammesse arriva dal telefono, lo stesso dei pulsanti della scheda).
Le proposte non toccano mai ciò che è già compilato: i campi pieni vengono scartati qui e di nuovo sul telefono,
le voci rapide si possono solo aggiungere. Il tecnico conferma le proposte una per una.
"""
import json
import re

import ai

SYSTEM = ("Sei l'assistente di un agronomo che compila le schede V.T.A. sul campo. Ricevi la trascrizione di una nota "
          "vocale (trascrizione automatica: correggi a senso i termini tecnici storpiati) e la scheda già compilata. Metti ogni informazione detta nel campo giusto, scegliendo solo tra le "
          "voci ammesse. Non inventare nulla che non sia detto; non dedurre classi CPC, impatto o interventi se non sono "
          "detti esplicitamente. Rispondi solo con JSON valido.")


def transcribe(wav):
    return ai.transcribe(wav)


def _empty(v):
    return v is None or v == "" or v == [] or v == {}


def proposals(transcript, current, schema):
    """Proposte [{key, value, label}] per i campi ancora vuoti; scartate [{label, value, why}]."""
    prompt = f"""TRASCRIZIONE DELLA NOTA VOCALE:
{transcript}

SCHEDA GIÀ COMPILATA (non va modificata, serve per capire il contesto):
{json.dumps(current, ensure_ascii=False)}

CAMPI DISPONIBILI E VOCI AMMESSE:
{json.dumps(schema, ensure_ascii=False)}

Restituisci un oggetto JSON:
{{"proposte": [{{"campo": "<chiave di un campo disponibile>", "valore": <valore>}}], "non_assegnato": "<parti della nota che non trovano posto in nessun campo, testo breve>"}}
Regole:
- "chips.<nome>": valore = elenco di voci prese esattamente dall'elenco ammesso;
- "scelta": valore = una delle voci ammesse, scritta esattamente;
- "numero": valore = numero in formato italiano (es. "1,40"); circonferenze in metri, diametri in cm, altezze in metri;
- "testo": valore = frase breve in italiano tecnico e impersonale (es. "Si rileva una ferita di 20 cm sul lato nord.");
- "criticita": valore = {{"zone": <zona ammessa>, "type": <tipo ammesso per quella zona>, "exposure": <esposizione ammessa o "">, "severity": <gravità ammessa o "">, "height": <altezza da terra in m o "">, "notes": <dettagli detti>}};
- una stessa informazione va in un solo campo: se c'è una voce rapida adatta usa quella, il testo solo per i dettagli;
- se la nota non dice nulla per un campo, non proporlo."""
    raw = ai.chat(prompt, model_id=ai.reviewer_model() or None, system=SYSTEM, max_tokens=6000, timeout=300,
                  attempts=3, reasoning="low")
    m = re.search(r"\{.*\}", raw, re.S)
    out = json.loads(m.group(0)) if m else {}
    return _filter(out, current, schema)


def _filter(out, current, schema):
    fields = {f["key"]: f for f in schema.get("campi", [])}
    keep, skipped = [], []
    for p in out.get("proposte", []):
        key, val = p.get("campo"), p.get("valore")
        f = fields.get(key)
        if key == "criticita":
            crit = schema.get("criticita", {})
            v = val if isinstance(val, dict) else {}
            if v.get("type") not in crit.get(v.get("zone"), []):
                continue
            v = {k: v.get(k) or "" for k in ("zone", "type", "exposure", "severity", "height", "notes")}
            if v["exposure"] not in schema.get("esposizione", []):
                v["exposure"] = ""
            if v["severity"] not in schema.get("gravita", []):
                v["severity"] = ""
            if any(e.get("zone") == v["zone"] and e.get("type") == v["type"] for e in current.get("evidences", [])):
                skipped.append({"label": "Criticità", "value": f"{v['zone']}: {v['type']}", "why": "già registrata"})
                continue
            keep.append({"key": "criticita", "value": v, "label": "Nuova criticità"})
            continue
        if not f or _empty(val):
            continue
        cur = _get(current, key)
        if f["tipo"] == "chips":
            vals = [x for x in (val if isinstance(val, list) else [val]) if x in f["voci"] and x not in (cur or [])]
            if vals:
                keep.append({"key": key, "value": vals, "label": f["etichetta"]})
            continue
        if f["tipo"] == "scelta" and str(val) not in [str(x) for x in f["voci"]]:
            continue
        val = str(val).strip()
        if not _empty(cur):
            skipped.append({"label": f["etichetta"], "value": val, "why": f"già compilato ({cur})"})
            continue
        keep.append({"key": key, "value": val, "label": f["etichetta"]})
    return {"proposals": keep, "skipped": skipped, "unassigned": (out.get("non_assegnato") or "").strip()}


def _get(current, key):
    if key.startswith("chips."):
        return (current.get("chips") or {}).get(key[6:], [])
    if key.startswith("tree."):
        return (current.get("tree") or {}).get(key[5:])
    return current.get(key)
