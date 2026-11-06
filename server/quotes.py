"""Preventivi per le indagini di stabilità (intestatario: Dott. Agr. Simone Faggiana).

- prezzo suggerito dallo storico: preventivi VTA passati (Word e registro offerte) più quelli fatti con l'app;
- Word dal modello (templates/modello_preventivo_vta.docx, copia dell'ultimo preventivo VTA), salvato come i
  precedenti in <cartella preventivi>/ANNO <aaaa>/INDAGINI DI STABILITA'/<NOME> -  Indagine di stabilità.docx;
  non sovrascrive mai un file esistente (V2, V3…);
- riga nel REGISTRO OFFERTE - DOTT. FAGGIANA.xlsx, foglio dell'anno, tramite Excel: openpyxl perderebbe le convalide
  dei dati e le formattazioni del registro. Se il registro è aperto da qualcuno l'aggiornamento resta in sospeso e si
  riprova (pulsante nell'app o alla generazione successiva).
"""
import copy
import itertools
import json
import re
import statistics
import threading
from datetime import date
from pathlib import Path

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm
from docx.text.paragraph import Paragraph
from PIL import Image, ImageOps

import report_text as rt
from catalog import clean
from report import img_stream

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "templates" / "modello_preventivo_vta.docx"
CONFIG = ROOT / "config.json"
DEFAULT_DIR = "Z:/Contratti - Preventivi/SIMONE FAGGIANA"
REGISTER_NAME = "REGISTRO OFFERTE - DOTT. FAGGIANA.xlsx"
REGISTER_OBJECT = "Consulenza Verde Urbano"  # voce dell'elenco servizi del registro per le indagini di stabilità
ESITO = {"bozza": "", "inviato": "Inviata (stand-by)", "accettato": "ACCETTATA", "rifiutato": "RIFIUTATA"}
_excel_lock = threading.Lock()

# Preventivi VTA già fatti (numero di piante, importo, esito), per suggerire il prezzo: stanno in
# templates/preventivi_passati.json, fuori dal repository perché contengono nomi dei clienti e importi.
HISTORY_FILE = ROOT / "templates" / "preventivi_passati.json"
HISTORY = json.loads(HISTORY_FILE.read_text(encoding="utf-8")) if HISTORY_FILE.exists() else []


def config():
    return json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}


def base_dir():
    return Path(config().get("preventivi_dir") or DEFAULT_DIR)


# ---------------------------------------------------------------- prezzo suggerito

def history(quotes):
    """Storico: preventivi passati + quelli dell'app con importo (non le bozze)."""
    out = [dict(h, fonte="archivio") for h in HISTORY]
    for q in quotes:
        d = q["data"]
        if d.get("status") in ("inviato", "accettato", "rifiutato") and rt.num(d.get("price")):
            out.append({"anno": int((d.get("date") or "0000")[:4] or 0), "cliente": d.get("client") or d.get("site_name") or "",
                        "piante": int(rt.num(d.get("n_trees"))) or None, "descrizione": d.get("subject") or "",
                        "importo": rt.num(d.get("price")), "esito": d.get("status"), "fonte": "app", "id": q["id"]})
    return out


def suggest(n, quotes=()):
    """Prezzo per n piante: mediana per numero di piante, resa crescente (più piante non costano meno) e interpolata;
    oltre l'ultimo punto si prosegue con il costo marginale per pianta dell'ultimo tratto. Arrotondato a 10 €."""
    pts = {}
    for h in history(quotes):
        if h["piante"] and h["importo"]:
            pts.setdefault(h["piante"], []).append(h["importo"])
    if not pts or not n:
        return None
    xs = sorted(pts)
    ys = list(itertools.accumulate((statistics.median(pts[x]) for x in xs), max))
    if len(xs) == 1 or n <= xs[0]:
        val = ys[0]
    elif n >= xs[-1]:
        val = ys[-1] + (ys[-1] - ys[-2]) / (xs[-1] - xs[-2]) * (n - xs[-1])
    else:
        val = next(y1 + (y2 - y1) * (n - x1) / (x2 - x1) for x1, y1, x2, y2 in zip(xs, ys, xs[1:], ys[1:]) if x1 <= n <= x2)
    return int(round(val / 10.0)) * 10


# ---------------------------------------------------------------- importo in lettere

