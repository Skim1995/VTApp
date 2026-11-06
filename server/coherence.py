"""Controllo di coerenza tecnica di una valutazione (protocollo SIA e coerenza interna dei dati).

Non modifica nulla: restituisce avvisi da mostrare al tecnico (app, verifica di fine sopralluogo, registro di
revisione). Livelli: "errore" = quasi certamente da correggere; "attenzione" = da verificare.
"""
import math
import re

import report_text as rt

SIA_MAX_YEARS = {"A": 5, "B": 3, "C": 2, "C/D": 1}
DECAY = {"Armillaria spp.": "Bianca", "Ganoderma spp.": "Bianca", "Meripilus giganteus": "Bianca", "Inonotus hispidus": "Bianca",
         "Inonotus dryadeus": "Bianca", "Fomes fomentarius": "Bianca", "Phellinus spp.": "Bianca", "Perenniporia fraxinea": "Bianca",
         "Kretzschmaria deusta": "Soffice", "Laetiporus sulphureus": "Bruna", "Fistulina hepatica": "Bruna",
         "Polyporus squamosus": "Bianca", "Rigidoporus ulmarius": "Bianca", "Heterobasidion annosum": "Bianca",
         "Phaeolus schweinitzii": "Bruna", "Fomitopsis pinicola": "Bruna", "Pleurotus ostreatus": "Bianca"}
FELLING = re.compile(r"abbatt", re.I)


