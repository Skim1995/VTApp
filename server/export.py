"""Fine sopralluogo: esporta il parco nella sua cartella dell'archivio.

<archivio>/<Parco>/
    Rilievo <Parco> <data>.xlsx   piante, criticità, prove strumentali, gruppi, committente, cartellini con QR
    Posizioni piante.kml          da aprire con Google Earth
    dati.json                     copia completa dei dati grezzi
    Pianta NNN - Specie/<data>/   foto e referti (già copiati da catalog.py)
"""
import json
import math
import re
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

import report_text as rt
from catalog import CONFIG, clean, target_paths
from report import ZONES
from report_text import NEUTRAL, num, risk

ZONE_LABELS = {**ZONES, "ambiente": "Ambiente / manufatti"}

# Etichette dei dettagli delle criticità (stesse chiavi di web/vocab.js).
CRIT_LABELS = {
    "fungus": "Specie fungina", "fungus_other": "Altra specie", "decay": "Carie", "state": "Stato carpoforo",
    "site": "Inserzione", "count": "N°", "size": "Dimensioni", "circ_pct": "% circonferenza", "texture": "Consistenza",
    "depth": "Profondità cm", "opening": "Apertura", "wall": "Parete residua cm", "content": "Contenuto",
    "callus": "Callo", "origin": "Origine", "healing": "Cicatrizzazione", "wood": "Legno esposto",
    "length": "Lunghezza cm", "width": "Apertura mm", "direction": "Andamento", "through": "Passante",
    "activity": "Attività", "stems": "N° fusti", "angle": "Angolo °", "signs": "Segni", "kind": "Tipo",
    "insect": "Insetto", "insect_other": "Altra specie", "diam": "Ø max cm", "over_target": "Sopra bersaglio",
    "cut_pct": "% radici tagliate", "cut_dist": "Distanza colletto m", "cause": "Causa", "soil": "Zolla",
    "status": "Stato", "cover": "Copertura %", "where": "Interessa",
    "structure": "Manufatto", "damage": "Danno", "lift": "Sollevamento cm", "span": "Estensione m",
    "owner": "Proprietà", "trip": "Rischio inciampo", "clearance": "Distanza m", "line": "Linea / impianto",
    "old": "Presente da oltre 20 anni", "distance": "Distanza dal colletto m",
}
COMMON = {"id", "zone", "type", "exposure", "exposure_az", "height", "extent", "severity", "needs_instr", "notes"}


def diameter(s):
    v = str(s or "").replace(",", ".")
    nums = [float(n) for n in re.split(r"[+*x]", v) if re.fullmatch(r"\d+(\.\d+)?", n.strip() or "x")]
    if not nums:
        return 0.0
    if "+" in v:
        return math.sqrt(sum(n * n for n in nums))
    return sum(nums) / len(nums)


def with_chips(i, key):
    """Voci rapide selezionate + testo libero, come nella scheda di rilievo."""
    chips = ", ".join(i.get("chips", {}).get(key, []))
    txt = (i.get(key) or "").strip()
    return "; ".join(p for p in (chips, txt) if p)


