"""Controllo foto e note: un modello con visione confronta le foto di ogni pianta con quanto registrato nella scheda.

Segnala solo incongruenze evidenti (difetti visibili non registrati, difetti registrati che la foto collegata non
mostra, foto in sezione sbagliata, foto inutilizzabili). Non modifica i dati e non fa diagnosi: gli avvisi finiscono
nel registro di revisione e nella scheda della pianta. I risultati restano in data/photocheck finché foto e scheda
non cambiano.
"""
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pillow_heif
from PIL import Image, ImageOps

pillow_heif.register_heif_opener()

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "photocheck"
ZONES = {"generale": "vista generale", "radici": "radici", "colletto": "colletto", "tronco": "fusto", "chioma": "chioma",
         "ambiente": "ambiente / manufatti"}
MAX_PHOTOS = 10
SYSTEM = ("Sei un dottore agronomo esperto di valutazione visiva degli alberi (V.T.A.). Controlli la coerenza tra foto e "
          "annotazioni di una scheda di rilievo. Sei prudente: segnali solo ciò che è chiaramente visibile; se una foto "
          "non permette di giudicare, non la segnali. Rispondi solo con il JSON richiesto.")


def _png(path, side=1024):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        im.thumbnail((side, side))
        b = io.BytesIO()
        im.convert("RGB").save(b, "JPEG", quality=82)
    return b.getvalue()


def _recorded(i):
    chips = i.get("chips", {})
    lines = []
    for z in ("radici", "colletto", "tronco", "chioma"):
        bits = chips.get(z, []) + ([i[z]] if i.get(z) else [])
        lines.append(f"- {ZONES[z]}: {'; '.join(bits) or 'nessuna annotazione'}")
    for e in i.get("evidences", []):
        lines.append(f"- criticità ({ZONES.get(e.get('zone'), e.get('zone'))}): {e.get('type') or 'tipo non indicato'}"
                     + (f", {e['fungus']}" if e.get("fungus") else "") + (f" – {e['notes']}" if e.get("notes") else ""))
    return "\n".join(lines)


def check_tree(tree, insp, files, disk):
    """Avvisi [{"livello", "testo"}] per una pianta; None se il controllo non è possibile."""
    import ai
    if not ai.available():
        return None
    i = insp["data"]
    photos = [f for f in files if f["data"].get("inspection_id") == insp["id"] and f["data"].get("kind") not in ("pdf", "audio")
              and f["id"] in disk][:MAX_PHOTOS]
    if not photos:
        return []
    key = hashlib.sha1(json.dumps([insp["updated_at"], [f["id"] for f in photos], [f["data"].get("zone") for f in photos],
                                   [f["data"].get("evidence_id") for f in photos]]).encode()).hexdigest()
    cache = CACHE / f"{insp['id']}.json"
    if cache.exists():
        old = json.loads(cache.read_text(encoding="utf-8"))
        if old.get("key") == key:
            return old["warnings"]
    evs = {e.get("id"): e for e in i.get("evidences", [])}
    labels = []
    for n, f in enumerate(photos, 1):
        d = f["data"]
        ev = evs.get(d.get("evidence_id"))
        labels.append(f"Foto {n}: sezione {ZONES.get(d.get('zone'), d.get('zone'))}"
                      + (f", collegata alla criticità '{ev.get('type')}'" if ev else "")
                      + (f", didascalia '{d['caption']}'" if d.get("caption") else ""))
    images = [_png(disk[f["id"]]) for f in photos]
    td = tree["data"]
    out = ai.chat(
        f"Pianta N° {td.get('number')}, specie {td.get('species') or 'non indicata'}.\n\nANNOTAZIONI DELLA SCHEDA:\n{_recorded(i)}"
        f"\n\nFOTO ALLEGATE (nell'ordine):\n" + "\n".join(labels) +
        "\n\nControlla: (1) difetti chiaramente visibili nelle foto ma assenti dalle annotazioni (es. carpofori, cavità, "
        "ferite, fessure, edera, secco evidente, legature); (2) criticità annotate che la foto collegata non mostra affatto; "
        "(3) foto assegnate a una sezione sbagliata (es. una foto della chioma nella sezione colletto); (4) foto sfocate, "
        "buie o che non inquadrano la pianta. Non fare diagnosi e non stimare classi di rischio.\n"
        'Rispondi solo con JSON: {"avvisi": [{"livello": "attenzione" oppure "info", "foto": numero o null, '
        '"testo": "avviso breve in italiano"}]}. Se è tutto coerente: {"avvisi": []}.',
        model_id=ai.reviewer_model() or None, system=SYSTEM, images=images, max_tokens=8000)
    data = ai._json(out) or {}
    warnings = [{"livello": w.get("livello", "info"),
                 "testo": (f"Foto {w['foto']}: " if w.get("foto") else "") + str(w.get("testo", "")).strip()}
                for w in data.get("avvisi", []) if w.get("testo")]
    CACHE.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"key": key, "warnings": warnings}, ensure_ascii=False), encoding="utf-8")
    return warnings


def check_site(ctx, progress=None):
    """{tree_id: [avvisi]} per tutte le piante del rilievo (in parallelo, al massimo 3 alla volta)."""
    todo = [(t, ctx["last"][t["id"]]) for t in ctx["trees"] if t["id"] in ctx["last"]]
    results, done = {}, [0]

    def one(item):
        t, insp = item
        try:
            results[t["id"]] = check_tree(t, insp, ctx["files"], ctx["disk"])
        except Exception as e:
            results[t["id"]] = [{"livello": "info", "testo": f"Controllo foto non riuscito: {e}"}]
        done[0] += 1
        if progress:
            progress(done[0], len(todo))

    with ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(one, todo))
    return results
