"""Riconoscimento della specie dalle foto: Pl@ntNet propone le specie probabili, l'IA indica i caratteri da verificare.

Pl@ntNet guarda solo le foto e non sa dove si trova la pianta: le specie vengono riordinate con le segnalazioni GBIF
(archivio pubblico delle osservazioni) entro 50 km dalla pianta e in Italia. Le specie mai segnalate in Italia finiscono
in fondo, senza sparire: le piante coltivate nei giardini sono poco segnalate, quindi è un indizio, non un divieto.

La chiave Pl@ntNet sta in env.txt, su una riga che termina con la parola "plant" (es. "2b10abc… plant"), oppure come
PLANTNET_API_KEY=…; non viene mai registrata. Le foto restano in memoria qualche minuto, il tempo di chiedere all'IA
i caratteri distintivi, poi vengono dimenticate. È solo un suggerimento: la specie la sceglie sempre il tecnico.
"""
import io
import json
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pillow_heif
import requests
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()

ROOT = Path(__file__).resolve().parent.parent
KEY_FILE = ROOT / "env.txt"
URL = "https://my-api.plantnet.org/v2/identify/all"
ORGANS = {"leaf", "flower", "fruit", "bark", "habit", "auto"}
ORGAN_IT = {"leaf": "foglia o aghi", "flower": "fiore", "fruit": "frutto o pigna", "bark": "corteccia",
            "habit": "portamento", "auto": "parte non indicata"}
MAX_IMAGES = 5  # limite di Pl@ntNet per richiesta
GBIF = "https://api.gbif.org/v1"
NEAR_KM = 50
RARE = 3  # meno segnalazioni in Italia: quasi certamente solo orti botanici o errori
SHOW = 6  # specie inviate all'IA per i caratteri da verificare
_gbif = {}  # (specie, luogo arrotondato) -> segnalazioni, per non ripetere le richieste
CACHE = ROOT / "data" / "gbif_cache.json"
GBIF_WAIT = 10  # secondi al massimo di attesa per le segnalazioni
_gbif_pool = ThreadPoolExecutor(max_workers=6)
KEEP = 600  # secondi in cui le foto restano disponibili per i caratteri dall'IA
_pending = {}
_lock = threading.Lock()

SYSTEM = ("Sei un dottore agronomo e botanico esperto di alberi ornamentali e forestali italiani. Aiuti un collega a "
          "confermare in campo la specie di un albero. Sei prudente: indichi caratteri osservabili da terra (foglie o aghi, "
          "corteccia, gemme, frutti, portamento) che distinguono le specie candidate, senza inventare. Rispondi solo con il "
          "JSON richiesto.")


def _key():
    if not KEY_FILE.exists():
        return ""
    for line in KEY_FILE.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line.upper().startswith("PLANTNET") and "=" in line:
            return line.split("=", 1)[1].strip().strip("\"'")
        if line.lower().endswith("plant"):
            return line[:-len("plant")].strip()
    return ""


def available():
    return bool(_key())


def _jpeg(data, side=1600):
    """Foto ridotta (anche HEIC dell'iPhone), raddrizzata secondo l'EXIF."""
    with Image.open(io.BytesIO(data)) as im:
        im = ImageOps.exif_transpose(im)
        im.thumbnail((side, side))
        b = io.BytesIO()
        im.convert("RGB").save(b, "JPEG", quality=85)
    return b.getvalue()


def _forget_old():
    now = time.time()
    for k in [k for k, v in _pending.items() if now - v["t"] > KEEP]:
        del _pending[k]


def _load_cache():
    """Segnalazioni già chieste a GBIF (data/gbif_cache.json): le specie già viste tornano subito."""
    if _gbif or not CACHE.exists():
        return
    try:
        _gbif.update({tuple(k): v for k, v in json.loads(CACHE.read_text(encoding="utf-8"))})
    except (OSError, ValueError):
        pass


def presence_all(cands, lat, lng, name="species"):
    """Segnalazioni per i candidati, aspettando GBIF al massimo GBIF_WAIT secondi: le risposte in ritardo finiscono
    comunque nella cache e serviranno la volta dopo."""
    futures = [_gbif_pool.submit(presence, c[name], lat, lng) for c in cands]
    end = time.time() + GBIF_WAIT
    for c, f in zip(cands, futures):
        try:
            c["presence"] = f.result(timeout=max(0, end - time.time()))
        except Exception:
            c["presence"] = None