def check_site(site_id, docs, files_dir: Path, manifest):
    """Verifica, a partire da ciò che c'è sul PC, che il trasferimento sia completo e cosa manca nelle schede.

    manifest: elenco dal telefono di {id, collection, updated_at, deleted} dei documenti del parco.
    """
    server = {d["id"]: d for d in docs}
    stale = [m for m in manifest
             if m["id"] not in server or server[m["id"]]["updated_at"] < m["updated_at"]]
    alive = [d for d in docs if not d["deleted"]]
    site = next((d for d in alive if d["id"] == site_id and d["collection"] == "sites"), None)
    if not site:
        return {"ok": False, "transfer": {"ok": False, "stale": len(stale), "files": []},
                "site_issues": ["Il parco non è ancora sul PC"], "trees": []}
    trees = sorted((d for d in alive if d["collection"] == "trees" and d["data"].get("site_id") == site_id),
                   key=lambda t: (num(t["data"].get("number")) or 1e9, str(t["data"].get("number"))))
    tree_ids = {t["id"] for t in trees}
    insps = [d for d in alive if d["collection"] == "inspections" and d["data"].get("tree_id") in tree_ids]
    files = [d for d in alive if d["collection"] == "files" and (d["data"].get("tree_id") in tree_ids
                                                                  or not d["data"].get("tree_id") and d["data"].get("site_id") == site_id)]
    on_disk = {p.stem for p in files_dir.iterdir() if p.suffix != ".part"}
    files_missing = [f for f in files if f["id"] not in on_disk]
    last = {}
    for i in insps:
        cur = last.get(i["data"]["tree_id"])
        if not cur or (i["data"].get("date") or "") > (cur["data"].get("date") or ""):
            last[i["data"]["tree_id"]] = i

    s = site["data"]
    site_issues = [label for label, key in [("nome del parco", "name"), ("committente", "client"),
                                            ("indirizzo del committente", "client_address"),
                                            ("indirizzo del sito", "address"), ("comune", "comune")] if not s.get(key)]
    if not trees:
        site_issues.append("nessuna pianta rilevata")
    seen_numbers = {}
    for t in trees:  # lavoro in squadra: due telefoni possono aver usato lo stesso numero
        seen_numbers.setdefault(str(t["data"].get("number") or "").strip(), []).append(t)
    dup = [n for n, ts in seen_numbers.items() if n and len(ts) > 1]
    if dup:
        site_issues.append("numeri di pianta ripetuti: " + ", ".join(f"{n} ({len(seen_numbers[n])} schede)" for n in dup))

    out = []
    for t in trees:
        td = t["data"]
        insp = last.get(t["id"])
        i = insp["data"] if insp else {}
        mine = [f for f in files if insp and f["data"].get("inspection_id") == insp["id"]]
        info, photos = [], []
        if not insp:
            info.append("nessuna valutazione")
        if not td.get("species"):
            info.append("specie")
        if td.get("lat") is None:
            info.append("posizione GPS")
        if not i.get("diam_130") and not i.get("circ_1m"):
            info.append("diametro a 130 cm")
        if not i.get("height") and not i.get("height_class"):
            info.append("altezza")
        if i.get("vta") != "NO":
            for z, label in ZONES.items():
                if not i.get(z) and not i.get("chips", {}).get(z):
                    info.append(f"descrizione {label.lower()}")
            if not i.get("cpc"):
                info.append("classe CPC")
            if not i.get("impact"):
                info.append("impatto")
            if not i.get("synthesis"):
                info.append("interventi richiesti (sì/no) e sintesi")
            if i.get("synthesis") and i.get("synthesis") != "Nessun intervento" and not i.get("priority"):
                info.append("annata dell'intervento")
            if i.get("cpc") in ("C/D", "D") and not any(rt.interventions(i)[:2]):
                info.append(f"descrizione intervento (CPC {i.get('cpc')})")
            if not i.get("next_check") and i.get("cpc") != "D":
                info.append("prossimo controllo")
        if i.get("instrumental") == "Necessaria":
            info.append("prova strumentale indicata come necessaria ma non eseguita")
        if i.get("instrumental") == "Eseguita":
            if not i.get("instr_rows"):
                info.append("misure della prova strumentale")
            if not any(f["data"].get("zone") == "strumentale" for f in mine):
                photos.append("referto strumentale (PDF/JPG)")
        if not any(f["data"].get("zone") == "generale" for f in mine):
            photos.append("foto generale")
        for z, label in ZONES.items():
            zone_chips = i.get("chips", {}).get(z, [])
            defects = [c for c in zone_chips if c not in NEUTRAL]
            if defects and not any(f["data"].get("zone") == z for f in mine):
                photos.append(f"{label.lower()} ({', '.join(defects)}) senza foto")
            elif {"Regolare", "Regolari"} & set(zone_chips) and not any(f["data"].get("zone") == z for f in mine):
                photos.append(f"{label.lower()} (nulla da segnalare) senza foto")
        for e in i.get("evidences", []):
            name = f"criticità {ZONE_LABELS.get(e.get('zone'), '').lower()} «{e.get('type') or 'senza tipo'}»"
            if not e.get("type"):
                info.append(f"{name}: tipo")
            if not e.get("severity"):
                info.append(f"{name}: gravità")
            if e.get("type") == "Carpoforo (fungo)" and not (e.get("fungus") or e.get("fungus_other")):
                info.append(f"{name}: specie fungina")
            if not any(f["data"].get("evidence_id") == e.get("id") for f in mine):
                photos.append(f"{name} senza foto")
        if info or photos:
            out.append({"id": t["id"], "number": td.get("number"), "species": td.get("species") or "",
                        "info": info, "photos": photos})

    import coherence
    coh = coherence.check_site(trees, last)
    coherence_list = [{"id": t["id"], "number": t["data"].get("number"), "species": t["data"].get("species") or "",
                       "warnings": coh[t["id"]]} for t in trees if t["id"] in coh]
    transfer_ok = not stale and not files_missing
    return {
        "coherence": coherence_list,
        "ok": True,
        "transfer": {
            "ok": transfer_ok, "stale": len(stale),
            "files": [f"{next((f'N° ' + str(t['data'].get('number')) for t in trees if t['id'] == f['data'].get('tree_id')), 'Contesto/gruppi')}: "
                      f"{f['data'].get('name') or f['id']}" for f in files_missing],
            "docs": len([d for d in alive if d["id"] in {m['id'] for m in manifest}]),
            "n_files": len(files) - len(files_missing),
        },
        "site_issues": site_issues,
        "trees": out,
        "n_trees": len(trees),
    }


