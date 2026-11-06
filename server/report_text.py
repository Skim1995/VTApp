"""Testi della relazione composti dai dati del rilievo, nello stile delle relazioni dello studio.

Convenzioni di marcatura (interpretate da report.py):
  *testo*   corsivo (nomi scientifici)
  **testo** grassetto
  [[testo]] evidenziato in giallo: parte da completare o verificare a mano
"""
import datetime as dt
import math
import re

MONTHS = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
          "ottobre", "novembre", "dicembre"]
WEEKDAYS = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]

CPC_NAME = {"A": "trascurabile", "B": "bassa", "C": "moderata", "C/D": "elevata", "D": "estrema"}
CPC_ORDER = ["A", "B", "C", "C/D", "D"]
LEVELS = ["Trascurabile", "Basso", "Moderato", "Elevato", "Estremo"]
MATRIX = [[0, 1, 1, 2, 2], [1, 1, 2, 2, 2], [1, 2, 2, 3, 3], [2, 2, 3, 3, 4], [2, 3, 3, 4, 4]]

# Tabella 2 delle relazioni (indice di impatto): strade/piazze e manufatti, citati nelle conclusioni.
IMPACT = {
    1: ("aree con sentieri di difficoltà elevata", "manufatti non difficilmente danneggiabili"),
    2: ("sentieri e strade di servizio con sbarra, dislocati in luoghi di scarsa importanza ricreazionale",
        "manufatti di basso valore economico o poco danneggiabili"),
    3: ("sentieri e strade di servizio con sbarra in luoghi di moderata importanza ricreazionale",
        "manufatti di modesto valore economico o che possano subire danni lievi"),
    4: ("strade vicinali o interne a parchi", "manufatti di discreto valore economico o che possono subire danni moderati"),
    5: ("piazze, strade e marciapiedi in zone residenziali poco frequentate",
        "manufatti di valore che possono subire danni intensi ma riparabili facilmente ed a costi moderati"),
    6: ("piazze, strade e marciapiedi mediamente frequentati, parcheggi secondari",
        "manufatti di valore economico che possano subire danni riparabili"),
    7: ("piazze, strade e marciapiedi molto frequentati, parcheggi in zone residenziali",
        "manufatti di valore economico che possono subire danni intensi e difficilmente riparabili"),
    8: ("piazze e giardini con elevata frequentazione pedonale, strade e marciapiedi in zone residenziali, parcheggi molto frequentati",
        "manufatti di notevole valore economico che possano subire danni non riparabili"),
    9: ("strade, piazze e viali a traffico elevato, marciapiedi molto frequentati tutto il giorno",
        "manufatti di elevato valore economico o storico"),
    10: ("autostrade, viali a scorrimento veloce, strade di accesso a servizi di emergenza",
         "manufatti di elevatissimo valore economico o storico"),
}

# Voci rapide della scheda -> frase nello stile delle relazioni.
PHRASES = {
    "radici": ("Le radici", {
        "Non visibili": "non risultano visibili", "Regolari": "non presentano anomalie evidenti",
        "Affioranti": "risultano affioranti", "Danneggiate": "presentano danneggiamenti",
        "Tagliate / scavi": "mostrano tagli riconducibili a scavi", "Coperte da pavimentazione": "risultano coperte da pavimentazione",
        "Anastomosi": "presentano anastomosi", "Sollevamento zolla": "evidenziano un sollevamento della zolla",
        "Carpofori": "presentano carpofori fungini", "Suolo compattato": "insistono su un suolo compattato"}),
    "colletto": ("Il colletto", {
        "Regolare": "non presenta anomalie", "Contrafforti": "presenta contrafforti", "Ovalizzato": "risulta ovalizzato",
        "Corteccia inclusa": "presenta corteccia inclusa", "Ferite": "presenta ferite", "Vecchi tagli": "presenta vecchi tagli di potatura",
        "Cavità": "presenta una cavità", "Carie": "evidenzia carie del legno", "Carpofori": "presenta carpofori fungini",
        "Essudati": "presenta essudati", "Marciume": "evidenzia marciume", "Distacchi corticali": "presenta distacchi corticali"}),
    "tronco": ("Il fusto", {
        "Regolare": "non presenta difetti strutturali evidenti", "Inclinato": "risulta inclinato", "Sinuoso": "presenta un portamento sinuoso",
        "Biforcato / codominanti": "presenta una biforcazione con branche codominanti", "Corteccia inclusa": "presenta corteccia inclusa",
        "Capitozzato": "presenta capitozzature pregresse", "Legno di reazione": "evidenzia la formazione di legno di reazione",
        "Ferite": "presenta ferite", "Cavità": "presenta cavità", "Fessurazioni": "presenta fessurazioni",
        "Distacchi corticali": "presenta distacchi corticali", "Essudati": "presenta essudati", "Carpofori": "presenta carpofori fungini",
        "Edera": "risulta ricoperto da edera", "Legature / tiranti": "presenta legature o tiranti"}),
    "chioma": ("La chioma", {
        "Regolare": "si presenta regolare", "Compatta": "si mostra compatta", "Asimmetrica / sbilanciata": "risulta asimmetrica e sbilanciata",
        "Già contenuta": "risulta già contenuta da potature passate", "Ricacci da capitozzatura": "presenta ricacci originati da capitozzature",
        "Secco interno": "presenta secco interno", "Secco pericolante / monconi": "presenta secco pericolante e monconi",
        "In riduzione / rada": "risulta rada e in riduzione", "Disseccamenti": "evidenzia disseccamenti",
        "Rami su strada": "presenta rami protesi verso la strada", "Rami su edifici / gronde": "presenta rami a ridosso di edifici e gronde",
        "Parassiti": "evidenzia la presenza di parassiti"}),
}
NEUTRAL = {"Regolare", "Regolari", "Non visibili", "Compatta"}