_UNITS = ["", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci", "undici", "dodici",
          "tredici", "quattordici", "quindici", "sedici", "diciassette", "diciotto", "diciannove"]
_TENS = ["", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta"]


def _below_1000(n):
    h, r = divmod(n, 100)
    out = "" if h == 0 else "cento" if h == 1 else _UNITS[h] + "cento"
    if r:
        if r < 20:
            part = _UNITS[r]
        else:
            t, u = divmod(r, 10)
            part = _TENS[t]
            if u in (1, 8):
                part = part[:-1]
            part += _UNITS[u]
        if out and part[0] == "o":  # centottanta, novecentottanta
            out = out[:-1]
        out += part
    return out


def in_words(amount):
    """1780 -> 'millesettecentottanta/00' (come nei preventivi)."""
    euros = int(amount)
    cents = int(round((float(amount) - euros) * 100))
    th, r = divmod(euros, 1000)
    words = ("" if th == 0 else "mille" if th == 1 else _below_1000(th) + "mila") + _below_1000(r)
    if words.endswith("tre") and euros > 10:
        words = words[:-3] + "tré"
    return f"{words or 'zero'}/{cents:02d}"


def euro(amount):
    """1780 -> '1.780,00'."""
    s = f"{float(amount):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------------------------------------------------------- testi

KIND = {"Condominio": ("della Vostra struttura condominiale", "della vs. struttura condominiale"),
        "Abitazione privata": ("della Vostra abitazione", "della vs. abitazione"),
        "Azienda": ("della Vostra sede aziendale", "della vs. sede aziendale"),
        "Ente pubblico": ("della Vostra struttura", "della vs. struttura"),
        "Parco pubblico": ("del parco", "del parco")}


def default_subject(d):
    """'nr. 1 Cedro (Cedrus deodara)' / 'nr. 6 alberature ad alto fusto (Picea abies e Pinus strobus)'."""
    n = int(rt.num(d.get("n_trees")))
    species = [s.strip() for s in (d.get("species") or "").split(",") if s.strip()]
    sp = rt.join([f"*{s}*" for s in species])
    counted = {}
    for p in d.get("plants") or []:  # conta delle piante fatta in campo: "nr. 3 Picea abies e nr. 2 Pinus strobus"
        if p.get("species"):
            counted[p["species"]] = counted.get(p["species"], 0) + 1
    if len(counted) > 1 and sum(counted.values()) == n:
        sp = rt.join([f"nr. {k} *{s}*" for s, k in counted.items()])
    if n == 1 and species:
        return f"nr. 1 {d.get('common') or 'esemplare'} ({sp})" if d.get("common") else f"nr. 1 esemplare di {sp}"
    if n:
        return f"nr. {n} alberature ad alto fusto" + (f" ({sp})" if sp else "")
    return "alberature ad alto fusto"


def texts(d):
    """Testi variabili del preventivo, dai dati della scheda."""
    n = int(rt.num(d.get("n_trees")))
    many = n != 1
    subject = (d.get("subject") or "").strip() or default_subject(d)
    long_k, short_k = KIND.get(d.get("site_kind"), ("della Vostra struttura", "della vs. struttura"))
    name = f" “{d['site_name']}”" if d.get("site_name") and d.get("site_kind") not in ("Abitazione privata",) else ""
    addr = d.get("site_address") or "[[indirizzo]]"
    comune = d.get("site_comune") or "[[comune]]"
    prov = f" ({d['site_prov'].upper()})" if d.get("site_prov") else ""
    plan = d.get("management_plan")
    census = d.get("census")
    service = ("per un servizio di consulenza e valutazione dello stato fitoiatrico e della stabilità, mediante tecnica V.T.A."
               if plan or census else "per un servizio di consulenza e valutazione della stabilità, mediante tecnica V.T.A.")
    if census:
        service += ", censimento arboreo" + (" con cartellinatura delle piante" if d.get("tagging") else "")
    if plan:
        service += ", e redazione di un piano di gestione del verde"
    oggetto = (f"proposta di preventivo, {service}, con oggetto {subject}, present{'i' if many else 'e'} presso l’area verde "
               f"di pertinenza {long_k}{name}, con indirizzo in {addr}, nel comune di {comune}{prov}.")
    where = (d.get("area_where") or "").strip()
    obiettivo = (f"la valutazione dello stato fitoiatrico e di stabilità {'degli esemplari' if many else 'dell’esemplare'} "
                 f"({subject}) sit{'i' if many else 'o'} presso {where or 'l’area verde di pertinenza'} {short_k}"
                 + (f", {d['reason'].strip().rstrip('.')}" if d.get("reason") else "")
                 + ", al fine di una corretta gestione del verde in considerazione della sicurezza degli ambienti, dello "
                 "stato di salute delle piante e dei regolamenti comunali.")
    aree = (d.get("areas") or "").strip() or (
        f"Il presente servizio di consulenza comprende {subject}, sit{'e' if many else 'a'} presso "
        f"{where or 'l’area verde'} {short_k}" + (" (figura 1)" if d.get("photo_ids") else "") + ".")
    extras = []
    if census:
        extras.append("censimento del patrimonio arboreo" + (" comprensivo di cartellinatura" if d.get("tagging") else ""))
    if d.get("management_plan"):
        extras.append("piano di gestione del verde con allegato tecnico")
    if rt.num(d.get("instrumental_n")):
        k = int(rt.num(d["instrumental_n"]))
        extras.append(f"nr. {k} analisi strumental{'i' if k > 1 else 'e'} con dendrodensimetro")
    price = rt.num(d.get("price"))
    corrispettivo_lead = (f"Il corrispettivo per l’effettuazione dell’indagine e studio, per {'le alberature indicate' if many else 'l’alberatura indicata'} "
                          "al punto 2), mediante tecnica VTA, oltre alla "
                          + rt.join(["stesura di relazione professionale agronomica"] + extras) + ", si attesta a euro: ")
    amount = (f"{euro(price)} ({in_words(price)}) + Contributo Integrativo Cassa di provvidenza (EPAP) del 4%." if price
              else "[[importo]] + Contributo Integrativo Cassa di provvidenza (EPAP) del 4%.")
    # censimento e cartellinatura, come nei preventivi di censimento già fatti
    h = rt.fmt(d.get("census_min_h") or 3)
    tag = d.get("tagging")
    census_goal = (f"censimento arboreo{' comprensivo di cartellinatura' if tag else ''}, esclusivo delle piante ad alto fusto "
                   "identificate come tali al momento dell’ispezione, presenti all’interno delle aree oggetto dello studio "
                   f"(si considerano “ad alto fusto” tutti quegli esemplari il cui fusto raggiunge un’altezza di nr. {h} metri). "
                   "Vengono rilevati: posizione cartografica, specie, diametro e altezza"
                   + (", con applicazione a ogni pianta di un cartellino plastificato con identificativo numerico" if tag else "") + ";")
    census_method = (f"Il servizio comprende il censimento delle alberature ad alto fusto (altezza superiore a {h} metri). Tale "
                     "rilievo cartografico comprende il sopralluogo di rilievo delle piante identificando la posizione "
                     "cartografica, specie, diametri, altezza"
                     + (" e posizionamento di cartellino plastificato con identificativo numerico" if tag else "") + ".")
    census_doc = ("censimento del patrimonio arboreo (esclusivo delle piante ad alto fusto identificate come tali in fase di "
                  "studio) presente all’interno delle aree oggetto dello studio"
                  + (", con numerazione corrispondente ai cartellini applicati;" if tag else ";"))
    plan_doc = ("allegato tecnico con indicazioni riguardo gli eventuali interventi di manutenzione prescritti (utile per una "
                "rapida comunicazione con i preposti alle operazioni).")
    return {"census_goal": census_goal if census else "", "census_method": census_method if census else "",
            "census_doc": census_doc if census else "", "plan_doc": plan_doc if plan else "",
            "oggetto": oggetto, "obiettivo": obiettivo, "aree": aree, "corr_lead": corrispettivo_lead, "corr_amount": amount,
            "billing": d.get("billing") or "a fine intervento.",
            "payment": d.get("payment") or "rimessa diretta, al ricevimento fattura."}


# ---------------------------------------------------------------- Word

def _runs(par, parts, rpr):
    """Riscrive il paragrafo: parts = [(testo, {'b':…, 'u':…, 'i':…})], con il carattere del modello."""
    for child in list(par._p):
        if child.tag != qn("w:pPr"):
            par._p.remove(child)
    for text, fmt in parts:
        for piece in re.split(r"(\*[^*]+\*|\[\[.+?\]\])", text):
            if not piece:
                continue
            italic = piece.startswith("*") and piece.endswith("*")
            hl = piece.startswith("[[")
            piece = piece.strip("*") if italic else piece[2:-2] if hl else piece
            r = par.add_run(piece)
            if rpr is not None:
                r._r.insert(0, copy.deepcopy(rpr))
            r.bold = bool(fmt.get("b"))
            r.underline = bool(fmt.get("u"))
            r.italic = italic or bool(fmt.get("i"))
            if hl:
                from docx.enum.text import WD_COLOR_INDEX
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW


def _base_rpr(par):
    r = par._p.find(qn("w:r"))
    rpr = copy.deepcopy(r.find(qn("w:rPr"))) if r is not None and r.find(qn("w:rPr")) is not None else None
    if rpr is not None:
        for tag in ("w:b", "w:bCs", "w:u", "w:i", "w:vanish", "w:highlight"):
            for x in rpr.findall(qn(tag)):
                rpr.remove(x)
    return rpr


def _find(doc, pred, start=0):
    for k, p in enumerate(doc.paragraphs[start:], start):
        if pred(p.text):
            return k, p
    raise ValueError("paragrafo del modello non trovato")


def _figure(doc, after_p, photos, caption):
    """Tabella senza bordi con le foto (come nei preventivi già fatti) e didascalia numerata."""
    t = doc.add_table(rows=1, cols=len(photos))
    tblPr = t._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "none")
        b.append(e)
    tblPr.append(b)
    width = 15.5 if len(photos) == 1 else 7.6
    for cell, p in zip(t.rows[0].cells, photos):
        par = cell.paragraphs[0]
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        with Image.open(p) as im:
            w, h = ImageOps.exif_transpose(im).size
        par.add_run().add_picture(img_stream(p, 1400), width=Cm(min(width, 9.5 * w / h)))
    cap = doc.add_paragraph(style="Caption")
    cap.add_run("Figura ")
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), " SEQ Figura \\* ARABIC ")
    r = OxmlElement("w:r")
    tt = OxmlElement("w:t")
    tt.text = "1"
    r.append(tt)
    fld.append(r)
    cap._p.append(fld)
    cap.add_run(f": {caption}")
    after_p._p.addnext(t._tbl)
    t._tbl.addnext(cap._p)
    spacer = copy.deepcopy(after_p._p)
    for child in list(spacer):
        if child.tag != qn("w:pPr"):
            spacer.remove(child)
    after_p._p.addnext(spacer)  # riga vuota tra testo e foto


