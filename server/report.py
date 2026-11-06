"""Relazione Word sulla carta intestata SF, partendo dai modelli dello studio (cartella templates).

- modello_singola.docx (relazione su una pianta): una o poche piante, valutazione P × I = R.
- modello_parco.docx (relazione su un parco): parco con gruppi omogenei, Allegato 1 (interventi) e
  Allegato 2 (schede di rilievo).

Del modello si conservano prima pagina, carta intestata, sommario, Materiali e metodi, tabelle, firma
e bibliografia; le parti variabili vengono sostituite con testi e foto del rilievo. Le parti da
completare a mano sono evidenziate in giallo.
"""
import copy
import functools
import io
import json
import math
import re
from datetime import date
from pathlib import Path

import docx
import fitz
import pillow_heif
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor, Twips
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image, ImageOps

import report_text as rt
from catalog import clean

pillow_heif.register_heif_opener()

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates"
CONFIG = ROOT / "config.json"

ZONES = {"radici": "Radici", "colletto": "Colletto", "tronco": "Tronco", "chioma": "Chioma"}
FILL_CPC = {"A": "C8E6C9", "B": "DCEDC8", "C": "FFF9C4", "C/D": "FFE0B2", "D": "FFCDD2"}
FILL_RISK = {"Trascurabile": "C8E6C9", "Basso": "DCEDC8", "Moderato": "FFF9C4", "Elevato": "FFE0B2", "Estremo": "FFCDD2"}
LABEL_FILL = "E3ECE1"


# ---------------------------------------------------------------- utilità docx

def style_name(el, doc):
    return Paragraph(el, doc).style.name if el.tag == qn("w:p") else ""


def text_of(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def body(doc):
    return list(doc.element.body.iterchildren())


def find(doc, pred, start=None):
    """Primo elemento del corpo che soddisfa pred(el), dopo start (elemento) se indicato."""
    els = body(doc)
    i0 = els.index(start) + 1 if start is not None else 0
    return next((e for e in els[i0:] if pred(e)), None)


def heading(doc, text, start=None):
    t = text.lower()
    return find(doc, lambda e: style_name(e, doc).startswith("Heading") and t in text_of(e).lower(), start)


def remove_between(a, b, include_a=False):
    """Rimuove i fratelli tra a e b (esclusi), oppure da a incluso."""
    el = a if include_a else a.getnext()
    while el is not None and el is not b:
        nxt = el.getnext()
        el.getparent().remove(el)
        el = nxt


TOKEN = re.compile(r"(\*\*.+?\*\*|\[\[.+?\]\]|\*[^*]+?\*)", re.S)


def add_rich(par, text, size=None, bold=False, italic=False, rpr=None, color=None):
    """**grassetto**, *corsivo*, [[evidenziato]]; '\\n' = a capo nello stesso paragrafo."""
    for part in TOKEN.split(text or ""):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            add_rich(par, part[2:-2], size, True, italic, rpr, color)
            continue
        hl = part.startswith("[[") and part.endswith("]]")
        it = italic
        if hl:
            part = part[2:-2]
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            part, it = part[1:-1], True
        lines = part.split("\n")
        for k, line in enumerate(lines):
            r = par.add_run(line)
            if rpr is not None:
                r._r.insert(0, copy.deepcopy(rpr))
            if bold:
                r.bold = True
            if it:
                r.italic = True
            if hl:
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = color
            if k < len(lines) - 1:
                r.add_break()


def set_par(par, text, **kw):
    """Sostituisce il testo del paragrafo mantenendo la formattazione del primo run."""
    runs = par._p.findall(qn("w:r"))
    rpr = None
    if runs and runs[0].find(qn("w:rPr")) is not None:
        rpr = copy.deepcopy(runs[0].find(qn("w:rPr")))
        for tag in ("w:b", "w:i", "w:highlight"):
            for x in rpr.findall(qn(tag)):
                rpr.remove(x)
    for child in list(par._p):
        if child.tag != qn("w:pPr"):
            par._p.remove(child)
    add_rich(par, text, rpr=rpr, **kw)


def set_cell(tc, text, parent, **kw):
    ps = tc.findall(qn("w:p"))
    for p in ps[1:]:
        tc.remove(p)
    set_par(Paragraph(ps[0], parent), text, **kw)


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    for s in tcPr.findall(qn("w:shd")):
        tcPr.remove(s)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def fill_table(tbl_el, header_rows, rows, parent, fills=None):
    """Tiene le righe d'intestazione, usa la prima riga dati come modello e la ripete per ogni riga."""
    trs = tbl_el.findall(qn("w:tr"))
    proto = trs[header_rows] if len(trs) > header_rows else trs[-1]
    for tr in trs[header_rows:]:
        tbl_el.remove(tr)
    for n, values in enumerate(rows):
        tr = copy.deepcopy(proto)
        tbl_el.append(tr)
        tcs = tr.findall(qn("w:tc"))
        for k, tc in enumerate(tcs):
            set_cell(tc, str(values[k]) if k < len(values) and values[k] is not None else "", parent)
        if fills:
            t = Table(tbl_el, parent)
            for k, f in (fills[n] or {}).items():
                if f:
                    shade(t.rows[header_rows + n].cells[k], f)


def img_stream(path, max_px=1600, aspect=None):
    """Foto ridotta per il Word; con aspect (larghezza/altezza) ritagliata al centro, per griglie di foto uguali."""
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        if aspect:
            w, h = im.size
            im = ImageOps.fit(im, (min(w, int(h * aspect)), min(h, int(w / aspect))))
        im.thumbnail((max_px, max_px))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=85)
    b.seek(0)
    return b


def pdf_images(path):
    with fitz.open(path) as d:
        for page in d:
            yield io.BytesIO(page.get_pixmap(dpi=130).tobytes("png"))


def drop_unused_images(doc):
    xml = doc.element.xml
    for rid, rel in list(doc.part.rels.items()):
        if rel.reltype.endswith("/image") and f'"{rid}"' not in xml:
            doc.part.drop_rel(rid)


# ---------------------------------------------------------------- scrittura nel punto voluto

def set_reference(doc):
    """Carattere e spaziatura dei paragrafi generati: quelli del testo fisso del modello."""
    ref = next((p for p in doc.paragraphs if p.text.startswith("Il presente studio non si sofferma")), None)
    doc._vta_rpr = doc._vta_ppr = None
    if ref is None:
        return
    r = ref._p.find(qn("w:r"))
    if r is not None and r.find(qn("w:rPr")) is not None:
        rpr = copy.deepcopy(r.find(qn("w:rPr")))
        for tag in ("w:b", "w:i", "w:highlight", "w:u"):
            for x in rpr.findall(qn(tag)):
                rpr.remove(x)
        doc._vta_rpr = rpr
    if ref._p.pPr is not None:
        doc._vta_ppr = copy.deepcopy(ref._p.pPr)


class Out:
    """Crea paragrafi e tabelle e li inserisce prima di `anchor` (None = in fondo al documento)."""

    def __init__(self, doc, anchor=None):
        self.doc = doc
        self.anchor = anchor if anchor is not None else doc.element.body.find(qn("w:sectPr"))
        self.fig = 0
        self.rpr = getattr(doc, "_vta_rpr", None)
        self.ppr = getattr(doc, "_vta_ppr", None)

    def _place(self, el):
        self.anchor.addprevious(el)

    def w(self, par, text, **kw):
        """Testo con il carattere del modello (anche nelle celle delle tabelle)."""
        add_rich(par, text, rpr=self.rpr, **kw)

    def p(self, text="", style=None, align=None, **kw):
        par = self.doc.add_paragraph(style=style)
        self._place(par._p)
        if style is None and self.ppr is not None:
            if par._p.pPr is not None:
                par._p.remove(par._p.pPr)
            par._p.insert(0, copy.deepcopy(self.ppr))
        add_rich(par, text, rpr=None if style and style.startswith("Heading") else self.rpr, **kw)
        if align:
            par.alignment = align
        return par

    def h(self, text, level=2):
        return self.p(text, style=f"Heading {level}")

    def caption(self, text, kind="Figura"):
        """Didascalia numerata da Word (campo SEQ), come nei modelli."""
        par = self.doc.add_paragraph(style="Caption")
        self._place(par._p)
        self.w(par, f"{kind} ")
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), f" SEQ {kind} \\* ARABIC ")
        r = OxmlElement("w:r")
        t = OxmlElement("w:t")
        t.text = "1"
        r.append(t)
        fld.append(r)
        par._p.append(fld)
        self.w(par, f": {text}")
        return par

    def page_break(self):
        par = self.doc.add_paragraph()
        self._place(par._p)
        par.add_run().add_break(WD_BREAK.PAGE)

    def table(self, rows, cols, widths=None):
        t = self.doc.add_table(rows=rows, cols=cols)
        t.style = "Table Grid"
        self._place(t._tbl)
        if widths:
            for row in t.rows:
                for k, w in enumerate(widths):
                    row.cells[k].width = Cm(w)
        return t

    def clone(self, proto_el, header_rows, rows, fills=None, header_text=None):
        el = copy.deepcopy(proto_el)
        self._place(el)
        if header_text:
            set_cell(el.findall(qn("w:tr"))[0].findall(qn("w:tc"))[0], header_text, self.doc, bold=True)
        fill_table(el, header_rows, rows, self.doc, fills)
        return Table(el, self.doc)

    @staticmethod
    def no_borders(t):
        tblPr = t._tbl.tblPr
        b = OxmlElement("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:val"), "nil")
            b.append(e)
        tblPr.append(b)


# ---------------------------------------------------------------- dati

def load(site_id, docs, files_dir: Path):
    alive = [d for d in docs if not d["deleted"]]
    by = {}
    for d in alive:
        by.setdefault(d["collection"], []).append(d)
    site = next((d for d in by.get("sites", []) if d["id"] == site_id), None)
    if not site:
        return None
    trees = sorted((t for t in by.get("trees", []) if t["data"].get("site_id") == site_id),
                   key=lambda t: (rt.num(t["data"].get("number")) or 1e9, str(t["data"].get("number"))))
    ids = {t["id"] for t in trees}
    insps = [i for i in by.get("inspections", []) if i["data"].get("tree_id") in ids]
    last = {}
    for i in insps:
        cur = last.get(i["data"]["tree_id"])
        if not cur or (i["data"].get("date") or "") > (cur["data"].get("date") or ""):
            last[i["data"]["tree_id"]] = i
    # le note vocali restano nella scheda e nell'archivio: nella relazione vanno solo foto e referti
    files = sorted((f for f in by.get("files", []) if f["data"].get("tree_id") in ids and f["data"].get("kind") != "audio"),
                   key=lambda f: f["data"].get("created_at", 0))
    groups = sorted((g for g in by.get("groups", []) if g["data"].get("site_id") == site_id),
                    key=lambda g: g["data"].get("created_at", 0))
    # foto del contesto e dei gruppi, scattate dai dati del parco e non da una pianta
    site_files = sorted((f for f in by.get("files", []) if f["data"].get("site_id") == site_id and not f["data"].get("tree_id")),
                        key=lambda f: f["data"].get("created_at", 0))
    disk = {p.stem: p for p in files_dir.iterdir() if p.suffix != ".part"}
    return {"site": site, "trees": trees, "last": last, "insps": [last[t["id"]] for t in trees if t["id"] in last],
            "files": files, "site_files": site_files, "groups": groups, "disk": disk}