def num(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


def diameter(s):
    v = str(s or "").replace(",", ".")
    nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", v)]
    if not nums:
        return 0.0
    return math.sqrt(sum(n * n for n in nums)) if "+" in v else sum(nums) / len(nums)


def check(tree, i):
    """tree, i: dati (dict) della pianta e della valutazione. Restituisce [(livello, messaggio)]."""
    w = []
    add = lambda level, msg: w.append((level, msg))  # noqa: E731
    cpc = i.get("cpc")
    chips = i.get("chips", {})
    # con "interventi richiesti: NO" le voci e le descrizioni restano nella scheda ma non valgono (come nella relazione)
    works = i.get("int_required") != "NO"
    first = i.get("first_intervention") if works else ""
    int1 = rt.int_chips(i, "int1")
    interventions = " ".join(str(x) for x in (first, i.get("further_interventions") if works else "", i.get("synthesis"),
                                             " ".join(int1), " ".join(rt.int_chips(i, "int2"))) if x)
    evs = i.get("evidences", [])
    if i.get("vta") == "NO":
        return w

    # classe di propensione e interventi
    if cpc == "D" and not FELLING.search(interventions):
        add("errore", "Classe D: il protocollo SIA prevede l'abbattimento, ma non è indicato tra gli interventi.")
    if cpc == "C/D" and not (first or int1):
        add("errore", "Classe C/D: vanno indicati dettagliatamente gli interventi per ridurre la pericolosità (protocollo SIA).")
    if cpc in ("C", "C/D", "D") and i.get("synthesis") == "Nessun intervento":
        add("errore", f"Classe {cpc} con sintesi 'Nessun intervento'.")
    if cpc in ("A", "B") and FELLING.search(interventions) and not re.search(r"sostitu", interventions, re.I):
        add("attenzione", f"Abbattimento prescritto con classe {cpc}: motivarlo (es. sostituzione, deperimento) o rivedere la classe.")
    if re.search(r"capitozz", interventions, re.I):
        add("errore", "Tra gli interventi compare la capitozzatura: il protocollo SIA la esclude come intervento valido.")
    if i.get("synthesis") == "Nessun intervento" and (int1 or first):
        add("attenzione", "Sintesi 'Nessun intervento' ma sono descritti interventi.")
    if i.get("synthesis") and i["synthesis"] != "Nessun intervento" and not i.get("priority"):
        add("attenzione", "Manca l'annata del primo intervento.")

    # ricontrollo entro i limiti della classe
    if cpc in SIA_MAX_YEARS and i.get("next_check"):
        y0 = int(str(i.get("date") or "0")[:4] or 0)
        m = re.search(r"\d{4}", str(i["next_check"]))
        if y0 and m and int(m.group()) - y0 > SIA_MAX_YEARS[cpc]:
            add("errore", f"Ricontrollo nel {m.group()}: per la classe {cpc} il protocollo SIA prevede al massimo "
                          f"{SIA_MAX_YEARS[cpc]} ann{'i' if SIA_MAX_YEARS[cpc] > 1 else 'o'} (entro il {y0 + SIA_MAX_YEARS[cpc]}).")
    if cpc == "C/D":
        add("attenzione", "Classe C/D: dopo gli interventi la pianta va rivalutata con emissione di una nuova classe (protocollo SIA).")

    # funghi, carie, prove
    fungi = [e for e in evs if e.get("type") == "Carpoforo (fungo)"]
    for e in fungi:
        exp = DECAY.get(e.get("fungus"))
        if exp and e.get("decay") and e["decay"] not in (exp, "Non determinata"):
            add("errore", f"{e['fungus']} causa carie {exp.lower()}, ma è indicata carie {e['decay'].lower()}.")
        if e.get("zone") in ("radici", "colletto") and cpc in ("A", "B"):
            add("attenzione", f"Carpofori a {e['zone']} con classe {cpc}: verificare la classe o motivare (es. esito strumentale).")
    if fungi and i.get("instrumental") in (None, "", "Non necessaria"):
        add("attenzione", "Presenza di carpofori senza prova strumentale: valutarne la necessità.")
    if any(e.get("needs_instr") == "Sì" for e in evs) and i.get("instrumental") in (None, "", "Non necessaria"):
        add("attenzione", "Una criticità richiede un approfondimento strumentale, ma la prova è indicata come non necessaria.")
    if i.get("instrumental") == "Necessaria":
        add("attenzione", "Prova strumentale 'Necessaria' ma non eseguita: indicarla tra gli interventi o eseguirla.")
    low = [n for n, r in enumerate(i.get("instr_rows", []), 1)
           if r.get("t") and num(r.get("d")) and num(r["t"]) < round(0.32 * num(r["d"]) / 2)]
    if low and cpc in ("A", "B"):
        add("attenzione", f"Rilievo strumentale R{', R'.join(map(str, low))} sotto il limite t/R con classe {cpc}: motivare la classe.")
    if i.get("acoustic") == "Positiva" and cpc == "A":
        add("attenzione", "Prova acustica positiva con classe A.")
    if any(e.get("severity") == "Grave" for e in evs if e.get("zone") != "ambiente") and cpc in ("A", "B"):
        add("attenzione", f"Criticità di gravità grave con classe {cpc}.")

    # impatto e bersagli
    imp = num(i.get("impact"))
    targets = chips.get("bersagli", [])
    if imp >= 7 and not targets:
        add("attenzione", f"Impatto {int(imp)} senza bersagli indicati.")
    if imp and imp <= 3 and any(t in targets for t in ("Area giochi", "Strada", "Parcheggio", "Edifici")):
        add("attenzione", f"Impatto {int(imp)} basso con bersagli rilevanti ({', '.join(targets)}).")
    if i.get("urgent") == "SI" and cpc in ("A", "B"):
        add("attenzione", f"Intervento urgente con classe {cpc}.")

    # stato vegetativo e misure
    if num(i.get("dieback")) >= 50 and i.get("vigor") in ("Buono", "Discreto"):
        add("attenzione", f"Disseccamento del {int(num(i['dieback']))}% con vigoria '{i['vigor'].lower()}'.")
    h, d = num(i.get("height")), diameter(i.get("diam_130"))
    pos, gpos = rt.group_position(i)
    if h and d and h / (d / 100) > 50 and (pos == "Isolato" or gpos == "Periferica"):
        where = "albero isolato" if pos == "Isolato" else "albero al margine del gruppo"
        add("attenzione", f"Snellezza H/D ≈ {round(h / (d / 100))} (oltre 50) su {where}: valutarla nelle conclusioni.")
    if num(i.get("lean_deg")) >= 15 and "Inclinato" not in chips.get("tronco", []):
        add("attenzione", f"Inclinazione di {int(num(i['lean_deg']))}° non indicata tra i difetti del fusto.")
    if h and i.get("height_class"):
        lo, _, hi = i["height_class"].replace("<", "0-").replace(">", "").partition("-")
        if (hi and h > num(hi) + 0.5) or h < num(lo) - 0.5:
            add("errore", f"Altezza {i['height']} m fuori dalla classe {i['height_class']} m.")
    return w


def check_site(trees, last):
    """trees: documenti pianta; last: {tree_id: documento valutazione}. -> {tree_id: [(livello, messaggio)]}"""
    out = {}
    for t in trees:
        insp = last.get(t["id"])
        if insp:
            warns = check(t["data"], insp["data"])
            if warns:
                out[t["id"]] = warns
    return out