def target_path(d):
    year = (d.get("date") or date.today().isoformat())[:4]
    folder = base_dir() / f"ANNO {year}" / "INDAGINI DI STABILITA'"
    name = clean((d.get("site_name") or d.get("client") or "Preventivo").upper())
    base = f"{name} -  Indagine di stabilità"
    path = folder / f"{base}.docx"
    n = 2
    while path.exists():  # mai sovrascrivere un preventivo già fatto o modificato
        path = folder / f"{base} V{n}.docx"
        n += 1
    return path


def build(d, photo_paths, path):
    doc = docx.Document(TEMPLATE)
    tx = texts(d)
    # data e titolo del destinatario: "Gallarate, 24 settembre 2026<tab>Spettabile"
    k, p = _find(doc, lambda t: re.match(r"^\s*\w[\w ]*, \d{1,2} \w+ \d{4}", t))
    luogo = config().get("luogo_preventivi", "Gallarate")
    _runs(p, [(f"{luogo}, {rt.date_long(d.get('date') or date.today().isoformat())}\t{d.get('client_title') or 'Spettabile'}", {})], _base_rpr(p))
    # nome in grassetto (paragrafo successivo con testo) e indirizzo
    k_name, p_name = _find(doc, lambda t: t.strip() != "", k + 1)
    _runs(p_name, [("\t", {}), ((d.get("client") or "[[committente]]").upper(), {"b": True})], _base_rpr(p_name))
    k_ogg, p_ogg = _find(doc, lambda t: t.startswith("Oggetto"), k_name)
    addr_ps = [q for q in doc.paragraphs[k_name + 1:k_ogg] if q.text.strip()]
    lines = []
    for ln in (d.get("client_address") or "[[indirizzo del committente]]").splitlines():
        lines += [x.strip() for x in re.split(r"[\s\u00a0]+(?=\d{5}\s)", ln.replace("\u00a0", " ")) if x.strip()]
    proto = addr_ps[0]
    for q in addr_ps[1:]:
        q._p.getparent().remove(q._p)
    for line in lines:
        el = copy.deepcopy(proto._p)
        proto._p.addprevious(el)
        q = Paragraph(el, proto._parent)
        _runs(q, [("\t" + line, {})], _base_rpr(proto))
    proto._p.getparent().remove(proto._p)
    # oggetto
    _runs(p_ogg, [("Oggetto: ", {"b": True}), (tx["oggetto"], {"b": True})], _base_rpr(p_ogg))
    # 1. obiettivi
    _, p_obj = _find(doc, lambda t: t.startswith("Il presente servizio di indagine e studio ha per oggetto"))
    _runs(p_obj, [("Il presente servizio di indagine e studio ha per oggetto", {"u": True}), (": " + tx["obiettivo"], {})], _base_rpr(p_obj))
    # censimento e cartellinatura: primo obiettivo dell'elenco, paragrafo nel metodo, voce nella documentazione
    def insert_like(proto, text, before=True):
        el = copy.deepcopy(proto._p)
        (proto._p.addprevious if before else proto._p.addnext)(el)
        q = Paragraph(el, proto._parent)
        _runs(q, [(text, {})], _base_rpr(proto))
        return q
    if tx["census_goal"]:
        _, p_g = _find(doc, lambda t: t.startswith("valutazione sullo stato fisiopatologico"))
        insert_like(p_g, tx["census_goal"])
        _, p_m = _find(doc, lambda t: t.startswith("L’approccio procedurale"))
        insert_like(p_m, tx["census_method"])
        insert_like(p_m, "")  # riga vuota, come tra gli altri paragrafi del metodo
    _, p_rel = _find(doc, lambda t: t.startswith("relazione tecnica firmata"))
    for extra in (tx["plan_doc"], tx["census_doc"]):  # in coda alla relazione: prima il censimento, poi l'allegato
        if extra:
            insert_like(p_rel, extra, before=False)
    # 2. aree di intervento (+ foto)
    k_aree, _ = _find(doc, lambda t: "Aree di intervento" in t)
    k_a, p_a = _find(doc, lambda t: t.strip() != "", k_aree + 1)
    _runs(p_a, [(tx["aree"], {})], _base_rpr(p_a))
    if photo_paths:
        _figure(doc, p_a, photo_paths[:2], d.get("photo_caption") or "alberature oggetto di indagine.")
    # 6. corrispettivi
    _, p_c = _find(doc, lambda t: t.startswith("Il corrispettivo per l’effettuazione"))
    _runs(p_c, [(tx["corr_lead"], {"b": True}), (tx["corr_amount"], {"b": True, "u": True})], _base_rpr(p_c))
    _, p_f = _find(doc, lambda t: t.startswith("Fatturazione"))
    _runs(p_f, [("Fatturazione: ", {"b": True}), (tx["billing"] + "\t\t", {}), ("Pagamento: ", {"b": True}), (tx["payment"], {})],
          _base_rpr(p_f))
    # intestazione delle pagine successive: "<NOME> – Indagine Di Stabilità"
    for sec in doc.sections:
        for hdr in (sec.header, sec.first_page_header):
            for par in hdr._element.iter(qn("w:p")):
                ts = list(par.iter(qn("w:t")))
                if any("Indagine" in (t.text or "") for t in ts):
                    k0 = next(i for i, t in enumerate(ts) if "Indagine" in (t.text or ""))
                    ts[0].text = f"{(d.get('site_name') or d.get('client') or '').upper()} – "
                    for t in ts[1:k0]:
                        t.text = ""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


