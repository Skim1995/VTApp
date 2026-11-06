"""Server locale VTA: sincronizzazione dati e file con l'app su iPhone.

I dati sono documenti JSON (collezioni: sites, groups, trees, inspections, files)
con ultima-scrittura-vince su `updated_at`. Ogni scrittura riceve un `rev`
progressivo, il client chiede le modifiche successive al suo ultimo `rev`.
"""
import asyncio
import json
import sqlite3
import threading
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps

import ai
import catalog
import clients  # noqa: F401  (all'avvio legge l'anagrafica in background)
import coherence
import export
import jobs
import learn
import quotes
import report

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
FILES = DATA / "files"
THUMBS = DATA / "thumbs"
WEB = ROOT / "web"
FILES.mkdir(parents=True, exist_ok=True)
THUMBS.mkdir(parents=True, exist_ok=True)

COLLECTIONS = {"sites", "groups", "trees", "inspections", "files", "quotes"}
MIME = {"jpg": "image/jpeg", "png": "image/png", "heic": "image/heic", "pdf": "application/pdf", "wav": "audio/wav"}
EXT_OF = {"image/jpeg": "jpg", "image/png": "png", "image/heic": "heic", "image/heif": "heic", "application/pdf": "pdf",
          "audio/wav": "wav", "audio/x-wav": "wav"}


def db():
    con = sqlite3.connect(DATA / "vta.db")
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


with db() as con:
    con.execute(
        """CREATE TABLE IF NOT EXISTS docs (
            collection TEXT NOT NULL,
            id TEXT PRIMARY KEY,
            data TEXT NOT NULL,
            updated_at INTEGER NOT NULL,
            deleted INTEGER NOT NULL DEFAULT 0,
            rev INTEGER NOT NULL
        )"""
    )
    con.execute("CREATE INDEX IF NOT EXISTS docs_rev ON docs(rev)")

app = FastAPI(title="VTA")


def next_rev(con):
    return (con.execute("SELECT COALESCE(MAX(rev), 0) FROM docs").fetchone()[0]) + 1


def refresh_catalog():
    try:
        with db() as con:
            catalog.refresh(con, FILES)
    except Exception as e:  # l'archivio non deve mai bloccare la sincronizzazione
        print("Archivio foto non aggiornato:", e)


def row_to_doc(r):
    return {
        "collection": r["collection"],
        "id": r["id"],
        "data": json.loads(r["data"]),
        "updated_at": r["updated_at"],
        "deleted": bool(r["deleted"]),
        "rev": r["rev"],
    }


@app.post("/api/sync")
async def sync(request: Request):
    body = await request.json()
    last_rev = int(body.get("lastRev") or 0)
    accepted = []
    with db() as con:
        for d in body.get("docs", []):
            if d.get("collection") not in COLLECTIONS or not d.get("id"):
                continue
            cur = con.execute("SELECT updated_at FROM docs WHERE id=?", (d["id"],)).fetchone()
            if cur and cur["updated_at"] > d["updated_at"]:
                continue  # il server ha una versione più recente
            con.execute(
                "INSERT OR REPLACE INTO docs(collection,id,data,updated_at,deleted,rev) VALUES(?,?,?,?,?,?)",
                (d["collection"], d["id"], json.dumps(d.get("data", {}), ensure_ascii=False),
                 int(d["updated_at"]), int(bool(d.get("deleted"))), next_rev(con)),
            )
            accepted.append(d["id"])
        rows = con.execute("SELECT * FROM docs WHERE rev>? ORDER BY rev", (last_rev,)).fetchall()
        rev = con.execute("SELECT COALESCE(MAX(rev), 0) FROM docs").fetchone()[0]
    if accepted:
        refresh_catalog()
    return {"accepted": accepted, "docs": [row_to_doc(r) for r in rows], "rev": rev}


def file_path(file_id: str):
    if not file_id.replace("-", "").isalnum():
        raise HTTPException(400, "id non valido")
    for ext in MIME:
        p = FILES / f"{file_id}.{ext}"
        if p.exists():
            return p
    return None


@app.put("/api/files/{file_id}")
async def put_file(file_id: str, file: UploadFile):
    ext = EXT_OF.get(file.content_type, "jpg")
    if file_path(file_id):
        return {"ok": True, "existing": True}
    tmp = FILES / f"{file_id}.part"
    tmp.write_bytes(await file.read())
    tmp.replace(FILES / f"{file_id}.{ext}")
    refresh_catalog()
    return {"ok": True}