def presence(species, lat=None, lng=None):
    """Segnalazioni GBIF della specie: {"italia": n, "zona": n entro NEAR_KM (None senza posizione)}; None se non si sa."""
    key = (species, round(lat, 1) if lat else None, round(lng, 1) if lng else None)
    _load_cache()
    if key in _gbif:
        return _gbif[key]

    def get(path, **params):  # un secondo tentativo: con molte richieste insieme GBIF a volte risponde in ritardo
        for n in range(2):
            try:
                r = requests.get(f"{GBIF}/{path}", params=params, timeout=15)
                if r.ok:
                    return r.json()
            except requests.RequestException:
                pass
            time.sleep(1 + n)
        raise ValueError("GBIF non risponde")
    try:
        m = get("species/match", name=species)
        if m.get("matchType") not in ("EXACT", "FUZZY") or m.get("rank") not in ("SPECIES", "SUBSPECIES", "VARIETY", "FORM"):
            return None  # nome non trovato o riconosciuto solo come genere: meglio non giudicare
        taxon = m.get("acceptedUsageKey") or m["usageKey"]  # i sinonimi (es. Camphora / Cinnamomum) contano come la specie accettata
        count = lambda **q: get("occurrence/search", taxonKey=taxon, limit=0, **q).get("count", 0)  # noqa: E731
        out = {"italia": count(country="IT"), "zona": count(geoDistance=f"{lat},{lng},{NEAR_KM}km") if lat and lng else None}
    except (ValueError, KeyError):
        return None
    with _lock:
        _gbif[key] = out
        try:
            CACHE.write_text(json.dumps([[list(k), v] for k, v in _gbif.items()]), encoding="utf-8")
        except OSError:
            pass
    return out


def _rank(c):
    """Prima le specie segnalate in zona, poi quelle segnalate in Italia, in fondo quelle mai segnalate in Italia."""
    p = c.get("presence")
    group = 1 if not p else 2 if p["italia"] < RARE else 0 if p.get("zona") else 1
    return group, -c["score"]


def identify(images, organs, lat=None, lng=None, place=""):
    """images: foto (bytes); organs: parte fotografata per ciascuna; lat, lng: posizione della pianta; place: comune.
    -> {ok, id, candidates, remaining} oppure {ok: False, error}."""
    images = [_jpeg(b) for b in images[:MAX_IMAGES]]
    organs = [(o if o in ORGANS else "auto") for o in organs[:len(images)]] + ["auto"] * (len(images) - len(organs))
    rid = uuid.uuid4().hex
    with _lock:
        _forget_old()
        _pending[rid] = {"t": time.time(), "images": images, "organs": organs, "candidates": [], "lat": lat, "lng": lng,
                         "place": place}
    if not available():
        return {"ok": True, "id": rid, "candidates": [], "error": "Chiave Pl@ntNet mancante in env.txt: solo proposta dell'IA."}
    try:
        r = requests.post(URL, params={"api-key": _key(), "lang": "it", "nb-results": 10, "include-related-images": "false"},
                          files=[("images", (f"foto{n}.jpg", b, "image/jpeg")) for n, b in enumerate(images)],
                          data={"organs": organs}, timeout=60)
    except requests.RequestException as e:
        return {"ok": True, "id": rid, "candidates": [], "error": f"Pl@ntNet non raggiungibile ({type(e).__name__})."}
    if r.status_code == 404:  # nessuna specie riconosciuta
        return {"ok": True, "id": rid, "candidates": [], "error": "Pl@ntNet non ha riconosciuto la specie da queste foto."}
    if r.status_code in (401, 403):
        return {"ok": True, "id": rid, "candidates": [], "error": "Chiave Pl@ntNet non valida o non autorizzata."}
    if r.status_code == 429:
        return {"ok": True, "id": rid, "candidates": [], "error": "Raggiunto il limite giornaliero di Pl@ntNet."}
    if not r.ok:
        return {"ok": True, "id": rid, "candidates": [], "error": f"Pl@ntNet ha risposto con errore {r.status_code}: {r.text[:200]}"}
    out = r.json()
    cands = []
    for res in out.get("results", [])[:10]:
        sp = res.get("species", {})
        cands.append({"species": sp.get("scientificNameWithoutAuthor", ""), "author": sp.get("scientificNameAuthorship", ""),
                      "common": (sp.get("commonNames") or [""])[0], "family": (sp.get("family") or {}).get("scientificNameWithoutAuthor", ""),
                      "score": round(float(res.get("score", 0)), 3)})
    presence_all(cands, lat, lng)
    cands.sort(key=_rank)
    with _lock:
        if rid in _pending:
            _pending[rid]["candidates"] = cands
    return {"ok": True, "id": rid, "candidates": cands, "remaining": out.get("remainingIdentificationRequests")}


