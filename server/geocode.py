"""Indirizzo dalla posizione (geocodifica inversa con OpenStreetMap Nominatim), per sito di indagine e preventivo.

Al servizio vanno solo le coordinate; le risposte restano in memoria per non ripetere le richieste (Nominatim chiede
al massimo una richiesta al secondo e un'intestazione che identifichi l'applicazione).
"""
import threading
import time

import requests

URL = "https://nominatim.openstreetmap.org/reverse"
HEADERS = {"User-Agent": "VTA-Rilievi/1.0 (app interna di uno studio agronomico)"}
_cache = {}
_lock = threading.Lock()
_last = [0.0]


def reverse(lat, lng):
    """{ok, address, comune, prov, cap} oppure {ok: False, error}."""
    key = (round(lat, 5), round(lng, 5))
    if key in _cache:
        return _cache[key]
    with _lock:  # una richiesta al secondo
        time.sleep(max(0, 1 - (time.time() - _last[0])))
        _last[0] = time.time()
        try:
            r = requests.get(URL, params={"lat": lat, "lon": lng, "format": "jsonv2", "addressdetails": 1, "zoom": 18,
                                          "accept-language": "it"}, headers=HEADERS, timeout=15)
            a = r.json().get("address", {}) if r.ok else None
        except (requests.RequestException, ValueError):
            a = None
    if not a:
        return {"ok": False, "error": "Indirizzo non trovato: il PC non raggiunge il servizio delle mappe."}
    road = a.get("road") or a.get("pedestrian") or a.get("footway") or a.get("square") or ""
    iso = a.get("ISO3166-2-lvl6", "")  # es. IT-VA
    out = {"ok": True, "address": f"{road}, {a['house_number']}" if road and a.get("house_number") else road,
           "comune": a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or "",
           "frazione": a.get("hamlet") or a.get("suburb") or "", "cap": a.get("postcode", ""),
           "prov": iso.split("-")[-1] if iso.startswith("IT-") else ""}
    _cache[key] = out
    return out


def postcode(street, city, prov=""):
    """CAP di un indirizzo (per l'indirizzo del committente preso dall'anagrafica, che non lo riporta)."""
    key = ("cap", street.lower(), city.lower())
    if key in _cache:
        return _cache[key]
    with _lock:
        time.sleep(max(0, 1 - (time.time() - _last[0])))
        _last[0] = time.time()
        try:
            r = requests.get("https://nominatim.openstreetmap.org/search", headers=HEADERS, timeout=15, params={
                "street": street, "city": city, "county": prov, "country": "Italia", "format": "jsonv2", "addressdetails": 1,
                "limit": 1})
            hits = r.json() if r.ok else []
        except (requests.RequestException, ValueError):
            hits = []
    cap = (hits[0].get("address", {}).get("postcode", "") if hits else "").split(";")[0]
    _cache[key] = cap
    return cap