def site_photos(ctx, group_id=""):
    """Foto del contesto (group_id "") o di un gruppo, come voci per fig_items."""
    default = "vista del gruppo" if group_id else "vista dell’area"
    return [(f, default, f["data"].get("zone")) for f in ctx.get("site_files", [])
            if (f["data"].get("group_id") or "") == (group_id or "") and f["id"] in ctx["disk"]][:6]


def tree_files(ctx, tree, zone=None, evidence=None, kind=None):
    insp = ctx["last"].get(tree["id"])
    out = []
    for f in ctx["files"]:
        d = f["data"]
        if not insp or d.get("inspection_id") != insp["id"] or f["id"] not in ctx["disk"]:
            continue
        if zone and d.get("zone") != zone:
            continue
        if evidence is not None and (d.get("evidence_id") or "") != evidence:
            continue
        if kind and d.get("kind") != kind:
            continue
        out.append(f)
    return out


def photo_items(ctx, files, limit=None, default=""):
    items = []
    for f in files:
        if f["data"].get("kind") == "pdf":
            continue
        cap = f["data"].get("caption") or default or {**ZONES, "generale": "vista generale"}.get(f["data"].get("zone"), "").lower()
        try:
            items.append((img_stream(ctx["disk"][f["id"]]), cap))
        except Exception:
            continue
        if limit and len(items) >= limit:
            break
    return items


# ---------------------------------------------------------------- blocchi di testo (bozza standard, poi eventualmente IA)

def pick(ctx, key, draft):
    """Testo riscritto dall'IA se disponibile e superato dai controlli, altrimenti la bozza standard.

    Ogni testo usato viene annotato in ctx["used"]: l'istantanea serve poi a imparare dalle correzioni del tecnico.
    """
    paras = ctx.get("ai", {}).get(key) or draft
    block = key[-1] if key[0] == "tree" else key[0]
    tree = next((t for t in ctx["trees"] if key[0] == "tree" and t["id"] == key[1]), None)
    ctx.setdefault("used", []).append({"block": block, "species": (tree or {}).get("data", {}).get("species", ""),
                                       "ai": bool(ctx.get("ai", {}).get(key)), "paras": list(paras)})
    return paras


def species_list(trees):
    seen = {}
    for t in trees:
        sp = t["data"].get("species")
        if sp and sp not in seen:
            seen[sp] = t["data"].get("common") or ""
    return list(seen.items())


def site_blocks(ctx):
    d = rt.site_description(ctx["site"]["data"], ctx["trees"], ctx["insps"])
    return {"intro": [d[0]], "sito": [d[2]]}  # d[1] è il segnaposto della descrizione botanica


def tree_blocks(td, i, many=False, figs=None):
    """Bozza standard dei testi di una pianta. Le criticità sono descritte nel paragrafo della loro parte della pianta.

    figs: {zona: "3A"} rimandi alle figure (vedi figure_plan); None = solo la figura 1 di inquadramento.
    """
    figs = {"generale": "1"} if figs is None else figs
    z = lambda zone: rt.zone_text(i, zone, figs.get(zone, ""))
    other = [e for e in i.get("evidences", []) if e.get("zone") not in ("radici", "colletto", "tronco", "chioma", "ambiente")]
    # ordine dell'analisi: pianta e contesto, radici, colletto, tronco, chioma (con lo stato vegetativo)
    return {
        "a1": [x for x in (rt.measures(td, i, figs.get("generale", "")), rt.context_text(i), rt.history_text(i), z("radici"),
                           z("colletto")) if x],
        "a2": [x for x in (z("tronco"), z("chioma"), rt.vitality(i)) if x],
        "a3": [rt.evidence_text(e) for e in other] + [x for x in (rt.instrumental_text(i), rt.limits_text(i)) if x],
        "concl": rt.conclusion(td, i, f"(N° {td.get('number')})" if many else ""),
    }


FIG_ZONES = {"a1": ("radici", "colletto"), "a2": ("tronco", "chioma"), "env": ("ambiente",)}


def tree_figures(ctx, tree):
    """Foto delle figure di analisi di una pianta: {"a1"|"a2"|"env": [(file, didascalia, zona)]}.
    Le foto di una criticità stanno nella figura della sua parte della pianta, subito dopo le foto generali della parte."""
    i = (ctx["last"].get(tree["id"]) or {}).get("data", {})
    out = {}
    for fig, zones in FIG_ZONES.items():
        items = []
        for zone in zones:
            items += [(f, "", zone) for f in tree_files(ctx, tree, zone, evidence="") if zone != "ambiente"]
            for e in i.get("evidences", []):
                if e.get("zone") == zone:
                    items += [(f, (e.get("type") or "").lower(), zone) for f in tree_files(ctx, tree, evidence=e.get("id"))]
        out[fig] = [x for x in items if x[0]["data"].get("kind") != "pdf"][:6]
    return out


@functools.cache
def fixed_figures():
    """Figure che precedono l'analisi nella relazione su singola pianta: quelle del modello che build_singola conserva
    (inquadramento, schema del metodo V.T.A. …) più la mappa della posizione, che sostituisce il paragrafo 1.2."""
    doc = docx.Document(TEMPLATES / "modello_singola.docx")
    h12, h_mm, h_an = heading(doc, "1.2"), heading(doc, "Materiali e metodi"), None
    h_an = heading(doc, "Analisi", h_mm)
    els = body(doc)
    removed = set(els[els.index(h12) + 1:els.index(h_mm)]) if h12 is not None and h_mm is not None else set()
    n = 0
    for e in els[:els.index(h_an)] if h_an is not None else els:
        if e in removed:
            continue
        instr = [f.get(qn("w:instr")) or "" for f in e.iter(qn("w:fldSimple"))] + [x.text or "" for x in e.iter(qn("w:instrText"))]
        n += any("SEQ Figura" in i for i in instr)
    return n + 1


def figure_plan(ctx):
    """Numeri di figura della relazione su singola pianta, nell'ordine in cui build_singola le inserisce:
    1 inquadramento, 2 posizione, poi per ogni pianta radici/colletto, fusto/chioma, criticità ambientali.
    Restituisce {tree_id: {zona: "3A", ..., "_a1": 3}} per i rimandi nei testi."""
    n, plan = fixed_figures() + (1 if site_photos(ctx) else 0), {}  # + figura del contesto, se ci sono foto
    for k, tree in enumerate(ctx["trees"]):
        if tree["id"] not in ctx["last"]:
            continue
        refs = {"generale": "1"} if k < 2 and tree_files(ctx, tree, "generale") else {}
        for fig, items in tree_figures(ctx, tree).items():
            if not items:
                continue
            n += 1
            refs[f"_{fig}"] = n
            for pos, (_, _, zone) in enumerate(items):
                refs.setdefault(zone, f"{n}{chr(65 + pos)}" if len(items) > 1 else str(n))
        plan[tree["id"]] = refs
    return plan


def needs_interpretation(i):
    """Interpretazione diagnostica solo se ci sono difetti da interpretare."""
    return bool(rt.defects_summary(i) or i.get("instr_rows")
                or any(e.get("zone") != "ambiente" for e in i.get("evidences", [])))


def memo_of(i):
    """Appunti liberi del tecnico per la relazione (campo dell'app), da integrare nei testi."""
    return (i.get("memo") or "").strip()


def group_paras(ctx, g, ts, area=None):
    """Testo di un gruppo; con area (relazione senza gruppi) descrive le alberature dell'area verde nel suo insieme."""
    species = sorted({t["data"].get("species") for t in ts if t["data"].get("species")})
    sp = (f" delle specie {rt.join([f'*{s}*' for s in species])}" if len(species) > 1
          else f" della specie *{species[0]}*" if species else "")
    nums = ", ".join(str(t["data"].get("number")) for t in ts)
    if area:
        out = [f"L’{area} oggetto di indagine ospita nr. {len(ts)} alberatur{'e' if len(ts) != 1 else 'a'} ad alto fusto "
               f"({nums}){sp}." if area[0] in "aeiou" else
               f"Il {area} oggetto di indagine ospita nr. {len(ts)} alberatur{'e' if len(ts) != 1 else 'a'} ad alto fusto ({nums}){sp}."]
    else:
        out = [(f"Il presente gruppo è costituito da nr. {len(ts)} esemplar{'i' if len(ts) != 1 else 'e'} ({nums}){sp}."
                + (f" {g['description'].strip().rstrip('.')}." if g.get("description") else ""))]
    cpcs = {}
    for t in ts:
        c = (ctx["last"].get(t["id"]) or {}).get("data", {}).get("cpc")
        if c:
            cpcs.setdefault(c, []).append(str(t["data"].get("number")))
    if cpcs:
        out.append("Le classi di propensione al cedimento attribuite risultano: "
                   + rt.join([f"classe {c} per {'le piante' if len(v) > 1 else 'la pianta'} {', '.join(v)}" for c, v in sorted(cpcs.items())]) + ".")
    if g.get("objectives") and not area:
        out.append(f"Obiettivo della gestione: {g['objectives'].strip().rstrip('.')}." + (f" Cadenza degli interventi: {g['cadence']}." if g.get("cadence") else ""))
    elif area:
        out.append("Ogni esemplare è gestito singolarmente secondo le indicazioni riportate nella relativa scheda di rilievo "
                   "(Allegato 2) e riassunte nell’Allegato 1.")
    if any(t["data"].get("crown_type") == "Chioma unica (bosco)" for t in ts):
        out.append("Le chiome degli esemplari formano una chioma unica: in presenza di vento le piante agiscono come un sistema integrato, "
                   "fornendo protezione reciproca. Gli interventi dovranno pertanto preservare tale equilibrio, evitando rimozioni selettive "
                   "che aumenterebbero la vulnerabilità dei soggetti rimasti.")
    return out