def app_url():
    """Indirizzo dell'app sul telefono (Tailscale, "app_url" in config.json), per i QR dei cartellini."""
    cfg = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    return (cfg.get("app_url") or "http://localhost:8765").rstrip("/") + "/"


def cartellini(wb, trees):
    """Foglio da stampare e ritagliare: numero, genere e specie, QR che apre la scheda della pianta nell'app."""
    import io
    import qrcode
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Border, Side
    w = wb.create_sheet("Cartellini")
    w.append(["N°", "Genere e specie", "QR (apre la scheda)"])
    for c in w[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="2F5D34")
    for col, width in (("A", 12), ("B", 34), ("C", 18)):
        w.column_dimensions[col].width = width
    cut = Side(style="dashed", color="9E9E9E")
    base = app_url()
    for r, t in enumerate(trees, 2):
        td = t["data"]
        cells = [w.cell(r, 1, str(td.get("number") or "")), w.cell(r, 2, td.get("species") or "Specie da definire"),
                 w.cell(r, 3)]
        cells[0].font = Font(bold=True, size=36)
        cells[1].font = Font(italic=bool(td.get("species")), size=16)
        for c in cells:
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = Border(top=cut, bottom=cut, left=cut, right=cut)
        buf = io.BytesIO()
        qrcode.make(f"{base}#/tree/{t['id']}", border=1).save(buf, "PNG")
        img = XLImage(buf)
        img.width = img.height = 110
        w.add_image(img, f"C{r}")
        w.row_dimensions[r].height = 88
    w.print_title_rows = "1:1"
    w.page_setup.fitToWidth = 1
    w.page_setup.fitToHeight = 0
    w.sheet_properties.pageSetUpPr.fitToPage = True