@app.get("/api/files/{file_id}")
def get_file(file_id: str, thumb: int = 0):
    p = file_path(file_id)
    if not p:
        raise HTTPException(404)
    if thumb and p.suffix in (".jpg", ".png"):
        t = THUMBS / f"{file_id}.jpg"
        if not t.exists():
            with Image.open(p) as im:
                im = ImageOps.exif_transpose(im)
                im.thumbnail((480, 480))
                im.convert("RGB").save(t, "JPEG", quality=80)
        return FileResponse(t, media_type="image/jpeg")
    return FileResponse(p, media_type=MIME[p.suffix[1:]])


@app.post("/api/coherence")
async def coherence_check(request: Request):
    """Avvisi di coerenza tecnica per la scheda aperta sul telefono (dati inviati dal telefono)."""
    body = await request.json()
    return [{"level": lv, "msg": m} for lv, m in coherence.check(body.get("tree", {}), body.get("inspection", {}))]


@app.post("/api/photocheck/{tree_id}")
def photo_check(tree_id: str):
    """Controllo foto e note per una pianta (dati già sincronizzati sul PC)."""
    import photocheck
    with db() as con:
        docs = [row_to_doc(r) for r in con.execute("SELECT * FROM docs")]
    tree = next((d for d in docs if d["id"] == tree_id and not d["deleted"]), None)
    if not tree:
        return {"ok": False, "error": "Pianta non ancora sul PC: sincronizza e riprova."}
    ctx = report.load(tree["data"]["site_id"], docs, FILES)
    insp = ctx["last"].get(tree_id)
    if not insp:
        return {"ok": False, "error": "Nessuna valutazione per questa pianta."}
    warnings = photocheck.check_tree(tree, insp, ctx["files"], ctx["disk"])
    if warnings is None:
        return {"ok": False, "error": "IA non configurata."}
    return {"ok": True, "warnings": warnings}


@app.get("/api/ai")
def ai_status():
    import plantid
    return {**ai.status(), "plantnet": plantid.available()}


@app.post("/api/identify")
async def identify(request: Request):
    """Riconoscimento della specie: foto già sul PC (campo ids, così il telefono non le rimanda) oppure foto inviate
    (campo images), e parte fotografata (campo organs)."""
    import plantid
    form = await request.form()
    paths = [file_path(i) for i in form.getlist("ids")]
    if any(p is None for p in paths):
        return {"ok": False, "error": "Alcune foto non sono ancora arrivate sul PC: riprova tra poco."}
    images = [p.read_bytes() for p in paths] + [await f.read() for f in form.getlist("images")]
    if not images:
        return {"ok": False, "error": "Nessuna foto ricevuta."}
    try:  # in un thread: la chiamata a Pl@ntNet non deve fermare la sincronizzazione degli altri
        num = lambda k: float(form.get(k)) if form.get(k) else None  # noqa: E731
        return await asyncio.to_thread(plantid.identify, images, form.getlist("organs"), num("lat"), num("lng"),
                                       form.get("place") or "")
    except Exception as e:
        return {"ok": False, "error": f"Foto non leggibili: {e}"}


@app.get("/api/clients")
def client_search(q: str = "", names_only: int = 0):
    """Clienti dall'anagrafica e dai registri offerte (più i preventivi dell'app) che contengono le parole cercate."""
    import clients
    qs = [d["data"] for d in _docs() if d["collection"] == "quotes" and not d["deleted"]]
    return clients.search(q, qs, names_only=bool(names_only))


@app.get("/api/geocode")
def geocode_reverse(lat: float, lng: float):
    """Indirizzo del punto in cui si trova il telefono (via, comune, CAP, provincia)."""
    import geocode
    return geocode.reverse(lat, lng)


@app.get("/api/geocode/cap")
def geocode_cap(street: str = "", city: str = "", prov: str = ""):
    """CAP di un indirizzo, per completare l'indirizzo del committente preso dall'anagrafica."""
    import geocode
    return {"cap": geocode.postcode(street, city, prov) if street and city else ""}


@app.post("/api/identify/{rid}/notes")
def identify_notes(rid: str, species: str = ""):
    """Caratteri da verificare per le specie candidate, scritti dall'IA guardando le stesse foto."""
    import plantid
    try:
        return plantid.notes(rid, species)
    except Exception as e:
        return {"ok": False, "error": f"IA non disponibile: {e}"}


@app.post("/api/voice")
async def voice_note(request: Request):
    """Nota vocale della scheda pianta: trascrizione e proposte per i campi ancora vuoti.

    Campi: id (registrazione già sul PC) oppure audio (WAV), payload = {"current": scheda, "schema": voci ammesse}."""
    import voice
    if not ai.available():
        return {"ok": False, "error": "IA non configurata sul PC: la registrazione resta nella scheda."}
    form = await request.form()
    p = file_path(form["id"]) if form.get("id") else None
    wav = p.read_bytes() if p else (await form["audio"].read() if form.get("audio") else None)
    if not wav:
        return {"ok": False, "error": "La registrazione non è ancora arrivata sul PC: riprova tra poco."}
    payload = json.loads(form.get("payload") or "{}")
    try:
        transcript = await asyncio.to_thread(voice.transcribe, wav)
        out = await asyncio.to_thread(voice.proposals, transcript, payload.get("current", {}), payload.get("schema", {}))
    except Exception as e:
        return {"ok": False, "error": f"Nota non elaborata: {e}"}
    return {"ok": True, "transcript": transcript, **out}


