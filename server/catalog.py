"""Archivio foto leggibile: <archivio>/<Parco>/Pianta NNN - Specie/<data>/PNNN_01_colletto_Carpofori.jpg
Foto del parco senza pianta: <Parco>/Contesto/Contesto_01.jpg e <Parco>/Gruppo II° Faggi/Gruppo II°_01.jpg

Stessi nomi generati dall'app (web/naming.js). L'archivio è una copia: l'originale resta in data/files.
Se cambiano numero, specie o data la copia viene spostata; se la foto viene eliminata, viene rimossa.
"""
import json
import re
import shutil
from pathlib import Path

import exifgps

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"


def archive_dir():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    return Path(cfg.get("archivio_foto") or ROOT / "Archivio foto")


def clean(s):
    return re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", str(s or ""))).strip()


def tree_code(n):
    n = str(n or "")
    return n.zfill(3) if n.isdigit() else clean(n) or "X"


def group_label(g):
    return clean(f"Gruppo {g['data'].get('code') or g['data'].get('name') or ''}" if g else "Contesto")


def group_folder(g):
    return clean("Gruppo " + " ".join(x for x in (g["data"].get("code"), g["data"].get("name")) if x) if g else "Contesto")


def target_paths(docs):
    """file_id -> percorso relativo nell'archivio, per i file non eliminati."""
    by = {}
    for d in docs:
        by.setdefault(d["collection"], {})[d["id"]] = d
    sites, trees, insps = by.get("sites", {}), by.get("trees", {}), by.get("inspections", {})
    groups = {}
    site_files = {}  # foto del contesto e dei gruppi, senza pianta
    for f in by.get("files", {}).values():
        if f["deleted"]:
            continue
        if f["data"].get("tree_id"):
            groups.setdefault(f["data"].get("inspection_id"), []).append(f)
        elif f["data"].get("site_id"):
            site_files.setdefault(f["data"]["site_id"], []).append(f)
    out = {}
    plant_groups = {gid: g for gid, g in by.get("groups", {}).items() if not g["deleted"]}
    for site_id, files in site_files.items():
        site = sites.get(site_id)
        seen = {}
        for f in sorted(files, key=lambda f: f["data"].get("created_at", 0)):
            g = plant_groups.get(f["data"].get("group_id"))
            label, folder = group_label(g), group_folder(g)  # stessi nomi di web/naming.js
            seen[label] = seen.get(label, 0) + 1
            out[f["id"]] = Path(clean((site or {}).get("data", {}).get("name") or "Senza nome"), folder,
                                f"{label}_{seen[label]:02d}.{f['data'].get('ext') or 'jpg'}")
    for insp_id, files in groups.items():
        insp = insps.get(insp_id)
        tree = trees.get((insp or {}).get("data", {}).get("tree_id")) if insp else None
        if not tree:
            continue
        site = sites.get(tree["data"].get("site_id"))
        code = tree_code(tree["data"].get("number"))
        folder = Path(
            clean((site or {}).get("data", {}).get("name") or "Senza nome"),
            clean(f"Pianta {code} - {tree['data'].get('species') or 'specie da definire'}"),
            insp["data"].get("date") or "senza data",
        )
        ev_types = {e.get("id"): e.get("type") for e in insp["data"].get("evidences", [])}
        files.sort(key=lambda f: f["data"].get("created_at", 0))
        for i, f in enumerate(files, 1):
            ext = "pdf" if f["data"].get("kind") == "pdf" else f["data"].get("ext") or "jpg"
            parts = [f"P{code}", f"{i:02d}", f["data"].get("zone"), ev_types.get(f["data"].get("evidence_id"))]
            out[f["id"]] = folder / (clean("_".join(p for p in parts if p)) + "." + ext)
    return out


def refresh(con, files_dir: Path):
    con.execute("CREATE TABLE IF NOT EXISTS catalog (file_id TEXT PRIMARY KEY, path TEXT NOT NULL)")
    docs = [
        {"collection": r["collection"], "id": r["id"], "data": json.loads(r["data"]), "deleted": bool(r["deleted"])}
        for r in con.execute("SELECT collection, id, data, deleted FROM docs")
    ]
    base = archive_dir()
    wanted = target_paths(docs)
    known = {r["file_id"]: r["path"] for r in con.execute("SELECT file_id, path FROM catalog")}
    for file_id, old in known.items():
        if wanted.get(file_id) != Path(old):
            (base / old).unlink(missing_ok=True)
            con.execute("DELETE FROM catalog WHERE file_id=?", (file_id,))
            known_dir = (base / old).parent
            while known_dir != base and known_dir.exists() and not any(known_dir.iterdir()):
                known_dir.rmdir()
                known_dir = known_dir.parent
    meta = {d["id"]: d["data"] for d in docs if d["collection"] == "files"}
    for file_id, rel in wanted.items():
        src = next((p for p in files_dir.glob(f"{file_id}.*") if p.suffix != ".part"), None)
        if not src:
            continue  # foto non ancora arrivata dal telefono
        dst = base / rel
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            exifgps.archive_copy(src, dst, meta.get(file_id, {}))  # con posizione e data di scatto
            shutil.copystat(src, dst)
        con.execute("INSERT OR REPLACE INTO catalog(file_id, path) VALUES(?, ?)", (file_id, str(rel)))