# ---------------------------------------------------------------- registro offerte (Excel)

def register_row(d, word_path=None):
    """Valori delle colonne del registro, nell'ordine del foglio. Come nel registro: per un condominio la ragione
    sociale è il condominio e l'amministratore (committente) va nelle note."""
    addr = d.get("site_address") or ""
    city = f"{d.get('site_comune') or ''}" + (f" ({d['site_prov'].upper()})" if d.get("site_prov") else "")
    condo = d.get("site_kind") == "Condominio" and d.get("site_name")
    name = (d.get("site_name") if condo else d.get("client")) or d.get("client") or ""
    note = d.get("register_note") or ""
    if condo and d.get("client") and d["client"].strip().upper() != d["site_name"].strip().upper() and "amministrat" not in note.lower():
        note = f"Condominio amministrato da: {d['client']}" + (f"; {note}" if note else "")
    return [None, d.get("date"), d.get("client_code") or None, d.get("client_status") or "Nuovo Cliente",
            d.get("origin") or None, d.get("client_type") or None, name.upper(), addr, city,
            REGISTER_OBJECT, "Preventivo", rt.num(d.get("price")) or None, ESITO.get(d.get("status") or "bozza") or "Inviata (stand-by)",
            note or None, str(word_path) if word_path else None]


def _serial(iso):
    """Data come numero di serie di Excel (evita conversioni di fuso orario e di formato gg/mm)."""
    return (date.fromisoformat(iso) - date(1899, 12, 30)).days