def park_groups(ctx):
    """Gruppi del parco; le piante senza gruppo formano le "Alberature indipendenti" (chiave None)."""
    trees = ctx["trees"]
    gdefs = [(g["id"], g["data"]) for g in ctx["groups"]]
    free = [t for t in trees if not t["data"].get("group_id") or t["data"]["group_id"] not in {g for g, _ in gdefs}]
    if free:
        used = {g.get("code") for _, g in gdefs}
        gdefs.insert(0, (None, {"code": "I°" if "I°" not in used else "Indip.", "name": "Alberature indipendenti",
                                "description": "Piante con gestione indipendente non raggruppabile",
                                "objectives": "Gestione dei singoli esemplari secondo le indicazioni delle schede."}))
    members = {gid: free if gid is None else [t for t in trees if t["data"].get("group_id") == gid] for gid, _ in gdefs}
    return gdefs, members


BLOCK_NAMES = {"a1": "Analisi – misure, contesto, anamnesi, radici, colletto", "a2": "Analisi – fusto, chioma, vegetazione",
               "a3": "Analisi – criticità, prove, limiti", "concl": "Conclusioni", "sito": "Descrizione del sito",
               "gruppo": "Descrizione del gruppo", "bot": "Descrizione botanica", "sintesi": "Sintesi dei risultati"}


def prepare_ai(ctx, kind, progress=None):
    """Riscrive in parallelo i blocchi di testo con l'IA.

    Restituisce (testi, errori) e registra in ctx["review"] bozza, testo IA ed esito di ogni blocco per il
    registro di revisione; ctx["memo_done"] indica le piante i cui appunti sono stati integrati dall'IA.
    """
    import ai
    import corpus
    import knowledge
    review = ctx.setdefault("review", [])
    if not ai.available():
        return {}, ["IA non configurata (chiave mancante in env.txt)"]
    site = ctx["site"]["data"]
    jobs, drafts, kb, interp_label = {}, {}, {}, {}
    if kind == "singola":
        for sp, common in species_list(ctx["trees"]):
            jobs[("bot", sp)] = (lambda sp=sp, common=common: ({"bot": [ai.botanical(sp, common)]}, {}, {}))
            drafts[("bot", sp)] = ("", {"bot": ["(descrizione botanica scritta dall'IA e verificata dal revisore indipendente)"]})
        many = len(ctx["trees"]) > 1
        for t in ctx["trees"]:
            insp = ctx["last"].get(t["id"])
            if not insp:
                continue
            blocks = tree_blocks(t["data"], insp["data"], many, ctx.setdefault("figs", figure_plan(ctx)).get(t["id"], {}))
            facts = {"pianta": t["data"], "valutazione": insp["data"]}
            label = f"N° {t['data'].get('number')} – {t['data'].get('species') or ''}"
            drafts[("tree", t["id"])] = (label, blocks)
            ks = knowledge.for_tree(t["data"], insp["data"], site)
            kb[("tree", t["id"])] = knowledge.sources(ks)
            jobs[("tree", t["id"])] = (lambda b=blocks, f=facts, td=t["data"], i=insp["data"], k=knowledge.as_text(ks): ai.rewrite(
                "analisi V.T.A. e conclusioni di una relazione su singola pianta", f, b,
                "Blocchi: a1 = misure, contesto della pianta, anamnesi, radici e colletto (con la prova acustica); a2 = fusto, "
                "chioma e stato vegetativo; a3 = criticità, prove strumentali e limiti dell'ispezione; concl = conclusioni con "
                "classe di propensione, impatto, rischio e prescrizioni. Mantieni l'ordine dell'analisi: contesto, radici, "
                "colletto, fusto, chioma.", notes=memo_of(i), examples=corpus.similar(td, i), knowledge=k))
            if needs_interpretation(insp["data"]) and ai.config().get("ai_interpretazione", True):
                memo = memo_of(insp["data"])
                draft_text = "\n\n".join(p for b in blocks.values() for p in b) + (f"\n\nAPPUNTI DEL TECNICO: {memo}" if memo else "")
                jobs[("interp", t["id"])] = (lambda f=facts, d=draft_text, k=knowledge.as_text(ks): ai.interpretation(f, d, k))
                interp_label[t["id"]] = label
        sb = site_blocks(ctx)
        site_facts = {k: site.get(k) for k in ("name", "kind", "address", "comune", "prov", "context", "site_history", "soil",
                                               "access")}  # non le note generali
        drafts[("site", "sito")] = ("Sito", {"sito": sb["sito"]})
        jobs[("site", "sito")] = (lambda: ai.rewrite("descrizione del sito e del contesto", {"sito": site_facts}, {"sito": sb["sito"]}))
    if site.get("notes"):
        nd = rt.notes_draft(site["notes"])
        site_facts = {k: site.get(k) for k in ("name", "kind", "address", "comune", "context", "constraints", "notes")}
        drafts[("site", "note")] = ("Considerazioni sull'area verde", {"note": nd})
        jobs[("site", "note")] = (lambda nd=nd, f=site_facts: ai.rewrite(
            "considerazioni gestionali sull'area verde, sviluppate in prosa dagli appunti del tecnico", {"sito": f}, {"note": nd},
            "Gli appunti del tecnico sono telegrafici: sviluppali in prosa tecnica scorrevole (uno o due paragrafi), collegando i "
            "punti e spiegandone brevemente il significato per la gestione dell'area verde e per la sicurezza, senza aggiungere "
            "fatti, misure o prescrizioni che non siano negli appunti."))
    gdefs, members = park_groups(ctx) if kind == "parco" else ([], {})
    for gid, g in gdefs:
        ts = members[gid]
        paras = group_paras(ctx, g, ts, area=None if ctx["groups"] else rt.area_name(site))
        facts = {"gruppo": g, "piante": [{"numero": t["data"].get("number"), "specie": t["data"].get("species"),
                                          "cpc": (ctx["last"].get(t["id"]) or {}).get("data", {}).get("cpc")} for t in ts]}
        drafts[("group", gid)] = (f"Gruppo {g.get('code') or ''} {g.get('name') or ''}", {"gruppo": paras})
        ks = [e for t in ts for e in knowledge.for_tree(t["data"], (ctx["last"].get(t["id"]) or {}).get("data", {}), site)
              if e["source"] == "specie"]
        ks = list({e["title"]: e for e in ks}.values())
        kb[("group", gid)] = knowledge.sources(ks)
        jobs[("group", gid)] = (lambda p=paras, f=facts, k=knowledge.as_text(ks): ai.rewrite(
            "descrizione di un gruppo omogeneo di alberature in una relazione su un parco", f, {"gruppo": p}, knowledge=k))
    if kind == "parco":
        stats, paras = park_summary(ctx)
        ks = knowledge.for_park(site, [i["data"] for i in ctx["insps"]])
        kb[("park", "sintesi")] = knowledge.sources(ks)
        drafts[("park", "sintesi")] = ("Parco", {"sintesi": paras})
        jobs[("park", "sintesi")] = (lambda p=paras, f=stats, k=knowledge.as_text(ks): ai.rewrite(
            "sintesi dei risultati dell'indagine su un parco, prima delle conclusioni", f, {"sintesi": p}, knowledge=k))
    results, errors = ai.run_all(jobs, progress=progress)
    out = {}
    ctx["memo_done"] = {}
    ctx["interp"] = {}
    for tid, label in interp_label.items():
        text = results.get(("interp", tid)) or ""
        ctx["interp"][tid] = text
        review.append({"where": label, "block": "Interpretazione diagnostica (proposta, evidenziata nel Word)",
                       "draft": ["(nessuna bozza: proposta dell'IA verificata dal revisore indipendente)"],
                       "final": [text] if text else None, "reason": "" if text else "scartata dal revisore o dai controlli",
                       "check": None, "sources": kb.get(("tree", tid), [])})
    for key, (label, blocks) in drafts.items():
        val = results.get(key)
        blocks = {b: v for b, v in blocks.items() if v}  # blocchi vuoti (es. nessuna criticità): niente da riscrivere
        texts, reasons, checks = val if val else ({}, {b: "errore di comunicazione con il modello" for b in blocks}, {})
        for name, draft in blocks.items():
            final = texts.get(name)
            if final and any(str(x).strip() for x in final):
                okey = (key[0], key[1], name) if key[0] == "tree" else key
                out[okey] = final
            review.append({"where": label or f"Specie {key[1]}", "block": BLOCK_NAMES.get(name, name),
                           "draft": draft, "final": final, "reason": "" if final else reasons.get(name, ""),
                           "check": checks.get(name), "sources": kb.get(key, [])})
        if key[0] == "tree":
            ctx["memo_done"][key[1]] = all(texts.get(n) for n in blocks)
    return out, errors