@app.get("/api/rules")
def rules_for_site(comune: str = "", park: str = "", constraints: str = ""):
    """Regolamenti del comune, del parco e generali che valgono per il sito, e parchi tra cui scegliere."""
    import knowledge
    return knowledge.site_rules({"comune": comune, "park": park, "constraints": constraints})


@app.post("/api/rules/folder")
def rules_folder(comune: str):
    """Crea la cartella dei regolamenti del comune, da riempire con i PDF."""
    import knowledge
    try:
        return {"ok": True, "folder": knowledge.make_comune_folder(comune)}
    except OSError as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/sites/{site_id}/instruments")
def import_instruments(site_id: str):
    """Importa i referti e i file delle prove strumentali messi nella cartella "Prove strumentali" del parco."""
    import uuid
    from datetime import date
    import instruments
    docs = [d for d in _docs() if not d["deleted"]]
    site = next((d for d in docs if d["id"] == site_id), None)
    if not site:
        return {"ok": False, "error": "Il parco non è ancora sul PC: sincronizza e riprova."}
    folder = instruments.folder_of(catalog.archive_dir(), site["data"].get("name"))
    folder.mkdir(parents=True, exist_ok=True)
    trees = [d for d in docs if d["collection"] == "trees" and d["data"].get("site_id") == site_id]
    last = {}
    for i in (d for d in docs if d["collection"] == "inspections"):
        cur = last.get(i["data"].get("tree_id"))
        if not cur or (i["data"].get("date") or "") > (cur["data"].get("date") or ""):
            last[i["data"].get("tree_id")] = i
    by_number = {str(t["data"].get("number") or "").lstrip("0") or "0": (t, last.get(t["id"])) for t in trees}
    imported = {(f["data"].get("source_rel"), f["data"].get("source_mtime")) for f in docs
                if f["collection"] == "files" and f["data"].get("site_id") == site_id and f["data"].get("source_rel")}
    actions, unmatched, unknown = instruments.scan(folder, by_number, imported)
    now = int(time.time() * 1000)
    done = []
    with db() as con:
        def put(coll, doc_id, data):
            con.execute("INSERT OR REPLACE INTO docs(collection,id,data,updated_at,deleted,rev) VALUES(?,?,?,?,0,?)",
                        (coll, doc_id, json.dumps(data, ensure_ascii=False), now, next_rev(con)))
        for k, a in enumerate(actions):
            tree, insp = a["tree"], a["insp"]
            if not insp:  # pianta senza valutazione: se ne crea una per agganciare il referto
                insp = {"id": str(uuid.uuid4()), "data": {"tree_id": tree["id"], "site_id": site_id,
                                                         "date": date.today().isoformat(), "vta": "SI", "chips": {},
                                                         "evidences": [], "instr_rows": []}}
                last[tree["id"]] = insp
            if insp["data"].get("instrumental") != "Eseguita":
                insp["data"]["instrumental"] = "Eseguita"
                put("inspections", insp["id"], insp["data"])
            fid = str(uuid.uuid4())
            (FILES / f"{fid}.{a['ext']}").write_bytes(a["content"])
            put("files", fid, {"site_id": site_id, "tree_id": tree["id"], "inspection_id": insp["id"],
                               "zone": "strumentale", "kind": a["kind"], "ext": a["ext"], "name": a["name"],
                               "size": len(a["content"]), "created_at": now + k, "caption": a["caption"],
                               "evidence_id": "", "source_rel": a["rel"], "source_mtime": a["mtime"]})
            done.append({"number": tree["data"].get("number"), "file": a["rel"]})
    if done:
        refresh_catalog()
    return {"ok": True, "folder": str(folder), "imported": done, "unmatched": unmatched, "unknown": unknown}


def run_report(job, progress):
    """Eseguita dalla coda: legge i dati aggiornati al momento dell'avvio e genera il Word (o esegue il banco di prova)."""
    if job["kind"] == "bench":
        import bench
        import corpus
        return bench.run(corpus._source(), progress=progress)
    refresh_catalog()
    with db() as con:
        docs = [row_to_doc(r) for r in con.execute("SELECT * FROM docs")]
    try:
        return report.generate(job["site_id"], docs, FILES, catalog.archive_dir(), job["kind"], job["use_ai"], progress)
    except PermissionError:
        return {"ok": False, "error": "Il file Word è aperto sul PC: chiudilo e riprova."}