def num(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


def fmt(v):
    """3.0 -> '3', 2.35 -> '2,35' (virgola decimale)."""
    f = num(v)
    return (f"{f:.2f}".rstrip("0").rstrip(".") if f != int(f) else str(int(f))).replace(".", ",")


def flat(text):
    """Appunti su più righe -> frasi di un unico paragrafo (gli a capo nel testo giustificato lasciano spazi larghi)."""
    lines = [ln.strip().strip("-•").strip().rstrip(".;") for ln in str(text or "").splitlines()]
    lines = [ln for ln in lines if ln]
    return ". ".join(ln[0].upper() + ln[1:] if k else ln for k, ln in enumerate(lines))


def metres(v):
    """Circonferenze: la scheda le chiede in metri, ma a volte vengono scritte in centimetri (214 -> 2,14)."""
    f = num(v)
    return fmt(f / 100) if f >= 15 else fmt(v)


def join(items):
    items = [i for i in items if i]
    if len(items) < 2:
        return items[0] if items else ""
    return ", ".join(items[:-1]) + (" ed " if items[-1][:1].lower() == "e" else " e ") + items[-1]


def date_long(iso, weekday=False):
    try:
        d = dt.date.fromisoformat(iso)
    except (TypeError, ValueError):
        return "[[data]]"
    s = f"{d.day} {MONTHS[d.month - 1]} {d.year}"
    return f"{WEEKDAYS[d.weekday()]} {s}" if weekday else s


def risk(cpc, impact):
    if cpc not in CPC_ORDER or not num(impact):
        return ""
    return LEVELS[MATRIX[CPC_ORDER.index(cpc)][math.ceil(num(impact) / 2) - 1]]


def impact_level(i):
    return LEVELS[math.ceil(num(i) / 2) - 1] if num(i) else ""


def species_md(td):
    """'Abete rosso (*Picea abies*)' oppure solo '*Picea abies*'."""
    sp = td.get("species") or "[[specie]]"
    return f"{td['common']} (*{sp}*)" if td.get("common") and td["common"].lower() != sp.lower() else f"*{sp}*"


def stems(s):
    v = str(s or "").replace(",", ".")
    return [n.strip() for n in re.split(r"[+]", v) if n.strip()] if "+" in v else []


# ---------------------------------------------------------------- analisi

def with_fig(text, fig):
    """Rimando alla figura dopo la prima frase: "… pregresse (figura 4A)." """
    if not text or not fig:
        return text
    m = re.search(r"\.(?=\s+[A-ZÀ-Ý]|\s*$)", text)
    k = m.start() if m else len(text)
    return f"{text[:k]} (figura {fig}){text[k:]}"


def measures(td, i, fig="1"):
    sp = f"*{td.get('species')}*" if td.get("species") else "[[specie]]"
    parts = []
    if num(i.get("height")):
        parts.append(f"un’altezza di circa {fmt(i['height'])} m")
    elif i.get("height_class"):
        parts.append(f"un’altezza compresa nella classe {i['height_class']} m")
    if i.get("circ_colletto"):
        parts.append(f"una circonferenza al colletto pari a {metres(i['circ_colletto'])} m")
    if i.get("circ_1m"):
        parts.append(f"una circonferenza a 1 m di altezza pari a {metres(i['circ_1m'])} m")
    st = stems(i.get("diam_130"))
    derived = i.get("diam_130") and i.get("diam_130") == i.get("diam_130_auto")  # calcolato in app dalla circonferenza
    if st:
        parts.append(f"nr. {len(st)} fusti con diametri {'corrispondenti' if derived else 'a 130 cm'} pari a {join([fmt(x) for x in st])} cm")
    elif derived and i.get("circ_1m"):
        parts.append(f"un diametro corrispondente di circa {fmt(i['diam_130'])} cm")
    elif i.get("diam_130"):
        d = str(i["diam_130"]).replace("*", " × ")
        parts.append(f"un diametro a 130 cm pari a {d} cm")
    if not parts:
        return f"L’esemplare di {sp} [[inserire altezza e diametro]]."
    text = f"L’esemplare di {sp}{f' (figura {fig})' if fig else ''} si presenta con {join(parts)}."
    if num(i.get("lean_deg")) >= 5:
        text += f" Il fusto presenta un’inclinazione di circa {fmt(i['lean_deg'])}°" + (f" verso {i['lean_dir']}" if i.get("lean_dir") else "")
        extra = i.get("chips", {}).get("inclinazione", [])
        text += (f" ({', '.join(e.lower() for e in extra)})." if extra else ".")
    return text


def group_position(i):
    """(posizione, posizione nel gruppo), anche per le schede precedenti con "Margine di gruppo"."""
    if i.get("position") == "Margine di gruppo":
        return "In gruppo / filare", i.get("group_pos") or "Periferica"
    return i.get("position") or "", i.get("group_pos") or ""


WIND_TEXT = {"Protetto": "risulta protetto dal vento", "Parzialmente esposto": "risulta parzialmente esposto al vento",
             "Esposto": "risulta esposto al vento", "Isolamento recente": "è stato isolato di recente, con una maggiore esposizione al vento"}


def context_text(i):
    """Contesto della pianta: posizione (isolata, in gruppo al centro o in periferia), vento, stazione e distanze."""
    pos, gpos = group_position(i)
    bits = []
    if pos == "Isolato":
        bits.append("si trova in posizione isolata")
    elif pos:
        where = {"Centrale": " in posizione centrale", "Periferica": " in posizione periferica"}.get(gpos, "")
        bits.append(f"è inserito in un gruppo o filare di alberature{where}")
    if i.get("wind") in WIND_TEXT:
        bits.append(WIND_TEXT[i["wind"]])
    text = f"Nel contesto in cui è collocato, l’esemplare {join(bits)}." if bits else ""
    station = [c.lower() for c in i.get("chips", {}).get("stazione", [])]
    if station:
        text += f" La stazione di radicazione presenta: {join(station)}."
    dist = [f"a circa {fmt(i['confine_dist'])} m dal confine" if i.get("confine_dist") not in (None, "") else "",
            f"a circa {fmt(i['building_dist'])} m dagli edifici" if i.get("building_dist") not in (None, "") else ""]
    if any(dist):
        text += f" Il colletto si trova {join(dist)}."
    return text.strip()


def acoustic_text(i):
    """Prova acustica con martello, eseguita al colletto."""
    return {"Regolare": "La prova acustica con martello eseguita al colletto ha restituito un suono regolare.",
            "Positiva": "La prova acustica con martello eseguita al colletto ha evidenziato un suono anomalo, indice di possibili "
                        "alterazioni interne del legno."}.get(i.get("acoustic"), "")


def vitality(i):
    bits = []
    if i.get("vigor"):
        bits.append(f"uno stato vegetativo {i['vigor'].lower()}")
    if i.get("foliage") and i["foliage"] != "Normale":
        bits.append(f"fogliame {i['foliage'].lower()}")
    if i.get("density") and i["density"] != "Normale":
        bits.append(f"chioma {i['density'].lower()}")
    if num(i.get("dieback")):
        bits.append(f"un disseccamento della chioma stimato intorno al {fmt(i['dieback'])}%")
    text = f"L’esemplare evidenzia {join(bits)}." if bits else ""
    if i.get("stage"):
        text += f" Lo stadio di sviluppo è da considerarsi {i['stage'].lower()}."
    if i.get("pests"):
        text += f" Si segnala inoltre: {flat(i['pests']).rstrip('.')}."
    return text.strip()


# Voce rapida già descritta in dettaglio da una criticità della stessa zona: non si ripete.
COVERED_BY = {
    "Carpofori": "Carpoforo (fungo)", "Cavità": "Cavità", "Ferite": "Ferita / scortecciatura",
    "Distacchi corticali": "Ferita / scortecciatura", "Fessurazioni": "Fessurazione / crepa",
    "Corteccia inclusa": "Corteccia inclusa / codominanza", "Biforcato / codominanti": "Corteccia inclusa / codominanza",
    "Carie": "Carie / legno degradato", "Marciume": "Carie / legno degradato", "Essudati": "Essudati",
    "Parassiti": "Insetti / fori", "Secco pericolante / monconi": "Secco / monconi / rami pericolanti",
    "Danneggiate": "Danno radicale", "Tagliate / scavi": "Danno radicale", "Edera": "Edera / rampicanti",
    "Legature / tiranti": "Legature / tiranti / corpi estranei",
}


def zone_text(i, zone, fig=""):
    """Paragrafo di una parte della pianta: voci rapide, note e criticità di quella parte in un unico discorso."""
    subject, phrases = PHRASES[zone]
    evs = [e for e in i.get("evidences", []) if e.get("zone") == zone]
    types = {e.get("type") for e in evs}
    chips = [c for c in i.get("chips", {}).get(zone, [])
             if COVERED_BY.get(c) not in types and not (evs and c in ("Regolare", "Regolari"))]
    said = [phrases.get(c, c.lower()) for c in chips]
    text = f"{subject} {join(said)}." if said else ""
    free = flat(i.get(zone))
    if free:
        free = free[0].upper() + free[1:]
        text = f"{text} {free}{'' if free.endswith('.') else '.'}".strip()
    for e in evs:
        text = f"{text} {evidence_text(e)}".strip()
    if zone == "colletto":
        text = f"{text} {acoustic_text(i)}".strip()
    return with_fig(text, fig)


SEVERITY = {"Lieve": "di lieve entità", "Moderata": "di moderata entità", "Grave": "di grave entità"}
EV_GENERIC = {"Carie / legno degradato": "Si evidenzia legno degradato da carie", "Essudati": "Si rilevano essudati",
              "Legature / tiranti / corpi estranei": "Si rileva la presenza di legature, tiranti o corpi estranei",
              "Edera / rampicanti": "Si rileva la presenza di edera e rampicanti"}


def evidence_text(e):
    """Una criticità in una frase."""
    t = e.get("type") or "criticità"
    where = []
    if e.get("exposure"):
        where.append(f"esposta a {e['exposure']}" if e["exposure"] != "Tutto intorno" else "estesa su tutta la circonferenza")
    if e.get("height"):
        where.append(f"a circa {fmt(e['height'])} m da terra")
    if e.get("distance"):
        where.append(f"a circa {fmt(e['distance'])} m dal colletto")
    w = f", {join(where)}" if where else ""
    sev = f", {SEVERITY[e['severity']]}" if e.get("severity") in SEVERITY else ""
    notes = flat(e.get("notes")).rstrip(".")
    if t == "Carpoforo (fungo)":
        sp = e.get("fungus") if e.get("fungus") and e.get("fungus") != "Da determinare" else e.get("fungus_other")
        n = f"nr. {fmt(e['count'])} carpofori" if num(e.get("count")) > 1 else "un carpoforo"
        s = f"Si rileva la presenza di {n}" + (f" di *{sp}*" if sp else " fungini [[specie da determinare]]")
        if e.get("decay") and e["decay"] != "Non determinata":
            s += f", agente di carie {e['decay'].lower()}"
        if e.get("state"):
            s += f", allo stato {e['state'].lower()}"
        if e.get("site"):
            s += f", con inserzione {e['site'].lower()}"
        if e.get("size"):
            s += f" (dimensioni {e['size']} cm)"
        if num(e.get("circ_pct")):
            s += f", interessante circa il {fmt(e['circ_pct'])}% della circonferenza"
        text = s + w + sev + "."
    elif t == "Cavità":
        bits = [f"apertura {e['opening']} cm" if e.get("opening") else "", f"profondità di circa {fmt(e['depth'])} cm" if e.get("depth") else "",
                f"parete residua di circa {fmt(e['wall'])} cm" if e.get("wall") else ""]
        text = f"Si evidenzia una cavità{w}" + (f" ({join(bits)})" if any(bits) else "") + \
            (f", contenente {e['content'].lower()}" if e.get("content") else "") + \
            (f", con callo di chiusura {e['callus'].lower()}" if e.get("callus") else "") + sev + "."
    elif t == "Ferita / scortecciatura":
        text = f"Si rileva una ferita{w}" + (f" di dimensioni {e['size']} cm" if e.get("size") else "") + \
            (f", di origine {e['origin'].lower()}" if e.get("origin") else "") + \
            (f", con cicatrizzazione {e['healing'].lower()}" if e.get("healing") else "") + \
            (f" e legno esposto {e['wood'].lower()}" if e.get("wood") else "") + sev + "."
    elif t == "Fessurazione / crepa":
        text = f"Si osserva una fessurazione{(' ' + e['direction'].lower()) if e.get('direction') else ''}{w}" + \
            (f", lunga circa {fmt(e['length'])} cm" if e.get("length") else "") + \
            (f", {'passante' if e.get('through') == 'Sì' else 'non passante'}" if e.get("through") in ("Sì", "No") else "") + \
            (f", {e['activity'].lower()}" if e.get("activity") and e["activity"] != "Non determinabile" else "") + sev + "."
    elif t == "Corteccia inclusa / codominanza":
        text = "Si evidenzia " + (f"una codominanza tra nr. {fmt(e['stems'])} fusti/branche" if e.get("stems") else "una codominanza") + \
            (f" con corteccia inclusa per circa {fmt(e['length'])} cm" if num(e.get("length")) else "") + (f" (angolo di inserzione di circa {fmt(e['angle'])}°)" if e.get("angle") else "") + w + \
            (f", con {e['signs'].lower()}" if e.get("signs") and e["signs"] != "Nessuno" else "") + sev + "."
    elif t == "Insetti / fori":
        sp = e.get("insect") if e.get("insect") and e.get("insect") != "Da determinare" else e.get("insect_other")
        text = f"Si rilevano {e['signs'].lower() if e.get('signs') else 'segni di attacco di insetti'}" + \
            (f" riconducibili a *{sp}*" if sp else "") + w + sev + "."
    elif t == "Secco / monconi / rami pericolanti":
        text = "Si segnala la presenza di secco, monconi e rami pericolanti" + \
            (f" (diametro massimo {fmt(e['diam'])} cm)" if e.get("diam") else "") + \
            (", posti al di sopra di bersagli" if e.get("over_target") == "Sì" else "") + w + sev + "."
    elif t == "Danno radicale":
        text = "Si evidenzia un danno all’apparato radicale" + \
            (f" con circa il {fmt(e['cut_pct'])}% delle radici tagliate" if e.get("cut_pct") else "") + \
            (f" a {fmt(e['cut_dist'])} m dal colletto" if e.get("cut_dist") else "") + \
            (f", causato da {e['cause'].lower()}" if e.get("cause") else "") + \
            (f"; la zolla risulta {e['soil'].lower()}" if e.get("soil") else "") + sev + "."
    elif t == "Altro" and notes:  # criticità descritta solo dalle note: diventano la frase
        text, notes = notes[0].upper() + notes[1:] + w + sev + ".", ""
    else:
        details = [f"{v}".lower() for k, v in e.items() if k in ("kind", "status", "structure", "damage", "line", "decay", "texture") and v]
        lead = EV_GENERIC.get(t) or f"Si segnala la seguente criticità: {t.lower()}"
        text = lead + (f" ({', '.join(details)})" if details else "") + w + sev + "."
    if notes:
        text += f" {notes[0].upper() + notes[1:]}."
    if e.get("needs_instr") == "Sì":
        text += " Si ritiene opportuno un approfondimento di indagine strumentale."
    return text


def environment_text(e):
    t = e.get("type") or "Criticità ambientale"
    d = [f"{k}: {v}" for k, v in (("manufatto", e.get("structure")), ("impianto", e.get("line")), ("danno", e.get("damage")),
                                  ("sollevamento", f"{fmt(e['lift'])} cm" if e.get("lift") else ""),
                                  ("estensione", f"{fmt(e['span'])} m" if e.get("span") else ""),
                                  ("distanza", f"{fmt(e['clearance'])} m" if e.get("clearance") else ""),
                                  ("proprietà", e.get("owner"))) if v]
    s = f"**{t}**" + (f" ({'; '.join(d)})" if d else "")
    if e.get("distance"):
        s += f", a circa {fmt(e['distance'])} m dal colletto"
    if e.get("severity"):
        s += f", gravità {e['severity'].lower()}"
    s += "."
    if e.get("trip") == "Sì":
        s += " La pavimentazione danneggiata costituisce un potenziale rischio di inciampo per i fruitori."
    if t.startswith("Distanza dal confine"):
        s += (" Le alberature a meno di 3 m dal confine possono essere soggette alle disposizioni dell’art. 894 del Codice civile;"
              " l’usucapione non si applica ai rami sconfinati, per i quali vale l’art. 896.")
    if t.startswith("Rami su proprietà"):
        s += " Ai sensi dell’art. 896 del Codice civile il confinante può sempre richiedere il taglio dei rami che si protendono sul proprio fondo."
    if e.get("notes"):
        s += f" {e['notes'].strip().rstrip('.')}."
    return s


# ---------------------------------------------------------------- conclusioni

def int_chips(i, key):
    """Voci rapide degli interventi (int1 | int2): "Altro" diventa il testo scritto accanto; nessuna se gli interventi
    non sono richiesti (le voci restano salvate nella scheda ma non valgono)."""
    if i.get("int_required") == "NO":
        return []
    other = (i.get(f"{key}_other") or "").strip()
    return [other if c == "Altro" else c for c in i.get("chips", {}).get(key, []) if c != "Altro" or other]


def interventions(i):
    if i.get("int_required") == "NO":
        return "", "", "", ""
    chips1 = int_chips(i, "int1")
    first = flat(i.get("first_intervention")).rstrip(".")
    chips2 = int_chips(i, "int2")
    further = flat(i.get("further_interventions")).rstrip(".")
    return (join([_lc(c) for c in chips1]), first, join([_lc(c) for c in chips2]), further)


def summary_indications(i):
    """Testo breve per la colonna 'Indicazioni riassuntive'."""
    c1, first, c2, further = interventions(i)
    parts = [first or c1.capitalize()]
    if i.get("priority") and i["priority"] != "Nessun intervento":
        parts[0] = (parts[0] + f" (annata {i['priority']})") if parts[0] else f"Interventi nell’annata {i['priority']}"
    if further or c2:
        parts.append((further or c2.capitalize()) + (f" – {i['cadence'].lower()}" if i.get("cadence") and i["cadence"] != "//" else ""))
    if i.get("next_check"):
        parts.append(f"Ricontrollo: {i['next_check']}")
    return "; ".join(p for p in parts if p) or (i.get("synthesis") or "[[indicazioni]]")


ZONE_AT = {"radici": "a carico delle radici", "colletto": "al colletto", "tronco": "sul fusto", "chioma": "in chioma"}
# Difetti come sostantivi, per "manifesta …" nelle conclusioni.
NOUNS = {
    "Affioranti": "radici affioranti", "Danneggiate": "radici danneggiate", "Tagliate / scavi": "radici tagliate da scavi",
    "Coperte da pavimentazione": "radici coperte da pavimentazione", "Sollevamento zolla": "sollevamento della zolla",
    "Suolo compattato": "suolo compattato", "Ovalizzato": "ovalizzazione del colletto", "Inclinato": "inclinazione del fusto",
    "Sinuoso": "portamento sinuoso", "Biforcato / codominanti": "branche codominanti", "Capitozzato": "capitozzature pregresse",
    "Edera": "presenza di edera", "Legature / tiranti": "legature", "Asimmetrica / sbilanciata": "chioma sbilanciata",
    "Ricacci da capitozzatura": "ricacci da capitozzatura", "Secco pericolante / monconi": "secco pericolante e monconi",
    "In riduzione / rada": "chioma rada e in riduzione", "Rami su strada": "rami protesi verso la strada",
    "Rami su edifici / gronde": "rami a ridosso di edifici", "Carpofori": "carpofori fungini", "Parassiti": "presenza di parassiti",
    "Già contenuta": "", "Contrafforti": "",
}
EV_NOUNS = {"Carpoforo (fungo)": "carpofori fungini", "Secco / monconi / rami pericolanti": "secco e rami pericolanti",
            "Corteccia inclusa / codominanza": "codominanza con corteccia inclusa", "Ferita / scortecciatura": "ferite",
            "Fessurazione / crepa": "fessurazioni", "Insetti / fori": "attacchi di insetti", "Carie / legno degradato": "carie del legno"}


def defects_summary(i):
    serious = [e for e in i.get("evidences", []) if e.get("zone") != "ambiente" and e.get("severity") in ("Grave", "Moderata")]
    if serious:
        return join([f"{EV_NOUNS.get(e.get('type'), (e.get('type') or 'criticità').lower())} {ZONE_AT.get(e.get('zone'), '')}".strip()
                     for e in serious])
    found = []
    for z in ("radici", "colletto", "tronco", "chioma"):
        for c in i.get("chips", {}).get(z, []):
            if c in NEUTRAL:
                continue
            noun = NOUNS.get(c, f"{c.lower()} {ZONE_AT[z]}")
            if noun:
                found.append(noun)
    return join(found[:4])


RISK_FEM = {"Trascurabile": "trascurabile", "Basso": "bassa", "Moderato": "moderata", "Elevato": "elevata", "Estremo": "estrema"}
RECHECK_YEARS = {"A": 5, "B": 3, "C": 2, "C/D": 1}  # intervallo massimo di ricontrollo del protocollo S.I.A.
# bersagli -> quale categoria della tabella 2 citare (manufatti, strade e piazze)
WORKS = {"Edifici", "Recinzione / confine", "Impianti / tubazioni", "Proprietà confinante"}
ROADS = {"Strada", "Marciapiede", "Parcheggio", "Area giochi", "Viale interno", "Prato"}


def cadence_text(c):
    """'Annuale' -> 'con cadenza annuale'; 'Ogni 2-3 anni' -> 'ogni 2-3 anni'."""
    if not c or c == "//":
        return ""
    return f"con cadenza {c.lower()}" if not c.lower().startswith("ogni") else c.lower()


def _lc(s):
    return s[0].lower() + s[1:] if s else s


def conclusion(td, i, n_label=""):
    sp = f"*{td.get('species')}*" if td.get("species") else "[[specie]]"
    who = f"L’esemplare di {sp}{(' ' + n_label) if n_label else ''}"  # "Il Picea" sarebbe errato: forma neutra
    cpc = i.get("cpc")
    out = []
    if cpc:
        d = defects_summary(i)
        none = ", in quanto, al momento dell’indagine, non manifesta segni, sintomi o difetti significativi"
        if cpc == "A" or not d:
            why = none if cpc in ("A", "B") else ", in quanto [[indicare i difetti o le condizioni che motivano la classe]]"
        elif cpc == "B":
            why = (f", in quanto, al momento dell’indagine, manifesta {d}, senza tuttavia evidenziare difetti o segni "
                   "significativi di una cattiva reazione della pianta")
        else:
            why = f", in quanto, al momento dell’indagine, manifesta {d}"
        out.append(f"{who} evidenzia una propensione al cedimento di categoria “{cpc}” ({CPC_NAME[cpc]}){why}.")
    else:
        out.append(f"{who}: [[indicare la classe di propensione al cedimento]].")
    imp = int(num(i.get("impact"))) if num(i.get("impact")) else 0
    if imp:
        roads, works = IMPACT[imp]
        targets = i.get("chips", {}).get("bersagli", [])
        w, r_ = bool(set(targets) & WORKS), bool(set(targets) & ROADS)
        if w == r_:  # entrambi o nessun bersaglio indicato: si citano le due categorie
            cited = f"“{works}”, oltre a “{roads}”"
        else:
            cited = f"“{works}”" if w else f"“{roads}”"
        out.append(f"L’analisi dell’impatto attesta un valore pari a {imp}, poiché, seguendo le categorie indicate in tabella 2, "
                   f"in caso di cedimento sarebbero coinvolti {cited}"
                   + (f" (bersagli individuati: {join([t.lower() for t in targets])})" if targets else "") + ".")
        r = risk(cpc, imp)
        if r:
            out.append(f"In tal caso, la classe di rischio viene identificata come “{RISK_FEM[r]}” "
                       "(seguendo la formula n. 1 e la conseguente matrice in tabella 3).")
    c1, first, c2, further = interventions(i)
    every = f"{first} {c1} {further} {c2} {i.get('synthesis') or ''}"
    felling = bool(re.search(r"abbatt|estirp", f"{first} {c1} {i.get('synthesis') or ''}", re.I)) or cpc == "D"
    replace = bool(re.search(r"sostitu|nuovo impianto|reimpiant|ripiant", every, re.I))
    if cpc == "D":
        out.append("Le anomalie riscontrate sono tali da far ritenere che il fattore di sicurezza naturale dell’albero si sia ormai "
                   "esaurito; ogni intervento di riduzione del livello di pericolosità risulterebbe insufficiente. "
                   + (f"Si prescrive pertanto: {_lc(first or c1)}." if (first or c1) else "Se ne prescrive pertanto l’abbattimento."))
    elif first or c1:
        when = f" a partire dall’annata {i['priority']}" if i.get("priority") and i["priority"] != "Nessun intervento" else ""
        out.append(f"Al fine di una corretta gestione della pianta si prescrive quanto segue: {_lc(first) if first else c1}{when}.")
    elif i.get("synthesis") == "Nessun intervento":
        out.append("Allo stato attuale non si ritengono necessari interventi di manutenzione straordinaria.")
    if further or c2:
        what = _lc(further) if further else c2
        # la cadenza si aggiunge solo se gli appunti non la indicano già (evita "ogni 2-3 anni … con cadenza annuale")
        cad = cadence_text(i.get("cadence")) if not re.search(r"ogni|cadenza|annual|biennal", what, re.I) else ""
        pruning = not re.search(r"abbatt|sostitu|impianto|estirp|dimora|ripiant", what, re.I)
        out.append(f"Successivamente si prevedono i seguenti interventi: {what}{' ' + cad if cad else ''}"
                   + (", in funzione del vigore vegetativo riscontrato." if pruning else "."))
    if felling and replace:
        out.append("La sostituzione con un nuovo impianto consentirà di recuperare il valore paesaggistico e funzionale dell’area.")
    if i.get("urgent") == "SI":
        out.append("**Si segnala la necessità di un intervento urgente, con interdizione dell’area sottostante fino alla sua esecuzione.**")
    if cpc == "C/D":
        out.append("Come previsto dal protocollo S.I.A., a seguito degli interventi prescritti l’esemplare dovrà essere sottoposto a "
                   "rivalutazione con emissione di una nuova classe di propensione al cedimento.")
    if not felling:  # per una pianta da abbattere non ha senso prescrivere la rivalutazione
        if i.get("next_check"):
            nxt = f"entro l’anno {i['next_check']}"
        elif cpc in RECHECK_YEARS:
            n = RECHECK_YEARS[cpc]
            nxt = f"entro {'un anno' if n == 1 else f'{n} anni'}, come previsto dal protocollo S.I.A. per la classe “{cpc}”"
        else:
            nxt = "[[indicare quando]]"
        out.append("Visto lo stato di vegetazione, lo stato fisiologico della pianta, il contesto, l’analisi del rischio e le "
                   f"necessarie azioni di manutenzione, si prescrive la rivalutazione dell’esemplare {nxt}.")
    return out


# Anamnesi già visibile sulla pianta (voce rapida della zona): non si ripete come "evento pregresso".
HISTORY_SEEN = {"Capitozzature": ("Capitozzato", "Ricacci da capitozzatura"), "Legature / tiranti": ("Legature / tiranti",),
                "Potature drastiche": ("Già contenuta", "Ricacci da capitozzatura")}


def history_text(i):
    """Anamnesi (protocollo SIA): interventi ed eventi pregressi, informazioni dal committente."""
    seen = {c for z in ("radici", "colletto", "tronco", "chioma") for c in i.get("chips", {}).get(z, [])}
    chips = [c.lower() for c in i.get("chips", {}).get("anamnesi", []) if not seen & set(HISTORY_SEEN.get(c, ()))]
    free = flat(i.get("history")).rstrip(".")
    if not chips and not free:
        return ""
    plural = len(chips) > 1 or (chips and chips[0].split()[0][-1] in "ie")
    s = (f"Tra gli interventi e gli eventi pregressi {'si segnalano' if plural else 'si segnala'}: {join(chips)}." if chips else "")
    if free:
        s += f" {free[0].upper() + free[1:]}."
    return s.strip()


def limits_text(i):
    """Limiti dell'ispezione visiva (protocollo SIA: parti non ispezionabili restano indeterminate)."""
    lim = [c.lower() for c in i.get("chips", {}).get("limiti", [])]
    if not lim:
        return ""
    return (f"Si precisa che l’ispezione è stata condotta da terra e che le condizioni rilevate ({join(lim)}) non hanno "
            "consentito di esaminare compiutamente tutte le parti dell’albero; gli elementi non ispezionabili restano pertanto "
            "indeterminati.")


def instrumental_text(i):
    rows = i.get("instr_rows", [])
    if not rows and not i.get("instrumental_result"):
        return ""
    s = (f"Al fine di valutare la consistenza interna del legno è stato effettuato un approfondimento strumentale con "
         f"dendrodensimetro ({i.get('instrument') or 'Resistograph IML PD400'})" + (f", con nr. {len(rows)} rilievi" if rows else ""))
    low = [n for n, r in enumerate(rows, 1) if r.get("t") and num(r.get("d")) and num(r["t"]) < round(0.32 * num(r["d"]) / 2)]
    if rows and low:
        s += (f"; {'i rilievi' if len(low) > 1 else 'il rilievo'} {join([f'R{n}' for n in low])} "
              f"{'evidenziano' if len(low) > 1 else 'evidenzia'} uno spessore di legno sano residuo inferiore al limite t/R")
    elif rows:
        s += "; tutti i rilievi rispettano il limite di sicurezza t/R"
    s += " (si veda l’allegato strumentale)."
    if i.get("instrumental_result"):
        res = flat(i["instrumental_result"]).rstrip(".")
        s += f" {res[0].upper() + res[1:]}."
    return s


def oggetto_singola(site, trees):
    s = site
    many = len(trees) > 1
    species = join(sorted({species_md(t["data"]) for t in trees})) or "[[specie]]"
    where = {"Condominio": f"Vostra struttura condominiale “{s.get('name')}”", "Abitazione privata": "Vostra abitazione"}.get(
        s.get("kind"), f"“{s.get('name')}”")
    return (f"**Oggetto:** **Relazione tecnica con oggetto valutazione della stabilità, mediante tecnica V.T.A., con oggetto "
            f"alberatur{'e' if many else 'a'} ad alto fusto, in particolare esemplar{'i' if many else 'e'} di {species} "
            f"sit{'i' if many else 'o'} presso le aree verdi di pertinenza {where}, con indirizzo {s.get('address') or '[[indirizzo]]'}, "
            f"nel comune di {s.get('comune') or '[[comune]]'}{(' (' + s['prov'].capitalize() + ')') if s.get('prov') else ''}.**")


def oggetto_parco(site):
    s = site
    where = {"Condominio": f"Vs. struttura condominiale “{s.get('name')}”"}.get(s.get("kind"), f"“{s.get('name')}”")
    return (f"**Oggetto:** **Relazione tecnica riguardo lo stato fitoiatrico, comprensivo di VTA e redazione di un piano di gestione "
            f"del verde, con oggetto alberature ad alto fusto, site presso le aree verdi {where}, con indirizzo "
            f"{s.get('address') or '[[indirizzo]]'}, nel comune di {s.get('comune') or '[[comune]]'}"
            f"{(' (' + s['prov'].capitalize() + ')') if s.get('prov') else ''}.**")


def objectives_singola(site, trees, client_short):
    s = site
    n = len(trees)
    species = join(sorted({f"*{t['data'].get('species')}*" for t in trees if t["data"].get("species")})) or "[[specie]]"
    client = client_short or "[[committente]]"
    role = {"Condominio": "amministratore della struttura condominiale", "Abitazione privata": "proprietario dell’immobile"}.get(s.get("kind"), "committente")
    # "dal Sig.", "dalla Sig.ra", "dal Rag." …; per società e nomi senza titolo resta "da".
    prep = "dalla" if re.match(r"(Sig\.ra|Dott\.ssa|Signora|Rag\.ra)\b", client) else \
        "dal" if re.match(r"(Sig\.|Rag\.|Dott\.|Geom\.|Ing\.|Arch\.|Avv\.|Signor)", client) else "da"
    return (f"L’incarico affidatomi {prep} {client}, in qualità di {role} sito in "
            f"{s.get('address') or '[[indirizzo]]'} nel comune di {s.get('comune') or '[[comune]]'}, ha come oggetto la valutazione di "
            f"nr. {n} esemplar{'i' if n > 1 else 'e'} di {species}. Tale indagine coniuga la descrizione dello stato fitopatologico e "
            f"biomeccanico {'delle piante' if n > 1 else 'della pianta'} e delle {'loro' if n > 1 else 'sue'} varie parti (analisi V.T.A.), "
            f"con la necessità di fornire indicazioni riguardo la corretta gestione {'delle stesse' if n > 1 else 'della stessa'}.")


def client_request_text(site):
    """Motivo dell'incarico e aspettative della committenza (dati del parco)."""
    chips = site.get("chips") or {}
    why = [c.lower() for c in chips.get("motivo", [])]
    wants = [c.lower() for c in chips.get("aspettative", [])]
    out = []
    if why:
        out.append(f"La richiesta di indagine nasce da: {join(why)}.")
    if wants:
        out.append(f"La committenza ha manifestato le seguenti esigenze: {join(wants)}.")
    for k in ("expectations", "client_info"):
        txt = flat(site.get(k)).rstrip(".")
        if txt:
            out.append(txt[0].upper() + txt[1:] + ".")
    if site.get("deadline"):
        out.append(f"Tempistiche indicate dalla committenza: {flat(site['deadline']).rstrip('.')}.")
    return " ".join(out)


ACCESS_TEXT = {"Agevole": "L’area risulta agevolmente accessibile ai mezzi d’opera.",
               "Limitata": "L’accessibilità dell’area ai mezzi d’opera risulta limitata.",
               "Difficile (no piattaforma)": "L’area risulta difficilmente accessibile ai mezzi d’opera e non consente "
                                             "l’impiego di piattaforme aeree."}


def site_context_text(site):
    """Storia del sito, suolo e accessibilità (il contesto e la frequentazione sono in site_description)."""
    out = []
    for k in ("site_history", "soil"):
        txt = flat(site.get(k)).rstrip(".")
        if txt:
            out.append(txt[0].upper() + txt[1:] + ".")
    if site.get("access") in ACCESS_TEXT:
        out.append(ACCESS_TEXT[site["access"]])
    return " ".join(out)


def site_description(site, trees, insps):
    dates = sorted({i["data"].get("date") for i in insps if i["data"].get("date")})
    when = date_long(dates[0], weekday=True) if dates else "[[data]]"
    n = len(trees)
    species = join(sorted({species_md(t["data"]) for t in trees}))
    out = [f"Il sopralluogo di indagine, effettuato nella giornata di {when}, ha come oggetto nr. {n} alberatur{'e' if n > 1 else 'a'} "
           f"della specie {species or '[[specie]]'}."]
    out.append("[[Inserire la descrizione botanica della specie (portamento, foglie, corteccia, fiori e frutti).]]")
    targets = sorted({b for i in insps for b in i["data"].get("chips", {}).get("bersagli", [])})
    imp = max((num(i["data"].get("impact")) for i in insps), default=0)
    subj = "Gli esemplari oggetto di studio sono" if n > 1 else "L’esemplare oggetto di studio è"
    txt = (f"{subj} a dimora presso l’area verde di pertinenza sita in {site.get('address') or '[[indirizzo]]'}"
           f", nel comune di {site.get('comune') or '[[comune]]'}.")
    if targets:
        txt += (f" Le aree interessate dalla presenza delle alberature risultano essere: " if n > 1
                else " Le aree interessate dalla presenza dell’alberatura risultano essere: ") + join([t.lower() for t in targets]) + "."
    if imp:
        fem = {"Trascurabile": "trascurabile", "Basso": "bassa", "Moderato": "moderata", "Elevato": "elevata", "Estremo": "estrema"}
        txt += f" Tali zone sono da considerarsi a {fem[impact_level(imp)]} frequentazione per quanto riguarda l’affluenza di persone e di automezzi."
    if site.get("context"):
        txt += f" {site['context'].strip().rstrip('.')}."
    if site_context_text(site):
        txt += f" {site_context_text(site)}"
    out.append(txt)
    return out


# Periodi di riferimento della tabella priorità (modello parco), solo per i tipi di intervento prescritti.
PERIODS = [
    (r"abbatt|sostitu|estirp|ceppaia", "abbattimenti ed eventuali sostituzioni: ottobre {y} – febbraio {y1}"),
    (r"potatur|alleggerim|sfoltim|diradam|contenim|tagli di ritorno|innalzam|rimonda|selezione ricacci|riduzion",
     "per le potature: ottobre {y}, novembre {y}, febbraio {y1} e marzo {y1}"),
    (r"secco|moncon", "per rimozione secco: giugno {y1} e luglio {y1}"),
    (r"edera|rampicant|vite", "rimozione di edera e rampicanti: ottobre {y} – marzo {y1}"),
    (r"legatur|tirant|cord[ae]|corpi estranei", "rimozione di legature e corpi estranei: appena possibile, entro l’annata {y}-{y1s}"),
    (r"concima|pacciam|decompatt|irrigaz", "concimazioni e cure del suolo: maggio {y1}"),
    (r"consolidam", "consolidamenti: contestualmente alle potature"),
    (r"trattament|fitosanit", "trattamenti fitosanitari: secondo il ciclo del patogeno o del fitofago"),
]


def priority_period(season, texts=None):
    """'2026-27' -> periodi di riferimento. texts: interventi prescritti per quell'annata (solo i periodi pertinenti);
    None = tutti i periodi standard del modello."""
    m = re.match(r"(\d{4})-(\d{2,4})", season or "")
    if not m:
        return ""
    y = int(m.group(1))
    all_text = " ".join(texts or []).lower()
    out = [line.format(y=y, y1=y + 1, y1s=str(y + 1)[-2:]) for pat, line in PERIODS
           if texts is None and not line.startswith(("abbatt", "rimozione di", "consolid", "tratt"))
           or texts is not None and re.search(pat, all_text)]
    return "\n".join(out) or "secondo le indicazioni riportate nelle schede delle singole piante"


AREA = {"Condominio": "area verde condominiale", "Abitazione privata": "giardino", "Parco pubblico": "parco",
        "Azienda": "area verde aziendale"}


def area_name(site):
    return AREA.get(site.get("kind"), "area verde")


# Raccomandazione fissa prima dei saluti (testo del tecnico, non passa dall'IA).
INSURANCE_TEXT = ("Si raccomanda al Committente di verificare che la propria polizza assicurativa comprenda la responsabilità "
                  "civile derivante dalla proprietà di alberi d’alto fusto e i danni da caduta di alberi, anche a seguito di "
                  "eventi atmosferici, nonché le relative franchigie e condizioni di operatività. Si raccomanda inoltre di "
                  "conservare la presente relazione e la documentazione degli interventi eseguiti, utile anche in caso di sinistro.")


def notes_draft(notes):
    """Appunti del sito (una riga per idea) -> frasi complete, come bozza da sviluppare in prosa."""
    out = []
    for ln in re.split(r"\n+", notes or ""):
        ln = ln.strip().strip("-•* ").rstrip(".;")
        if ln:
            out.append(ln[0].upper() + ln[1:] + ".")
    return [" ".join(out)] if out else []


def method_paras(site, trees, insps):
    """Testo della sezione 2.2 (mappatura) composto da ciò che è stato fatto davvero in questo lavoro."""
    n = len(trees)
    area = area_name(site)
    acc = [t["data"].get("gps_acc") for t in trees if t["data"].get("lat") is not None]
    manual = sum(1 for a in acc if a == "manuale")
    if not acc:
        where = "La posizione delle alberature è indicata in modo indicativo sulla planimetria"
    elif manual == len(acc):
        where = ("La posizione di ciascun albero è stata individuata in campo e riportata su ortofoto mediante un applicativo "
                 "dedicato, che consente la realizzazione di una planimetria")
    elif manual:
        where = ("La posizione di ciascun albero è stata determinata tramite il GPS dello smartphone collegato a un applicativo "
                 "dedicato e, dove il segnale non risultava sufficientemente preciso, riportata manualmente su ortofoto; "
                 "l’applicativo consente la realizzazione di una planimetria")
    else:
        where = ("La posizione di ciascun albero è stata determinata tramite il GPS dello smartphone collegato a un applicativo "
                 "che consente la realizzazione di una planimetria")
    if acc:
        where += " leggibile anche con strumenti semplici come “Google Earth” (file “Posizioni piante.kml”)"
    acoustic = any(i.get("acoustic") in ("Regolare", "Positiva") for i in insps)
    instr = sum(1 for i in insps if i.get("instr_rows") or i.get("instrumental") == "Eseguita")
    extra = [x for x in ("prove acustiche con martello" if acoustic else "",
                         f"indagini strumentali con dendrodensimetro su nr. {instr} esemplar{'i' if instr > 1 else 'e'}" if instr else "") if x]
    return [
        "Le attività svolte hanno previsto diverse fasi di lavoro: la prima è stata la mappatura delle alberature, seguita dalla "
        "redazione di una planimetria digitale che ne indica la posizione, la specie e le dimensioni. Sono state prese in "
        f"considerazione le alberature ad alto fusto presenti nell’{area} oggetto di incarico, per un totale di nr. {n} "
        f"esemplar{'i' if n != 1 else 'e'}.",
        f"{where}. Una volta creata la planimetria, le piante sono state valutate con il metodo V.T.A. precedentemente descritto"
        + (f", integrato da {join(extra)}" if extra else "") + ".",
        "Oltre alle classi di propensione al cedimento (CPC), è stata aggiunta la descrizione degli interventi di gestione e le "
        "relative priorità, al fine di identificare quali azioni siano necessarie nel breve termine e quali possano essere "
        "rimandate agli anni futuri (tabella 2).",
    ]