def park_summary(ctx):
    """Sintesi dei risultati del parco (dati aggregati e testo standard) per le conclusioni."""
    trees, last = ctx["trees"], ctx["last"]
    data = [(t, (last.get(t["id"]) or {}).get("data", {})) for t in trees]
    n = len(trees)
    species = sorted({t["data"].get("species") for t in trees if t["data"].get("species")})
    cpc = {c: [str(t["data"].get("number")) for t, i in data if i.get("cpc") == c] for c in ("A", "B", "C", "C/D", "D")}
    fell = [str(t["data"].get("number")) for t, i in data if i.get("cpc") == "D" or "abbatt" in (i.get("synthesis") or "").lower()]
    urgent = [str(t["data"].get("number")) for t, i in data if i.get("urgent") == "SI"]
    seasons = {}
    for t, i in data:
        if i.get("priority") and i["priority"] != "Nessun intervento":
            seasons.setdefault(i["priority"], []).append(i.get("synthesis") or "intervento")
    defects = {}
    for t, i in data:
        found = set()  # ogni difetto conta una volta per pianta, anche se presente sia come voce rapida che come criticità
        for e in i.get("evidences", []):
            if e.get("zone") != "ambiente" and e.get("type"):
                found.add(rt.EV_NOUNS.get(e["type"], e["type"].lower()))
        for z in ("radici", "colletto", "tronco", "chioma"):
            for c in i.get("chips", {}).get(z, []):
                if c not in rt.NEUTRAL:
                    k = rt.NOUNS.get(c, f"{c.lower()} {rt.ZONE_AT[z]}")
                    if k:  # "" = non è un difetto (es. contrafforti)
                        found.add(k)
        for k in found:
            defects[k] = defects.get(k, 0) + 1
    env = sum(1 for _, i in data for e in i.get("evidences", []) if e.get("zone") == "ambiente")
    checks = {}
    for t, i in data:
        if i.get("next_check"):
            checks.setdefault(str(i["next_check"]), []).append(str(t["data"].get("number")))
    stats = {"piante": n, "specie": species, "classi": {c: v for c, v in cpc.items() if v}, "abbattimenti": fell,
             "urgenti": urgent, "interventi_per_annata": {s: len(v) for s, v in sorted(seasons.items())},
             "criticita_ricorrenti": dict(sorted(defects.items(), key=lambda x: -x[1])[:6]),
             "criticita_ambientali": env, "rivalutazioni": dict(sorted(checks.items()))}
    paras = [f"L’indagine ha interessato nr. {n} alberature ad alto fusto, appartenenti a nr. {len(species)} specie. "
             "Le classi di propensione al cedimento attribuite risultano così distribuite: "
             + rt.join([f"classe {c} nr. {len(v)} ({round(100 * len(v) / n)}%)" for c, v in cpc.items() if v]) + "."]
    if fell:
        paras.append(f"Per nr. {len(fell)} esemplar{'i' if len(fell) > 1 else 'e'} (N° {', '.join(fell)}) è prescritto l’abbattimento, "
                     "con eventuale sostituzione mediante nuovo impianto.")
    if urgent:
        paras.append(f"Per gli esemplari N° {', '.join(urgent)} è richiesto un intervento urgente, con interdizione delle aree sottostanti "
                     "fino alla sua esecuzione.")
    if seasons:
        paras.append("Gli interventi prescritti si distribuiscono come segue: "
                     + rt.join([f"annata {s}: nr. {len(v)} piante" for s, v in sorted(seasons.items())])
                     + " (si veda l’Allegato 1).")
    if defects:
        top = sorted(defects.items(), key=lambda x: -x[1])[:5]
        paras.append("Le criticità più ricorrenti riguardano: "
                     + rt.join([f"{k} ({v} piant{'e' if v > 1 else 'a'})" for k, v in top]) + ".")
    if env:
        paras.append(f"Sono state inoltre rilevate nr. {env} criticità ambientali e interferenze con i manufatti, descritte nel capitolo "
                     "dedicato.")
    if checks:
        paras.append("Le rivalutazioni sono previste come segue: "
                     + rt.join([f"entro il {y} per nr. {len(v)} piante" for y, v in sorted(checks.items())]) + ".")
    return stats, paras


def site_map(ctx, highlight=None, title=None):
    """Mappa satellitare indicativa (stream PNG) dai GPS delle piante, o dall'indirizzo; None se non disponibile."""
    import sitemap
    s = ctx["site"]["data"]
    num = {t["id"]: str(t["data"].get("number")) for t in ctx["trees"]}
    pts = [(num[t["id"]], t["data"].get("lat"), t["data"].get("lng"), (ctx["last"].get(t["id"]) or {}).get("data", {}).get("cpc"))
           for t in ctx["trees"] if t["data"].get("lat") is not None]
    links = {tuple(sorted((num[t["id"]], num[l]))) for t in ctx["trees"] for l in t["data"].get("crown_links", []) if l in num}
    address = ", ".join(x for x in (re.sub(r"\bnr?\.?\s*", "", s.get("address") or ""), s.get("comune"), s.get("prov"), "Italia") if x)
    try:
        stream, src = sitemap.render(pts, address if s.get("comune") else None, highlight, sorted(links), title=title)
    except Exception as e:  # senza internet la relazione esce con il segnaposto
        return None, str(e)
    return stream, src


def map_caption(src):
    """src da sitemap.render: "6 punti rilevati in campo; immagine: ortofoto AGEA 2021 – Regione Lombardia"."""
    where, _, source = src.partition("; immagine: ")
    source = f"; immagine: {source}" if source else ""
    if "indirizzo" in where:
        return f"inquadramento indicativo dell’area, ricavato dall’indirizzo del sito (posizione delle alberature non rilevata){source}."
    return f"planimetria indicativa elaborata dalla posizione delle alberature ({where}){source}."


def client_short(site):
    title = re.sub(r"^(Egregi[oa]|Spettabile|Spett\.le|Gentil[ei]ssim[oa]|Gent\.m[oa])\s*", "", site.get("client_title") or "", flags=re.I)
    return f"{title} {site.get('client') or ''}".strip() or site.get("name") or ""


# ---------------------------------------------------------------- prima pagina e intestazione