def export_site(site_id, docs, files_dir: Path, archive: Path):
    alive = [d for d in docs if not d["deleted"]]
    by = {}
    for d in alive:
        by.setdefault(d["collection"], []).append(d)
    site = next((d for d in by.get("sites", []) if d["id"] == site_id), None)
    if not site:
        return {"ok": False, "error": "Parco non trovato sul PC: sincronizza e riprova."}
    s = site["data"]
    trees = sorted((t for t in by.get("trees", []) if t["data"].get("site_id") == site_id),
                   key=lambda t: (num(t["data"].get("number")) or 1e9, str(t["data"].get("number"))))
    tree_ids = {t["id"] for t in trees}
    insps = [i for i in by.get("inspections", []) if i["data"].get("tree_id") in tree_ids]
    last = {}
    for i in insps:
        cur = last.get(i["data"]["tree_id"])
        if not cur or (i["data"].get("date") or "") > (cur["data"].get("date") or ""):
            last[i["data"]["tree_id"]] = i
    files = [f for f in by.get("files", []) if f["data"].get("tree_id") in tree_ids]
    site_files = [f for f in by.get("files", []) if not f["data"].get("tree_id") and f["data"].get("site_id") == site_id]
    groups = {g["id"]: g for g in by.get("groups", []) if g["data"].get("site_id") == site_id}
    paths = target_paths(docs)
    missing = [f for f in files if not any(files_dir.glob(f"{f['id']}.*"))]

    folder = archive / clean(s.get("name") or "Senza nome")
    folder.mkdir(parents=True, exist_ok=True)
    survey_date = max((i["data"].get("date") or "" for i in insps), default="") or date.today().isoformat()
    xlsx = folder / clean(f"Rilievo {s.get('name') or ''} {survey_date}.xlsx")

    wb = Workbook()
    ws = wb.active
    ws.title = "Piante"
    head = ["N°", "Specie", "Nome comune", "Gruppo", "Data rilievo", "VTA", "Ø base [cm]", "Ø 130 [cm]",
            "Circ. colletto [m]", "Circ. 1 m [m]", "Altezza [m]", "Classe H [m]", "H/D", "Inserzione chioma [m]",
            "Ø chioma [m]", "Inclinazione [°]", "Verso", "Portamento", "Vigoria", "Fogliame", "Densità chioma",
            "Disseccamento [%]", "Stadio", "Parassiti", "Posizione", "Posizione nel gruppo", "Vento", "Stazione", "Dist. confine [m]",
            "Dist. edifici [m]", "Bersagli", "Anamnesi", "Radici", "Colletto", "Tronco", "Chioma", "Tipo chioma",
            "Chioma collegata con", "N° criticità", "Limiti ispezione", "Prova acustica (colletto)", "Prova strumentale",
            "Esito strumentale", "CPC", "Impatto", "Rischio", "Urgente", "Interventi richiesti", "Primo intervento", "Annata", "Sintesi",
            "Ulteriori interventi", "Cadenza", "Prossimo controllo", "Note interventi", "Appunti relazione",
            "N° foto", "Lat", "Lng", "Precisione GPS"]
    ws.append(head)
    num_of = {t["id"]: t["data"].get("number") for t in trees}
    crit_rows, instr_rows = [], []
    for t in trees:
        td = t["data"]
        insp = last.get(t["id"])
        i = insp["data"] if insp else {}
        g = groups.get(td.get("group_id"))
        d130 = diameter(i.get("diam_130")) or num(i.get("circ_1m")) * 100 / math.pi
        hd = round(num(i.get("height")) / (d130 / 100)) if d130 and num(i.get("height")) else ""
        n_photos = sum(1 for f in files if insp and f["data"].get("inspection_id") == insp["id"])
        ws.append([
            td.get("number"), td.get("species"), td.get("common"),
            f"{g['data'].get('code', '')} {g['data'].get('name', '')}".strip() if g else "",
            i.get("date"), i.get("vta"), i.get("diam_base"), i.get("diam_130"), i.get("circ_colletto"), i.get("circ_1m"),
            i.get("height"), i.get("height_class"), hd, i.get("crown_base"), i.get("crown_diam"), i.get("lean_deg"),
            i.get("lean_dir"), ", ".join(i.get("chips", {}).get("inclinazione", [])), i.get("vigor"), i.get("foliage"),
            i.get("density"), i.get("dieback"), i.get("stage"), i.get("pests"), *rt.group_position(i), i.get("wind"),
            ", ".join(i.get("chips", {}).get("stazione", [])), i.get("confine_dist"), i.get("building_dist"),
            ", ".join(i.get("chips", {}).get("bersagli", [])), with_chips(i, "anamnesi") or i.get("history"),
            with_chips(i, "radici"), with_chips(i, "colletto"), with_chips(i, "tronco"), with_chips(i, "chioma"),
            td.get("crown_type"), ", ".join(str(num_of.get(x, "")) for x in td.get("crown_links", [])),
            len(i.get("evidences", [])), ", ".join(i.get("chips", {}).get("limiti", [])), i.get("acoustic"),
            i.get("instrumental"), i.get("instrumental_result"), i.get("cpc"), i.get("impact"),
            risk(i.get("cpc"), i.get("impact")), i.get("urgent"), i.get("int_required"),
            "; ".join(p for p in (", ".join(rt.int_chips(i, "int1")), rt.interventions(i)[1]) if p),
            i.get("priority"), i.get("synthesis"),
            "; ".join(p for p in (", ".join(rt.int_chips(i, "int2")), rt.interventions(i)[3]) if p),
            i.get("cadence"), i.get("next_check"), i.get("notes"), i.get("memo"), n_photos,
            td.get("lat"), td.get("lng"), td.get("gps_acc"),
        ])
        for e in i.get("evidences", []):
            details = "; ".join(f"{CRIT_LABELS.get(k, k)}: {v}" for k, v in e.items() if k not in COMMON and v)
            photos = ", ".join(paths[f["id"]].name for f in files
                               if f["data"].get("evidence_id") == e["id"] and f["id"] in paths)
            crit_rows.append([td.get("number"), td.get("species"), ZONE_LABELS.get(e.get("zone"), e.get("zone")), e.get("type"),
                              details, e.get("exposure"), e.get("height"), e.get("extent"), e.get("severity"),
                              e.get("needs_instr"), e.get("notes"), photos])
        for n, r in enumerate(i.get("instr_rows", []), 1):
            lim = round(0.32 * num(r.get("d")) / 2) if num(r.get("d")) else ""
            esito = "" if lim == "" or not r.get("t") else ("Sufficiente" if num(r.get("t")) >= lim else "Insufficiente")
            instr_rows.append([td.get("number"), td.get("species"), f"R{n}", r.get("n_mis"), r.get("h"), r.get("d"),
                               r.get("pos"), r.get("exp"), r.get("t"), lim, esito, r.get("comment")])

    sheets = [
        ("Criticità", ["N°", "Specie", "Zona", "Criticità", "Dettagli", "Esposizione", "Altezza [m]", "Estensione",
                       "Gravità", "Approfondimento strumentale", "Note", "Foto"], crit_rows),
        ("Prove strumentali", ["N°", "Specie", "R", "N° misura", "H [cm]", "Ø [cm]", "Posizione", "Esposizione",
                               "t rilevato [cm]", "t/R limite [cm]", "Esito", "Commento"], instr_rows),
        ("Gruppi", ["Codice", "Nome", "Descrizione", "Obiettivi", "Cadenza", "Piante", "Note per il preventivo", "Foto"],
         [[g["data"].get("code"), g["data"].get("name"), g["data"].get("description"), g["data"].get("objectives"),
           g["data"].get("cadence"), ", ".join(str(t["data"].get("number")) for t in trees if t["data"].get("group_id") == gid),
           g["data"].get("quote_notes"), ", ".join(paths[f["id"]].name for f in site_files
                                                  if f["data"].get("group_id") == gid and f["id"] in paths)]
          for gid, g in groups.items()]),
        ("Committente", ["Campo", "Valore"],
         [[k, s.get(f)] for k, f in [("Parco / struttura", "name"), ("Committente", "client"), ("Titolo", "client_title"),
                                     ("Indirizzo committente", "client_address"), ("Indirizzo sito", "address"),
                                     ("Comune", "comune"), ("Prov.", "prov"), ("Tipo proprietà", "kind"),
                                     ("Vincoli", "constraints"), ("Contesto e frequentazione", "context"),
                                     ("Storia del sito", "site_history"), ("Suolo e morfologia", "soil"),
                                     ("Accessibilità mezzi", "access"), ("Aspettative della committenza", "expectations"),
                                     ("Informazioni dal committente", "client_info"), ("Tempistiche", "deadline"),
                                     ("Note", "notes")]]
         + [["Motivo della richiesta", ", ".join((s.get("chips") or {}).get("motivo", []))],
            ["Cosa si aspetta il committente", ", ".join((s.get("chips") or {}).get("aspettative", []))]]),
    ]
    for title, h, rows in sheets:
        w = wb.create_sheet(title)
        w.append(h)
        for r in rows:
            w.append(r)
    fill = PatternFill("solid", fgColor="2F5D34")
    for w in wb.worksheets:
        w.freeze_panes = "B2" if w.title != "Committente" else "A2"
        for c in w[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = fill
            c.alignment = Alignment(wrap_text=True, vertical="top")
        for col in w.columns:
            width = max(len(str(c.value or "")) for c in col)
            w.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 50)
    cartellini(wb, trees)
    wb.save(xlsx)

    kml = folder / "Posizioni piante.kml"
    marks = []
    for t in trees:
        td = t["data"]
        if td.get("lat") is None:
            continue
        i = (last.get(t["id"]) or {}).get("data", {})
        desc = f"{td.get('species') or ''} – CPC {i.get('cpc') or '—'} – {i.get('synthesis') or ''}"
        marks.append(f"<Placemark><name>{escape(str(td.get('number')))}</name><description>{escape(desc)}</description>"
                     f"<Point><coordinates>{td['lng']},{td['lat']},0</coordinates></Point></Placemark>")
    kml.write_text('<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
                   f"<name>{escape(s.get('name') or '')}</name>{''.join(marks)}</Document></kml>", encoding="utf-8")

    site_docs = [site] + trees + insps + files + site_files + list(groups.values())
    (folder / "dati.json").write_text(json.dumps(site_docs, ensure_ascii=False, indent=1), encoding="utf-8")

    return {
        "ok": True,
        "folder": str(folder),
        "files": [xlsx.name, kml.name, "dati.json"],
        "trees": len(trees),
        "inspections": len(insps),
        "photos": sum(1 for f in files + site_files if f["data"].get("kind") not in ("pdf", "audio")),
        "pdf": sum(1 for f in files if f["data"].get("kind") == "pdf"),
        "criticita": len(crit_rows),
        "missing": [f"{num_of.get(f['data'].get('tree_id'))}: {f['data'].get('name') or f['id']}" for f in missing],
        "no_gps": [td for td in (t["data"].get("number") for t in trees if t["data"].get("lat") is None)],
    }