def register(d, word_path=None):
    """Aggiunge o aggiorna la riga nel registro (foglio dell'anno). Restituisce {'ok', 'row', 'sheet'} o {'ok': False, 'error'}.
    La riga già scritta si ritrova dal numero salvato nel preventivo, oppure da ragione sociale e data dell'offerta."""
    import pythoncom
    import win32com.client
    path = base_dir() / REGISTER_NAME
    if not path.exists():
        return {"ok": False, "error": f"registro non trovato: {path}"}
    vals = register_row(d, word_path)
    year = (d.get("date") or date.today().isoformat())[:4]
    prev = d.get("register") or {}
    with _excel_lock:
        pythoncom.CoInitialize()
        xl = wb = None
        try:
            xl = win32com.client.DispatchEx("Excel.Application")  # istanza separata: non tocca gli Excel aperti
            xl.Visible = False
            xl.DisplayAlerts = False
            wb = xl.Workbooks.Open(str(path.resolve()), 0, False)  # percorso completo; argomenti posizionali (UpdateLinks, ReadOnly)
            if wb.ReadOnly:
                return {"ok": False, "error": "il registro è aperto da un altro utente: riprova più tardi"}
            try:
                ws = wb.Worksheets(year)
            except Exception:
                return {"ok": False, "error": f"nel registro manca il foglio {year}"}
            lo = ws.ListObjects(1)
            body = lo.DataBodyRange
            first = body.Row if body is not None else lo.Range.Row + 1
            target, last_used = None, 0
            if body is not None:
                n = body.Rows.Count
                names = body.Columns(7).Value  # una sola lettura: tupla di righe
                dates = body.Columns(2).Value
                for r in range(1, n + 1):
                    name, when = names[r - 1][0], dates[r - 1][0]
                    if name or when:
                        last_used = r
                    same = name and str(name).strip().upper() == vals[6]
                    if same and prev.get("sheet") == year and prev.get("row") == first + r - 1:
                        target = r
                        break
                    if same and when and str(when)[:10] == str(d.get("date")) and target is None:
                        target = r
            if target is None:  # prima riga vuota della tabella, altrimenti una riga nuova
                if body is not None and last_used < body.Rows.Count:
                    target = last_used + 1
                else:
                    lo.ListRows.Add()
                    body = lo.DataBodyRange
                    target = body.Rows.Count
            for c, v in enumerate(vals, 1):
                if c == 1 or v is None:
                    continue  # numero offerta: non usato per il Dott. Faggiana
                cell = body.Cells(target, c)
                if c == 2:
                    cell.Value = _serial(v)  # la colonna della tabella è già in formato data
                else:
                    cell.Value = v
            row = first + target - 1
            wb.Save()
            return {"ok": True, "row": int(row), "sheet": year}
        except Exception as e:
            return {"ok": False, "error": f"Excel: {e}"}
        finally:
            if wb is not None:
                try:
                    wb.Close(False)
                except Exception:
                    pass
            if xl is not None:
                try:
                    xl.Quit()
                except Exception:
                    pass
            pythoncom.CoUninitialize()