def front(doc, site, oggetto, header_text):
    els = body(doc)
    ogg = next(e for e in els if text_of(e).strip().startswith("Oggetto"))
    head = els[:els.index(ogg)]
    cfg = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    luogo = cfg.get("luogo", "Cardano Al Campo")
    date_p = next(e for e in head if re.match(r"^[^\d,]+,\s*\d", text_of(e).strip()))
    set_par(Paragraph(date_p, doc), f"{luogo}, {rt.date_long(date.today().isoformat())}")
    addr = [e for e in head[head.index(date_p) + 1:] if text_of(e).strip()]
    lines = [site.get("client_title") or "Spettabile", f"**{(site.get('client') or '[[committente]]').upper()}**"]
    for ln in (site.get("client_address") or "[[indirizzo del committente]]").splitlines():
        # "Via Roma, 1  21013 Gallarate (VA)" su due righe come nel modello: via, poi CAP e comune
        lines += [x.strip() for x in re.split(r"[\s ]+(?=\d{5}\s)", ln.replace(" ", " ")) if x.strip()]
    proto = addr[0]
    for e in addr[1:]:
        e.getparent().remove(e)
    # Il modello porta il destinatario in posizione con un tabulatore: le righe lunghe andrebbero a capo fuori
    # allineamento. Si usa invece un rientro sinistro pari alla posizione in cui il tabulatore porta il testo
    # (prima tabulazione personalizzata oltre il rientro, altrimenti la tabulazione predefinita successiva).
    ind = proto.find(qn("w:pPr") + "/" + qn("w:ind"))
    left = int(ind.get(qn("w:left"), "0")) if ind is not None else 0
    stops = sorted(int(t.get(qn("w:pos"))) for t in proto.iter(qn("w:tab")) if t.get(qn("w:pos")) and int(t.get(qn("w:pos"))) > left)
    dts = doc.settings.element.find(qn("w:defaultTabStop"))
    step = int(dts.get(qn("w:val"))) if dts is not None else 708
    start = stops[0] if stops else (left // step + 1) * step
    visual = 0
    for line in lines:
        e = copy.deepcopy(proto)
        proto.addprevious(e)
        par = Paragraph(e, doc)
        set_par(par, line)
        par.paragraph_format.left_indent = Twips(start)
        par.paragraph_format.first_line_indent = Twips(0)
        plain = re.sub(r"\*+", "", line)
        sec = doc.sections[0]
        avail = (sec.page_width - sec.left_margin - sec.right_margin) / 635 - start  # twip disponibili sulla riga
        visual += max(1, math.ceil(len(plain) * (150 if line.startswith("**") else 115) / avail))
    proto.getparent().remove(proto)
    # L'oggetto deve restare accanto al riquadro "Sede legale", come nel modello (4 righe di destinatario):
    # per ogni riga in più si toglie un paragrafo vuoto tra destinatario e oggetto.
    gap = [e for e in body(doc)[body(doc).index(ogg) - 12:body(doc).index(ogg)] if e.tag == qn("w:p") and not text_of(e).strip()
           and not e.findall(".//" + qn("w:drawing"))]
    tail = []
    for e in reversed(body(doc)[:body(doc).index(ogg)]):
        if e not in gap:
            break
        tail.append(e)
    for e in tail[:max(0, min(visual - 4, len(tail) - 1))]:
        e.getparent().remove(e)
    set_par(Paragraph(ogg, doc), oggetto)
    for sec in doc.sections:
        for t in sec.header.tables:
            for row in t.rows:
                for cell in row.cells:
                    if "Indagine" in cell.text:
                        set_par(cell.paragraphs[0], header_text, bold=True)
    # aggiorna sommario e numeri di figura all'apertura in Word
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    doc.settings.element.append(upd)


def replace_figure(doc, tbl_el, items):
    """Sostituisce l'immagine di una tabella-figura 1x1 del modello."""
    t = Table(tbl_el, doc)
    cell = t.rows[0].cells[0]
    for p in cell.paragraphs[1:]:
        p._p.getparent().remove(p._p)
    par = cell.paragraphs[0]
    set_par(par, "")
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if items:
        for stream, _ in items[:2]:
            par.add_run().add_picture(stream, width=Cm(14 if len(items) == 1 else 8))
    else:
        add_rich(par, "[[Inserire la foto dell’alberatura oggetto di studio]]")


# ---------------------------------------------------------------- relazione singola pianta

def fig_items(out, ctx, items, caption):
    """Figura di analisi da tree_figures(): una didascalia per figura, lettere A) B) … per le singole foto."""
    items = [(f, f["data"].get("caption") or default or ZONES.get(zone, zone).lower(), zone) for f, default, zone in items
             if f["data"].get("kind") != "pdf" and f["id"] in ctx["disk"]]
    if not items:
        return
    if len(items) == 1:  # foto singola: proporzioni originali
        photo_grid(out, ctx, [(items[0][0], "")], width=8.0, aspect=None, per_row=1)
        out.caption(caption or "particolari rilevati.")
        return
    # più foto: griglia ordinata di riquadri quadrati della stessa misura, lettera sotto ciascuna, didascalia unica
    per_row = 2 if len(items) in (2, 4) else 3
    photo_grid(out, ctx, [(f, "") for f, _, _ in items], width=7.0 if per_row == 2 else 5.2, aspect=1.0,
               per_row=per_row, letters=True, size=9)
    out.caption(" ".join(f"{chr(65 + n)}) {cap}" for n, (_, cap, _) in enumerate(items)) + ".")


def build_singola(ctx, path):
    doc = docx.Document(TEMPLATES / "modello_singola.docx")
    set_reference(doc)
    site, trees = ctx["site"]["data"], ctx["trees"]
    front(doc, site, rt.oggetto_singola(site, trees), f"Indagine V.T.A. – {site.get('name') or client_short(site)}")

    h_obj = heading(doc, "Obiettivi")
    obj = find(doc, lambda e: e.tag == qn("w:p") and text_of(e).strip(), h_obj)
    set_par(Paragraph(obj, doc), rt.objectives_singola(site, trees, client_short(site)))
    fig1 = find(doc, lambda e: e.tag == qn("w:tbl"), obj)
    if rt.client_request_text(site):  # motivo dell'incarico e aspettative della committenza
        req = Out(doc, obj.getnext())
        req.p("")
        req.p(rt.client_request_text(site))
    cover = []
    for t in trees[:2]:
        cover += photo_items(ctx, tree_files(ctx, t, "generale"), limit=1)
    replace_figure(doc, fig1, cover)
    cap1 = fig1.getnext()
    Out(doc, cap1).caption("alberatur" + ("e" if len(trees) > 1 else "a") + " oggetto di studio.")
    cap1.getparent().remove(cap1)

    h12 = heading(doc, "1.2")
    h_mm = heading(doc, "Materiali e metodi")
    remove_between(h12, h_mm)
    out = Out(doc, h_mm)
    out.p("")
    sito = site_blocks(ctx)
    for txt in sito["intro"]:
        out.p(txt)
        out.p("")
    for sp, common in species_list(trees):
        out.p(pick(ctx, ("bot", sp), ["[[Inserire la descrizione botanica della specie (portamento, foglie, corteccia, fiori e frutti).]]"])[0])
        out.p("")
    for txt in pick(ctx, ("site", "sito"), sito["sito"]):
        out.p(txt)
        out.p("")
    if site_photos(ctx):  # conteggiata in figure_plan
        fig_items(out, ctx, site_photos(ctx), "contesto dell’area di indagine.")
        out.p("")
    stream, src = site_map(ctx)
    t = out.table(1, 1)
    par = t.rows[0].cells[0].paragraphs[0]
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if stream:
        par.add_run().add_picture(stream, width=Cm(16))
        out.caption(f"indicazione posizione {'delle alberature' if len(trees) > 1 else 'dell’alberatura'} oggetto di studio: {map_caption(src)}")
    else:
        out.w(par, "[[Inserire l’immagine della posizione (es. Google Earth con il file “Posizioni piante.kml”)]]")
        out.caption("indicazione posizione dell’alberatura oggetto di studio")
    out.p("")

    h_an = heading(doc, "Analisi", h_mm)
    h_ris = heading(doc, "Risultati e conclusione", h_an)
    remove_between(h_an, h_ris)
    out = Out(doc, h_ris)
    many = len(trees) > 1
    ctx.setdefault("figs", figure_plan(ctx))
    for tree in trees:
        insp = ctx["last"].get(tree["id"])
        if not insp:
            continue
        i, td = insp["data"], tree["data"]
        if many:
            out.h(f"Esemplare N° {td.get('number')} – *{td.get('species') or 'specie da definire'}*", 2)
        blocks = tree_blocks(td, i, many, ctx["figs"].get(tree["id"], {}))
        figs = tree_figures(ctx, tree)
        for txt in pick(ctx, ("tree", tree["id"], "a1"), blocks["a1"]):
            out.p(txt)
            out.p("")
        fig_items(out, ctx, figs["a1"], "radici e colletto.")
        for txt in pick(ctx, ("tree", tree["id"], "a2"), blocks["a2"]):
            out.p(txt)
            out.p("")
        fig_items(out, ctx, figs["a2"], "fusto e chioma.")
        if blocks["a3"]:
            for txt in pick(ctx, ("tree", tree["id"], "a3"), blocks["a3"]):
                out.p(txt)
            out.p("")
        # Interpretazione diagnostica proposta dall'IA: evidenziata, il tecnico la conferma, corregge o elimina.
        if ctx.get("interp", {}).get(tree["id"]):
            out.p(f"[[Interpretazione proposta dall’IA, da confermare o eliminare: {ctx['interp'][tree['id']].replace('*', '')}]]")
            out.p("")
        # Appunti del tecnico: l'IA li integra nei testi; altrimenti restano evidenziati da integrare a mano.
        if memo_of(i) and not ctx.get("memo_done", {}).get(tree["id"]):
            out.p(f"[[Appunti del tecnico da integrare: {memo_of(i)}]]")
            out.p("")
        env = [e for e in i.get("evidences", []) if e.get("zone") == "ambiente"]
        if env:
            out.p("Si segnalano inoltre le seguenti criticità ambientali e interferenze con i manufatti:")
            for e in env:
                out.p(rt.environment_text(e), style="List Paragraph")
            fig_items(out, ctx, figs["env"], "criticità ambientali.")
            out.p("")

    proto_risk = find(doc, lambda e: e.tag == qn("w:tbl") and "Valutazione del Rischio" in text_of(e), h_ris)
    proto_risk = copy.deepcopy(proto_risk)
    end = find(doc, lambda e: text_of(e).strip().startswith("Auspicando"), h_ris)
    remove_between(h_ris, end)
    out = Out(doc, end)
    n = len(trees)
    species = rt.join(sorted({f"*{t['data'].get('species')}*" for t in trees if t["data"].get("species")}))
    out.p(f"L’indagine effettuata a carico {'di nr. ' + str(n) + ' esemplari' if n > 1 else 'dell’esemplare'} di {species or '[[specie]]'}, "
          "presso l’area verde di pertinenza, ha potuto delineare le criticità e le necessarie azioni di manutenzione.")
    out.p("Di seguito in tabella viene evidenziata la valutazione del rischio e le indicazioni riassuntive.")
    out.p("")
    out.caption("valutazione del rischio ed indicazioni riassuntive.", kind="Tabella")
    rows, fills = [], []
    for tree in trees:
        i = (ctx["last"].get(tree["id"]) or {}).get("data", {})
        td = tree["data"]
        label = (f"N° {td.get('number')} – *{td.get('species') or ''}*" if many
                 else f"Nr. 1 esemplare di *{td.get('species') or '[[specie]]'}*")
        r = rt.risk(i.get("cpc"), i.get("impact"))
        rows.append([label, i.get("cpc") or "", str(i.get("impact") or ""), r, rt.summary_indications(i)])
        fills.append({1: FILL_CPC.get(i.get("cpc")), 2: FILL_RISK.get(rt.impact_level(i.get("impact"))), 3: FILL_RISK.get(r)})
    out.clone(proto_risk, 2, rows, fills)
    out.p("")
    for tree in trees:
        i = (ctx["last"].get(tree["id"]) or {}).get("data", {})
        for par in pick(ctx, ("tree", tree["id"], "concl"), tree_blocks(tree["data"], i, many, ctx["figs"].get(tree["id"], {}))["concl"]):
            out.p(par)
        out.p("")
    if site.get("notes"):  # appunti generali sul sito, sviluppati in prosa (con l'IA) prima dei saluti
        for txt in pick(ctx, ("site", "note"), rt.notes_draft(site["notes"])):
            out.p(txt)
            out.p("")
    out.p(rt.INSURANCE_TEXT)
    out.p("")

    instrumental_annex(doc, ctx, Out(doc))
    drop_unused_images(doc)
    doc.save(path)


def instrumental_annex(doc, ctx, out, title="ALLEGATO 1 – Indagine strumentale"):
    with_instr = [t for t in ctx["trees"] if (ctx["last"].get(t["id"]) or {}).get("data", {}).get("instr_rows")
                  or tree_files(ctx, t, "strumentale")]
    if not with_instr:
        return
    out.page_break()
    out.h(title, 1)
    out.p("Tabella: R – numero rilievo; N° mis – numero della misura del dendrodensimetro; H – altezza della misura; "
          "Ø – diametro nel punto; posizione; t/R limite – spessore minimo di legno sano (0,32 R, Mattheck); "
          "t/R rilevato – valore misurato; commento.", size=9)
    for tree in with_instr:
        i = ctx["last"][tree["id"]]["data"]
        out.h(f"Esemplare N° {tree['data'].get('number')} – *{tree['data'].get('species') or ''}*", 2)
        instr_table(out, i)
        referti(out, ctx, tree)
        if i.get("instrumental_result"):
            out.p(i["instrumental_result"])


def instr_table(out, i, size=9):
    rows = i.get("instr_rows", [])
    if not rows:
        return
    head = ["R", "N° mis", "H [cm]", "Ø [cm]", "Posizione", "t/R limite", "t/R rilevato", "Commento"]
    t = out.table(len(rows) + 1, len(head), widths=[1, 1.4, 1.4, 1.4, 3, 1.6, 1.8, 5.4])
    for k, h in enumerate(head):
        out.w(t.rows[0].cells[k].paragraphs[0], h, size=size, bold=True)
        shade(t.rows[0].cells[k], LABEL_FILL)
    for n, r in enumerate(rows, 1):
        lim = round(0.32 * rt.num(r.get("d")) / 2) if rt.num(r.get("d")) else ""
        pos = " ".join(x for x in (r.get("pos"), r.get("exp")) if x)
        vals = [n, r.get("n_mis"), r.get("h"), r.get("d"), pos, lim, r.get("t"), r.get("comment")]
        for k, v in enumerate(vals):
            out.w(t.rows[n].cells[k].paragraphs[0], str(v or ""), size=size)
        if lim != "" and r.get("t"):
            shade(t.rows[n].cells[6], "C8E6C9" if rt.num(r["t"]) >= lim else "FFCDD2")


def referti(out, ctx, tree):
    for f in tree_files(ctx, tree, "strumentale"):
        p = ctx["disk"][f["id"]]
        try:
            streams = list(pdf_images(p)) if p.suffix == ".pdf" else [img_stream(p, 2000)]
        except Exception:
            continue
        for s in streams:
            par = out.p("", align=WD_ALIGN_PARAGRAPH.CENTER)
            par.add_run().add_picture(s, width=Cm(16))
        out.caption(f"Referto strumentale: {f['data'].get('caption') or f['data'].get('name') or ''}")


# ---------------------------------------------------------------- relazione parco

def build_parco(ctx, path):
    doc = docx.Document(TEMPLATES / "modello_parco.docx")
    set_reference(doc)
    site, trees, groups = ctx["site"]["data"], ctx["trees"], ctx["groups"]
    front(doc, site, rt.oggetto_parco(site), f"Indagine Fitoiatrica – {site.get('name') or ''}")

    cens = find(doc, lambda e: text_of(e).strip().startswith("censimento arboreo"))
    if cens is not None:
        set_par(Paragraph(cens, doc),
                "censimento arboreo comprensivo di cartellinatura, esclusivo delle piante ad alto fusto identificate come tali al momento "
                "dell’ispezione, presenti all’interno delle aree oggetto dello studio. Vengono rilevati la posizione cartografica, specie, "
                "diametro e altezza, disponibili su file “Posizioni piante.kml” accessibile mediante applicativo “Google Earth”;")
    h_obj = heading(doc, "Obiettivi")
    fig = find(doc, lambda e: e.tag == qn("w:tbl"), h_obj)
    # dopo il primo paragrafo degli obiettivi: richiesta e aspettative della committenza, contesto del sito con le foto
    first_obj = find(doc, lambda e: e.tag == qn("w:p") and text_of(e).strip(), h_obj)
    context = " ".join(x for x in ((site.get("context") or "").strip().rstrip(".") + "." if site.get("context") else "",
                                   rt.site_context_text(site)) if x)
    if first_obj is not None and (rt.client_request_text(site) or context or site_photos(ctx)):
        o = Out(doc, first_obj.getnext())
        for txt in (rt.client_request_text(site), context):
            if txt:
                o.p("")
                o.p(txt)
        if site_photos(ctx):
            o.p("")
            fig_items(o, ctx, site_photos(ctx), "contesto dell’area di indagine.")
    stream, src = site_map(ctx, title=site.get("name"))
    if stream:  # planimetria indicativa del parco al posto della foto
        replace_figure(doc, fig, [(stream, "")])
        cap = fig.getnext()
        Out(doc, cap).caption(f"alberature oggetto di studio – {map_caption(src)}")
        cap.getparent().remove(cap)
    else:
        cover = []
        for t in trees:
            cover += photo_items(ctx, tree_files(ctx, t, "generale"), 1)
            if len(cover) >= 2:
                break
        replace_figure(doc, fig, cover)

    no_groups = not groups
    area = rt.area_name(site)
    seasons = sorted({i["data"].get("priority") for i in ctx["insps"]
                      if i["data"].get("priority") and i["data"]["priority"] != "Nessun intervento"})

    def season_texts(s):
        return [" ".join([rt.interventions(i["data"])[1], " ".join(rt.int_chips(i["data"], "int1")),
                          i["data"].get("synthesis") or ""]) for i in ctx["insps"] if i["data"].get("priority") == s]

    idle = [t for t in trees if not (ctx["last"].get(t["id"]) or {}).get("data", {}).get("priority")
            or ctx["last"][t["id"]]["data"]["priority"] == "Nessun intervento"]
    prio = find(doc, lambda e: e.tag == qn("w:tbl") and text_of(e).startswith("Priorit"))
    fill_table(prio, 1, [[s, rt.priority_period(s, season_texts(s))] for s in seasons]
               + ([["Nessun intervento prescritto", "Nel periodo considerato non si identificano operazioni di gestione necessarie."]]
                  if idle else []), doc)
    align_left([Table(prio, doc)])

    # sezione 2.2: testo composto da ciò che è stato fatto in questo lavoro (non quello della relazione modello)
    h22 = heading(doc, "Metodo applicato per la mappatura")
    if h22 is not None:
        if no_groups:
            set_par(Paragraph(h22, doc), "Metodo applicato per la mappatura")
        cap2 = find(doc, lambda e: style_name(e, doc) == "Caption" and "priorit" in text_of(e).lower(), h22)
        remove_between(h22, cap2)
        out22 = Out(doc, cap2)
        for txt in rt.method_paras(site, trees, [i["data"] for i in ctx["insps"]]):
            out22.p(txt)
        out22.p("")

    gdefs, members = park_groups(ctx)
    gtab = find(doc, lambda e: e.tag == qn("w:tbl") and text_of(e).startswith("Codice Gruppo"))
    if no_groups:  # niente tabella dei gruppi né paragrafi che li introducono
        start = find(doc, lambda e: text_of(e).strip().startswith("La discussione procede"))
        stop = heading(doc, "Indicazioni per una facile")
        if start is not None and stop is not None:
            remove_between(start, stop, include_a=True)
        obj = find(doc, lambda e: text_of(e).strip().startswith("definizione e considerazioni riguardanti aree omogenee"))
        if obj is not None:
            obj.getparent().remove(obj)
    else:
        fill_table(gtab, 1, [[g.get("code"), g.get("name"), g.get("description")] for _, g in gdefs], doc)

    h_q = heading(doc, "Ulteriori questioni")
    h_g = heading(doc, "Considerazioni gruppi di lavoro")
    if h_q is not None:
        remove_between(h_q, h_g, include_a=True)
    proto_g = copy.deepcopy(find(doc, lambda e: e.tag == qn("w:tbl") and text_of(e).startswith("Codice identificativo Gruppo")
                                 and len(e.findall(qn("w:tr"))) == 6, h_g))
    h_c = heading(doc, "Conclusioni", h_g)
    remove_between(h_g, h_c)
    if no_groups:
        set_par(Paragraph(h_g, doc), f"Considerazioni sull’{area}" if area[0] in "aeiou" else f"Considerazioni sul {area}")
    out = Out(doc, h_c)
    for gid, g in gdefs:
        ts = members[gid]
        if no_groups:
            out.h(f"Alberature {'dell’' + area if area[0] in 'aeiou' else 'del ' + area}", 2)
            for txt in pick(ctx, ("group", gid), group_paras(ctx, g, ts, area=area)):
                out.p(txt)
            out.p("")
            continue
        out.h(g.get("name") or g.get("code") or "Gruppo", 2)
        species = sorted({t["data"].get("species") for t in ts if t["data"].get("species")})
        for txt in pick(ctx, ("group", gid), group_paras(ctx, g, ts)):
            out.p(txt)
        out.p("")
        if any(t["data"].get("lat") is not None for t in ts) and len(gdefs) > 1:
            stream, src = site_map(ctx, highlight={str(t["data"].get("number")) for t in ts}, title=g.get("name"))
            if stream:
                par = out.p("", align=WD_ALIGN_PARAGRAPH.CENTER)
                par.add_run().add_picture(stream, width=Cm(15))
                out.caption(f"indicazione gruppo {g.get('name') or ''} ({g.get('code') or ''}); in grigio le altre alberature. "
                            f"Immagine indicativa: {src.partition('; immagine: ')[2] or 'fotografia aerea'}.")
                out.p("")
        if gid and site_photos(ctx, gid):
            fig_items(out, ctx, site_photos(ctx, gid), f"gruppo {g.get('name') or ''} ({g.get('code') or ''}).")
            out.p("")
        out.caption(f"indicazioni sommarie {g.get('code') or ''} gruppo.", kind="Tabella")
        el = copy.deepcopy(proto_g)  # tabella a due colonne etichetta | valore, 6 righe
        out._place(el)
        vals = [g.get("code") or "", g.get("name") or "", ", ".join(str(x["data"].get("number")) for x in ts),
                ", ".join(f"*{s}*" for s in species), g.get("description") or "", g.get("objectives") or ""]
        for tr, v in zip(el.findall(qn("w:tr")), vals):
            set_cell(tr.findall(qn("w:tc"))[1], v, doc)
        out.p("")

    env = [(t, e) for t in trees for e in (ctx["last"].get(t["id"]) or {}).get("data", {}).get("evidences", []) if e.get("zone") == "ambiente"]
    if env:
        out.h("Criticità ambientali e interferenze con i manufatti", 2)
        out.p("Nel corso del sopralluogo sono state rilevate le seguenti interferenze tra le alberature e i manufatti o il contesto circostante:")
        for t, e in env:
            out.p(f"Pianta N° {t['data'].get('number')} (*{t['data'].get('species') or ''}*): {rt.environment_text(e)}", style="List Paragraph")
        out.p("")
    if site.get("notes"):
        out.h("Ulteriori considerazioni riguardo la gestione delle aree verdi", 2)
        for txt in pick(ctx, ("site", "note"), rt.notes_draft(site["notes"])):
            out.p(txt)
            out.p("")

    # Sintesi dei risultati in apertura delle conclusioni, prima del testo fisso del modello
    first = h_c.getnext()
    out = Out(doc, first)
    out.h("Sintesi dei risultati", 2)
    for txt in pick(ctx, ("park", "sintesi"), park_summary(ctx)[1]):
        out.p(txt)
        out.p("")
    out.h("Considerazioni conclusive", 2)
    if site.get("kind") != "Parco pubblico":
        stop = heading(doc, "ALLEGATO 1")
        el = h_c.getnext()
        while el is not None and el is not stop:
            for t in el.iter(qn("w:t")):
                if t.text and "parco" in t.text:
                    t.text = (t.text.replace("alberature del parco", f"alberature dell’{area}" if area[0] in "aeiou" else f"alberature del {area}")
                              .replace("funzionale del parco", f"funzionale dell’{area}" if area[0] in "aeiou" else f"funzionale del {area}")
                              .replace("del parco", "dell’area verde"))
            el = el.getnext()

    # Raccomandazione sulla polizza, prima dei saluti del modello
    greet = find(doc, lambda e: text_of(e).strip().startswith("Rimango a disposizione"), h_c)
    if greet is not None:
        Out(doc, greet).p(rt.INSURANCE_TEXT)

    # Allegato 1
    a1 = heading(doc, "ALLEGATO 1")
    a2 = heading(doc, "ALLEGATO 2", a1)
    p_int = copy.deepcopy(find(doc, lambda e: e.tag == qn("w:tbl") and text_of(e).startswith("NR") and len(Table(e, doc).columns) == 5, a1))
    p_abb = copy.deepcopy(find(doc, lambda e: e.tag == qn("w:tbl") and text_of(e).startswith("NR") and len(Table(e, doc).columns) == 3, a1))
    p_riv = copy.deepcopy(find(doc, lambda e: e.tag == qn("w:tbl") and text_of(e).startswith("ALBERATURE DA RIVALUTARE"), a1))
    remove_between(a1, a2)
    out = Out(doc, a2)

    def desc(i):
        c1, first, _, _ = rt.interventions(i)
        return first or c1.capitalize() or "//"

    for s in seasons:
        rows = [[t["data"].get("number"), t["data"].get("species"), desc(i), i.get("synthesis") or "", i.get("notes") or "//"]
                for t in trees for i in [(ctx["last"].get(t["id"]) or {}).get("data", {})] if i.get("priority") == s]
        out.h(f"Lista interventi: anno {s}", 2)
        out.clone(p_int, 1, rows)
        out.page_break()
    periodic = [[t["data"].get("number"), t["data"].get("species"),
                 rt.interventions(i)[2].capitalize() or rt.interventions(i)[3],
                 i.get("cadence") or "", i.get("notes") or "//"]
                for t in trees for i in [(ctx["last"].get(t["id"]) or {}).get("data", {})]
                if rt.interventions(i)[2] or rt.interventions(i)[3]]
    if periodic:
        out.h("Interventi periodici successivi", 2)
        tb = out.clone(p_int, 1, periodic)
        for k, h in enumerate(["NR", "Genere e Specie", "Intervento", "Cadenza", "Note Extra"]):
            set_cell(tb.rows[0].cells[k]._tc, h, doc, bold=True)
        out.page_break()
    fell = [[t["data"].get("number"), t["data"].get("species"), desc(i) if desc(i) != "//" else (i.get("notes") or "//")]
            for t in trees for i in [(ctx["last"].get(t["id"]) or {}).get("data", {})]
            if i.get("cpc") == "D" or "Abbattimento" in (i.get("synthesis") or "")]
    if fell:
        out.h("Abbattimenti e sostituzioni", 2)
        out.clone(p_abb, 1, fell)
        out.page_break()
    by_year = {}
    for t in trees:
        i = (ctx["last"].get(t["id"]) or {}).get("data", {})
        if i.get("next_check") and i.get("cpc") != "D":
            by_year.setdefault(str(i["next_check"]), []).append([t["data"].get("number"), t["data"].get("species"), i.get("cpc") or ""])
    if by_year:
        out.h("Rivalutazione alberature in funzione della Classe di Propensione al Cedimento", 2)
        for y in sorted(by_year):
            out.clone(p_riv, 2, by_year[y], header_text=f"ALBERATURE DA RIVALUTARE PRIMAVERA ANNO {y}")
            out.p("")

    # Allegato 2: schede di rilievo
    out = Out(doc)
    for tree in trees:
        scheda(out, ctx, tree, gdefs)
    drop_unused_images(doc)
    doc.save(path)


SF_GREEN = "5B8A3C"         # verde del logo SF: fascia del titolo
BAR_FILL = "DDE8D3"         # barre di sezione
SEV_FILL = {"Lieve": "FFF9C4", "Moderata": "FFE0B2", "Grave": "FFCDD2"}


def table_style(t, color="BFBFBF", inner=True, pad=60):
    """Bordi sottili grigi (al posto della griglia nera) e margini interni delle celle."""
    tblPr = t._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")) + tblPr.findall(qn("w:tblCellMar")):
        tblPr.remove(old)
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right") + (("insideH", "insideV") if inner else ()):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), "4")
        e.set(qn("w:color"), color)
        b.append(e)
    tblPr.append(b)
    mar = OxmlElement("w:tblCellMar")
    for side, v in (("top", pad), ("bottom", pad), ("left", 90), ("right", 90)):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:w"), str(v))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tblPr.append(mar)
    for row in t.rows:  # una riga non si spezza tra due pagine
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
    _STYLED.append(t)


_STYLED = []  # tabelle della scheda in costruzione, da allineare a sinistra una volta riempite


def align_left(tables):
    """Testo delle celle allineato a sinistra: giustificato in colonne strette lascia spazi larghi."""
    for t in tables:
        for row in t.rows:
            for c in row.cells:
                for par in c.paragraphs:
                    if par.alignment is None or par.alignment == WD_ALIGN_PARAGRAPH.JUSTIFY:
                        par.alignment = WD_ALIGN_PARAGRAPH.LEFT


def merge_row(t, r):
    row = t.rows[r]
    return row.cells[0].merge(row.cells[-1])


def photo_grid(out, ctx, items, width=5.5, aspect=3 / 4, per_row=3, letters=False, size=8):
    """items: [(file, didascalia)] -> griglia di foto della stessa misura, con didascalia sotto ciascuna."""
    items = [(f, c) for f, c in items if f["data"].get("kind") != "pdf" and f["id"] in ctx["disk"]]
    if not items:
        return
    rows = (len(items) + per_row - 1) // per_row
    t = out.table(rows, per_row)
    out.no_borders(t)
    for n, (f, cap) in enumerate(items):
        cell = t.rows[n // per_row].cells[n % per_row]
        par = cell.paragraphs[0]
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        try:
            stream = img_stream(ctx["disk"][f["id"]], 1400, aspect)
            w = width
            if aspect is None:  # proporzioni originali: le verticali non oltre 9 cm di altezza
                with Image.open(stream) as im:
                    w = min(width, 9.0 * im.width / im.height)
                stream.seek(0)
            par.add_run().add_picture(stream, width=Cm(w))
        except Exception:
            continue
        q = cell.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        label = (f"{chr(65 + n)}) " if letters else "") + (cap[:1].upper() + cap[1:] if cap else "")
        out.w(q, label, size=size, italic=True, color=RGBColor(0x55, 0x55, 0x55))


def scheda(out, ctx, tree, gdefs):
    td = tree["data"]
    insp = ctx["last"].get(tree["id"])
    i = insp["data"] if insp else {}
    has_groups = any(gid for gid, _ in gdefs)
    gname = next((g.get("code") for gid, g in gdefs if gid and gid == td.get("group_id")), "") or \
        next((g.get("code") for gid, g in gdefs if gid is None), "")
    S = 9
    _STYLED.clear()
    WHITE = RGBColor(0xFF, 0xFF, 0xFF)
    GREEN = RGBColor(0x3E, 0x63, 0x26)

    def title(sub=""):
        t = out.table(1, 2, widths=[10.5, 6.5])
        table_style(t, color=SF_GREEN, inner=False, pad=90)
        for c in t.rows[0].cells:
            shade(c, SF_GREEN)
        out.w(t.rows[0].cells[0].paragraphs[0], f"SCHEDA DI RILIEVO  ·  N° {td.get('number')}", size=13, bold=True, color=WHITE)
        if sub:
            out.w(t.rows[0].cells[0].add_paragraph(), sub, size=8, color=WHITE)
        p = t.rows[0].cells[1].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        out.w(p, f"*{td.get('species') or ''}*", size=12, bold=True, color=WHITE)
        if td.get("common") and td.get("common") != td.get("species"):
            q = t.rows[0].cells[1].add_paragraph()
            q.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            out.w(q, td["common"], size=9, color=WHITE)

    def bar(text):
        t = out.table(1, 1, widths=[17])
        table_style(t, color=BAR_FILL, inner=False, pad=30)
        shade(t.rows[0].cells[0], BAR_FILL)
        out.w(t.rows[0].cells[0].paragraphs[0], text, size=S, bold=True, color=GREEN)

    def spacer():
        par = out.p("")
        par.paragraph_format.line_spacing = Pt(5)
        par.paragraph_format.space_after = Pt(0)
        par.paragraph_format.space_before = Pt(0)

    brk = out.p("")  # interruzione di pagina in un paragrafo minimo: se la scheda precedente riempie la pagina, niente pagina vuota
    brk.paragraph_format.line_spacing = Pt(1)
    brk.paragraph_format.space_after = Pt(0)
    brk.paragraph_format.space_before = Pt(0)
    r = brk.add_run()
    r.font.size = Pt(1)
    r.add_break(WD_BREAK.PAGE)
    title(f"Rilievo del {rt.date_long(i.get('date'))}" if i.get("date") else "")
    spacer()
    height = rt.fmt(i["height"]) + " m" if rt.num(i.get("height")) else ""
    if i.get("height_class"):
        height = f"{height} (classe {i['height_class']} m)".strip() if height else f"classe {i['height_class']} m"
    cpc = i.get("cpc") or ""
    risk = rt.risk(cpc, i.get("impact"))
    info = [("Diametro alla base", f"{i['diam_base']} cm" if i.get("diam_base") else "—"),
            ("Diametro a 130 cm", f"{i['diam_130']} cm" if i.get("diam_130") else "—"),
            ("Altezza", height or "—"),
            ("Gruppo" if has_groups else "Indagine V.T.A.", gname if has_groups else (i.get("vta") or "—")),
            ("Prova acustica", i.get("acoustic") or "—"), ("Prova strumentale", i.get("instrumental") or "—"),
            ("Classe CPC", f"{cpc} – {rt.CPC_NAME[cpc]}" if cpc in rt.CPC_NAME else "—"),
            ("Impatto", f"{i['impact']} ({rt.impact_level(i['impact']).lower()})" if rt.num(i.get("impact")) else "—"),
            ("Rischio", risk.lower() if risk else "—")]
    t = out.table(3, 6, widths=[2.5, 3.2, 2.5, 3.2, 2.4, 3.2])
    table_style(t)
    for n, (lab, val) in enumerate(info):
        r, c = divmod(n, 3)
        lc, vc = t.rows[r].cells[c * 2], t.rows[r].cells[c * 2 + 1]
        out.w(lc.paragraphs[0], lab, size=8, color=GREEN)
        shade(lc, LABEL_FILL)
        out.w(vc.paragraphs[0], str(val), size=S, bold=True)
        if lab == "Classe CPC" and cpc:
            shade(vc, FILL_CPC.get(cpc, "FFFFFF"))
        if lab == "Rischio" and risk:
            shade(vc, FILL_RISK.get(risk, "FFFFFF"))
        if lab == "Impatto" and rt.num(i.get("impact")):
            shade(vc, FILL_RISK.get(rt.impact_level(i["impact"]), "FFFFFF"))
    spacer()

    bar("RISCONTRI DELL’ANALISI V.T.A.")
    z = out.table(2, 2, widths=[8.5, 8.5])
    table_style(z)
    for n, (key, lab) in enumerate(ZONES.items()):
        cell = z.rows[n // 2].cells[n % 2]
        out.w(cell.paragraphs[0], lab.upper(), size=8, bold=True, color=GREEN)
        chips = ", ".join(i.get("chips", {}).get(key, []))
        free = (i.get(key) or "").strip()
        q = cell.add_paragraph()
        if chips:
            out.w(q, chips + ("." if not free else ". "), size=S, bold=True)
        if free:
            out.w(q, free[0].upper() + free[1:], size=S)
        if not chips and not free:
            out.w(q, "—", size=S)
    spacer()

    bar("INTERVENTI DI GESTIONE")
    c1, first, c2, further = rt.interventions(i)
    iv = out.table(2 if i.get("notes") else 1, 2, widths=[8.5, 8.5])
    table_style(iv)
    for k, (lab, extra, txt) in enumerate([("Primo intervento", f"annata {i['priority']}" if i.get("priority") else "",
                                            first or c1.capitalize() or "Nessun intervento prescritto"),
                                           ("Interventi successivi", (i.get("cadence") or "") if i.get("cadence") != "//" else "",
                                            further or c2.capitalize() or "—")]):
        cell = iv.rows[0].cells[k]
        par = cell.paragraphs[0]
        out.w(par, lab.upper(), size=8, bold=True, color=GREEN)
        if extra:
            out.w(par, f"   ·   {extra}", size=8, bold=True)
        out.w(cell.add_paragraph(), txt, size=S)
        if k == 0 and i.get("urgent") == "SI":
            out.w(cell.add_paragraph(), "Intervento urgente", size=S, bold=True, color=RGBColor(0xC6, 0x28, 0x28))
    if i.get("notes"):
        cell = merge_row(iv, 1)
        out.w(cell.paragraphs[0], "NOTE", size=8, bold=True, color=GREEN)
        out.w(cell.add_paragraph(), i["notes"], size=S)
    spacer()

    general = [(f, "vista generale") for f in tree_files(ctx, tree, "generale")][:1]
    zone_ph = [(f, ZONES[zz].lower()) for zz in ZONES for f in tree_files(ctx, tree, zz, evidence="")]
    photos = (general + zone_ph)[:3]
    if photos:
        bar("DOCUMENTAZIONE FOTOGRAFICA")
        photo_grid(out, ctx, photos, width=4.5, aspect=3 / 4)

    evs = i.get("evidences", [])
    if evs:
        spacer()
        bar("CRITICITÀ RILEVATE")
        t = out.table(len(evs) + 1, 4, widths=[2.4, 3.6, 8.8, 2.2])
        table_style(t)
        for k, h in enumerate(["Zona", "Criticità", "Dettagli", "Gravità"]):
            out.w(t.rows[0].cells[k].paragraphs[0], h, size=8, bold=True, color=GREEN)
            shade(t.rows[0].cells[k], LABEL_FILL)
        for n, e in enumerate(evs, 1):
            text = rt.environment_text(e) if e.get("zone") == "ambiente" else rt.evidence_text(e)
            vals = [{"ambiente": "Ambiente"}.get(e.get("zone"), ZONES.get(e.get("zone"), "")), e.get("type") or "", text,
                    e.get("severity") or "—"]
            for k, v in enumerate(vals):
                out.w(t.rows[n].cells[k].paragraphs[0], v, size=S - 1 if k == 2 else S, bold=k == 3)
            if e.get("severity") in SEV_FILL:
                shade(t.rows[n].cells[3], SEV_FILL[e["severity"]])
        ev_ph = []
        for e in evs:
            ev_ph += [(f, f"{(e.get('type') or 'criticità').split(' / ')[0].split(' (')[0].lower()} – {ZONES.get(e.get('zone'), 'ambiente').lower()}")
                      for f in tree_files(ctx, tree, evidence=e.get("id"))][:2]
        if ev_ph:
            spacer()
            photo_grid(out, ctx, ev_ph[:4], width=3.9, aspect=4 / 3, per_row=4, letters=len(ev_ph) > 1, size=7)

    if i.get("instr_rows") or tree_files(ctx, tree, "strumentale"):
        out.page_break()
        title("Esito dell’analisi strumentale")
        spacer()
        instr_table(out, i)
        referti(out, ctx, tree)
        if i.get("instrumental_result"):
            out.p(f"**Conclusione**  {i['instrumental_result']}", size=S)
    align_left(_STYLED)


# ---------------------------------------------------------------- registro di revisione

def build_review(ctx, report_name, path, use_ai):
    """Documento di lavoro accanto alla relazione: avvisi di coerenza, appunti del tecnico, testi IA a confronto."""
    import coherence
    from docx.enum.section import WD_ORIENT
    from docx.shared import RGBColor

    doc = docx.Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Cm(1.6))
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)
    RED, ORANGE, GREY = RGBColor(0xC6, 0x28, 0x28), RGBColor(0xE6, 0x51, 0x00), RGBColor(0x66, 0x66, 0x66)

    doc.add_heading("Registro di revisione", 0)
    p = doc.add_paragraph()
    add_rich(p, f"Relazione: **{report_name}**\nGenerata il {rt.date_long(date.today().isoformat())}"
                f" · {'testi con IA (' + __import__('ai').model() + '), verifica indipendente (' + (__import__('ai').reviewer_model() or 'disattivata') + ')' if use_ai else 'testi standard, senza IA'}\n"
                "Documento di lavoro per il tecnico: non va consegnato al committente.")

    doc.add_heading("1. Avvisi di coerenza tecnica", 1)
    warns = coherence.check_site(ctx["trees"], ctx["last"])
    if not warns:
        doc.add_paragraph("Nessuna incoerenza rilevata dai controlli automatici.")
    for t in ctx["trees"]:
        if t["id"] not in warns:
            continue
        add_rich(doc.add_paragraph(), f"**N° {t['data'].get('number')}** – *{t['data'].get('species') or ''}*")
        for level, msg in warns[t["id"]]:
            q = doc.add_paragraph(style="List Bullet")
            r = q.add_run(f"{level.upper()}: ")
            r.bold = True
            r.font.color.rgb = RED if level == "errore" else ORANGE
            q.add_run(msg)

    doc.add_heading("2. Appunti del tecnico", 1)
    memos = [(t, memo_of((ctx["last"].get(t["id"]) or {}).get("data", {}))) for t in ctx["trees"]]
    memos = [(t, m) for t, m in memos if m]
    if not memos:
        doc.add_paragraph("Nessun appunto inserito nelle schede.")
    for t, m in memos:
        done = ctx.get("memo_done", {}).get(t["id"])
        add_rich(doc.add_paragraph(), f"**N° {t['data'].get('number')}** – {m}\n"
                 + ("→ integrati dall'IA nei testi dell'analisi e delle conclusioni: verificare."
                    if done else "→ inseriti nella relazione come paragrafo evidenziato in giallo, da integrare a mano."))

    if ctx.get("photo_check") is not None:
        doc.add_heading("Controllo foto e note (IA con visione)", 1)
        doc.add_paragraph("Il revisore ha confrontato le foto di ogni pianta con le annotazioni della scheda. Gli avvisi sono "
                          "indicativi: verifica sulla foto e, se serve, correggi la scheda e rigenera la relazione.")
        any_w = False
        for t in ctx["trees"]:
            ws = ctx["photo_check"].get(t["id"])
            if not ws:
                continue
            any_w = True
            add_rich(doc.add_paragraph(), f"**N° {t['data'].get('number')}** – *{t['data'].get('species') or ''}*")
            for w in ws:
                q = doc.add_paragraph(style="List Bullet")
                r = q.add_run(f"{w['livello'].upper()}: ")
                r.bold = True
                r.font.color.rgb = ORANGE if w["livello"] == "attenzione" else GREY
                q.add_run(w["testo"])
        if not any_w:
            doc.add_paragraph("Nessuna incongruenza tra foto e annotazioni.")

    doc.add_heading("3. Testi riscritti dall'IA", 1)
    review = ctx.get("review", [])
    if not review:
        doc.add_paragraph("L'IA non è stata usata per questa relazione: tutti i testi sono quelli standard."
                          if not use_ai else "Nessun testo da riscrivere.")
    else:
        ok = sum(1 for r in review if r["final"])
        doc.add_paragraph(f"{ok} blocchi riscritti dall'IA e superati i controlli; {len(review) - ok} rimasti nella versione standard. "
                          "Confronta ogni testo con la bozza: i fatti devono coincidere.")
        t = doc.add_table(rows=1, cols=3)
        t.style = "Table Grid"
        for k, h in enumerate(("Dove", "Bozza standard (dai dati del rilievo)", "Testo nella relazione")):
            add_rich(t.rows[0].cells[k].paragraphs[0], h, bold=True)
            shade(t.rows[0].cells[k], LABEL_FILL)
        for r in review:
            row = t.add_row().cells
            add_rich(row[0].paragraphs[0], f"**{r['where']}**\n{r['block']}", size=9)
            if r.get("sources"):
                add_rich(row[0].add_paragraph(), "Fonti: " + "; ".join(r["sources"]), size=8, color=GREY)
            add_rich(row[1].paragraphs[0], "\n\n".join(r["draft"]), size=9, color=GREY)
            if r["final"]:
                add_rich(row[2].paragraphs[0], "\n\n".join(r["final"]), size=9)
            else:
                add_rich(row[2].paragraphs[0], f"Rimasto standard. Motivo: {r['reason'] or 'n.d.'}", size=9, italic=True, color=ORANGE)
            chk = r.get("check")
            if chk:
                probs = "; ".join(str(x) for x in chk.get("problemi", []))
                note = ("Verifica indipendente: corretto dal revisore" if chk.get("corretto")
                        else f"Verifica indipendente: {chk.get('esito') or 'n.d.'}") + (f" – {probs}" if probs else "")
                add_rich(row[2].add_paragraph(), note, size=8, italic=True, color=ORANGE if probs else GREY)
        for row in t.rows:
            for k, w in enumerate((4, 11.5, 11.5)):
                row.cells[k].width = Cm(w)
    doc.save(path)
    return sum(len(v) for v in warns.values())


# ---------------------------------------------------------------- ingresso

def generate(site_id, docs, files_dir: Path, archive: Path, kind="auto", use_ai=False, progress=None):
    progress = progress or (lambda msg: None)
    ctx = load(site_id, docs, files_dir)
    if not ctx:
        return {"ok": False, "error": "Parco non trovato sul PC: sincronizza e riprova."}
    if not ctx["trees"]:
        return {"ok": False, "error": "Il parco non ha piante."}
    if kind == "auto":
        # il formato a grandi gruppi serve solo con più gruppi; un giardino segue lo schema della relazione su poche piante
        kind = "parco" if len(ctx["groups"]) >= 2 else "singola"
    ai_info = None
    if use_ai:
        progress("Testi con IA: preparazione")
        ctx["ai"], errors = prepare_ai(ctx, kind, lambda d, n: progress(f"Testi con IA: {d} di {n} completati"))
        ai_info = {"texts": len(ctx["ai"]), "errors": errors[:5]}
    progress("Composizione del documento Word e delle mappe")
    name = ctx["site"]["data"].get("name") or "Senza nome"
    folder = archive / clean(name)
    folder.mkdir(parents=True, exist_ok=True)
    base = clean(f"Relazione {'VTA' if kind == 'singola' else 'Indagine Tecnica'} {name} {date.today().isoformat()}")
    n = 1
    while (folder / f"{base} V{n}.docx").exists():  # mai sovrascrivere una relazione già modificata a mano
        n += 1
    path = folder / f"{base} V{n}.docx"
    (build_singola if kind == "singola" else build_parco)(ctx, path)
    import learn
    learn.save_snapshot(path, site_id, ctx.get("used", []))
    if use_ai:
        import photocheck
        progress("Controllo foto e note con l'IA")
        ctx["photo_check"] = photocheck.check_site(ctx, lambda d, n: progress(f"Controllo foto e note: {d} di {n} piante"))
    progress("Registro di revisione")
    review_path = folder / f"{base} V{n} - registro di revisione.docx"
    warnings = build_review(ctx, path.name, review_path, use_ai)
    return {"ok": True, "kind": kind, "path": str(path), "name": path.name, "ai": ai_info,
            "review": review_path.name, "warnings": warnings}