def notes(rid, current=""):
    """Caratteri da verificare per le specie candidate (o, senza Pl@ntNet, una proposta dell'IA). current: specie già scritta."""
    import ai
    with _lock:
        req = _pending.get(rid)
    if not req:
        return {"ok": False, "error": "Foto non più disponibili: ripeti il riconoscimento."}
    if not ai.available():
        return {"ok": False, "error": "IA non configurata."}
    cands = req["candidates"][:SHOW]
    lat, lng = req.get("lat"), req.get("lng")
    where = ", ".join(x for x in (req.get("place"), f"coordinate {lat:.4f}, {lng:.4f}" if lat and lng else "") if x)

    def seen(p):
        if not p:
            return "segnalazioni non disponibili"
        return f"segnalazioni GBIF in Italia: {p['italia']}" + (f", entro {NEAR_KM} km: {p['zona']}" if p.get("zona") is not None else "")
    photos = "\n".join(f"Foto {n}: {ORGAN_IT.get(o, o)}" for n, o in enumerate(req["organs"], 1))
    if cands:
        task = ("Pl@ntNet propone queste specie (punteggio 0-1):\n"
                + "\n".join(f"- {c['species']} ({c['common'] or 'nome comune non indicato'}), punteggio {c['score']}, "
                            f"{seen(c.get('presence'))}" for c in cands)
                + "\n\nPer ciascuna specie dai un giudizio (probabile, possibile, da escludere) e indica in una frase i caratteri "
                  "visibili da controllare per confermarla o escluderla "
                  "rispetto alle altre. Pl@ntNet guarda solo le foto: tieni conto anche della località e della presenza della "
                  "specie in Italia, spontanea o coltivata in parchi e giardini (le piante coltivate sono poco segnalate, quindi "
                  "poche segnalazioni non bastano a escluderle). Se una specie è da escludere per le foto o perché non presente "
                  "in Italia, dillo. Se ritieni probabile una specie diversa (o una cultivar) non in elenco, aggiungila in \"altre\"; "
                  "se il tecnico ha già indicato una specie che non è in elenco, valutala sempre in \"altre\", in modo "
                  "indipendente, anche per escluderla.")
    else:
        task = ("Pl@ntNet non ha dato risultati. Proponi al massimo 3 specie probabili per la località, dalla più alla meno probabile, "
                "con la probabilità (alta, media, bassa) e i caratteri da controllare per confermarle.")
    text = ai.chat(
        f"Località della pianta: {where or 'non indicata'}, Italia.\nFoto allegate:\n{photos}\n" + (f"Specie indicata finora dal tecnico: {current}\n" if current else "") + f"\n{task}\n\n"
        'Rispondi solo con JSON: {"candidati": [{"specie": "Genere specie", "giudizio": "probabile|possibile|da escludere", '
        '"caratteri": "frase breve"}], '
        '"altre": [{"specie": "Genere specie", "nome_comune": "…", "probabilita": "alta|media|bassa", "caratteri": "frase breve"}], '
        '"nota": "eventuale avvertenza breve sul riconoscimento (cosa fotografare o controllare), oppure stringa vuota"}. '
        "Non dare indicazioni su stato di salute, difetti o interventi: solo il riconoscimento della specie.",
        model_id=ai.reviewer_model() or None, system=SYSTEM, images=req["images"], max_tokens=6000, timeout=180, attempts=2)
    data = ai._json(text) or {}
    names = {c["species"].lower() for c in cands}
    judged = [c for c in data.get("candidati", []) if str(c.get("specie", "")).lower() in names]
    others = [o for o in data.get("altre", []) if o.get("specie")]
    # specie giudicate dall'IA ma non proposte da Pl@ntNet (es. quella già scritta dal tecnico): diventano proposte dell'IA
    known = {o["specie"].lower() for o in others}
    others += [{**c, "probabilita": {"probabile": "alta", "possibile": "media"}.get(c.get("giudizio"), "bassa")}
               for c in data.get("candidati", []) if c.get("specie") and c not in judged and c["specie"].lower() not in known]
    presence_all(others, lat, lng, name="specie")
    return {"ok": True, "candidati": judged, "altre": others, "nota": data.get("nota", "")}
