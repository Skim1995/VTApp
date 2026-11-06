"""Coda delle relazioni: una alla volta, in background, con stato salvato in data/jobs/<id>.json.

Il telefono può chiudere l'app: il lavoro prosegue sul PC. Al riavvio del server i lavori non conclusi
ripartono da capo.
"""
import json
import queue
import threading
import time
import traceback
import uuid
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "data" / "jobs"
DIR.mkdir(parents=True, exist_ok=True)
_q = queue.Queue()
_lock = threading.RLock()
DONE = ("completata", "errore")


def _path(job_id):
    return DIR / f"{job_id}.json"


def get(job_id):
    p = _path(job_id)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _save(job):
    with _lock:
        tmp = _path(job["id"]).with_suffix(".tmp")
        tmp.write_text(json.dumps(job, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(_path(job["id"]))


def update(job_id, **kw):
    with _lock:  # i testi IA in parallelo aggiornano l'avanzamento insieme
        job = get(job_id)
        job.update(kw, updated=time.time())
        _save(job)
    return job


def submit(site_id, kind, use_ai):
    job = {"id": uuid.uuid4().hex[:12], "site_id": site_id, "kind": kind, "use_ai": use_ai,
           "status": "in coda", "progress": "In attesa", "created": time.time(), "updated": time.time()}
    _save(job)
    _q.put(job["id"])
    return job


def for_site(site_id, limit=8):
    jobs = [json.loads(p.read_text(encoding="utf-8")) for p in DIR.glob("*.json")]
    return sorted((j for j in jobs if j["site_id"] == site_id), key=lambda j: j["created"], reverse=True)[:limit]


def start(run):
    """run(job, progress) -> risultato; eseguito da un unico thread di lavoro."""
    for p in sorted(DIR.glob("*.json"), key=lambda p: p.stat().st_mtime):  # riprende i lavori interrotti
        job = json.loads(p.read_text(encoding="utf-8"))
        if job["status"] not in DONE:
            update(job["id"], status="in coda", progress="Ripresa dopo il riavvio del PC")
            _q.put(job["id"])

    def worker():
        while True:
            job_id = _q.get()
            job = update(job_id, status="in corso", progress="Avvio", started=time.time())
            try:
                result = run(job, lambda msg: update(job_id, progress=msg))
                update(job_id, status="completata" if result.get("ok") else "errore", progress="", result=result,
                       finished=time.time())
            except Exception as e:
                update(job_id, status="errore", progress="", result={"ok": False, "error": str(e)},
                       trace=traceback.format_exc()[-2000:], finished=time.time())

    threading.Thread(target=worker, daemon=True, name="relazioni").start()