jobs.start(run_report)


def _learn_loop():
    """Ogni 6 ore cerca relazioni corrette a mano e ne impara le preferenze."""
    while True:
        try:
            learn.scan()
        except Exception as e:
            print("Apprendimento non riuscito:", e)
        time.sleep(6 * 3600)


threading.Thread(target=_learn_loop, daemon=True, name="apprendimento").start()


@app.post("/api/bench")
def bench_start():
    """Mette in coda il banco di prova dell'IA sulle relazioni passate."""
    return jobs.submit("_bench", "bench", True)


@app.post("/api/learn")
def learn_now():
    """Confronta subito le relazioni generate con i Word corretti."""
    return {"added": learn.scan(), **learn.stats()}


@app.get("/api/learn")
def learn_stats():
    return learn.stats()


@app.post("/api/sites/{site_id}/report")
def make_report(site_id: str, kind: str = "auto", use_ai: int = 0):
    """Mette in coda la relazione Word (kind: auto | singola | parco; use_ai: bozze con l'IA)."""
    return jobs.submit(site_id, kind, bool(use_ai))


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404)
    return job


@app.get("/api/sites/{site_id}/jobs")
def site_jobs(site_id: str):
    return jobs.for_site(site_id)


@app.post("/api/sites/{site_id}/check")
async def check(site_id: str, request: Request):
    """Prima di concludere: tutto è arrivato sul PC? Cosa manca nelle schede?"""
    manifest = (await request.json()).get("manifest", [])
    with db() as con:
        docs = [row_to_doc(r) for r in con.execute("SELECT * FROM docs")]
    return export.check_site(site_id, docs, FILES, manifest)


@app.post("/api/sites/{site_id}/conclude")
def conclude(site_id: str):
    """Fine sopralluogo: verifica che tutto sia arrivato ed esporta nella cartella del parco."""
    refresh_catalog()
    with db() as con:
        docs = [row_to_doc(r) for r in con.execute("SELECT * FROM docs")]
    return export.export_site(site_id, docs, FILES, catalog.archive_dir())


def _docs():
    with db() as con:
        return [row_to_doc(r) for r in con.execute("SELECT * FROM docs")]


def _quote(quote_id):
    docs = _docs()
    q = next((d for d in docs if d["id"] == quote_id and d["collection"] == "quotes" and not d["deleted"]), None)
    if not q:
        raise HTTPException(404, "Preventivo non trovato sul PC: sincronizza e riprova.")
    return q, docs


@app.get("/api/quotes/suggest")
def quote_suggest(n: int = 0):
    """Prezzo suggerito per n piante e storico dei preventivi VTA."""
    qs = [d for d in _docs() if d["collection"] == "quotes" and not d["deleted"]]
    return {"suggested": quotes.suggest(n, qs), "history": quotes.history(qs)}


@app.post("/api/quotes/{quote_id}/word")
def quote_word(quote_id: str):
    """Word del preventivo nella cartella dell'anno (mai sovrascritto: V2, V3…)."""
    q, docs = _quote(quote_id)
    d = q["data"]
    ids = d.get("photo_ids") or []
    photos = [file_path(i) for i in ids]
    if any(p is None for p in photos):
        return {"ok": False, "error": "Alcune foto non sono ancora arrivate sul PC: sincronizza e riprova."}
    path = quotes.target_path(d)
    try:
        quotes.build(d, [p for p in photos if p and p.suffix.lower() != ".pdf"], path)
    except PermissionError:
        return {"ok": False, "error": "Il file Word è aperto sul PC: chiudilo e riprova."}
    except OSError as e:
        return {"ok": False, "error": f"Cartella dei preventivi non raggiungibile: {e}"}
    return {"ok": True, "path": str(path), "name": path.name}


@app.post("/api/quotes/{quote_id}/register")
def quote_register(quote_id: str):
    """Aggiunge o aggiorna la riga del preventivo nel registro offerte (Excel)."""
    q, _ = _quote(quote_id)
    return quotes.register(q["data"], q["data"].get("word_path"))


@app.head("/api/files/{file_id}")
def head_file(file_id: str):
    if not file_path(file_id):
        raise HTTPException(404)
    return JSONResponse({})


@app.middleware("http")
async def no_cache_shell(request: Request, call_next):
    resp = await call_next(request)
    if request.url.path == "/" or request.url.path.endswith((".js", ".css", ".html", ".webmanifest")):
        resp.headers["Cache-Control"] = "no-cache"  # l'iPhone deve sempre ricevere l'ultima versione
    return resp


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
