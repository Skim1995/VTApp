import * as db from './db.js';
import {
  SPECIES, CHIPS, ZONES, HEIGHT_CLASSES, CPC, CPC_RECHECK, IMPACT, SYNTHESIS, CADENCE, EXPOSURE, SEVERITY,
  CRITICITA_ZONES,
  VIGOR, FOLIAGE, DENSITY, STAGE, WIND, POSITION, GROUP_POSITION, ACOUSTIC, ACCESS, FUNGI, CRITICITA, DECAY_OF, ZONE_LABELS, ORGANS,
  impactLevel, risk, seasons, diameter, diamFromCirc, tLimit,
} from './vocab.js';
import { photoNames, sitePhotoNames, folderName } from './naming.js';
import { withPlace } from './exif.js';

const main = document.getElementById('main');
const statusEl = document.getElementById('sync');

const uuid = () => (crypto.randomUUID ? crypto.randomUUID()
  : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === 'x' ? r : (r & 3) | 8).toString(16);
  }));
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const today = () => new Date().toISOString().slice(0, 10);
const fmtDate = (s) => (s ? s.split('-').reverse().join('/') : '');
const num = (s) => parseFloat(String(s ?? '').replace(',', '.')) || 0;
const byNumber = (a, b) => (parseFloat(a.data.number) || 0) - (parseFloat(b.data.number) || 0) || String(a.data.number).localeCompare(String(b.data.number));

// ---------------------------------------------------------------- sincronizzazione

let syncing = false;
let syncAgain = false;

async function updateStatus(state) {
  const pending = (await db.dirtyDocs()).length + (await db.pendingBlobs()).length;
  const online = navigator.onLine && state !== 'offline';
  statusEl.className = 'sync ' + (state === 'busy' ? 'busy' : !online ? 'off' : pending ? 'wait' : 'ok');
  statusEl.textContent = state === 'busy' ? 'Sincronizzo…'
    : !online ? `Offline${pending ? ` · ${pending} da inviare` : ''}`
      : pending ? `${pending} da inviare` : 'Sincronizzato';
}

async function sync() {
  if (syncing) { syncAgain = true; return; }
  syncing = true;
  await updateStatus('busy');
  let state = 'ok';
  try {
    const lastRev = (await db.meta('lastRev')) || 0;
    const dirty = await db.dirtyDocs();
    const res = await fetch('api/sync', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lastRev, docs: dirty.map(({ dirty: _, ...d }) => d) }),
    });
    if (!res.ok) throw new Error(res.status);
    const out = await res.json();
    await db.markClean(dirty);
    let changed = false;
    for (const d of out.docs) changed = (await db.applyRemote(d)) || changed;
    await db.meta('lastRev', out.rev);
    for (const b of await db.pendingBlobs()) {
      const fd = new FormData();
      fd.append('file', b.blob, b.id);
      const r = await fetch(`api/files/${b.id}`, { method: 'PUT', body: fd });
      if (!r.ok) throw new Error(r.status);
      await db.markUploaded(b.id);
    }
    if (changed && lastRev > 0 && !document.activeElement?.matches('input,textarea,select')) route();
  } catch (e) {
    state = 'offline';
  }
  syncing = false;
  await updateStatus(state);
  if (syncAgain) { syncAgain = false; sync(); }
}

let syncTimer;
function scheduleSync() {
  clearTimeout(syncTimer);
  syncTimer = setTimeout(sync, 4000); // i dati sono già salvati sul telefono: si invia a raffiche, non a ogni tasto
  updateStatus();
}

// ---------------------------------------------------------------- salvataggio

const pendingSaves = new Map();
function save(collection, doc) {
  clearTimeout(pendingSaves.get(doc.id)?.timer);
  const run = async () => {
    pendingSaves.delete(doc.id);
    await db.put(collection, doc.id, doc.data);
    flash('Salvato');
    scheduleSync();
  };
  pendingSaves.set(doc.id, { run, timer: setTimeout(run, 400) });
}

// Scrive subito le modifiche in attesa, così una nuova lettura dal database le trova.
async function flushSaves() {
  for (const { run, timer } of [...pendingSaves.values()]) {
    clearTimeout(timer);
    await run();
  }
}

async function create(collection, data) {
  const doc = await db.put(collection, uuid(), data);
  scheduleSync();
  return doc;
}

let flashTimer;
function flash(msg) {
  const el = document.getElementById('flash');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => el.classList.remove('show'), 900);
}

// ---------------------------------------------------------------- tecnico e lavoro in squadra

const pref = (k, v) => {
  try {
    if (v === undefined) return localStorage.getItem(k) || '';
    localStorage.setItem(k, v);
  } catch (e) { /* memoria locale non disponibile: si usa il valore predefinito */ }
  return v;
};
const tech = () => pref('vta-tecnico');

// Intervallo di numeri del tecnico di questo telefono, se nel parco è impostato il lavoro in squadra.
function myRange(site) {
  const team = (site?.data.team || []).filter((m) => m.name && num(m.from)).sort((a, b) => num(a.from) - num(b.from));
  const me = team.findIndex((m) => m.name.trim().toLowerCase() === tech().trim().toLowerCase());
  if (me < 0) return null;
  return [num(team[me].from), team[me + 1] ? num(team[me + 1].from) - 1 : Infinity];
}

// Numero della prossima pianta: in squadra ognuno numera nel suo intervallo (es. 1-99 e 100-199),
// così due telefoni senza rete non danno lo stesso numero a due piante.
function nextNumber(site, trees) {
  const nums = trees.map((t) => parseInt(t.data.number, 10) || 0);
  const r = myRange(site);
  if (!r) return Math.max(0, ...nums) + 1;
  const mine = nums.filter((n) => n >= r[0] && n <= r[1]);
  return mine.length ? Math.max(...mine) + 1 : r[0];
}

async function newTree(siteId, extra = {}) {
  const [site, trees] = await Promise.all([db.get(siteId), db.all('trees')]);
  if (site?.data.team?.length && !myRange(site)) {
    const n = prompt(`Lavoro in squadra: scrivi il tuo nome come nei dati del parco (${site.data.team.map((m) => m.name).filter(Boolean).join(', ')})`, tech());
    if (n) pref('vta-tecnico', n.trim());
  }
  return create('trees', {
    site_id: siteId, number: String(nextNumber(site, trees.filter((t) => t.data.site_id === siteId))),
    created_at: Date.now(), created_by: tech(), ...extra,
  });
}

// ---------------------------------------------------------------- copia di una scheda

// Si copiano solo le informazioni nei campi ancora vuoti: mai foto, posizione, misure della singola pianta,
// criticità (hanno le loro foto) e prove strumentali.
const COPY_SKIP = new Set(['tree_id', 'site_id', 'date', 'evidences', 'instr_rows', 'diam_130', 'diam_base', 'diam_130_auto',
  'diam_base_auto', 'circ_1m', 'circ_colletto', 'height', 'lean_deg', 'lean_dir', 'lean_az', 'instrumental', 'instrument',
  'instrumental_result', 'memo', 'voice_notes', 'works_before', 'copied_from']);
const isEmpty = (v) => v === undefined || v === null || v === '' || (Array.isArray(v) && !v.length);

async function copyInto(src, dstTree, dstInsp) {
  const s0 = lastInspections((await db.all('inspections')).filter((i) => i.data.tree_id === src.id))[src.id]?.data || {};
  for (const k of ['species', 'common', 'group_id', 'crown_type']) {
    if (isEmpty(dstTree.data[k]) && !isEmpty(src.data[k])) dstTree.data[k] = src.data[k];
  }
  const d = dstInsp.data;
  d.chips ||= {};
  for (const [store, list] of Object.entries(s0.chips || {})) if (isEmpty(d.chips[store]) && list.length) d.chips[store] = [...list];
  for (const [k, v] of Object.entries(s0)) {
    if (k !== 'chips' && !COPY_SKIP.has(k) && isEmpty(d[k]) && !isEmpty(v)) d[k] = structuredClone(v);
  }
  d.copied_from = src.data.number;
  await db.put('trees', dstTree.id, dstTree.data);
  await db.put('inspections', dstInsp.id, d);
  scheduleSync();
}

// ---------------------------------------------------------------- foto e allegati

const EXT = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/heic': 'heic', 'image/heif': 'heic', 'application/pdf': 'pdf', 'audio/wav': 'wav' };

// Miniatura per le griglie; l'originale a piena risoluzione resta intatto.
async function thumbnail(file, max = 480) {
  try {
    const bmp = await createImageBitmap(file);
    const k = Math.min(1, max / Math.max(bmp.width, bmp.height));
    const c = document.createElement('canvas');
    c.width = Math.round(bmp.width * k);
    c.height = Math.round(bmp.height * k);
    c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height);
    bmp.close?.();
    return await new Promise((res) => c.toBlob(res, 'image/jpeg', 0.8));
  } catch (e) {
    return null;
  }
}

// Posizione al momento dello scatto, se il GPS risponde subito (non blocca la foto).
const quickPosition = () => new Promise((res) => {
  if (!navigator.geolocation) { res(null); return; }
  const t = setTimeout(() => res(null), 3000);
  navigator.geolocation.getCurrentPosition(
    (p) => { clearTimeout(t); res({ lat: p.coords.latitude, lng: p.coords.longitude, acc: Math.round(p.coords.accuracy) }); },
    () => { clearTimeout(t); res(null); },
    { maximumAge: 120000, timeout: 3000 },
  );
});

let pickFrom = ''; // 'camera' | 'gallery': da dove arrivano le foto che addFiles sta salvando
async function addFiles(files, meta) {
  const pos = await quickPosition();
  const ids = [];
  for (const f of files) {
    const isPdf = f.type === 'application/pdf';
    const id = uuid();
    // Originale com'è: stessa risoluzione e dati di scatto della Fotocamera.
    await db.putBlob(id, new Blob([f], { type: f.type || 'image/jpeg' }));
    if (!isPdf) {
      const t = await thumbnail(f);
      if (t) await db.putBlob(`${id}_t`, t, true);
    }
    await db.put('files', id, {
      ...meta, kind: isPdf ? 'pdf' : meta.kind, ext: EXT[f.type] || 'jpg', name: f.name, size: f.size,
      ...(pickFrom === 'gallery' ? { from_gallery: true } : {}), // posizione dell'app = dove si carica, non dove è stata scattata
      created_at: Date.now() + ids.length, caption: meta.caption || '',
      ...(pos ? { lat: pos.lat, lng: pos.lng, gps_acc: pos.acc } : {}),
    });
    ids.push(id);
  }
  pickFrom = '';
  flash(`${ids.length} file salvati`);
  scheduleSync();
  return ids;
}

const urls = new Map();
async function fileBlob(id) {
  const b = await db.getBlob(id);
  if (b) return b.blob;
  const r = await fetch(`api/files/${id}`);
  if (!r.ok) throw new Error('file non disponibile');
  const blob = await r.blob();
  await db.putBlob(id, blob);
  await db.markUploaded(id);
  return blob;
}
async function fileUrl(id, thumb) {
  const key = thumb ? `${id}_t` : id;
  if (urls.has(key)) return urls.get(key);
  // Senza miniatura sul telefono si usa quella del PC: decodificare l'originale da 12 Mpx per una casella consuma batteria.
  const b = thumb ? (await db.getBlob(key) || (!navigator.onLine && await db.getBlob(id))) : await db.getBlob(id);
  const u = b ? URL.createObjectURL(b.blob) : `api/files/${id}${thumb ? '?thumb=1' : ''}`;
  urls.set(key, u);
  return u;
}

async function fillThumbs(root = main) {
  for (const img of root.querySelectorAll('img[data-file]')) img.src = await fileUrl(img.dataset.file, img.dataset.full === undefined);
}

// Salvataggio nel rullino/File dell'iPhone tramite il pannello Condividi, con i nomi catalogati.
// iOS apre il pannello solo subito dopo un tocco: le foto vengono preparate prima (collectPhotos)
// e il tocco successivo chiama shareFiles senza attese.
let readyFiles = [];
const IS_ANDROID = /Android/i.test(navigator.userAgent);

function downloadPhotos(files) {
  files.forEach((f, n) => setTimeout(() => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(f);
    a.download = f.name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }, n * 400));
  if (files.length) flash('Foto salvata anche nel telefono (Download)');
}

function shareFiles() {
  const files = readyFiles;
  document.getElementById('savebar').hidden = true;
  if (!files.length) { alert('Nessuna foto da salvare.'); return; }
  if (!navigator.canShare?.({ files })) { alert('Il salvataggio sul telefono non è supportato da questo browser.'); return; }
  navigator.share({ files }).catch(() => { /* annullato dall'utente */ });
}

let saveBarTimer;
async function offerSave(collect, label) {
  const bar = document.getElementById('savebar');
  bar.innerHTML = '<span>Preparo le foto…</span>';
  bar.hidden = false;
  clearTimeout(saveBarTimer);
  readyFiles = await collect();
  bar.innerHTML = `<span>${esc(label)}</span>
    <button class="primary small" data-act="share-ready">Salva ${readyFiles.length > 1 ? `${readyFiles.length} foto` : 'foto'} nel rullino</button>
    <button class="link small" data-act="close-savebar">✕</button>`;
  saveBarTimer = setTimeout(() => { bar.hidden = true; }, 15000);
}

// Foto con posizione e ora dello scatto nei metadati, così nell'app Foto si ritrovano sulla mappa e per luogo.
// Le foto scelte dalla galleria restano come sono: la posizione dell'app sarebbe quella del caricamento.
async function placedBlob(f) {
  const blob = await fileBlob(f.id);
  if (!blob || f.data.from_gallery) return blob;
  try {
    return await withPlace(blob, { lat: f.data.lat, lng: f.data.lng, acc: f.data.gps_acc, time: f.data.created_at });
  } catch (e) {
    return blob; // in caso di JPEG insolito si salva la foto originale
  }
}

async function collectPhotos(treeIds, onlyIds) {
  const [trees, insps, files] = await Promise.all([db.all('trees'), db.all('inspections'), db.all('files')]);
  const out = [];
  for (const tid of treeIds) {
    const tree = trees.find((t) => t.id === tid);
    for (const insp of insps.filter((i) => i.data.tree_id === tid)) {
      const list = files.filter((f) => f.data.inspection_id === insp.id);
      const names = photoNames(list, tree, insp);
      for (const f of list) {
        if (f.data.kind === 'pdf' || f.data.kind === 'audio' || (onlyIds && !onlyIds.includes(f.id))) continue;
        const blob = await placedBlob(f);
        out.push(new File([blob], names[f.id], { type: blob.type || 'image/jpeg' }));
      }
    }
  }
  return out;
}

// Foto del contesto e dei gruppi (non legate a una pianta).
async function collectSitePhotos(siteId, onlyIds) {
  const [files, groups] = await Promise.all([db.all('files'), db.all('groups')]);
  const list = files.filter((f) => f.data.site_id === siteId && !f.data.tree_id);
  const names = sitePhotoNames(list, groups);
  const out = [];
  for (const f of list) {
    if (onlyIds && !onlyIds.includes(f.id)) continue;
    const blob = await placedBlob(f);
    out.push(new File([blob], names[f.id], { type: blob.type || 'image/jpeg' }));
  }
  return out;
}

// ---------------------------------------------------------------- GPS e mappa

let leafletP;
function loadLeaflet() {
  leafletP ||= new Promise((res, rej) => {
    const l = document.createElement('link');
    l.rel = 'stylesheet';
    l.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
    document.head.append(l);
    const s = document.createElement('script');
    s.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
    s.onload = () => res(window.L);
    s.onerror = () => { leafletP = null; rej(new Error('mappa non disponibile')); };
    document.head.append(s);
  });
  return leafletP;
}

function satellite(L, map) {
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 21, maxNativeZoom: 19, attribution: 'Esri World Imagery',
  }).addTo(map);
}

const CPC_COLORS = { A: '#2e7d32', B: '#7cb342', C: '#f9a825', 'C/D': '#ef6c00', D: '#c62828' };

function treeIcon(L, number, cpc, incomplete) {
  return L.divIcon({
    className: `pin${incomplete ? ' miss' : ''}`,
    html: `<span style="background:${CPC_COLORS[cpc] || '#546e7a'}">${esc(number)}</span>`,
    iconSize: [30, 30], iconAnchor: [15, 15],
  });
}

// Posizione mediata: le letture si raccolgono per un massimo di 60 s (si può salvare prima) e si fa la media pesata
// sulla precisione dichiarata, scartando quelle molto peggiori della migliore. Da fermi l'errore casuale cala; lo
// spostamento dovuto ai rimbalzi del segnale sotto chioma no: per quello servono il punto a distanza o la planimetria.
// sel: pulsante che mostra l'avanzamento (si cerca a ogni secondo: la pagina può essere ridisegnata nel frattempo).
let gps = null;
function gpsAverage(sel, label, onDone) {
  if (gps) { gps.finish(); return; }
  if (!navigator.geolocation) { alert('GPS non disponibile: apri l\'app dall\'indirizzo https.'); return; }
  const reads = [];
  const t0 = Date.now();
  const btn = () => main.querySelector(sel);
  const result = () => {
    if (!reads.length) return null;
    const best = Math.min(...reads.map((r) => r.acc));
    const used = reads.filter((r) => r.acc <= Math.max(best * 2, best + 5));
    const w = used.map((r) => 1 / (r.acc * r.acc));
    const sw = w.reduce((x, y) => x + y, 0);
    const accs = used.map((r) => r.acc).sort((x, y) => x - y);
    return {
      lat: used.reduce((x, r, k) => x + r.lat * w[k], 0) / sw,
      lng: used.reduce((x, r, k) => x + r.lng * w[k], 0) / sw,
      acc: Math.round(accs[Math.floor(accs.length / 2)]), // precisione tipica delle letture usate, non un errore garantito
      n: used.length,
    };
  };
  const show = () => {
    const r = result();
    const sec = Math.round((Date.now() - t0) / 1000);
    const b = btn();
    if (b) b.textContent = r ? `${label}: ${r.n} letture, ±${r.acc} m · ${sec} s (tocca per salvare)` : `${label}: attendo il segnale… ${sec} s`;
    if (Date.now() - t0 > 60000) gps?.finish();
  };
  const finish = () => {
    navigator.geolocation.clearWatch(gps.watch);
    clearInterval(gps.tick);
    gps = null;
    const r = result();
    if (r) onDone(r);
    else if (btn()) btn().textContent = 'Nessuna posizione: riprova all\'aperto';
  };
  gps = {
    finish, hash: location.hash, tick: setInterval(show, 1000),
    watch: navigator.geolocation.watchPosition((pos) => {
      reads.push({ lat: pos.coords.latitude, lng: pos.coords.longitude, acc: Math.max(1, pos.coords.accuracy) });
    }, (e) => {
      navigator.geolocation.clearWatch(gps?.watch);
      clearInterval(gps?.tick);
      gps = null;
      if (btn()) btn().textContent = `Errore GPS: ${e.message}`;
    }, { enableHighAccuracy: true, maximumAge: 0, timeout: 60000 }),
  };
  show();
}

function captureGps(tree) {
  gpsAverage('[data-act="gps"]', 'Rilevamento', async (r) => {
    const t = current.tree?.id === tree.id ? current.tree : await db.get(tree.id);
    Object.assign(t.data, { lat: r.lat, lng: r.lng, gps_acc: r.acc, gps_n: r.n, gps_at: Date.now(), gps_method: 'media' });
    delete t.data.gps_from;
    save('trees', t);
    route();
  });
}
function stopGps() {
  if (gps) { navigator.geolocation.clearWatch(gps.watch); clearInterval(gps.tick); }
  gps = null;
}

// Punto a distanza: sotto chioma il GPS sbaglia molto, quindi si rileva da un punto libero vicino e si aggiungono
// direzione (bussola) e distanza dal tronco. offset = { treeId, from, bearing, dist }.
let offset = null;
const R_EARTH = 6378137;
function destination(from, bearing, dist) {
  const b = bearing * Math.PI / 180;
  return {
    lat: from.lat + (dist * Math.cos(b)) / R_EARTH * 180 / Math.PI,
    lng: from.lng + (dist * Math.sin(b)) / (R_EARTH * Math.cos(from.lat * Math.PI / 180)) * 180 / Math.PI,
  };
}

function offsetPanel(o) {
  return `<div class="offset">
      <p class="hint">Mettiti in un punto libero, fuori dalla chioma, da cui vedi il tronco (meglio 5-15 m): il GPS lì è più
        preciso, e la posizione della pianta si calcola con direzione e distanza.</p>
      <ol>
        <li>${o.from ? `✅ La tua posizione: ±${o.from.acc} m (${o.from.n} letture) ` : ''}
          <button class="secondary small" data-act="off-gps">📍 ${o.from ? 'Rileva di nuovo' : 'Rileva la mia posizione'}</button></li>
        <li>${o.bearing != null ? `✅ Direzione del tronco: ${o.bearing}° (${sector(o.bearing)}) ` : ''}
          <button class="secondary small" data-act="off-aim">🧭 Punta l'iPhone verso il tronco</button></li>
        <li>${field('Distanza dal tronco [m]', `<input id="off-dist" inputmode="decimal" value="${esc(o.dist || '')}" placeholder="a passi o con il distanziometro">`)}</li>
      </ol>
      <div class="row"><button class="primary small" data-act="off-save"${o.from && o.bearing != null ? '' : ' disabled'}>Calcola e salva la posizione</button>
        <button class="link small" data-act="off-cancel">Annulla</button></div>
    </div>`;
}

// ---------------------------------------------------------------- mappa a schermo intero
// mapFull = pagina (hash) in cui la mappa è a schermo intero: resta tale anche se la pagina si ridisegna.
let mapFull = null;
let curMap = null;
const mapFullBtn = () => `<button class="secondary small map-full-btn" data-act="map-full">${mapFull === location.hash ? '✕ Esci dallo schermo intero' : '⛶ Schermo intero'}</button>`;

// ---------------------------------------------------------------- sensori iPhone (inclinometro e bussola)

const SECTORS = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'];
const sector = (deg) => SECTORS[Math.round(((deg % 360) + 360) % 360 / 45) % 8];

const SENSOR_HELP = {
  lean: 'Appoggia il bordo lungo dell\'iPhone al tronco, in verticale, sul lato verso cui pende. Attendi che il valore sia stabile e tocca Acquisisci.',
  lean_dir: 'Tieni l\'iPhone in piano e punta il lato superiore nella direzione verso cui pende l\'albero.',
  aim: 'Tieni l\'iPhone in piano davanti a te e punta il lato superiore verso il centro del tronco. Stai lontano da auto, recinzioni e pali metallici.',
  exposure: 'Mettiti davanti al difetto guardando il tronco e punta l\'iPhone, in piano, verso il tronco: l\'esposizione del difetto è calcolata al contrario.',
  row: 'Mettiti davanti al punto di sondaggio guardando il tronco e punta l\'iPhone, in piano, verso il tronco.',
};

// iOS concede movimento e orientamento solo dopo un tocco dell'utente e su https.
async function askSensors() {
  try {
    for (const Ev of [window.DeviceMotionEvent, window.DeviceOrientationEvent]) {
      if (typeof Ev?.requestPermission === 'function' && (await Ev.requestPermission()) !== 'granted') throw new Error();
    }
    return true;
  } catch (e) {
    alert('Consenti l\'accesso a "Movimento e orientamento" (serve l\'app aperta dall\'indirizzo https).');
    return false;
  }
}

function measure(mode, onValue) {
  const ov = document.getElementById('sensor');
  const samples = [];
  let value = null;
  let acc = null;
  const isTilt = mode === 'lean';
  const onMotion = (e) => {
    const g = e.accelerationIncludingGravity;
    if (!g || g.y == null) return;
    const n = Math.hypot(g.x, g.y, g.z);
    if (!n) return;
    samples.push(Math.acos(Math.min(1, Math.abs(g.y) / n)) * 180 / Math.PI);
    if (samples.length > 20) samples.shift();
    value = samples.reduce((a, b) => a + b, 0) / samples.length;
    show();
  };
  const onOrient = (e) => {
    const h = e.webkitCompassHeading ?? (e.absolute && e.alpha != null ? 360 - e.alpha : null);
    if (h == null) return;
    acc = e.webkitCompassAccuracy;
    samples.push(h * Math.PI / 180);
    if (samples.length > 15) samples.shift();
    const s = samples.reduce((a, r) => a + Math.sin(r), 0);
    const c = samples.reduce((a, r) => a + Math.cos(r), 0);
    let deg = Math.atan2(s, c) * 180 / Math.PI;
    if (mode === 'exposure' || mode === 'row') deg += 180;
    value = ((deg % 360) + 360) % 360;
    show();
  };
  const evName = isTilt ? 'devicemotion' : (('ondeviceorientationabsolute' in window) && !('webkitCompassHeading' in DeviceOrientationEvent.prototype) ? 'deviceorientationabsolute' : 'deviceorientation');
  const handler = isTilt ? onMotion : onOrient;
  const close = () => { window.removeEventListener(evName, handler); ov.hidden = true; clearTimeout(noData); };
  function show() {
    ov.querySelector('.big-value').textContent = value == null ? '…'
      : isTilt ? `${Math.round(value)}°` : `${sector(value)} · ${Math.round(value)}°`;
    ov.querySelector('.acc').textContent = acc > 0 ? `precisione bussola ±${Math.round(acc)}°${acc > 20 ? ' – allontanati da metalli o auto' : ''}` : '';
  }
  ov.innerHTML = `<div class="sensor-box">
      <p>${SENSOR_HELP[mode]}</p>
      <div class="big-value">…</div><p class="acc hint"></p>
      <div class="row"><button class="secondary" data-s="cancel">Annulla</button><button class="primary" data-s="ok">Acquisisci</button></div>
    </div>`;
  ov.hidden = false;
  ov.onclick = (e) => {
    const b = e.target.closest('[data-s]');
    if (!b) return;
    if (b.dataset.s === 'ok' && value != null) onValue(isTilt ? Math.round(value) : { deg: Math.round(value), sector: sector(value) });
    close();
  };
  window.addEventListener(evName, handler);
  const noData = setTimeout(() => { if (value == null) ov.querySelector('.big-value').textContent = 'Sensori non disponibili'; }, 2500);
}

// ---------------------------------------------------------------- campi
// data-t indica dove scrivere: site | tree | insp | ev:<id> (evidenza) | row:<id> (misura strumentale)

let current = {};

function target(t) {
  if (t === 'site') return { doc: current.site, coll: 'sites', obj: current.site.data };
  if (t === 'quote') return { doc: current.quote, coll: 'quotes', obj: current.quote.data };
  if (t === 'tree') return { doc: current.tree, coll: 'trees', obj: current.tree.data };
  const insp = { doc: current.insp, coll: 'inspections' };
  if (t.startsWith('ev:')) return { ...insp, obj: current.insp.data.evidences.find((e) => e.id === t.slice(3)) };
  if (t.startsWith('row:')) return { ...insp, obj: current.insp.data.instr_rows.find((r) => r.id === t.slice(4)) };
  return { ...insp, obj: current.insp.data };
}

const opt = (v, cur, label = v) => `<option value="${esc(v)}"${String(v) === String(cur ?? '') ? ' selected' : ''}>${esc(label)}</option>`;
const field = (label, input, cls = '') => `<label class="f ${cls}"><span>${label}</span>${input}</label>`;
const text = (t, k, val, attrs = '') => `<input data-t="${t}" data-k="${k}" value="${esc(val)}" ${attrs}>`;
const area = (t, k, val, rows = 3, ph = '') => `<textarea data-t="${t}" data-k="${k}" rows="${rows}" placeholder="${esc(ph)}">${esc(val)}</textarea>`;
const select = (t, k, val, options) => `<select data-t="${t}" data-k="${k}">${opt('', val, '—')}${options.map((o) => (Array.isArray(o) ? opt(o[0], val, o[1]) : opt(o, val))).join('')}</select>`;
const seg = (t, k, val, options) => `<div class="seg">${options.map((o) => {
  const [v, l] = Array.isArray(o) ? o : [o, o];
  return `<button type="button" data-seg="${t}" data-k="${k}" data-v="${esc(v)}" class="${String(val) === String(v) ? 'on' : ''}">${esc(l)}</button>`;
}).join('')}</div>`;
// Voci rapide più usate per prime (quelle di questo parco contano di più); "Altro" resta in fondo.
// Il conteggio si rifà entrando nel parco, non a ogni tocco: le voci non si spostano mentre si compila.
let chipFreq = {};
let chipFreqSite = null;
async function loadChipFreq(siteId) {
  const [insps, sites] = await Promise.all([db.all('inspections'), db.all('sites')]);
  const f = {};
  const add = (ch, w) => {
    for (const [store, list] of Object.entries(ch || {})) {
      const name = /^int\d$/.test(store) ? 'interventi' : store;
      for (const c of list) f[`${name}|${c}`] = (f[`${name}|${c}`] || 0) + w;
    }
  };
  for (const i of insps) add(i.data.chips, i.data.site_id === siteId ? 3 : 1);
  for (const x of sites) add(x.data.chips, 1);
  chipFreq = f;
  chipFreqSite = siteId;
}
const ordered = (list) => CHIPS[list].map((c, n) => [c, n])
  .sort((a, b) => (a[0] === 'Altro') - (b[0] === 'Altro') || (chipFreq[`${list}|${b[0]}`] || 0) - (chipFreq[`${list}|${a[0]}`] || 0) || a[1] - b[1])
  .map(([c]) => c);

// t: dove salvare le voci (insp = valutazione, site = parco), in obj.chips[store].
const chips = (list, store, selected = [], t = 'insp') => `<div class="chips">${ordered(list).map((c) => `<button type="button" data-chip="${store}" data-ct="${t}" data-v="${esc(c)}" class="${(selected || []).includes(c) ? 'on' : ''}">${esc(c)}</button>`).join('')}</div>`;
// Voce "Altro": campo di testo che compare solo quando la voce è selezionata.
const otherField = (store, k, val, selected = []) => `<div data-other="${store}"${(selected || []).includes('Altro') ? '' : ' hidden'}>${field('Altro (specificare)', text('insp', k, val))}</div>`;

// Come WhatsApp: scatta con la fotocamera oppure scegli dalla galleria (anche più foto).
// scope: '' = foto della pianta aperta, 'site' = contesto del parco, <id gruppo> = gruppo di piante.
const photoButtons = (zone, ev = '', scope = '') => `<span class="pbtns">
    <label class="cam" title="Scatta">📷<input type="file" accept="image/*" capture="environment" data-photo="${zone}" data-ev="${ev}" data-scope="${scope}" hidden></label>
    <label class="cam" title="Galleria">🖼️<input type="file" accept="image/*" multiple data-photo="${zone}" data-ev="${ev}" data-scope="${scope}" hidden></label>
  </span>`;
const thumbsOf = (list, names = {}) => (list.length ? `<div class="thumbs">${list.map((f) => (f.data.kind === 'pdf'
  ? `<a class="pdf" href="api/files/${f.id}" target="_blank">PDF<br><small>${esc(f.data.name)}</small></a>`
  : `<figure><img data-file="${f.id}" data-view="${f.id}" alt=""><figcaption>${esc(f.data.caption || names[f.id] || '')}</figcaption></figure>`)).join('')}</div>` : '');

function header(title, back) {
  document.getElementById('title').textContent = title;
  const b = document.getElementById('back');
  b.hidden = !back;
  b.onclick = () => { location.hash = back; };
}

// ---------------------------------------------------------------- calcoli

function missing(tree, insp, files) {
  const t = tree.data;
  const i = insp?.data || {};
  const m = [];
  if (!t.species) m.push('specie');
  if (!t.lat) m.push('GPS');
  if (!files.some((f) => f.data.inspection_id === insp?.id && f.data.zone === 'generale')) m.push('foto generale');
  if (!i.diam_130 && !i.circ_1m) m.push('diametro');
  if (!i.height && !i.height_class) m.push('altezza');
  for (const [z, l] of ZONES) { // "nulla da segnalare" va comunque documentato con una foto
    if ((i.chips?.[z] || []).some((c) => c === OK_CHIP[z]) && !files.some((f) => f.data.inspection_id === insp?.id && f.data.zone === z)) m.push(`foto ${l.toLowerCase()}`);
  }
  if (i.vta !== 'NO') {
    if (!i.cpc) m.push('CPC');
    if (!i.impact) m.push('impatto');
    if (!i.synthesis) m.push('intervento');
  }
  return m;
}

// Nessun intervento richiesto: sintesi e annata coerenti; i dettagli restano salvati se si torna a "SI".
function intRequiredChanged(obj) {
  const NONE = { synthesis: 'Nessun intervento', priority: 'Nessun intervento', cadence: '//' };
  if (obj.int_required === 'NO') {
    if (obj.synthesis !== NONE.synthesis) obj.works_before = { synthesis: obj.synthesis, priority: obj.priority, cadence: obj.cadence };
    Object.assign(obj, NONE);
  } else {
    for (const [f, v] of Object.entries(NONE)) if (obj[f] === v) obj[f] = obj.works_before?.[f] || '';
    delete obj.works_before;
  }
}

const OK_CHIP = { radici: 'Regolari', colletto: 'Regolare', tronco: 'Regolare', chioma: 'Regolare' };
const heightClass = (h) => (h < 6 ? '<6' : h < 12 ? '6-12' : h < 16 ? '12-16' : h <= 23 ? '16-23' : '>23');

function calc(i) {
  const d = diameter(i.diam_130) || (num(i.circ_1m) * 100) / Math.PI;
  const h = num(i.height);
  return {
    hd: d && h ? Math.round(h / (d / 100)) : 0,
    fall: h ? Math.round(h * 1.5 * 10) / 10 : 0,
    risk: risk(i.cpc, Number(i.impact)),
  };
}

// Avvisi di coerenza tecnica (regole SIA e dati) calcolati sul PC; senza rete il riquadro resta vuoto.
let cohTimer;
let cohLast = '';
function refreshCoherence() {
  clearTimeout(cohTimer);
  cohTimer = setTimeout(async () => {
    const box = main.querySelector('#coherence');
    if (!box || !current.insp) return;
    const body = JSON.stringify({ tree: current.tree.data, inspection: current.insp.data });
    if (body === cohLast && box.dataset.done) return; // niente di nuovo da controllare: nessuna richiesta
    cohLast = body;
    box.dataset.done = '1';
    try {
      const r = await fetch('api/coherence', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body });
      const list = await r.json();
      box.innerHTML = list.length ? `<div class="coherence-box"><b>Coerenza tecnica</b><ul>${list.map((w) => `<li class="${w.level}"><b>${w.level === 'errore' ? 'Errore' : 'Attenzione'}:</b> ${esc(w.msg)}</li>`).join('')}</ul></div>` : '';
    } catch (e) { delete box.dataset.done; /* offline */ }
  }, 3000);
}

function updateCalc() {
  const { insp } = current;
  if (!insp) return;
  refreshCoherence();
  const i = insp.data;
  const c = calc(i);
  const missEl = main.querySelector('.missing-state');
  if (missEl && current.files) {
    const m = missing(current.tree, insp, current.files);
    missEl.className = `missing missing-state${m.length ? '' : ' ok'}`;
    missEl.textContent = m.length ? `Da completare: ${m.join(', ')}` : 'Scheda completa';
  }
  const set = (k, html) => main.querySelectorAll(`[data-calc="${k}"]`).forEach((el) => { el.innerHTML = html; });
  set('hd', c.hd ? `Snellezza H/D ≈ <b>${c.hd}</b>${c.hd > 50 ? ' <span class="warn">oltre 50: valutare (soglia indicativa per alberi isolati)</span>' : ''}` : 'Snellezza H/D: inserisci altezza e Ø 130');
  const fromCirc = (k) => (i[k] && i[k] === i[`${k}_auto`] ? ' <small>(calcolato dalla circonferenza, C/π)</small>' : '');
  const multi = String(i.diam_130 || '').includes('+') ? ` · Ø equivalente ≈ <b>${Math.round(diameter(i.diam_130))} cm</b>` : '';
  set('diam', [i.diam_base ? `Ø base <b>${esc(i.diam_base)} cm</b>${fromCirc('diam_base')}` : '',
    i.diam_130 ? `Ø 130 <b>${esc(i.diam_130)} cm</b>${fromCirc('diam_130')}${multi}` : ''].filter(Boolean).join('<br>')
    || 'Inserisci le circonferenze: i diametri si calcolano da soli (C/π).');
  set('fall', c.fall ?`Area potenziale di caduta (1,5 × H): <b>${c.fall} m</b> dal colletto` : '');
  const conf = num(i.confine_dist);
  set('confine', i.confine_dist !== undefined && i.confine_dist !== '' && conf < 3 ? '<span class="warn">Distanza dal confine inferiore a 3 m (art. 892 c.c.)</span>' : '');
  const riskEl = main.querySelector('.risk');
  if (riskEl) {
    riskEl.className = `risk ${c.risk ? `r-${c.risk.toLowerCase()}` : ''}`;
    riskEl.innerHTML = `Rischio [R]: <b>${c.risk || '—'}</b>${i.impact ? ` <small>(impatto ${impactLevel(Number(i.impact)).toLowerCase()})</small>` : ''}`;
  }
  for (const r of i.instr_rows || []) {
    const lim = tLimit(num(r.d));
    const t = num(r.t);
    set(`tlim:${r.id}`, lim ? `t/R limite <b>${lim}</b> cm${r.t ? ` · ${t >= lim ? '<span class="ok">sufficiente</span>' : '<span class="warn">insufficiente</span>'}` : ''}` : 't/R limite: inserisci Ø');
  }
}

// ---------------------------------------------------------------- chioma a bosco

const CROWN_TYPES = ['Libera', 'In contatto', 'Chioma unica (bosco)'];

// Tutte le piante raggiungibili tramite i collegamenti (A-B e B-C formano un'unica chioma A-B-C).
function canopy(id, trees) {
  const byId = Object.fromEntries(trees.map((t) => [t.id, t]));
  const seen = new Set([id]);
  const stack = [id];
  while (stack.length) {
    for (const l of byId[stack.pop()]?.data.crown_links || []) {
      if (byId[l] && !seen.has(l)) { seen.add(l); stack.push(l); }
    }
  }
  return [...seen].map((x) => byId[x]).filter(Boolean).sort(byNumber);
}

async function linkTrees(aId, bId, on) {
  for (const [x, y] of [[aId, bId], [bId, aId]]) {
    const d = x === current.tree.id ? current.tree : await db.get(x);
    const set = new Set(d.data.crown_links || []);
    if (on) set.add(y); else set.delete(y);
    d.data.crown_links = [...set];
    if (on && !d.data.crown_type) d.data.crown_type = 'Chioma unica (bosco)';
    await db.put('trees', d.id, d.data);
  }
  scheduleSync();
  route();
}

// ---------------------------------------------------------------- viste

async function viewHome() {
  header('Parchi e clienti', '#/');
  current = {};
  const [sites, trees] = await Promise.all([db.all('sites'), db.all('trees')]);
  sites.sort((a, b) => (b.data.created_at || 0) - (a.data.created_at || 0));
  main.innerHTML = `
    <button class="primary big" data-act="new-site">+ Nuovo parco / cliente</button>
    <ul class="list">${sites.map((s) => {
    const n = trees.filter((t) => t.data.site_id === s.id).length;
    return `<li><a href="#/site/${s.id}"><b>${esc(s.data.name || 'Senza nome')}</b>
        <small>${esc([s.data.client, s.data.comune].filter(Boolean).join(' · '))}</small>
        <span class="badge">${n} piante</span></a></li>`;
  }).join('') || '<li class="empty">Nessun parco: creane uno per iniziare.</li>'}</ul>
    <section class="card bench">
      <h3>🧪 Banco di prova dell'IA</h3>
      <p class="hint">Riscrive con l'agente le tue relazioni passate (quelle indicate in templates\\banco_prova.json) partendo
        dai soli dati di scheda e le confronta con i tuoi originali. Il risultato è un Word nella cartella
        data\\banco_prova del PC, con i punteggi e lo storico per capire se le modifiche migliorano la scrittura.</p>
      <button class="secondary wide" data-act="bench">Avvia il banco di prova</button>
      <div id="report-jobs"></div>
    </section>`;
  loadJobs('_bench');
}

async function viewSite(id, tab = 'piante') {
  const site = await db.get(id);
  if (!site || site.deleted) { location.hash = '#/indagini'; return; }
  header(site.data.name || 'Parco', '#/indagini');
  current = { site };
  await loadChipFreq(site.id);
  const tabs = [['piante', 'Piante'], ['revisione', 'Revisione'], ['mappa', 'Planimetria'], ['gruppi', 'Gruppi'], ['dati', 'Dati']];
  let body = '';
  if (tab === 'piante') body = await sitePlants(site);
  if (tab === 'revisione') body = await siteReview(site);
  if (tab === 'mappa') body = await siteMapBody(site);
  if (tab === 'gruppi') body = `<div class="cols">${await siteGroups(site)}</div>`;
  if (tab === 'dati') body = `<div class="cols">${await siteData(site)}</div>`;
  main.innerHTML = `<nav class="tabs">${tabs.map(([k, l]) => `<a href="#/site/${id}/${k}" class="${k === tab ? 'on' : ''}">${l}</a>`).join('')}</nav>${body}`;
  if (tab === 'mappa') siteMap(site);
  if (tab === 'dati' || tab === 'gruppi') fillThumbs();
  if (tab === 'dati') loadRules(site);
  if (tab === 'piante' || tab === 'revisione') { showAiOption(); loadJobs(site.id); }
  if (tab === 'revisione' && rvCheck?.siteId !== site.id) runReviewCheck(site);
}

// ---------------------------------------------------------------- revisione (pensata per lo schermo del PC)

// Tutte le piante in una tabella: i dati che decidono la relazione si correggono qui senza aprire le schede,
// e accanto a ogni pianta ci sono le mancanze e gli avvisi di coerenza calcolati dal PC.
let rvOnlyIssues = false;
let rvSort = 'number';
let rvCheck = null; // ultima verifica sul PC: { siteId, byTree: { id: [[livello, testo]] }, siteIssues, at }
let rvDocs = {};

async function siteReview(site) {
  const [trees, insps, files, groups] = await Promise.all([db.all('trees'), db.all('inspections'), db.all('files'), db.all('groups')]);
  const last = lastInspections(insps);
  const gname = Object.fromEntries(groups.map((g) => [g.id, g.data.code || g.data.name]));
  const all = trees.filter((t) => t.data.site_id === site.id).sort(byNumber);
  rvDocs = {};
  for (const t of all) { rvDocs[t.id] = t; if (last[t.id]) rvDocs[last[t.id].id] = last[t.id]; }
  const checked = rvCheck?.siteId === site.id;
  const issues = (t) => {
    const local = missing(t, last[t.id], files);
    const pc = (checked && rvCheck.byTree[t.id]) || [];
    return [...local.map((m) => ['manca', m]), ...pc.filter(([lv, m]) => !local.includes(m) && !/nulla da segnalare/.test(m))];
  };
  let rows = rvOnlyIssues ? all.filter((t) => issues(t).length) : [...all];
  const KEY = {
    species: (t) => t.data.species || '~', cpc: (t) => -CPC.findIndex(([c]) => c === last[t.id]?.data.cpc),
    risk: (t) => -['Trascurabile', 'Basso', 'Moderato', 'Elevato', 'Estremo'].indexOf(calc(last[t.id]?.data || {}).risk),
    issues: (t) => -issues(t).filter(([lv]) => lv === 'errore').length * 100 - issues(t).length,
  }[rvSort];
  if (KEY) rows.sort((a, b) => (KEY(a) < KEY(b) ? -1 : KEY(a) > KEY(b) ? 1 : byNumber(a, b)));
  const inp = (doc, coll, k, cls = '', attrs = '') => (doc
    ? `<input data-rv="${doc.id}" data-rc="${coll}" data-k="${k}" class="${cls}" value="${esc(doc.data[k])}" ${attrs}>` : '—');
  const sel = (doc, k, options) => (doc
    ? `<select data-rv="${doc.id}" data-rc="inspections" data-k="${k}">${opt('', doc.data[k], '—')}${options.map((o) => (Array.isArray(o) ? opt(o[0], doc.data[k], o[1]) : opt(o, doc.data[k]))).join('')}</select>` : '—');
  const nOk = all.filter((t) => !issues(t).length).length;
  const nErr = all.filter((t) => issues(t).some(([lv]) => lv === 'errore')).length;
  const byCpc = CPC.map(([c]) => [c, all.filter((t) => last[t.id]?.data.cpc === c).length]).filter(([, n]) => n);
  const th = (k, label) => `<th data-act="rv-sort" data-v="${k}" class="${rvSort === k ? 'on' : ''}">${label} ↕</th>`;
  return `<section class="card review-head">
      <div class="review-stats"><span><b>${all.length}</b> piante</span><span class="ok"><b>${nOk}</b> senza avvisi</span>
        ${nErr ? `<span class="warn"><b>${nErr}</b> con errori di coerenza</span>` : ''}
        <span>CPC: ${byCpc.map(([c, n]) => `<b style="color:${CPC_COLORS[c]}">${c}</b> ${n}`).join(' · ') || '—'}</span></div>
      <div class="row review-tools">
        ${seg('_', 'rv-only', rvOnlyIssues ? 'si' : 'no', [['no', 'Tutte le piante'], ['si', 'Solo da sistemare']])}
        <button class="secondary small" data-act="rv-check">🔍 Verifica coerenza sul PC</button>
        <span class="hint" id="rv-status">${checked ? `Verificato alle ${new Date(rvCheck.at).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' })}` : ''}</span>
      </div>
      ${checked && rvCheck.siteIssues.length ? `<div class="missing">Dati del parco da completare: ${esc(rvCheck.siteIssues.join(', '))} · <a href="#/site/${site.id}/dati">apri</a></div>` : ''}
      <p class="hint">Le modifiche si salvano da sole. Il numero apre la scheda completa; lì, su schermo largo, l'elenco a sinistra
        (o Alt + ↑/↓) passa da una pianta all'altra.</p>
    </section>
    <div class="review-wrap"><table class="review">
      <thead><tr>${th('number', 'N°')}${th('species', 'Specie')}<th>Gruppo</th><th>Ø 130 [cm]</th><th>H [m]</th>
        ${th('cpc', 'CPC')}<th title="Impatto da 1 a 10, come nella scheda">Impatto</th>${th('risk', 'Rischio')}<th>Urgente</th><th>Interventi?</th><th>Primo intervento</th>
        <th>Sintesi</th><th>Annata</th><th>Prossimo controllo</th><th>Foto</th>${th('issues', 'Mancanze e avvisi')}</tr></thead>
      <tbody>${rows.map((t) => {
    const i = last[t.id];
    const d = i?.data || {};
    const iss = issues(t);
    const nf = files.filter((f) => f.data.inspection_id === i?.id && f.data.kind !== 'audio').length;
    return `<tr class="${iss.some(([lv]) => lv === 'errore') ? 'err' : iss.length ? 'todo' : 'ok'}">
          <td><a href="#/tree/${t.id}" class="num" style="background:${CPC_COLORS[d.cpc] || '#90a4ae'}" title="Apri la scheda">${esc(t.data.number)}</a></td>
          <td>${inp(t, 'trees', 'species', 'sp', 'data-suggest autocomplete="off"')}<small>${esc(t.data.common || '')}</small></td>
          <td>${esc(gname[t.data.group_id] || '')}</td>
          <td>${inp(i, 'inspections', 'diam_130', 'n', 'inputmode="decimal"')}</td>
          <td>${inp(i, 'inspections', 'height', 'n', 'inputmode="decimal"')}</td>
          <td>${sel(i, 'cpc', CPC.map(([c]) => c))}</td>
          <td>${sel(i, 'impact', IMPACT.map(([n]) => [n, String(n)]))}</td>
          <td class="risk-cell r-${esc((calc(d).risk || '').toLowerCase())}">${esc(calc(d).risk || '—')}</td>
          <td>${sel(i, 'urgent', ['NO', 'SI'])}</td>
          <td>${sel(i, 'int_required', ['SI', 'NO'])}</td>
          <td>${(() => {
    const x = [...(d.chips?.int1 || []).map((c) => (c === 'Altro' ? d.int1_other || 'Altro' : c)), d.first_intervention].filter(Boolean).join(' · ');
    return `<small class="clip" title="${esc(x)}">${esc(x || '—')}</small>`;
  })()}</td>
          <td>${sel(i, 'synthesis', SYNTHESIS)}</td>
          <td>${sel(i, 'priority', [...seasons(), 'Nessun intervento'])}</td>
          <td>${inp(i, 'inspections', 'next_check', 'n')}</td>
          <td class="c">${nf}</td>
          <td>${iss.length ? `<ul class="iss">${iss.map(([lv, m]) => `<li class="lv-${esc(lv)}">${esc(m)}</li>`).join('')}</ul>` : '<span class="ok">✓</span>'}</td>
        </tr>`;
  }).join('') || '<tr><td colspan="16" class="empty">Nessuna pianta da sistemare.</td></tr>'}</tbody>
    </table></div>
    ${reportBox(site)}`;
}

async function runReviewCheck(site) {
  const st = () => main.querySelector('#rv-status');
  if (st()) st().textContent = 'Invio dei dati e verifica sul PC in corso…';
  await syncAll();
  let r;
  try {
    r = await (await fetch(`api/sites/${site.id}/check`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ manifest: await siteManifest(site.id) }),
    })).json();
  } catch (e) {
    if (st()) st().textContent = 'Il PC non risponde: avvisi di coerenza non disponibili.';
    return;
  }
  const byTree = {};
  for (const t of r.trees || []) (byTree[t.id] ||= []).push(...t.photos.map((x) => ['foto', x]));
  for (const t of r.coherence || []) (byTree[t.id] ||= []).push(...t.warnings);
  rvCheck = { siteId: site.id, byTree, siteIssues: r.site_issues || [], at: Date.now() };
  if (current.site?.id === site.id && location.hash.endsWith('/revisione') && !document.activeElement?.matches('input,textarea,select')) route();
}

// Modifica dalla tabella: stesso effetto della scheda (nome comune, classe di altezza, prossimo controllo, interventi).
function rvSet(el) {
  const doc = rvDocs[el.dataset.rv];
  if (!doc) return;
  const k = el.dataset.k;
  const o = doc.data;
  o[k] = el.value;
  if (k === 'species') { const sp = SPECIES.find(([x]) => x === el.value); if (sp) o.common = sp[1]; }
  if (k === 'height' && num(el.value)) o.height_class = heightClass(num(el.value));
  if (k === 'cpc' && CPC_RECHECK[o.cpc] && !o.next_check) o.next_check = String(new Date(o.date || today()).getFullYear() + CPC_RECHECK[o.cpc]);
  if (k === 'int_required') intRequiredChanged(o);
  save(el.dataset.rc, doc);
  const tr = el.closest('tr');
  if (el.dataset.rc === 'inspections') {
    const cell = tr.querySelector('.risk-cell');
    cell.textContent = calc(o).risk || '—';
    cell.className = `risk-cell r-${(calc(o).risk || '').toLowerCase()}`;
  }
  if (['cpc', 'int_required'].includes(k)) { // valori collegati cambiati: si ridisegna la riga alla prossima occasione
    for (const f of ['next_check', 'synthesis', 'priority']) {
      const x = tr.querySelector(`[data-k="${f}"]`);
      if (x) x.value = o[f] || '';
    }
  }
}

// Elenco delle piante del parco accanto alla scheda (visibile su schermo largo).
function treeSide(site, trees, insps, files, tree) {
  const last = lastInspections(insps);
  const mine = trees.filter((x) => x.data.site_id === tree.data.site_id).sort(byNumber);
  return `<aside class="side">
      <a class="side-head" href="#/site/${tree.data.site_id}/revisione">📋 Revisione di tutte le piante</a>
      <ul>${mine.map((x) => {
    const m = missing(x, last[x.id], files).length;
    return `<li><a href="#/tree/${x.id}" class="${x.id === tree.id ? 'on' : ''}">
          <span class="num" style="background:${CPC_COLORS[last[x.id]?.data.cpc] || '#90a4ae'}">${esc(x.data.number)}</span>
          <span class="sp">${esc(x.data.species || 'Specie da definire')}</span>
          ${m ? `<small class="warn" title="Informazioni o foto da completare">${m}</small>` : '<small class="ok">✓</small>'}</a></li>`;
  }).join('')}</ul>
      <p class="hint">Alt + ↑ / ↓: pianta precedente o successiva</p>
    </aside>`;
}

function lastInspections(insps) {
  const last = {};
  for (const i of insps) {
    const cur = last[i.data.tree_id];
    if (!cur || (i.data.date || '') > (cur.data.date || '')) last[i.data.tree_id] = i;
  }
  return last;
}

let plantsMine = false; // lista piante: solo quelle del mio intervallo (lavoro in squadra)
let instrRes = null; // esito dell'ultima importazione delle prove strumentali

// Avanzamento per tecnico: piante nel suo intervallo di numeri e quante sono complete.
function teamProgress(site, mine, last, files) {
  const team = (site.data.team || []).filter((m) => m.name && num(m.from)).sort((a, b) => num(a.from) - num(b.from));
  if (team.length < 2) return '';
  return `<p class="hint team-progress">👥 ${team.map((m, k) => {
    const to = team[k + 1] ? num(team[k + 1].from) - 1 : Infinity;
    const ts = mine.filter((t) => { const n = parseInt(t.data.number, 10); return n >= num(m.from) && n <= to; });
    const ok = ts.filter((t) => !missing(t, last[t.id], files).length).length;
    return `<b>${esc(m.name)}</b> (${esc(m.from)}${to < Infinity ? `-${to}` : '+'}): ${ts.length} piante, ${ok} complete`;
  }).join(' · ')}</p>`;
}

async function sitePlants(site) {
  const [trees, insps, groups, files] = await Promise.all([db.all('trees'), db.all('inspections'), db.all('groups'), db.all('files')]);
  const all = trees.filter((t) => t.data.site_id === site.id).sort(byNumber);
  const range = myRange(site);
  const mine = plantsMine && range ? all.filter((t) => { const n = parseInt(t.data.number, 10); return n >= range[0] && n <= range[1]; }) : all;
  const last = lastInspections(insps);
  const gname = Object.fromEntries(groups.map((g) => [g.id, g.data.code]));
  return `
    <button class="primary big" data-act="new-tree" data-site="${site.id}">+ Nuova pianta</button>
    ${site.data.tagging ? '<p class="hint">🏷️ Preventivo con cartellinatura: il numero della scheda è quello del cartellino applicato. I cartellini da stampare, con QR, sono nell’Excel di fine sopralluogo.</p>' : ''}
    ${teamProgress(site, all, last, files)}
    ${range ? seg('_', 'plants-mine', plantsMine ? 'mie' : 'tutte', [['tutte', 'Tutte le piante'], ['mie', `Solo le mie (${range[0]}${range[1] < Infinity ? `-${range[1]}` : '+'})`]]) : ''}
    <input type="search" class="search" placeholder="Cerca numero o specie" data-filter>
    <ul class="list trees">${mine.map((t) => {
    const i = last[t.id];
    const cpc = i?.data.cpc;
    const miss = missing(t, i, files);
    const stand = t.data.crown_links?.length ? canopy(t.id, trees).filter((x) => x.id !== t.id) : [];
    return `<li data-search="${esc(`${t.data.number} ${t.data.species} ${t.data.common}`.toLowerCase())}">
        <a href="#/tree/${t.id}"><span class="num" style="background:${CPC_COLORS[cpc] || '#90a4ae'}">${esc(t.data.number)}</span>
        <b>${esc(t.data.species || 'Specie da definire')}${i?.data.urgent === 'SI' ? ' <span class="tag-urgent">URGENTE</span>' : ''}</b>
        <small>${esc([gname[t.data.group_id], i ? `CPC ${cpc || '—'} · ${fmtDate(i.data.date)}` : 'da valutare',
    t.data.created_by && site.data.team?.length ? `👤 ${t.data.created_by}` : '',
    stand.length ? `🌳 bosco con ${stand.map((x) => x.data.number).join(', ')}` : ''].filter(Boolean).join(' · '))}
        ${miss.length ? `<span class="warn">· manca: ${esc(miss.join(', '))}</span>` : '<span class="ok">· completa</span>'}</small></a></li>`;
  }).join('') || '<li class="empty">Nessuna pianta.</li>'}</ul>
    ${all.length ? `<section class="card">
      <h3>📥 Prove strumentali dal PC</h3>
      <p class="hint">Referti e file delle prove, in qualsiasi formato ricevuto (PDF, foto, CSV, TXT, RGP del resistografo…), vanno
        nella cartella "Prove strumentali" del parco sul PC, con il numero della pianta nel nome (es. P12_R1.pdf, Pianta 12.csv)
        o in una sottocartella "Pianta 12". L'app li abbina alle schede; dai profili numerici ricava il grafico.</p>
      <button class="secondary wide" data-act="instr-import">Importa le prove strumentali</button>
      <div id="instr-res">${instrRes?.siteId === site.id ? instrResult(instrRes) : ''}</div>
    </section>` : ''}
    ${all.length ? `<button class="secondary wide" data-act="save-phone-site">Salva tutte le foto sul telefono</button>
    <button class="primary big conclude" data-act="conclude">✅ Concludi sopralluogo e invia al PC</button>
    ${site.data.concluded_at ? `<p class="hint">Sopralluogo chiuso il ${new Date(site.data.concluded_at).toLocaleString('it-IT')}${site.data.concluded_incomplete ? ' (con informazioni mancanti)' : ''}</p>` : ''}
    ${reportBox(site)}` : ''}`;
}

function reportBox(site) {
  return `<section class="card report-box">
      <h3>📄 Relazione Word</h3>
      <p class="hint">Bozza sulla carta intestata SF, nella cartella del parco sul PC. Le parti da completare sono evidenziate in giallo.
        Ogni generazione crea una nuova versione (V1, V2…): le relazioni già modificate non vengono sovrascritte.
        "Automatica" sceglie il parco a gruppi solo se hai creato almeno due gruppi.</p>
      <div class="seg" id="report-kind">
        <button type="button" data-kind="auto" class="on">Automatica</button>
        <button type="button" data-kind="singola">Giardino / poche piante</button>
        <button type="button" data-kind="parco">Parco a gruppi (con schede)</button>
      </div>
      <label class="ai-toggle" id="ai-toggle" hidden><input type="checkbox" id="use-ai" checked>
        <span>Bozze dei testi con IA (<span id="ai-model"></span>): riscrive le frasi standard nel tuo stile, senza aggiungere dati</span></label>
      <button class="primary wide" data-act="make-report">Genera relazione Word</button>
      <div id="report-result"></div>
      <div id="report-jobs"></div>
      <button class="secondary wide" data-act="learn">🧠 Impara dalle mie correzioni</button>
      <p class="hint">Dopo aver corretto la relazione in Word (anche salvandola come nuova versione nella stessa cartella),
        il programma confronta i testi e ne ricava le tue preferenze. Lo fa comunque da solo ogni 6 ore.</p>
      <div id="learn-result"></div>
    </section>`;
}

async function learnNow(btn) {
  const box = main.querySelector('#learn-result');
  btn.disabled = true;
  try {
    const r = await (await fetch('api/learn', { method: 'POST' })).json();
    box.innerHTML = `<div class="missing ok">${r.added ? `Imparate ${r.added} nuove correzioni.` : 'Nessuna nuova correzione trovata.'}
      Totale: ${r.corrections} correzioni, ${r.preferences} preferenze di stile attive.</div>`;
  } catch (e) {
    box.innerHTML = '<div class="missing">Il PC non risponde.</div>';
  }
  btn.disabled = false;
}

async function photoCheck(btn) {
  const box = main.querySelector('#photocheck');
  btn.disabled = true;
  btn.textContent = 'Invio e controllo in corso (può richiedere un minuto)…';
  await syncAll();
  try {
    const r = await (await fetch(`api/photocheck/${current.tree.id}`, { method: 'POST' })).json();
    box.innerHTML = !r.ok ? `<div class="missing">${esc(r.error)}</div>`
      : r.warnings.length ? `<div class="coherence-box"><b>Foto e note</b><ul>${r.warnings.map((w) => `<li class="${w.livello === 'attenzione' ? 'errore' : ''}">${esc(w.testo)}</li>`).join('')}</ul></div>`
        : '<div class="missing ok">Foto e annotazioni risultano coerenti.</div>';
  } catch (e) {
    box.innerHTML = '<div class="missing">Il PC non risponde: serve la connessione.</div>';
  }
  btn.disabled = false;
  btn.textContent = "🔍 Controlla foto e note con l'IA";
}

// Relazioni in coda, in corso e pronte per il parco; si aggiorna da sola finché ce n'è una in lavorazione.
// Relazioni in lavorazione: controlli sempre più radi (5 s, poi fino a 1 min) e nessuno con l'app in background;
// il lavoro è tutto sul PC, il telefono deve solo guardare ogni tanto.
let jobsTimer;
let jobsWait = 5000;
let jobsSite = null;
async function loadJobs(siteId, again) {
  clearTimeout(jobsTimer);
  if (!again) jobsWait = 5000;
  jobsSite = siteId;
  const box = main.querySelector('#report-jobs');
  if (!box) return;
  let list;
  try {
    list = await (await fetch(`api/sites/${siteId}/jobs`)).json();
  } catch (e) {
    return;
  }
  const when = (t) => new Date(t * 1000).toLocaleString('it-IT', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
  const icon = { 'in coda': '⏳', 'in corso': '⚙️', completata: '✅', errore: '⚠️' };
  box.innerHTML = list.length ? `<h4>Relazioni richieste</h4><ul class="jobs">${list.map((j) => {
    const r = j.result || {};
    return `<li class="job ${j.status === 'errore' ? 'ko' : ''}">
      <b>${icon[j.status] || ''} ${esc(j.status)}</b> · ${when(j.created)} · ${{ auto: 'automatica', bench: 'banco di prova' }[j.kind] || esc(j.kind)}${j.use_ai ? ' · con IA' : ''}
      ${j.progress ? `<div class="hint">${esc(j.progress)}</div>` : ''}
      ${r.ok ? `<div><b>${esc(r.name)}</b></div><div class="path">${esc(r.path)}</div>` : ''}
      ${r.review ? `<div class="hint">Registro di revisione: ${esc(r.review)}${r.warnings ? ` · <span class="warn">${r.warnings} avvisi di coerenza</span>` : ''}</div>` : ''}
      ${r.medie ? `<div class="hint">Medie (1-10): fedeltà ${r.medie.fedelta}, completezza ${r.medie.completezza}, stile ${r.medie.stile}, terminologia ${r.medie.terminologia}${r.precedente ? ` · prima: ${r.precedente.fedelta}, ${r.precedente.completezza}, ${r.precedente.stile}, ${r.precedente.terminologia}` : ''}</div>` : ''}
      ${r.ai ? `<div class="hint">Testi riscritti dall'IA: ${r.ai.texts}${r.ai.errors.length ? ` · non riusciti, rimasti standard: ${esc(r.ai.errors.join('; '))}` : ''}</div>` : ''}
      ${r.error ? `<div class="warn">${esc(r.error)}</div>` : ''}
    </li>`;
  }).join('')}</ul>` : '';
  if (list.some((j) => j.status === 'in coda' || j.status === 'in corso')) {
    jobsTimer = setTimeout(() => { if (!document.hidden) loadJobs(siteId, true); }, jobsWait);
    jobsWait = Math.min(60000, jobsWait * 1.6);
  } else jobsSite = null;
}

// Mostra l'opzione IA solo se sul PC è configurata la chiave.
async function showAiOption() {
  try {
    const s = await (await fetch('api/ai')).json();
    const box = main.querySelector('#ai-toggle');
    if (box && s.available) {
      box.hidden = false;
      main.querySelector('#ai-model').textContent = s.model.split('/').pop()
        + (s.reviewer ? `, verificate da ${s.reviewer.split('/').pop()}` : '');
    }
  } catch (e) { /* offline: l'opzione resta nascosta */ }
}

async function makeReport(btn) {
  const site = current.site;
  const kind = main.querySelector('#report-kind .on')?.dataset.kind || 'auto';
  const useAi = !main.querySelector('#ai-toggle').hidden && main.querySelector('#use-ai').checked;
  const box = main.querySelector('#report-result');
  btn.disabled = true;
  btn.textContent = 'Invio dei dati al PC…';
  const pending = await syncAll();
  try {
    await fetch(`api/sites/${site.id}/report?kind=${kind}&use_ai=${useAi ? 1 : 0}`, { method: 'POST' });
    box.innerHTML = `<div class="missing ok">Relazione messa in preparazione sul PC${useAi ? ', con revisione accurata dei testi da parte dell’IA (può richiedere anche molto tempo)' : ''}.
      Puoi chiudere l’app: la ritrovi qui sotto quando è pronta.</div>`;
    if (pending) box.innerHTML += `<div class="missing">Attenzione: ${pending} elementi erano ancora sul telefono e non sono nella relazione.</div>`;
    loadJobs(site.id);
  } catch (e) {
    box.innerHTML = '<div class="missing">Il PC non risponde: controlla che sia acceso e che Tailscale sia attivo.</div>';
  }
  btn.disabled = false;
  btn.textContent = 'Genera relazione Word';
}

// Attende la fine della sincronizzazione in corso e ne avvia una completa; restituisce quanti elementi restano da inviare.
async function syncAll() {
  const idle = async () => { while (syncing) await new Promise((r) => setTimeout(r, 300)); };
  await flushSaves();
  await idle();
  await sync();
  await idle();
  return (await db.dirtyDocs()).length + (await db.pendingBlobs()).length;
}

// Documenti del parco presenti sul telefono: il PC li confronta con i propri per verificare l'invio.
async function siteManifest(siteId) {
  const [sites, groups, trees, insps, files] = await Promise.all(
    ['sites', 'groups', 'trees', 'inspections', 'files'].map((c) => db.all(c)));
  const treeIds = new Set(trees.filter((t) => t.data.site_id === siteId).map((t) => t.id));
  return [
    ...sites.filter((s) => s.id === siteId),
    ...groups.filter((g) => g.data.site_id === siteId),
    ...trees.filter((t) => treeIds.has(t.id)),
    ...insps.filter((i) => treeIds.has(i.data.tree_id)),
    ...files.filter((f) => treeIds.has(f.data.tree_id) || (!f.data.tree_id && f.data.site_id === siteId)),
  ].map((d) => ({ id: d.id, collection: d.collection, updated_at: d.updated_at }));
}

const step = (ok, title, body) => `<div class="step ${ok ? 'ok' : 'ko'}"><h4>${ok ? '✅' : '⚠️'} ${title}</h4>${body}</div>`;

// Concludi sopralluogo, fase 1: invia tutto, poi chiede al PC di verificare trasferimento e completezza.
async function concludeSite(btn) {
  const site = current.site;
  if (btn) { btn.disabled = true; btn.textContent = 'Invio di dati e foto in corso…'; }
  let pending = await syncAll();
  if (pending) pending = await syncAll(); // secondo tentativo
  if (btn) btn.textContent = 'Verifica sul PC in corso…';
  let chk;
  try {
    const r = await fetch(`api/sites/${site.id}/check`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ manifest: await siteManifest(site.id) }),
    });
    chk = await r.json();
  } catch (e) {
    alert(`Il PC non risponde: controlla che sia acceso e che Tailscale sia attivo.${pending ? `\nSul telefono restano ${pending} elementi da inviare.` : ''}`);
    route();
    return;
  }
  const tr = chk.transfer;
  const transferOk = tr.ok && !pending;
  const coh = chk.coherence || [];
  const cohErrors = coh.some((t) => t.warnings.some(([lv]) => lv === 'errore'));
  const allOk = transferOk && !chk.site_issues.length && !chk.trees.length && !cohErrors;
  header(`Concludi: ${site.data.name || 'parco'}`, `#/site/${site.id}`);
  main.innerHTML = `<section class="card report">
      <h3>Verifica di fine sopralluogo</h3>
      ${step(transferOk, '1. Invio al PC', transferOk
    ? `<p>Tutti i dati e le ${tr.n_files} foto/referti sono arrivati correttamente sul PC.</p>`
    : `<ul>${pending ? `<li>Sul telefono restano <b>${pending}</b> elementi non inviati.</li>` : ''}
          ${tr.stale ? `<li>Sul PC mancano o non sono aggiornati <b>${tr.stale}</b> dati.</li>` : ''}
          ${tr.files.length ? `<li>Foto non arrivate sul PC: ${esc(tr.files.join('; '))}</li>` : ''}</ul>
          <button class="secondary small" data-act="conclude-retry">↻ Riprova l'invio</button>`)}
      ${step(!chk.site_issues.length, '2. Dati del parco', chk.site_issues.length
    ? `<p>Mancano: ${esc(chk.site_issues.join(', '))}.</p><a class="link small" href="#/site/${site.id}/dati">Apri i dati del parco</a>`
    : '<p>Completi.</p>')}
      ${step(!chk.trees.length, `3. Schede piante (${chk.n_trees})`, chk.trees.length
    ? `<ul class="issues">${chk.trees.map((t) => `<li>
          <a href="#/tree/${t.id}"><b>N° ${esc(t.number)}</b> ${esc(t.species)} ›</a>
          ${t.info.length ? `<p><span class="tag">Informazioni</span> ${esc(t.info.join(', '))}</p>` : ''}
          ${t.photos.length ? `<p><span class="tag">Foto</span> ${esc(t.photos.join(', '))}</p>` : ''}</li>`).join('')}</ul>`
    : '<p>Tutte le schede sono complete.</p>')}
      ${step(!cohErrors, '4. Coerenza tecnica (regole SIA e dati)', coh.length
    ? `<ul class="issues">${coh.map((t) => `<li>
          <a href="#/tree/${t.id}"><b>N° ${esc(t.number)}</b> ${esc(t.species)} ›</a>
          ${t.warnings.map(([lv, msg]) => `<p class="coh-${lv}"><span class="tag">${lv === 'errore' ? 'Errore' : 'Attenzione'}</span> ${esc(msg)}</p>`).join('')}</li>`).join('')}</ul>`
    : '<p>Nessuna incoerenza rilevata.</p>')}
      <div class="actions">
        ${allOk
    ? '<button class="primary big" data-act="conclude-close">✅ Chiudi il sopralluogo</button>'
    : `<button class="primary big" data-act="back-site">↩ Torna indietro e verifica</button>
           <button class="secondary" data-act="conclude-close" data-force="1">Chiudi comunque il sopralluogo</button>`}
      </div>
    </section>`;
  window.scrollTo(0, 0);
}

// Fase 2: su conferma dell'utente il PC crea Excel, KML e dati nella cartella del parco.
async function closeSite(force) {
  const site = current.site;
  if (force && !confirm('Chiudere il sopralluogo anche se mancano informazioni o foto? Potrai completarle e ripetere la chiusura in seguito.')) return;
  let out;
  try {
    out = await (await fetch(`api/sites/${site.id}/conclude`, { method: 'POST' })).json();
  } catch (e) {
    alert('Il PC non risponde: controlla che sia acceso e che Tailscale sia attivo.');
    return;
  }
  if (!out.ok) { alert(out.error); return; }
  site.data.concluded_at = Date.now();
  site.data.concluded_incomplete = !!force;
  await db.put('sites', site.id, site.data);
  scheduleSync();
  main.innerHTML = `<section class="card report">
      <h3>✅ Sopralluogo chiuso e salvato sul PC</h3>
      <ul>
        <li><b>${out.trees}</b> piante · <b>${out.inspections}</b> valutazioni · <b>${out.criticita}</b> criticità</li>
        <li><b>${out.photos}</b> foto · <b>${out.pdf}</b> referti PDF</li>
      </ul>
      <p class="hint">Cartella sul PC:</p><p class="path">${esc(out.folder)}</p>
      <p class="hint">File creati: ${esc(out.files.join(', '))}, più le cartelle foto per pianta.</p>
      ${force ? '<div class="missing">Chiuso con informazioni mancanti: puoi completarle e ripetere "Concludi sopralluogo".</div>' : ''}
      <button class="primary big" data-act="back-site">Torna al parco</button>
    </section>
    ${reportBox(site)}`;
  showAiOption();
  loadJobs(site.id);
  window.scrollTo(0, 0);
}

// Planimetria del parco: il GPS del telefono sbaglia anche di 20-30 m, quindi i punti si correggono (o si mettono
// direttamente) toccando l'ortofoto. Modo: '' apri la pianta, 'move' trascina i punti, 'add' nuova pianta nel punto
// toccato, 'place' colloca una pianta che non ha posizione.
let mapMode = '';
let mapPlace = '';
let mapFocus = null; // pianta da centrare, aperta dalla scheda
let mapView = null; // inquadratura, per ritrovarla quando la pagina si ridisegna
const MAP_HINT = {
  '': 'Tocca un numero per aprire la pianta.',
  move: 'Trascina i numeri nella posizione giusta sull’ortofoto: la correzione si salva da sola.',
  add: 'Tocca l’ortofoto dove si trova la pianta: viene creata con il numero successivo. Tocca di nuovo il pulsante per finire.',
  place: 'Tocca l’ortofoto dove si trova la pianta scelta.',
};

async function siteMapBody(site) {
  const noPos = (await db.all('trees')).filter((t) => t.data.site_id === site.id && !t.data.lat).sort(byNumber);
  if (mapPlace && !noPos.some((t) => t.id === mapPlace)) { mapPlace = ''; if (mapMode === 'place') mapMode = ''; }
  return `<div class="map-tools">
      <button class="secondary small${mapMode === 'move' ? ' on' : ''}" data-act="map-mode" data-v="move">✋ Sposta i punti</button>
      <button class="secondary small${mapMode === 'add' ? ' on' : ''}" data-act="map-mode" data-v="add">➕ Nuova pianta dove tocco</button>
      ${noPos.length ? `<select data-act="map-place"><option value="">📍 Colloca una pianta senza posizione (${noPos.length})…</option>
        ${noPos.map((t) => opt(t.id, mapPlace, `N° ${t.data.number} – ${t.data.species || 'specie da definire'}`)).join('')}</select>` : ''}
    </div>
    <p class="hint map-hint">${MAP_HINT[mapMode]}</p>
    ${mapFullBtn()}
    <div id="map" class="map big"></div>
    <p class="hint">Colori = classe CPC; bordo giallo = scheda da completare. Linee tratteggiate = chioma unica (bosco).
      Il GPS del telefono può sbagliare di 20-30 m: controlla i punti sull’ortofoto e correggili con "Sposta i punti".</p>`;
}

async function siteMap(site) {
  try {
    const L = await loadLeaflet();
    const [trees, insps, files] = await Promise.all([db.all('trees'), db.all('inspections'), db.all('files')]);
    const last = lastInspections(insps);
    const mine = trees.filter((t) => t.data.site_id === site.id && t.data.lat);
    const map = L.map('map');
    curMap = map;
    satellite(L, map);
    const addMarker = (t) => {
      const m = L.marker([t.data.lat, t.data.lng], {
        icon: treeIcon(L, t.data.number, last[t.id]?.data.cpc, missing(t, last[t.id], files).length),
        draggable: mapMode === 'move',
      }).addTo(map);
      m.on('click', () => { if (mapMode !== 'move') location.hash = `#/tree/${t.id}`; });
      m.on('dragend', async (e) => {
        const p = e.target.getLatLng();
        const d = await db.get(t.id);
        Object.assign(d.data, { lat: p.lat, lng: p.lng, gps_acc: 'manuale' });
        await db.put('trees', d.id, d.data);
        scheduleSync();
        flash(`Pianta ${d.data.number} spostata`);
      });
      if (t.id === mapFocus) m.bindTooltip(`N° ${t.data.number}`, { permanent: true, direction: 'top', offset: [0, -14] });
      return [t.data.lat, t.data.lng];
    };
    const pts = mine.map(addMarker);
    const pos = Object.fromEntries(mine.map((t) => [t.id, [t.data.lat, t.data.lng]]));
    for (const t of mine) {
      for (const l of t.data.crown_links || []) {
        if (pos[l] && t.id < l) L.polyline([pos[t.id], pos[l]], { color: '#9be29f', weight: 3, dashArray: '6 6' }).addTo(map);
      }
    }
    const focus = mine.find((t) => t.id === mapFocus);
    if (mapView?.siteId === site.id) map.setView(mapView.center, mapView.zoom);
    else if (focus) map.setView([focus.data.lat, focus.data.lng], 20);
    else if (pts.length) map.fitBounds(pts, { padding: [30, 30], maxZoom: 20 });
    else map.setView([45.66, 8.79], 15);
    map.on('moveend', () => { mapView = { siteId: site.id, center: map.getCenter(), zoom: map.getZoom() }; });
    map.on('click', async (e) => {
      const at = { lat: e.latlng.lat, lng: e.latlng.lng, gps_acc: 'manuale' };
      if (mapMode === 'add') {
        const t = await newTree(site.id, at);
        addMarker(t);
        flash(`Pianta ${t.data.number} creata`);
      } else if (mapMode === 'place' && mapPlace) {
        const d = await db.get(mapPlace);
        Object.assign(d.data, at);
        await db.put('trees', d.id, d.data);
        scheduleSync();
        flash(`Pianta ${d.data.number} collocata`);
        mapPlace = '';
        mapMode = '';
        route();
      }
    });
    navigator.geolocation?.getCurrentPosition((p) => {
      const here = [p.coords.latitude, p.coords.longitude];
      L.circle(here, { radius: p.coords.accuracy, color: '#1976d2', weight: 1, fillOpacity: 0.08 }).addTo(map);
      L.circleMarker(here, { radius: 7, color: '#1976d2' }).addTo(map);
      if (!pts.length && mapView?.siteId !== site.id) map.setView(here, 19);
    });
  } catch (e) {
    console.error(e);
    document.getElementById('map').innerHTML = '<p class="empty">Mappa non disponibile senza connessione.</p>';
  }
}

async function siteGroups(site) {
  const [all, files] = await Promise.all([db.all('groups'), db.all('files')]);
  const groups = all.filter((g) => g.data.site_id === site.id)
    .sort((a, b) => (a.data.created_at || 0) - (b.data.created_at || 0));
  const names = sitePhotoNames(files.filter((f) => f.data.site_id === site.id && !f.data.tree_id), all);
  return `
    <p class="hint">Gruppi di piante omogenee (es. II° Faggi ingresso). Si assegnano dalla scheda pianta.</p>
    ${groups.map((g) => `<section class="card" data-group="${g.id}">
      <div class="row">${field('Codice', `<input data-group-k="code" value="${esc(g.data.code)}" placeholder="II°">`, 'w30')}
      ${field('Nome gruppo', `<input data-group-k="name" value="${esc(g.data.name)}">`)}</div>
      <h4>Foto del gruppo ${photoButtons('gruppo', '', g.id)}</h4>
      ${thumbsOf(files.filter((f) => f.data.group_id === g.id && !f.data.tree_id), names)}
      ${field('Descrizione', `<textarea data-group-k="description" rows="2">${esc(g.data.description)}</textarea>`)}
      ${field('Obiettivi', `<textarea data-group-k="objectives" rows="2">${esc(g.data.objectives)}</textarea>`)}
      ${field('Cadenza interventi', `<input data-group-k="cadence" value="${esc(g.data.cadence)}">`)}
      ${field('Note per il preventivo', `<textarea data-group-k="quote_notes" rows="2" placeholder="Mezzi e accessi, piattaforma o tree climbing, smaltimento, ore stimate…">${esc(g.data.quote_notes)}</textarea>`)}
      <button class="link danger" data-act="del-group" data-id="${g.id}">Elimina gruppo</button>
    </section>`).join('')}
    <button class="primary" data-act="new-group" data-site="${site.id}">+ Nuovo gruppo</button>`;
}

async function siteData(site) {
  const d = site.data;
  d.chips ||= {};
  const [files, groups] = await Promise.all([db.all('files'), db.all('groups')]);
  const mine = files.filter((f) => f.data.site_id === site.id && !f.data.tree_id);
  const names = sitePhotoNames(mine, groups);
  return `<section class="card">
    <h3>Committente</h3>
    ${field('Nome parco / struttura', text('site', 'name', d.name))}
    ${field('Committente (destinatario)', text('site', 'client', d.client, 'placeholder="es. VIR S.R.L."'))}
    ${field('Titolo / referente', text('site', 'client_title', d.client_title, 'placeholder="Spettabile / Egregio Sig."'))}
    ${field('Indirizzo committente', area('site', 'client_address', d.client_address, 2))}
    </section>
    <section class="card"><h3>Incarico e aspettative della committenza</h3>
    ${field('Motivo della richiesta', chips('motivo', 'motivo', d.chips.motivo, 'site'))}
    ${field('Cosa si aspetta il committente', chips('aspettative', 'aspettative', d.chips.aspettative, 'site'))}
    ${field('Aspettative e richieste specifiche', area('site', 'expectations', d.expectations, 3, 'es. desidera conservare il cedro all’ingresso; teme la caduta di rami sul parcheggio…'))}
    ${field('Informazioni fornite dal committente', area('site', 'client_info', d.client_info, 3, 'Interventi passati, cedimenti, segnalazioni, lavori previsti…'))}
    ${field('Tempistiche / scadenze', text('site', 'deadline', d.deadline, 'placeholder="es. prima della potatura invernale"'))}
    </section>
    <section class="card"><h3>Sito</h3>
    ${field('Indirizzo del sito', text('site', 'address', d.address))}
    <button class="secondary small" data-act="geo-addr" data-t="site">📍 Usa la posizione attuale</button>
    <div class="row">${field('Comune', text('site', 'comune', d.comune))}${field('Prov.', text('site', 'prov', d.prov, 'maxlength="2"'), 'w30')}</div>
    ${field('Tipo di proprietà', select('site', 'kind', d.kind, ['Condominio', 'Abitazione privata', 'Parco pubblico', 'Azienda', 'Altro']))}
    </section>
    <section class="card"><h3>Contesto ${photoButtons('contesto', '', 'site')}</h3>
    <p class="hint">Foto d'insieme dell'area: accessi, bersagli, vialetti, edifici vicini. Le foto di un gruppo di piante si aggiungono nella scheda Gruppi.</p>
    ${thumbsOf(mine.filter((f) => !f.data.group_id), names)}
    ${field('Contesto e frequentazione', area('site', 'context', d.context, 3))}
    ${field('Storia del sito e gestione pregressa', area('site', 'site_history', d.site_history, 2, 'es. giardino degli anni ’60, potature drastiche nel 2015…'))}
    ${field('Suolo, morfologia e drenaggio', area('site', 'soil', d.soil, 2, 'es. terreno in pendenza, ristagni dopo le piogge…'))}
    ${field('Accessibilità per mezzi e lavori', seg('site', 'access', d.access, ACCESS))}
    ${field('Vincoli (parco regionale, paesaggistico, regolamento comunale)', area('site', 'constraints', d.constraints, 2))}
    ${field('Parco / area protetta', text('site', 'park', d.park, 'list="park-list" autocomplete="off" placeholder="es. Campo dei Fiori"'))}
    <datalist id="park-list"></datalist>
    <div id="rules-box"></div>
    </section>
    <section class="card"><h3>👥 Lavoro in squadra</h3>
    <p class="hint">Con più tecnici sullo stesso parco ognuno numera le piante nel proprio intervallo: due telefoni senza rete
      non useranno lo stesso numero. Il nome deve essere uguale a quello indicato su ciascun telefono (nel menu iniziale).</p>
    ${(d.team || []).map((m, n) => `<div class="row team-row" data-team="${n}">
      ${field('Tecnico', `<input data-team-k="name" value="${esc(m.name)}">`)}
      ${field('Dal n°', `<input data-team-k="from" inputmode="numeric" value="${esc(m.from)}">`, 'w30')}
      <button class="link danger small" data-act="team-del" data-n="${n}">✕</button></div>`).join('')}
    <button class="secondary small" data-act="team-add">+ Tecnico</button>
    <p class="hint">Su questo telefono: <b>${esc(tech() || 'nome non indicato')}</b> <button class="link small" data-act="set-tech">cambia</button></p>
    </section>
    <section class="card"><h3>Note per la relazione</h3>
    ${area('site', 'notes', d.notes, 3)}
    </section>
    <button class="link danger" data-act="del-site" data-id="${site.id}">Elimina parco</button>`;
}

async function viewTree(id, inspId) {
  const tree = await db.get(id);
  if (!tree || tree.deleted) { history.back(); return; }
  const [site, groups, insps, files, allTrees] = await Promise.all([
    db.get(tree.data.site_id), db.all('groups'), db.all('inspections'), db.all('files'), db.all('trees')]);
  const mine = insps.filter((i) => i.data.tree_id === id).sort((a, b) => (b.data.date || '').localeCompare(a.data.date || ''));
  let insp = mine.find((i) => i.id === inspId) || mine[0];
  if (!insp) insp = await create('inspections', { tree_id: id, site_id: tree.data.site_id, date: today(), vta: 'SI', chips: {} });
  current = { site, tree, insp, files };
  if (chipFreqSite !== tree.data.site_id) await loadChipFreq(tree.data.site_id);
  header(`Pianta ${tree.data.number}`, `#/site/${tree.data.site_id}`);
  const t = tree.data;
  const i = insp.data;
  i.chips ||= {};
  i.evidences ||= [];
  i.instr_rows ||= [];
  if (i.position === 'Margine di gruppo') Object.assign(i, { position: 'In gruppo / filare', group_pos: i.group_pos || 'Periferica' }); // schede precedenti
  const inspFiles = files.filter((f) => f.data.inspection_id === insp.id);
  const names = photoNames(inspFiles, tree, insp);
  const miss = missing(tree, insp, files);
  const siteGroupsList = groups.filter((g) => g.data.site_id === t.site_id);

  const thumbs = (list) => thumbsOf(list, names);
  const zonePhotos = (zone) => inspFiles.filter((f) => f.data.zone === zone && !f.data.evidence_id);
  const idPhotos = zonePhotos('riconoscimento').slice(-5);
  const rec = CPC_RECHECK[i.cpc];
  const zoneLabel = ZONE_LABELS;

  const siteTrees = allTrees.filter((x) => x.data.site_id === t.site_id && x.id !== id).sort(byNumber);
  const linked = (t.crown_links || []).map((lid) => siteTrees.find((x) => x.id === lid)).filter(Boolean);
  const stand = canopy(id, allTrees).filter((x) => x.id !== id);
  const prev = siteTrees.filter((x) => byNumber(x, tree) < 0).at(-1);
  const dupNumber = siteTrees.some((x) => String(x.data.number).trim() === String(t.number).trim());
  const voiceFiles = inspFiles.filter((f) => f.data.kind === 'audio');
  const label = (x) => `N° ${x.data.number}${x.data.species ? ` ${x.data.species.split(' ')[0]}` : ''}`;
  const crownBlock = `<div class="crown-links">
      <h4>Chioma a bosco / piante collegate</h4>
      ${seg('tree', 'crown_type', t.crown_type, CROWN_TYPES)}
      ${linked.length ? `<div class="chips">${linked.map((x) => `<button type="button" class="on" data-act="unlink" data-id="${x.id}">${esc(label(x))} ✕</button>`).join('')}</div>` : '<p class="hint">Nessuna pianta collegata.</p>'}
      ${stand.length > linked.length ? `<p class="hint">Chioma unica con: ${esc(stand.map((x) => x.data.number).join(', '))} (${stand.length + 1} piante)</p>` : ''}
      <select data-act="link-tree"><option value="">+ Collega un'altra pianta…</option>${siteTrees.filter((x) => !linked.includes(x)).map((x) => opt(x.id, '', `N° ${x.data.number} – ${x.data.species || 'specie da definire'}`)).join('')}</select>
      ${prev && !linked.includes(prev) ? `<button class="secondary small" data-act="link-prev" data-id="${prev.id}">Collega alla precedente (${esc(label(prev))})</button>` : ''}
    </div>`;

  const critTypes = (zone) => Object.entries(CRITICITA).filter(([, c]) => c.zones.includes(zone)).map(([k]) => k);
  const critField = (e, [k, lbl, kind, options]) => {
    const tg = `ev:${e.id}`;
    if (kind === 'seg') return field(lbl, seg(tg, k, e[k], options), 'span2');
    if (kind === 'select') return field(lbl, select(tg, k, e[k], options), 'span2');
    if (kind === 'area') return field(lbl, area(tg, k, e[k], 2), 'span2');
    return field(lbl, text(tg, k, e[k], kind === 'num' ? 'inputmode="decimal"' : ''), kind === 'text' ? 'span2' : '');
  };
  const evPhotos = (e) => inspFiles.filter((f) => f.data.evidence_id === e.id);
  const evidenceCard = (e) => `<div class="evidence sev-${(e.severity || '').toLowerCase()}" data-evid="${e.id}">
      <div class="ev-head"><span>Criticità – ${esc(zoneLabel[e.zone])}</span>${photoButtons(e.zone, e.id)}</div>
      ${select(`ev:${e.id}`, 'type', e.type, critTypes(e.zone))}
      ${CRITICITA[e.type]?.fields.length ? `<div class="crit-details">${CRITICITA[e.type].fields.map((f) => critField(e, f)).join('')}</div>` : ''}
      ${field('Esposizione', seg(`ev:${e.id}`, 'exposure', e.exposure, EXPOSURE))}
      <button class="secondary small" data-act="m-exposure" data-id="${e.id}">🧭 Rileva con la bussola</button>
      <div class="row">${e.zone === 'ambiente'
    ? field('Distanza dal colletto [m]', text(`ev:${e.id}`, 'distance', e.distance, 'inputmode="decimal"'))
    : field('Altezza da terra [m]', text(`ev:${e.id}`, 'height', e.height, 'inputmode="decimal"'))}
      ${field('Estensione', text(`ev:${e.id}`, 'extent', e.extent, 'placeholder="es. 30×10 cm"'))}</div>
      ${field('Gravità', seg(`ev:${e.id}`, 'severity', e.severity, SEVERITY))}
      ${field('Richiede approfondimento strumentale', seg(`ev:${e.id}`, 'needs_instr', e.needs_instr, ['No', 'Sì']))}
      ${field('Note', area(`ev:${e.id}`, 'notes', e.notes, 2))}
      ${thumbs(evPhotos(e))}
      <button class="link danger small" data-act="del-ev" data-id="${e.id}">Rimuovi criticità</button>
    </div>`;
  const critSummary = (e) => {
    const extra = [e.fungus || e.insect || e.structure || e.line, e.exposure, e.severity, e.needs_instr === 'Sì' ? 'da approfondire' : ''].filter(Boolean);
    const n = evPhotos(e).length;
    return `<li><a data-goto="${e.id}"><b>${esc(zoneLabel[e.zone])} · ${esc(e.type || 'tipo da indicare')}</b>
      <small>${esc(extra.join(' · '))}${n ? ` · ${n} foto` : ' · <span class="warn">senza foto</span>'}</small></a></li>`;
  };

  const instrRow = (r, n) => `<div class="evidence" data-rowid="${r.id}">
      <div class="row"><b>R${n}</b>${field('N° misura', text(`row:${r.id}`, 'n_mis', r.n_mis, 'inputmode="numeric"'))}
      ${field('H [cm]', text(`row:${r.id}`, 'h', r.h, 'inputmode="decimal"'))}${field('Ø [cm]', text(`row:${r.id}`, 'd', r.d, 'inputmode="decimal"'))}</div>
      ${field('Posizione', text(`row:${r.id}`, 'pos', r.pos, 'placeholder="es. Colletto, contrafforte"'))}
      ${field('Esposizione', seg(`row:${r.id}`, 'exp', r.exp, SECTORS))}
      <button class="secondary small" data-act="m-row" data-id="${r.id}">🧭 Rileva con la bussola</button>
      ${field('t rilevato [cm] (legno sano residuo)', text(`row:${r.id}`, 't', r.t, 'inputmode="decimal"'))}
      <p class="hint" data-calc="tlim:${r.id}"></p>
      ${field('Commento', area(`row:${r.id}`, 'comment', r.comment, 2))}
      <button class="link danger small" data-act="del-row" data-id="${r.id}">Rimuovi misura</button>
    </div>`;

  // Analisi nell'ordine della relazione: contesto, radici, colletto, tronco, chioma.
  const sections = [['id', 'Pianta'], ['foto', 'Foto'], ['misure', 'Misure'], ['contesto', 'Contesto'],
    ['radici', 'Radici'], ['colletto', 'Colletto'], ['tronco', 'Tronco'], ['chioma', 'Chioma'], ['vita', 'Vitalità'],
    ['crit', `Criticità (${i.evidences.length})`], ['prove', 'Prove'], ['cpc', 'CPC'], ['int', 'Interventi']];
  const noWorks = i.int_required === 'NO';

  main.innerHTML = `<div class="tree-layout">${treeSide(site, allTrees, insps, files, tree)}<div class="tree-main">
    <nav class="jump">${sections.map(([k, l]) => `<a data-jump="${k}">${l}</a>`).join('')}<a data-act="tree-on-map">Planimetria</a></nav>
    ${dupNumber ? `<div class="missing">Il numero ${esc(t.number)} è già usato da un'altra pianta del parco: cambialo.</div>` : ''}
    ${i.copied_from ? `<div class="missing copied">📋 Dati copiati dalla pianta n. ${esc(i.copied_from)} (senza foto, misure e criticità):
      verifica in particolare CPC, impatto e interventi. <button class="secondary small" data-act="copied-ok">Verificato</button></div>` : ''}
    ${miss.length ? `<div class="missing missing-state">Da completare: ${esc(miss.join(', '))}</div>` : '<div class="missing missing-state ok">Scheda completa</div>'}
    <div class="quick">
      <button class="secondary${recording ? ' rec' : ''}" data-act="voice">${recording ? '⏹ Ferma la registrazione' : '🎙️ Nota vocale'}</button>
      <button class="secondary" data-act="guide">📸 Foto guidate</button>
    </div>
    <div id="voice-box"></div>
    <div id="coherence"></div>
    <div class="photocheck"><button class="secondary small" data-act="photocheck">🔍 Controlla foto e note con l'IA</button>
      <div id="photocheck"></div></div>

    <div class="tree-body">
    <section class="card" id="s-id">
      <div class="row">${field('N° / cartellino', text('tree', 'number', t.number, 'inputmode="numeric"'), 'w30')}
      ${field('Specie', `<input data-t="tree" data-k="species" value="${esc(t.species)}" data-suggest autocomplete="off" placeholder="Scrivi il nome scientifico o comune">`)}</div>
      ${field('Nome comune', text('tree', 'common', t.common))}
      ${identifyBlock(idPhotos)}
      ${field('Gruppo', select('tree', 'group_id', t.group_id, siteGroupsList.map((g) => [g.id, `${g.data.code} ${g.data.name}`])))}
      ${siteTrees.length ? field('Crea copia di…', `<select data-act="copy-from"><option value="">📋 Copia le informazioni da un'altra pianta…</option>
        ${siteTrees.map((x) => opt(x.id, '', `N° ${x.data.number} – ${x.data.species || 'specie da definire'}`)).join('')}</select>`) : ''}
      <div class="gps">
        <button class="secondary" data-act="gps">📍 ${t.lat ? 'Aggiorna posizione (media di 1 minuto)' : 'Rileva posizione GPS (media di 1 minuto)'}</button>
        <button class="secondary small" data-act="off-start">📐 Da un punto a distanza (sotto chioma)</button>
        ${offset?.treeId === tree.id ? offsetPanel(offset) : ''}
        <small>${t.lat ? `${t.lat.toFixed(6)}, ${t.lng.toFixed(6)} · ${t.gps_acc === 'manuale' ? 'spostata a mano'
    : t.gps_method === 'distanza' ? `da un punto a ${String(t.gps_from?.dist || "").replace(".", ",")} m verso ${sector(t.gps_from?.bearing || 0)}, ±${t.gps_acc} m stimati`
      : `±${t.gps_acc} m${t.gps_n ? ` (media di ${t.gps_n} letture)` : ''}`}` : 'Posizione non rilevata'}
          ${t.lat && t.gps_acc !== 'manuale' && t.gps_acc > 8 ? ' · <a data-act="tree-on-map">correggi sulla planimetria</a>' : ''}
          ${!t.lat ? ' · <a data-act="tree-on-map">oppure collocala sulla planimetria</a>' : ''}</small>
      </div>
      ${t.lat ? (mapShown === tree.id ? `${mapFullBtn()}<div id="map" class="map"></div><p class="hint">Trascina il segnaposto per correggere la posizione.</p>`
    : '<button class="secondary small" data-act="show-map">🗺️ Mostra sulla mappa</button>') : ''}
      <div class="row">${field('Valutazione del', text('insp', 'date', i.date, 'type="date"'))}
      ${field('Indagine V.T.A.', seg('insp', 'vta', i.vta, ['SI', 'NO']))}</div>
      ${mine.length > 1 ? field('Valutazioni precedenti', `<select data-act="pick-insp">${mine.map((m) => opt(m.id, insp.id, fmtDate(m.data.date))).join('')}</select>`) : ''}
    </section>

    <section class="card" id="s-foto">
      <h3>Foto generali ${photoButtons('generale')}</h3>
      <button class="secondary small" data-act="guide">📸 Foto guidate: pianta intera, bersagli, radici, colletto, tronco, chioma</button>
      <p class="hint">Consigliate: chioma intera, colletto, vista verso i bersagli. Tocca una foto per didascalia o sezione.</p>
      ${thumbs(zonePhotos('generale'))}
    </section>

    <section class="card" id="s-misure">
      <h3>Dimensioni e portamento</h3>
      <div class="row">${field('Circ. colletto [m]', text('insp', 'circ_colletto', i.circ_colletto, 'inputmode="decimal"'))}
      ${field('Circ. 1 m [m]', text('insp', 'circ_1m', i.circ_1m, 'inputmode="decimal" placeholder="es. 1,40 o 1,4+0,9"'))}</div>
      <div class="row">${field('Ø base [cm]', text('insp', 'diam_base', i.diam_base, 'inputmode="decimal" placeholder="es. 71*110"'))}
      ${field('Ø 130 cm [cm]', text('insp', 'diam_130', i.diam_130, 'inputmode="decimal" placeholder="es. 44+21+29"'))}</div>
      <p class="hint" data-calc="diam"></p>
      <div class="row">${field('Altezza [m]', text('insp', 'height', i.height, 'inputmode="decimal"'), 'w30')}
      ${field('Classe di altezza [m]', seg('insp', 'height_class', i.height_class, HEIGHT_CLASSES))}</div>
      <div class="row">${field('Inserzione chioma [m]', text('insp', 'crown_base', i.crown_base, 'inputmode="decimal"'))}
      ${field('Ø chioma [m]', text('insp', 'crown_diam', i.crown_diam, 'inputmode="decimal"'))}</div>
      <p class="hint" data-calc="hd"></p>
      <p class="hint" data-calc="fall"></p>
      <div class="row">${field('Inclinazione [°]', text('insp', 'lean_deg', i.lean_deg, 'inputmode="numeric"'), 'w30')}
      ${field('Verso', select('insp', 'lean_dir', i.lean_dir, EXPOSURE))}</div>
      <div class="row tools"><button class="secondary small" data-act="m-lean">📐 Misura inclinazione</button>
      <button class="secondary small" data-act="m-lean-dir">🧭 Direzione</button></div>
      ${chips('inclinazione', 'inclinazione', i.chips.inclinazione)}
      <p class="hint">Fusti multipli: separa con + (44+21+29). Sezione ovalizzata: usa * (71*110).
        Il diametro si compila da solo dalla circonferenza; se lo correggi a mano resta il tuo valore.</p>
    </section>

    <section class="card" id="s-contesto">
      <h3>Contesto e stazione</h3>
      ${field('Posizione', seg('insp', 'position', i.position, POSITION))}
      ${i.position === 'In gruppo / filare' ? field('Dove, nel gruppo o filare?', seg('insp', 'group_pos', i.group_pos, GROUP_POSITION)) : ''}
      ${field('Esposizione al vento', seg('insp', 'wind', i.wind, WIND))}
      ${chips('stazione', 'stazione', i.chips.stazione)}
      <div class="row">${field('Distanza dal confine [m]', text('insp', 'confine_dist', i.confine_dist, 'inputmode="decimal"'))}
      ${field('Distanza da edifici [m]', text('insp', 'building_dist', i.building_dist, 'inputmode="decimal"'))}</div>
      <p class="hint" data-calc="confine"></p>
      ${field('Bersagli in caso di cedimento', chips('bersagli', 'bersagli', i.chips.bersagli))}
      <h4>Anamnesi (interventi ed eventi pregressi)</h4>
      ${chips('anamnesi', 'anamnesi', i.chips.anamnesi)}
      ${area('insp', 'history', i.history, 2, 'Informazioni dal committente, anno degli interventi, eventi…')}
    </section>

    ${ZONES.map(([z, label]) => `<section class="card" id="s-${z}">
      <h3>${label} ${photoButtons(z)}</h3>
      ${!(i.chips[z] || []).length && !i.evidences.some((e) => e.zone === z) && !i[z] ? `<label class="zone-ok" data-act="zone-ok" data-zone="${z}">✓ Nulla da segnalare · 📷 foto<input type="file" accept="image/*" capture="environment" data-photo="${z}" data-ev="" data-scope="" hidden></label>` : ''}
      ${chips(z, z, i.chips[z])}
      ${area('insp', z, i[z], 2, 'Descrizione')}
      ${z === 'colletto' ? field('Prova acustica (martello)', seg('insp', 'acoustic', i.acoustic, ACOUSTIC)) : ''}
      ${thumbs(zonePhotos(z))}
      ${z === 'chioma' ? crownBlock : ''}
      ${i.evidences.filter((e) => e.zone === z).map(evidenceCard).join('')}
      <button class="secondary small" data-act="add-ev" data-zone="${z}">+ Criticità con foto (${label.toLowerCase()})</button>
    </section>`).join('')}

    <section class="card" id="s-vita">
      <h3>Stato vegetativo</h3>
      ${field('Vigoria', seg('insp', 'vigor', i.vigor, VIGOR))}
      ${field('Fogliame', seg('insp', 'foliage', i.foliage, FOLIAGE))}
      ${field('Densità chioma', seg('insp', 'density', i.density, DENSITY))}
      <div class="row">${field('Disseccamento chioma [%]', text('insp', 'dieback', i.dieback, 'inputmode="numeric"'))}
      ${field('Stadio di sviluppo', select('insp', 'stage', i.stage, STAGE))}</div>
      ${field('Parassiti / note fitosanitarie', area('insp', 'pests', i.pests, 2, 'es. Takahashia japonica, Phyllaphis fagi…'))}
    </section>

    <section class="card" id="s-crit">
      <h3>Ulteriori criticità rilevate</h3>
      <p class="hint">Sulla pianta: funghi, cavità, carie, ferite, fessure, codominanze, insetti, secco, danni radicali.
        Ambientali: radici che sollevano marciapiedi, danni a muretti e recinzioni, interferenze con edifici, linee e sottoservizi, rami su confinanti…</p>
      ${i.evidences.length ? `<ul class="list crit">${i.evidences.map(critSummary).join('')}</ul>` : '<p class="empty">Nessuna criticità registrata.</p>'}
      ${i.evidences.filter((e) => e.zone === 'ambiente').map(evidenceCard).join('')}
      <div class="add-crit">${ZONES.map(([z, l]) => `<button class="secondary small" data-act="add-ev" data-zone="${z}">+ ${l}</button>`).join('')}
        <button class="secondary small env" data-act="add-ev" data-zone="ambiente">+ Ambiente / manufatti</button></div>
    </section>

    <section class="card" id="s-prove">
      <h3>Limiti dell'ispezione</h3>
      ${chips('limiti', 'limiti', i.chips.limiti)}
      <h3>Prove</h3>
      <p class="hint">La prova acustica con il martello si registra nella sezione Colletto.</p>
      ${field('Prova strumentale', seg('insp', 'instrumental', i.instrumental, ['Non necessaria', 'Necessaria', 'Eseguita']))}
      ${i.instrumental && i.instrumental !== 'Non necessaria' ? `
        ${field('Strumento', text('insp', 'instrument', i.instrument ?? 'Resistograph IML PD400'))}
        ${i.instr_rows.map((r, n) => instrRow(r, n + 1)).join('')}
        <button class="secondary small" data-act="add-row">+ Misura (R${i.instr_rows.length + 1})</button>
        ${field('Esito / conclusione strumentale', area('insp', 'instrumental_result', i.instrumental_result, 3))}
        <h4>Referti (PDF o JPG) <label class="cam">📎<input type="file" accept="image/*,application/pdf" multiple data-photo="strumentale" data-kind="strumentale" hidden></label></h4>
        <p class="hint">Referti in altri formati o arrivati dopo: mettili nella cartella "Prove strumentali" del parco sul PC e usa
          "Importa le prove strumentali" nella lista delle piante.</p>
        ${thumbs(zonePhotos('strumentale'))}` : ''}
    </section>

    <section class="card" id="s-cpc">
      <h3>Classe di propensione al cedimento</h3>
      ${seg('insp', 'cpc', i.cpc, CPC.map(([c]) => c))}
      <p class="hint">${esc(CPC.find(([c]) => c === i.cpc)?.[1] || '')}${rec !== undefined ? (rec ? ` · controllo visivo entro ${rec} ann${rec > 1 ? 'i' : 'o'}` : ' · abbattimento') : ''}${i.cpc === 'C/D' ? ' · rivalutare dopo gli interventi (protocollo SIA)' : ''}</p>
      ${field('Impatto [I]', select('insp', 'impact', i.impact, IMPACT.map(([n, l]) => [n, `${n} – ${l}`])))}
      <div class="risk"></div>
      ${field('Intervento urgente / interdire l\'area', seg('insp', 'urgent', i.urgent, ['NO', 'SI']))}
    </section>

    <section class="card" id="s-int">
      <h3>Interventi</h3>
      ${field('Sono richiesti interventi?', seg('insp', 'int_required', i.int_required, ['SI', 'NO']))}
      ${noWorks ? '<p class="hint">Nessun intervento: sintesi e annata sono impostate su "Nessun intervento". Indica comunque il prossimo controllo.</p>' : `
      <h4>Primo intervento</h4>
      ${chips('interventi', 'int1', i.chips.int1)}
      ${otherField('int1', 'int1_other', i.int1_other, i.chips.int1)}
      ${area('insp', 'first_intervention', i.first_intervention, 3, 'Descrizione dettagliata')}
      <div class="row">${field('Annata', select('insp', 'priority', i.priority, [...seasons(), 'Nessun intervento']))}
      ${field('Sintesi', select('insp', 'synthesis', i.synthesis, SYNTHESIS))}</div>
      <h4>Ulteriori interventi</h4>
      ${chips('interventi', 'int2', i.chips.int2)}
      ${otherField('int2', 'int2_other', i.int2_other, i.chips.int2)}
      ${area('insp', 'further_interventions', i.further_interventions, 2, 'Descrizione')}
      ${field('Cadenza', select('insp', 'cadence', i.cadence, CADENCE))}`}
      ${field('Prossimo controllo', text('insp', 'next_check', i.next_check, 'placeholder="es. 2028"'))}
      ${noWorks ? '' : field('Note interventi', area('insp', 'notes', i.notes, 3, 'es. concimazione con alghe, microelementi e micorrize'))}
      ${field('Appunti per la relazione (liberi)', area('insp', 'memo', i.memo, 4))}
      ${voiceFiles.length ? `<h4>Note vocali</h4><ul class="voice-notes">${voiceFiles.map((f) => {
    const note = (i.voice_notes || []).find((v) => v.file_id === f.id);
    return `<li><audio controls preload="none" data-audio="${f.id}"></audio>
          ${note ? `<p>«${esc(note.text)}»</p>` : `<button class="secondary small" data-act="voice-retry" data-id="${f.id}">Trascrivi e smista nei campi</button>`}</li>`;
  }).join('')}</ul>` : ''}
    </section>

    </div>
    <div class="actions">
      <label class="ai-toggle"><input type="checkbox" data-act="copy-next"${pref('vta-copy-next') === '1' ? ' checked' : ''}>
        <span>Nella nuova pianta copia le informazioni di questa (senza foto, misure e criticità)</span></label>
      <button class="primary" data-act="next-tree">Pianta successiva →</button>
      <button class="secondary" data-act="save-phone">Salva le foto di questa pianta sul telefono</button>
      <button class="secondary" data-act="new-insp">Nuova valutazione (copia questa)</button>
      <p class="hint">Cartella sul PC: ${esc(folderName(site, tree, insp))}</p>
      <button class="link danger" data-act="del-tree">Elimina pianta</button>
    </div></div></div>`;
  main.querySelector('.side a.on')?.scrollIntoView({ block: 'nearest' });
  fillThumbs();
  for (const a of main.querySelectorAll('audio[data-audio]')) fileUrl(a.dataset.audio, false).then((u) => { a.src = u; });
  updateCalc();
  showVoice();
  if (t.lat && mapShown === tree.id) treeMap(tree);
}

// ---------------------------------------------------------------- foto guidate

// [zona, titolo, consiglio, didascalia]: una foto per passo, poi si passa da soli al successivo.
const GUIDE = [
  ['generale', 'Pianta intera', 'Allontanati fino a inquadrare tutta la pianta, dal colletto alla cima.', ''],
  ['generale', 'Verso i bersagli', 'Inquadra ciò che verrebbe colpito in caso di cedimento: strada, edifici, vialetti, parcheggi.', 'vista verso i bersagli'],
  ['radici', 'Radici e zolla', 'L’area attorno al colletto: radici affioranti, pavimentazioni, scavi, sollevamenti.', ''],
  ['colletto', 'Colletto', 'Da vicino, girando attorno alla pianta: contrafforti, ferite, carie, carpofori.', ''],
  ['tronco', 'Tronco', 'Dal basso verso l’alto: inclinazione, codominanze, cavità, fessure.', ''],
  ['chioma', 'Chioma', 'Dal basso, verso le inserzioni delle branche: secco, monconi, rami sbilanciati.', ''],
];
let guide = null; // { step, ids, taken }
const guideEl = Object.assign(document.createElement('div'), { id: 'guide', className: 'guide', hidden: true });
document.body.append(guideEl);

function showGuide() {
  if (!guide) { guideEl.hidden = true; return; }
  const [, title, help] = GUIDE[guide.step];
  guideEl.innerHTML = `<div class="guide-box">
      <p class="hint">Foto guidate · pianta ${esc(current.tree?.data.number)} · passo ${guide.step + 1} di ${GUIDE.length}</p>
      <div class="guide-dots">${GUIDE.map((g, k) => `<span class="${k === guide.step ? 'on' : guide.taken[k] ? 'done' : ''}" title="${esc(g[1])}">${guide.taken[k] ? '✓' : k + 1}</span>`).join('')}</div>
      <h3>${esc(title)}</h3>
      <p>${esc(help)}</p>
      <label class="guide-shot">📷 Scatta<input type="file" accept="image/*" capture="environment" data-guide hidden></label>
      <label class="guide-gallery">🖼️ Dalla galleria<input type="file" accept="image/*" multiple data-guide hidden></label>
      <div class="row"><button class="secondary" data-g="prev"${guide.step ? '' : ' disabled'}>← Indietro</button>
        <button class="secondary" data-g="next">${guide.step < GUIDE.length - 1 ? 'Salta →' : 'Fine'}</button></div>
      <button class="link" data-g="end">Chiudi</button>
    </div>`;
  guideEl.hidden = false;
}

async function endGuide() {
  const ids = guide?.ids || [];
  guide = null;
  showGuide();
  await route();
  if (!ids.length || !current.tree) return;
  if (IS_ANDROID) downloadPhotos(await collectPhotos([current.tree.id], ids));
  else offerSave(() => collectPhotos([current.tree.id], ids), `${ids.length} foto guidate salvate nella scheda`);
}

guideEl.addEventListener('change', async (e) => {
  if (!e.target.matches('[data-guide]') || !guide || !current.insp) return;
  const [zone, , , caption] = GUIDE[guide.step];
  const { tree, insp } = current;
  const ids = await addFiles([...e.target.files], {
    site_id: tree.data.site_id, tree_id: tree.id, inspection_id: insp.id, zone, kind: 'photo', evidence_id: '', caption,
  });
  guide.ids.push(...ids);
  guide.taken[guide.step] = (guide.taken[guide.step] || 0) + ids.length;
  if (guide.step < GUIDE.length - 1) { guide.step += 1; showGuide(); } else endGuide();
});

guideEl.addEventListener('click', (e) => {
  const b = e.target.closest('[data-g]');
  if (!b || !guide) return;
  if (b.dataset.g === 'prev') guide.step = Math.max(0, guide.step - 1);
  if (b.dataset.g === 'next' && guide.step < GUIDE.length - 1) guide.step += 1;
  else if (b.dataset.g === 'next' || b.dataset.g === 'end') { endGuide(); return; }
  showGuide();
});

// ---------------------------------------------------------------- nota vocale

// Registrazione WAV mono a 16 kHz: formato che il PC passa direttamente all'IA, uguale su iPhone e Android.
let recording = null;
async function startRecording() {
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    alert('Consenti l\'uso del microfono all\'app (serve l\'indirizzo https).');
    return;
  }
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const src = ctx.createMediaStreamSource(stream);
  const proc = ctx.createScriptProcessor(4096, 1, 1);
  const chunks = [];
  proc.onaudioprocess = (e) => chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
  src.connect(proc);
  proc.connect(ctx.destination);
  const t0 = Date.now();
  recording = {
    stream, ctx, proc, chunks, tree: current.tree, insp: current.insp,
    timer: setInterval(() => {
      const b = main.querySelector('[data-act="voice"]');
      if (b) b.textContent = `⏹ Ferma la registrazione (${Math.round((Date.now() - t0) / 1000)} s)`;
      if (Date.now() - t0 > 180000) stopRecording(); // al massimo 3 minuti per nota
    }, 500),
  };
  const b = main.querySelector('[data-act="voice"]');
  if (b) { b.classList.add('rec'); b.textContent = '⏹ Ferma la registrazione (0 s)'; }
}

function wavOf(chunks, rate, out = 16000) {
  const len = chunks.reduce((a, c) => a + c.length, 0);
  const data = new Float32Array(len);
  let o = 0;
  for (const c of chunks) { data.set(c, o); o += c.length; }
  const k = rate / out;
  const n = Math.floor(len / k);
  const v = new DataView(new ArrayBuffer(44 + n * 2));
  const str = (at, x) => [...x].forEach((ch, j) => v.setUint8(at + j, ch.charCodeAt(0)));
  str(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); str(8, 'WAVE'); str(12, 'fmt ');
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, out, true);
  v.setUint32(28, out * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, 'data'); v.setUint32(40, n * 2, true);
  for (let j = 0; j < n; j++) { // media dei campioni accorpati: filtro semplice contro l'aliasing
    const a = Math.floor(j * k);
    const b = Math.max(a + 1, Math.floor((j + 1) * k));
    let x = 0;
    for (let q = a; q < b; q++) x += data[q];
    v.setInt16(44 + j * 2, Math.max(-1, Math.min(1, x / (b - a))) * 0x7fff, true);
  }
  return new Blob([v], { type: 'audio/wav' });
}

async function stopRecording() {
  const r = recording;
  recording = null;
  if (!r) return;
  clearInterval(r.timer);
  r.proc.disconnect();
  r.stream.getTracks().forEach((x) => x.stop());
  const rate = r.ctx.sampleRate;
  await r.ctx.close();
  const blob = wavOf(r.chunks, rate);
  if (blob.size < 32000) { flash('Registrazione troppo breve'); route(); return; } // meno di un secondo
  const [id] = await addFiles([new File([blob], 'nota vocale.wav', { type: 'audio/wav' })], {
    site_id: r.tree.data.site_id, tree_id: r.tree.id, inspection_id: r.insp.id, zone: 'nota', kind: 'audio', evidence_id: '',
  });
  processVoice(id, r.insp.id);
}

// Campi che l'IA può proporre e voci ammesse: le stesse dei pulsanti della scheda.
function voiceSchema() {
  const ch = (key, label, list) => ({ key: `chips.${key}`, etichetta: label, tipo: 'chips', voci: CHIPS[list] });
  const sc = (key, label, voci) => ({ key, etichetta: label, tipo: 'scelta', voci: voci.map((x) => (Array.isArray(x) ? x[0] : x)) });
  const nu = (key, label) => ({ key, etichetta: label, tipo: 'numero' });
  const tx = (key, label) => ({ key, etichetta: label, tipo: 'testo' });
  return {
    campi: [
      sc('tree.species', 'Specie', SPECIES),
      ...ZONES.flatMap(([z, l]) => [ch(z, `${l} (voci)`, z), tx(z, `${l} (descrizione)`)]),
      ch('stazione', 'Stazione', 'stazione'), ch('bersagli', 'Bersagli', 'bersagli'), ch('anamnesi', 'Anamnesi', 'anamnesi'),
      ch('inclinazione', 'Inclinazione (voci)', 'inclinazione'), ch('limiti', 'Limiti dell\'ispezione', 'limiti'),
      ch('int1', 'Primo intervento', 'interventi'), ch('int2', 'Ulteriori interventi', 'interventi'),
      nu('circ_1m', 'Circonferenza a 1 m [m]'), nu('circ_colletto', 'Circonferenza al colletto [m]'), nu('height', 'Altezza [m]'),
      nu('crown_base', 'Inserzione chioma [m]'), nu('crown_diam', 'Ø chioma [m]'), nu('lean_deg', 'Inclinazione [°]'),
      sc('lean_dir', 'Verso dell\'inclinazione', EXPOSURE), nu('dieback', 'Disseccamento chioma [%]'),
      nu('confine_dist', 'Distanza dal confine [m]'), nu('building_dist', 'Distanza da edifici [m]'),
      sc('position', 'Posizione', POSITION), sc('group_pos', 'Posizione nel gruppo', GROUP_POSITION),
      sc('wind', 'Esposizione al vento', WIND), sc('acoustic', 'Prova acustica', ACOUSTIC), sc('vigor', 'Vigoria', VIGOR),
      sc('foliage', 'Fogliame', FOLIAGE), sc('density', 'Densità chioma', DENSITY), sc('stage', 'Stadio di sviluppo', STAGE),
      sc('cpc', 'Classe CPC', CPC), sc('impact', 'Impatto (1-10)', IMPACT), sc('urgent', 'Intervento urgente', ['SI', 'NO']),
      sc('int_required', 'Sono richiesti interventi', ['SI', 'NO']), sc('synthesis', 'Sintesi interventi', SYNTHESIS),
      tx('history', 'Anamnesi (note)'), tx('pests', 'Parassiti / note fitosanitarie'),
      tx('first_intervention', 'Primo intervento (descrizione)'), tx('further_interventions', 'Ulteriori interventi (descrizione)'),
      tx('notes', 'Note interventi'), tx('next_check', 'Prossimo controllo (anno)'),
    ],
    criticita: CRITICITA_ZONES, esposizione: EXPOSURE, gravita: SEVERITY,
  };
}

let voiceRes = null; // ultima nota elaborata: { inspId, ok, transcript, proposals, skipped, unassigned }
async function processVoice(fileId, inspId) {
  voiceRes = { inspId, busy: true };
  showVoice();
  await syncAll();
  const live = () => (current.insp?.id === inspId ? current.insp : null);
  const insp = live() || await db.get(inspId);
  const tree = current.tree?.id === insp.data.tree_id ? current.tree : await db.get(insp.data.tree_id);
  const fd = new FormData();
  if ((await db.pendingBlobs()).some((b) => b.id === fileId)) fd.append('audio', await fileBlob(fileId), `${fileId}.wav`);
  else fd.append('id', fileId);
  const { memo, voice_notes: _, ...cur } = insp.data;
  fd.append('payload', JSON.stringify({ current: { ...cur, tree: { species: tree.data.species } }, schema: voiceSchema() }));
  let r;
  try {
    r = await (await fetch('api/voice', { method: 'POST', body: fd })).json();
  } catch (e) {
    r = { ok: false, error: 'Serve la connessione con il PC: la registrazione resta nella scheda, puoi elaborarla dopo.' };
  }
  voiceRes = { inspId, fileId, ...r };
  if (r.ok) { // la trascrizione resta nella scheda, sotto gli appunti
    const doc = live() || await db.get(inspId);
    doc.data.voice_notes = [...(doc.data.voice_notes || []).filter((v) => v.file_id !== fileId),
      { file_id: fileId, text: r.transcript, at: Date.now() }];
    await db.put('inspections', doc.id, doc.data);
    scheduleSync();
  }
  if (live() && !document.activeElement?.matches('input,textarea,select')) route();
  else showVoice();
}

function showVoice() {
  const box = main.querySelector('#voice-box');
  if (!box) return;
  const r = voiceRes;
  if (!r || r.inspId !== current.insp?.id) { box.innerHTML = ''; return; }
  if (r.busy) { box.innerHTML = '<div class="missing ok">🎙️ Nota registrata: il PC la trascrive e la smista nei campi (circa mezzo minuto). Intanto puoi continuare.</div>'; return; }
  if (!r.ok) {
    box.innerHTML = `<div class="missing">${esc(r.error)}${r.fileId ? ` <button class="secondary small" data-act="voice-retry" data-id="${r.fileId}">Riprova</button>` : ''}</div>`;
    return;
  }
  const show = (p) => (p.key === 'criticita'
    ? [`${ZONE_LABELS[p.value.zone]}: ${p.value.type}`, p.value.exposure, p.value.severity, p.value.height && `a ${p.value.height} m`, p.value.notes].filter(Boolean).join(' · ')
    : Array.isArray(p.value) ? p.value.join(', ') : p.value);
  box.innerHTML = `<div class="voice-res">
      <h4>🎙️ Nota vocale</h4>
      <p class="transcript">«${esc(r.transcript)}»</p>
      ${r.proposals.length || r.unassigned ? `<p class="hint">Proposte per i campi ancora vuoti (quelli già compilati non si toccano): togli la spunta a quelle sbagliate.</p>
      <ul class="voice-props">${r.proposals.map((p, n) => `<li><label><input type="checkbox" data-vp="${n}" checked>
        <span><b>${esc(p.label)}</b>: ${esc(show(p))}</span></label></li>`).join('')}
        ${r.unassigned ? `<li><label><input type="checkbox" data-vp="memo" checked><span><b>Agli appunti</b>: ${esc(r.unassigned)}</span></label></li>` : ''}</ul>
      <button class="primary small" data-act="voice-apply">Inserisci le selezionate</button>` : '<p class="hint">Nessuna informazione nuova per i campi vuoti.</p>'}
      ${r.skipped?.length ? `<details><summary class="hint">Non inserite perché già compilate (${r.skipped.length})</summary>
        <ul>${r.skipped.map((x) => `<li>${esc(x.label)}: ${esc(x.value)} <small>(${esc(x.why)})</small></li>`).join('')}</ul></details>` : ''}
      <button class="link small" data-act="voice-close">Chiudi</button>
    </div>`;
}

function applyVoice() {
  const r = voiceRes;
  const i = current.insp.data;
  const t = current.tree.data;
  let n = 0;
  for (const k of [...main.querySelectorAll('[data-vp]:checked')].map((c) => c.dataset.vp)) {
    if (k === 'memo') { i.memo = [i.memo, r.unassigned].filter(Boolean).join('\n'); n += 1; continue; }
    const p = r.proposals[Number(k)];
    if (p.key === 'criticita') { i.evidences.push({ id: uuid(), ...p.value }); n += 1; continue; }
    if (p.key.startsWith('chips.')) {
      const list = (i.chips[p.key.slice(6)] ||= []);
      for (const v of p.value) if (!list.includes(v)) { list.push(v); n += 1; }
      continue;
    }
    const [obj, key] = p.key.startsWith('tree.') ? [t, p.key.slice(5)] : [i, p.key];
    if (!isEmpty(obj[key])) continue; // compilato a mano nel frattempo: resta il valore del tecnico
    obj[key] = p.value;
    n += 1;
    if (key === 'species') { const sp = SPECIES.find(([x]) => x === p.value); if (sp && !t.common) t.common = sp[1]; }
    const dk = { circ_1m: 'diam_130', circ_colletto: 'diam_base' }[key];
    if (dk && isEmpty(i[dk])) { i[dk] = diamFromCirc(p.value); i[`${dk}_auto`] = i[dk]; }
    if (key === 'height' && num(p.value) && !i.height_class) i.height_class = heightClass(num(p.value));
  }
  save('trees', current.tree);
  save('inspections', current.insp);
  voiceRes = null;
  flash(`${n} informazioni inserite`);
  setTimeout(route, 450);
}

// ---------------------------------------------------------------- regolamenti e prove strumentali

async function loadRules(site) {
  const box = main.querySelector('#rules-box');
  if (!box) return;
  const d = site.data;
  let r;
  try {
    r = await (await fetch(`api/rules?comune=${encodeURIComponent(d.comune || '')}&park=${encodeURIComponent(d.park || '')}&constraints=${encodeURIComponent(d.constraints || '')}`)).json();
  } catch (e) { return; }
  if (!main.contains(box)) return;
  if (!r.ok) { box.innerHTML = `<p class="hint">${esc(r.error)}</p>`; return; }
  main.querySelector('#park-list').innerHTML = r.parks.map((x) => `<option value="${esc(x)}">`).join('');
  const local = r.docs.filter((x) => x.kind !== 'generale');
  const general = r.docs.length - local.length;
  const bodies = [...new Set(local.map((x) => x.body))];
  const ofComune = bodies.some((x) => x.toLowerCase() === (d.comune || '').trim().toLowerCase());
  box.innerHTML = `<div class="rules">
      <h4>📚 Regolamenti usati per la relazione</h4>
      ${bodies.length ? `<ul>${bodies.map((x) => {
    const list = local.filter((y) => y.body === x);
    return `<li><details><summary><b>${esc(x)}</b>: ${list.length} document${list.length > 1 ? 'i' : 'o'}</summary>
          <small>${esc(list.map((y) => y.name).join(' · '))}</small></details></li>`;
  }).join('')}</ul>` : `<p class="hint">Nessun regolamento ${d.comune ? `per ${esc(d.comune)}` : 'del comune'}${d.park ? ` o per ${esc(d.park)}` : ''}.</p>`}
      ${general ? `<p class="hint">Più ${general} document${general > 1 ? 'i' : 'o'} di normativa regionale e nazionale.</p>` : ''}
      ${d.comune && !r.comune_exists && !ofComune ? `<button class="secondary small" data-act="rules-folder">📁 Crea la cartella del Comune di ${esc(d.comune)}</button>` : ''}
      <p class="hint">Cartelle sul PC: ${esc(r.base)}${d.comune && r.comune_exists ? `<br>Comune: ${esc(r.comune_folder)}` : ''}</p>
    </div>`;
}

function instrResult(r) {
  if (!r.ok) return `<div class="missing">${esc(r.error)}</div>`;
  return `<div class="missing ${r.imported.length ? 'ok' : ''}">${r.imported.length
    ? `Importati ${r.imported.length} file: ${esc(r.imported.map((x) => `n. ${x.number} ← ${x.file}`).join('; '))}`
    : 'Nessun file nuovo da importare.'}</div>
    ${r.unmatched.length ? `<p class="hint warn">Senza numero di pianta riconoscibile (rinominali, es. "P12_${esc(r.unmatched[0])}"): ${esc(r.unmatched.join('; '))}</p>` : ''}
    ${r.unknown.length ? `<p class="hint warn">Formato non leggibile, esporta in PDF o immagine: ${esc(r.unknown.join('; '))}</p>` : ''}
    <p class="hint">Cartella: ${esc(r.folder)}</p>`;
}

async function importInstruments(btn) {
  const site = current.site;
  btn.disabled = true;
  btn.textContent = 'Importazione in corso…';
  await syncAll();
  let r;
  try {
    r = await (await fetch(`api/sites/${site.id}/instruments`, { method: 'POST' })).json();
  } catch (e) {
    r = { ok: false, error: 'Il PC non risponde: controlla che sia acceso e che Tailscale sia attivo.' };
  }
  instrRes = { siteId: site.id, ...r };
  await syncAll(); // le schede ricevono i referti
  if (current.site?.id === site.id) route();
}

// ---------------------------------------------------------------- riconoscimento della specie

let idOrgan = 'leaf'; // parte che si sta fotografando
const normSp = (s) => String(s || '').toLowerCase().replace(/×/g, 'x').replace(/\s+/g, ' ').trim();

// Candidato da toccare per compilare specie e nome comune (con i nomi dell'elenco dell'app, se la specie c'è).
// Segnalazioni GBIF: in zona (50 km), in Italia, oppure quasi assente (meno di 3 segnalazioni in Italia).
const RARE = 3;
function presenceBadge(p) {
  if (!p) return '';
  if (p.italia < RARE) return `<small class="warn">⚠ ${p.italia ? `solo ${p.italia} segnalazion${p.italia > 1 ? 'i' : 'e'}` : 'nessuna segnalazione'} in Italia</small>`;
  return `<small>📍 ${p.zona ? `segnalata in zona (${p.zona})` : `segnalata in Italia (${p.italia})${p.zona === 0 ? ', non in zona' : ''}`}</small>`;
}

// Riquadro del riconoscimento, nella scheda pianta e nel preventivo (scope 'quote').
const identifyBlock = (photos, scope = '') => `<div class="identify">
    <h4>🔍 Riconosci la specie dalle foto ${photoButtons('riconoscimento', '', scope)}</h4>
    <p class="hint">Scegli la parte e fotografala da vicino: foglia o aghi, frutti o pigne, corteccia. Più parti diverse
      (fino a 5 foto) danno un risultato più sicuro.${scope === 'quote' ? ' Queste foto non vanno nel Word del preventivo.' : ' Le foto restano nella scheda.'}</p>
    <div class="seg">${ORGANS.map(([v, l]) => `<button type="button" data-act="organ" data-v="${v}" class="${v === idOrgan ? 'on' : ''}">${l}</button>`).join('')}</div>
    ${thumbsOf(photos)}
    ${photos.length ? `<button class="primary small" data-act="identify">Riconosci la specie (${photos.length} foto)</button>` : ''}
    <div id="identify-result"></div>
  </div>`;

const speciesList = (s) => String(s || '').split(',').map((x) => x.trim()).filter(Boolean);

// Dove si sta riconoscendo: scheda pianta (una specie) o preventivo (elenco di specie separate da virgola).
function idContext() {
  if (current.quote) {
    const d = current.quote.data;
    return { key: current.quote.id, files: current.files, pos: null, chosen: speciesList(d.species),
      place: [d.site_comune, d.site_prov && `(${d.site_prov})`].filter(Boolean).join(' ') };
  }
  const t = current.tree.data;
  const s = current.site?.data || {};
  return { key: current.tree.id, files: current.files.filter((f) => f.data.inspection_id === current.insp.id),
    pos: t.lat ? { lat: t.lat, lng: t.lng } : null, chosen: speciesList(t.species),
    place: [s.comune, s.prov && `(${s.prov})`].filter(Boolean).join(' ') };
}

function candidate(sp, common, extra, p) {
  const k = SPECIES.find(([s]) => normSp(s) === normSp(sp));
  const name = k ? k[0] : sp;
  const com = k ? k[1] : common || '';
  return `<li><button type="button" class="cand${idContext().chosen.some((c) => normSp(c) === normSp(name)) ? ' on' : ''}${p && p.italia < RARE ? ' rare' : ''}" data-act="pick-species" data-sp="${esc(name)}" data-common="${esc(com)}">
    <span><i>${esc(name)}</i>${com ? ` · ${esc(com)}` : ''}</span>${extra}${presenceBadge(p)}
    <span class="cand-notes" data-notes="${esc(normSp(sp))}"></span></button></li>`;
}

// Pl@ntNet propone le specie (in pochi secondi), poi l'IA aggiunge i caratteri da verificare guardando le stesse foto.
const plantnetCand = (c) => {
  const pct = Math.round(c.score * 100);
  return candidate(c.species, c.common, `<small>${esc(c.family)}</small><span class="score"><span><i style="width:${Math.min(100, pct * 2)}%"></i></span>${pct}%</span>`, c.presence);
};

async function identifySpecies(btn) {
  const box = main.querySelector('#identify-result');
  const ctx = idContext();
  const list = ctx.files.filter((f) => f.data.zone === 'riconoscimento').slice(-5);
  btn.disabled = true;
  btn.textContent = 'Riconoscimento in corso…';
  let r;
  try {
    const fd = new FormData();
    // Le foto vanno comunque inviate al PC: prima si sincronizza e poi si indicano solo i loro codici,
    // così il telefono non spedisce due volte foto da diversi MB. Se qualcuna non è partita, si manda quella.
    await syncAll();
    const waiting = new Set((await db.pendingBlobs()).map((b) => b.id));
    for (const f of list) {
      if (waiting.has(f.id)) fd.append('images', await fileBlob(f.id), `${f.id}.${f.data.ext || 'jpg'}`);
      else fd.append('ids', f.id);
      fd.append('organs', f.data.organ || 'auto');
    }
    // Pl@ntNet non sa dove siamo: con la posizione le specie si riordinano secondo le segnalazioni in zona e in Italia.
    const pos = ctx.pos || await quickPosition();
    if (pos) { fd.append('lat', pos.lat); fd.append('lng', pos.lng); }
    fd.append('place', ctx.place);
    r = await (await fetch('api/identify', { method: 'POST', body: fd })).json();
  } catch (e) {
    r = { ok: false, error: 'Serve la connessione con il PC per il riconoscimento.' };
  }
  btn.disabled = false;
  btn.textContent = `Riconosci la specie (${list.length} foto)`;
  if (!r.ok) { box.innerHTML = `<div class="missing">${esc(r.error)}</div>`; return; }
  box.innerHTML = `${r.error ? `<p class="hint warn">${esc(r.error)}</p>` : ''}
    ${r.candidates.length ? '<p class="hint">Specie probabili secondo Pl@ntNet, riordinate secondo le segnalazioni in zona e in Italia: tocca quella giusta per inserirla.</p>' : ''}
    <ul class="cands">${r.candidates.slice(0, 6).map(plantnetCand).join('')}</ul>
    ${r.candidates.length > 6 ? `<details><summary class="hint">Altre ${r.candidates.length - 6} specie meno probabili</summary>
      <ul class="cands">${r.candidates.slice(6).map(plantnetCand).join('')}</ul></details>` : ''}
    <p class="hint" id="id-ai">L'IA sta confrontando le foto con le specie proposte…</p>
    ${r.remaining != null ? `<p class="hint">Riconoscimenti Pl@ntNet ancora disponibili oggi: ${r.remaining}</p>` : ''}`;
  let n;
  try {
    n = await (await fetch(`api/identify/${r.id}/notes?species=${encodeURIComponent(ctx.chosen.join(', '))}`, { method: 'POST' })).json();
  } catch (e) {
    n = { ok: false };
  }
  if ((current.quote?.id || current.tree?.id) !== ctx.key || !main.contains(box)) return; // nel frattempo si è passati ad altro
  const ai = box.querySelector('#id-ai');
  if (!n.ok) { ai.textContent = n.error ? `Caratteri da verificare non disponibili: ${n.error}` : ''; return; }
  const notesOf = (sp) => box.querySelector(`[data-notes="${CSS.escape(normSp(sp))}"]`);
  const others = (n.altre || []).filter((c) => !notesOf(c.specie));
  const aiCand = (c) => candidate(c.specie, c.nome_comune,
    `<small>proposta dell'IA · probabilità ${esc(c.probabilita || 'non indicata')}</small>`, c.presence);
  const ul = box.querySelector('.cands');
  ul.insertAdjacentHTML('beforeend', others.map(aiCand).join(''));
  // Riordino col giudizio dell'IA: prima le probabili, in fondo le escluse e quelle quasi assenti in Italia.
  const RANK = { alta: 0, probabile: 0, media: 1, possibile: 1, bassa: 2, 'da escludere': 3 };
  for (const c of [...(n.candidati || []), ...others]) {
    const el = notesOf(c.specie);
    if (!el) continue;
    const verdict = c.giudizio || c.probabilita;
    el.textContent = `${c.giudizio ? `IA: ${c.giudizio}. ` : ''}${c.caratteri || ''}`;
    const btnEl = el.closest('.cand');
    const rare = btnEl.classList.contains('rare'); // quasi assente in Italia secondo GBIF
    btnEl.classList.toggle('rare', rare || c.giudizio === 'da escludere');
    btnEl.parentElement.dataset.rank = (RANK[verdict] ?? 1.5) + (rare ? 2 : 0);
  }
  [...ul.children].map((li, i) => [li, Number(li.dataset.rank ?? (li.querySelector('.rare') ? 3.5 : 1.5)), i])
    .sort((a, b) => a[1] - b[1] || a[2] - b[2]).forEach(([li]) => ul.append(li));
  ai.textContent = n.nota ? `Nota dell'IA: ${n.nota}` : '';
}

let mapShown = null; // pianta di cui si è aperta la mappa

async function treeMap(tree) {
  try {
    const L = await loadLeaflet();
    const map = L.map('map', { scrollWheelZoom: false }).setView([tree.data.lat, tree.data.lng], 19);
    curMap = map;
    satellite(L, map);
    L.marker([tree.data.lat, tree.data.lng], { draggable: true }).addTo(map).on('dragend', (e) => {
      const p = e.target.getLatLng();
      Object.assign(tree.data, { lat: p.lat, lng: p.lng, gps_acc: 'manuale' });
      save('trees', tree);
    });
  } catch (e) {
    document.getElementById('map')?.remove();
  }
}

async function viewPhoto(id) {
  const f = await db.get(id);
  if (!f) return;
  const ov = document.getElementById('viewer');
  const zones = Object.entries(ZONE_LABELS);
  const evs = (current.insp?.data.evidences || []).filter((e) => e.zone === f.data.zone);
  ov.innerHTML = `<img data-file="${id}" data-full alt="">
    <div class="viewer-bar">
      <input placeholder="Didascalia (es. ferita a nord)" data-caption value="${esc(f.data.caption)}">
      <div class="row"${f.data.tree_id ? '' : ' hidden'}>
        <select data-move="zone">${zones.map(([z, l]) => opt(z, f.data.zone, l)).join('')}</select>
        <select data-move="evidence_id">${opt('', f.data.evidence_id, 'Nessuna criticità')}${evs.map((e) => opt(e.id, f.data.evidence_id, e.type || 'Criticità')).join('')}</select>
      </div>
      <div class="row">
        <button class="link danger" data-act="del-file">Elimina</button>
        <button class="primary" data-act="close-viewer">Chiudi</button>
      </div>
    </div>`;
  ov.hidden = false;
  ov.dataset.id = id;
  fillThumbs(ov);
}

// ---------------------------------------------------------------- preventivi (indagini di stabilità, Dott. Agr. Simone Faggiana)

const Q_STATUS = [['bozza', 'Bozza'], ['inviato', 'Inviato'], ['accettato', 'Accettato'], ['rifiutato', 'Rifiutato']];
const Q_TITLE = ['Spettabile', 'Egregio', 'Gentile', 'Egregio Sig.', 'Gentile Sig.ra', 'Egregio Dott.', 'Egregio Avv.'];
const Q_CLIENT_TYPE = ['Privato', 'Condominio', 'Azienda', 'Ente pubblico'];
const Q_CLIENT_STATUS = ['Nuovo Cliente', 'Già Cliente', 'ex-cliente'];
const Q_ORIGIN = ['Web', 'Passaparola', 'Indotto', 'da cliente', 'da fornitore', 'Pagine Gialle', 'Dato non rilevato'];
const Q_SITE_KIND = ['Condominio', 'Abitazione privata', 'Azienda', 'Ente pubblico', 'Parco pubblico'];
const Q_REASON = ['Prezzo alto', 'Offerta sostituita', 'Nessuna risposta', 'Altro'];
const STATUS_ICON = { bozza: '📝', inviato: '📨', accettato: '✅', rifiutato: '❌' };

function viewMenu() {
  header('VTA Rilievi');
  current = {};
  main.innerHTML = `
    <a class="tile" href="#/indagini"><span>🌳</span><b>Indagini</b><small>Parchi, piante, rilievi V.T.A. e relazioni</small></a>
    <a class="tile" href="#/preventivi"><span>📝</span><b>Preventivi</b><small>Preventivi per le indagini di stabilità, registro offerte</small></a>
    <p class="hint">Tecnico su questo telefono: <b>${esc(tech() || 'non indicato')}</b>
      <button class="link small" data-act="set-tech">cambia</button> (serve per il lavoro in squadra)</p>`;
}

async function viewQuotes() {
  header('Preventivi', '#/');
  current = {};
  const qs = await db.all('quotes');
  qs.sort((a, b) => (b.data.date || '').localeCompare(a.data.date || '') || (b.data.created_at || 0) - (a.data.created_at || 0));
  main.innerHTML = `
    <button class="primary big" data-act="new-quote">+ Nuovo preventivo</button>
    <ul class="list">${qs.map((q) => {
    const d = q.data;
    return `<li><a href="#/quote/${q.id}"><b>${STATUS_ICON[d.status || 'bozza']} ${esc(d.site_name || d.client || 'Senza nome')}</b>
        <small>${esc([fmtDate(d.date), d.client, d.site_comune].filter(Boolean).join(' · '))}</small>
        <span class="badge">${num(d.price) ? `${esc(d.price)} €` : esc(Q_STATUS.find(([k]) => k === (d.status || 'bozza'))[1])}</span></a></li>`;
  }).join('') || '<li class="empty">Nessun preventivo: creane uno dopo il sopralluogo.</li>'}</ul>`;
}

function quoteMissing(d) {
  const m = [];
  if (!d.client) m.push('committente');
  if (!d.client_address) m.push('indirizzo del committente');
  if (!d.site_address || !d.site_comune) m.push('indirizzo del sito');
  if (!num(d.n_trees) && !d.subject) m.push('numero di piante o descrizione');
  if (!num(d.price)) m.push('importo');
  return m;
}

async function viewQuote(id) {
  const q = await db.get(id);
  if (!q || q.deleted) { location.hash = '#/preventivi'; return; }
  header(q.data.site_name || q.data.client || 'Preventivo', '#/preventivi');
  const d = q.data;
  const all = (await db.all('files')).filter((f) => f.data.quote_id === q.id)
    .sort((a, b) => (a.data.created_at || 0) - (b.data.created_at || 0));
  current = { quote: q, files: all };
  if (quoteShown !== q.id) { // altro preventivo: ricerca in anagrafica e specie da contare ripartono da zero
    quoteShown = q.id;
    anaOpen = false;
    anaAdmin = false;
    anaQuery = '';
    anaHint = '';
    countSp = '';
  }
  const files = all.filter((f) => f.data.zone !== 'riconoscimento'); // le foto ravvicinate per la specie non vanno nel Word
  const ids = files.map((f) => f.id);
  if (JSON.stringify(ids) !== JSON.stringify(d.photo_ids || [])) { d.photo_ids = ids; save('quotes', q); }
  const miss = quoteMissing(d);
  main.innerHTML = `<div class="cols">
    <section class="card"><h3>Stato</h3>
      ${seg('quote', 'status', d.status || 'bozza', Q_STATUS)}
      <div data-reason${d.status === 'rifiutato' ? '' : ' hidden'}>${field('Motivazione', seg('quote', 'reject_reason', d.reject_reason, Q_REASON))}</div>
      <div class="row">${field('Data offerta', text('quote', 'date', d.date, 'type="date"'))}${field('Sopralluogo', text('quote', 'inspection_date', d.inspection_date, 'type="date"'))}</div>
      <div id="q-register">${d.register ? `<p class="hint">${d.register.ok ? `🗒️ Registro offerte aggiornato (foglio ${esc(d.register.sheet)}, riga ${esc(d.register.row)}) il ${esc(d.register.at)}.` : `⚠️ Registro non aggiornato: ${esc(d.register.error)}`}</p>` : ''}</div>
    </section>
    <section class="card"><h3>Committente</h3>
      <label class="ai-toggle"><input type="checkbox" data-act="ana-toggle"${anaOpen ? ' checked' : ''}><span>Cliente già in anagrafica: cerca e compila</span></label>
      <div id="ana"${anaOpen ? '' : ' hidden'}>
        <input type="search" id="ana-q" class="search" value="${esc(anaQuery)}" placeholder="Ragione sociale, comune, amministratore o codice" autocomplete="off">
        <p class="hint" id="ana-hint">${esc(anaHint)}</p>
        <ul class="cands" id="ana-res"></ul>
      </div>
      ${field('Titolo', `<input data-t="quote" data-k="client_title" value="${esc(d.client_title || 'Spettabile')}" list="q-titles">`)}
      <datalist id="q-titles">${Q_TITLE.map((t) => `<option value="${esc(t)}">`).join('')}</datalist>
      ${field('Committente (ragione sociale o nominativo)', text('quote', 'client', d.client, 'placeholder="es. STUDIO ROSSI AMMINISTRAZIONI"'))}
      ${field('Indirizzo del committente', area('quote', 'client_address', d.client_address, 2, 'es. V.le Carlo Noè, 32  21013 Gallarate (VA)'))}
      ${field('Tipologia', seg('quote', 'client_type', d.client_type, Q_CLIENT_TYPE))}
      ${field('Cliente', seg('quote', 'client_status', d.client_status || 'Nuovo Cliente', Q_CLIENT_STATUS))}
      ${field('Origine del contatto', seg('quote', 'origin', d.origin, Q_ORIGIN))}
      <div class="row">${field('Codice cliente', text('quote', 'client_code', d.client_code), 'w30')}${field('Note per il registro', text('quote', 'register_note', d.register_note, 'placeholder="es. amministratore, telefono"'))}</div>
    </section>
    <section class="card"><h3>Sito</h3>
      ${field('Tipo', seg('quote', 'site_kind', d.site_kind, Q_SITE_KIND))}
      ${field('Nome della struttura', text('quote', 'site_name', d.site_name, 'placeholder="es. Condominio Le Querce"'))}
      ${field('Indirizzo del sito', text('quote', 'site_address', d.site_address, 'placeholder="es. Via Provinciale La Rasa, nr. 24"'))}
      <div class="row">${field('Comune', text('quote', 'site_comune', d.site_comune))}${field('Prov.', text('quote', 'site_prov', d.site_prov, 'maxlength="2"'), 'w30')}</div>
      <button class="secondary wide" data-act="quote-copy-addr">Uguale all'indirizzo del committente</button>
      <button class="secondary wide" data-act="geo-addr" data-t="quote">📍 Usa la posizione attuale</button>
    </section>
    <section class="card"><h3>Alberature ${photoButtons('preventivo', '', 'quote')}</h3>
      <div class="row">${field('Nr. piante', text('quote', 'n_trees', d.n_trees, 'inputmode="numeric"'), 'w30')}${field('Specie (separate da virgola)', text('quote', 'species', d.species, 'data-suggest autocomplete="off" placeholder="es. Picea abies, Pinus strobus"'))}</div>
      ${num(d.n_trees) === 1 ? field('Nome comune', text('quote', 'common', d.common, 'placeholder="es. Cedro"')) : ''}
      ${countBlock(d)}
      ${identifyBlock(all.filter((f) => f.data.zone === 'riconoscimento').slice(-5), 'quote')}
      ${field('Descrizione nell’oggetto (vuoto = automatica)', text('quote', 'subject', d.subject, 'placeholder="es. agglomerato di essenze ad alto fusto"'))}
      ${field('Dove si trovano', text('quote', 'area_where', d.area_where, 'placeholder="es. l’area verde limitrofa al corsello autorimesse"'))}
      ${field('Motivo / criticità segnalate', text('quote', 'reason', d.reason, 'placeholder="es. che presentano differenti criticità"'))}
      ${field('Testo “Aree di intervento” (vuoto = automatico)', area('quote', 'areas', d.areas, 2))}
      <p class="hint">Le prime due foto vanno nella figura del punto 2 del preventivo.</p>
      ${thumbsOf(files)}
      ${files.length ? field('Didascalia della figura', text('quote', 'photo_caption', d.photo_caption, 'placeholder="es. Conifere site a dimora presso vs. area verde."')) : ''}
    </section>
    <section class="card"><h3>Servizi inclusi</h3>
      ${field('La valutazione comprende il censimento arboreo?', seg('quote', 'census', d.census ? 'SI' : 'NO', [['SI', 'Sì'], ['NO', 'No']]))}
      ${d.census ? `${field('Con cartellinatura? (cartellino plastificato con numero su ogni pianta)', seg('quote', 'tagging', d.tagging ? 'SI' : 'NO', [['SI', 'Sì'], ['NO', 'No']]))}
      ${field('Si censiscono le piante alte almeno [m]', text('quote', 'census_min_h', d.census_min_h, 'inputmode="decimal" placeholder="3"'), 'w30')}
      <p class="hint">Nel Word: obiettivi, metodo, documentazione fornita e corrispettivo riportano censimento${d.tagging ? ' e cartellinatura' : ''}, come nei preventivi di censimento già fatti.</p>` : ''}
      ${field('Piano di gestione del verde', seg('quote', 'management_plan', d.management_plan ? 'SI' : 'NO', [['SI', 'Sì'], ['NO', 'No']]))}
      ${field('Analisi strumentali comprese (nr.)', text('quote', 'instrumental_n', d.instrumental_n, 'inputmode="numeric" placeholder="0 = solo se necessarie, a parte"'))}
    </section>
    <section class="card"><h3>Corrispettivo</h3>
      <div id="q-suggest" class="hint">Prezzo suggerito: indica il numero di piante.</div>
      ${field('Importo (€, + EPAP 4%)', text('quote', 'price', d.price, 'inputmode="decimal"'))}
      ${field('Fatturazione', text('quote', 'billing', d.billing, 'placeholder="a fine intervento."'))}
      ${field('Pagamento', text('quote', 'payment', d.payment, 'placeholder="rimessa diretta, al ricevimento fattura."'))}
    </section>
    <section class="card"><h3>📄 Documento</h3>
      ${miss.length ? `<div class="missing">Mancano: ${esc(miss.join(', '))}. Le parti mancanti restano evidenziate in giallo nel Word.</div>` : ''}
      <button class="primary wide" data-act="quote-word">Genera il Word del preventivo</button>
      <button class="secondary wide" data-act="quote-register">Aggiorna il registro offerte</button>
      <div id="q-result">${d.word_path ? `<p class="hint">Ultimo Word: ${esc(d.word_path)}</p>` : ''}</div>
      <p class="hint">Il Word va in Contratti - Preventivi\\SIMONE FAGGIANA\\ANNO &lt;anno&gt;\\INDAGINI DI STABILITA' e non sovrascrive mai un file esistente.
        Il registro si aggiorna da solo quando il preventivo passa a Inviato, Accettato o Rifiutato.</p>
    </section>
    ${d.status === 'accettato' ? `<section class="card"><h3>🌳 Indagine</h3>
      ${d.site_id ? '<button class="primary wide" data-act="quote-open-site">Apri l’indagine</button>'
    : `<button class="primary wide" data-act="quote-make-site">Crea l’indagine da questo preventivo</button><p class="hint">Committente, sito e foto passano nella nuova scheda del parco${d.plants?.length ? `; le ${d.plants.length} piante contate diventano le schede, con specie e posizione` : ''}.</p>`}
    </section>` : ''}
    <button class="link danger" data-act="del-quote" data-id="${q.id}">Elimina preventivo</button></div>`;
  fillThumbs();
  quoteSuggest();
  if (anaOpen && anaQuery) anaSearch(anaQuery);
}

// ---------------------------------------------------------------- preventivi: anagrafica clienti

let quoteShown = null; // preventivo aperto, per azzerare gli aiuti quando se ne apre un altro
let anaOpen = false;
let anaAdmin = false; // seconda ricerca: lo studio dell'amministratore, solo per nome
let anaQuery = '';
let anaHint = '';
let anaResults = [];
let anaTimer;

// Ricerca sul PC: anagrafica clienti e registri offerte (i file restano sul PC, il telefono riceve solo i risultati).
function anaSearch(q) {
  anaQuery = q;
  clearTimeout(anaTimer);
  anaTimer = setTimeout(async () => {
    const box = main.querySelector('#ana-res');
    if (!box) return;
    if (q.trim().length < 2) { box.innerHTML = ''; return; }
    try {
      anaResults = await (await fetch(`api/clients?q=${encodeURIComponent(q)}${anaAdmin ? '&names_only=1' : ''}`)).json();
    } catch (e) {
      box.innerHTML = '<li class="hint">Il PC non risponde: l’anagrafica si consulta sul PC.</li>';
      return;
    }
    box.innerHTML = anaResults.map((c, k) => `<li><button type="button" class="cand" data-act="ana-pick" data-i="${k}">
        <span><b>${esc(c.name)}</b>${c.code ? ` · cod. ${esc(c.code)}` : ''}</span>
        <small>${esc([c.address || c.client_address, [c.comune, c.prov && `(${c.prov})`].filter(Boolean).join(' ')].filter(Boolean).join(', '))}</small>
        <small>${esc([c.type, c.admin && `amministratore: ${c.admin}`, `${c.source} ${c.year || ''}`.trim()].filter(Boolean).join(' · '))}</small>
      </button></li>`).join('') || `<li class="hint">${anaAdmin ? 'Lo studio dell’amministratore non è in anagrafica né nei preventivi dell’app: completa a mano l’indirizzo del committente.' : 'Nessun cliente trovato.'}</li>`;
  }, 300);
}

// Compila committente (e sito, per un condominio) dal cliente scelto. Per un condominio il committente è
// l'amministratore: si propone subito di cercarlo.
async function anaPick(c) {
  const q = current.quote;
  const d = q.data;
  const city = [c.comune, c.prov && `(${c.prov})`].filter(Boolean).join(' ');
  const condo = c.type === 'Condominio' && c.source !== "preventivi dell'app";
  if (condo) {
    Object.assign(d, { site_kind: 'Condominio', site_name: c.name, site_address: c.address, site_comune: c.comune,
      site_prov: c.prov, client_type: 'Condominio' });
    if (c.code) d.client_code = c.code;
    if (c.admin && !d.client) d.client = c.admin; // il committente di un condominio è l'amministratore
  } else {
    let addr = c.client_address;
    if (!addr) {
      let cap = '';
      try { cap = (await (await fetch(`api/geocode/cap?street=${encodeURIComponent(c.address)}&city=${encodeURIComponent(c.comune)}&prov=${encodeURIComponent(c.prov)}`)).json()).cap; } catch (e) { /* senza CAP */ }
      addr = [c.address, [cap, city].filter(Boolean).join(' ')].filter(Boolean).join('\n');
    }
    Object.assign(d, { client: c.name, client_address: addr });
    if (c.code) d.client_code = c.code;
    if (Q_CLIENT_TYPE.includes(c.type) && !d.client_type) d.client_type = c.type;
    if (!d.site_address && c.address) Object.assign(d, { site_address: c.address, site_comune: c.comune, site_prov: c.prov });
  }
  if (c.source !== "preventivi dell'app" || c.code) d.client_status = 'Già Cliente';
  if (c.phone && !d.register_note) d.register_note = `tel. ${c.phone}`;
  save('quotes', q);
  anaOpen = condo && !!c.admin;
  anaAdmin = anaOpen;
  anaQuery = anaOpen ? c.admin : '';
  anaHint = anaOpen ? `${c.name}: sito compilato${d.client === c.admin ? ` e committente impostato su ${c.admin}` : ` (amministratore: ${c.admin})`}. Se lo studio è tra i clienti, sceglilo qui sotto per avere anche l’indirizzo.` : '';
  flash('Dati compilati dall’anagrafica');
  await route();
}

// ---------------------------------------------------------------- preventivi: conta delle piante

let countSp = '';

// Conta in campo: +1 davanti a ogni pianta. Numero di piante e specie del preventivo si aggiornano da soli e ogni
// pianta tiene la sua posizione, che passa all'indagine quando il preventivo è accettato.
function countBlock(d) {
  const plants = d.plants || [];
  const by = {};
  for (const x of plants) (by[x.species || 'Specie da definire'] ||= []).push(x);
  if (!countSp) countSp = plants.at(-1)?.species || speciesList(d.species)[0] || '';
  const pos = plants.filter((x) => x.lat).length;
  return `<div class="counter">
    <h4>🔢 Conta delle piante</h4>
    <p class="hint">Scegli la specie e tocca +1 davanti a ogni pianta: numero di piante e specie del preventivo si aggiornano
      da soli e ogni pianta tiene la sua posizione GPS, che passa all’indagine.</p>
    ${field('Specie da contare', `<input id="count-sp" value="${esc(countSp)}" data-suggest placeholder="es. Pinus strobus (anche dal riconoscimento)" autocomplete="off">`)}
    ${Object.keys(by).length > 1 || (Object.keys(by)[0] && Object.keys(by)[0] !== countSp) ? `<div class="chips">${Object.keys(by).map((x) => `<button type="button" data-act="count-pick" data-v="${esc(x)}" class="${x === countSp ? 'on' : ''}">${esc(x)}</button>`).join('')}</div>` : ''}
    <button class="primary big" data-act="count-add">+1 ${esc(countSp || 'pianta')}</button>
    ${plants.length ? `<ul class="count-list">${Object.entries(by).map(([x, ps]) => `<li><i>${esc(x)}</i><b>${ps.length}</b>
        <button type="button" class="secondary small" data-act="count-minus" data-v="${esc(x)}">−1</button></li>`).join('')}</ul>
      <p class="hint"><b>Totale: ${plants.length} piant${plants.length === 1 ? 'a' : 'e'}</b> · posizioni GPS: ${pos} di ${plants.length}</p>` : ''}
  </div>`;
}

function countChanged(q) {
  const d = q.data;
  const plants = d.plants || [];
  if (plants.length) {
    d.n_trees = String(plants.length);
    d.species = [...new Set(plants.map((x) => x.species).filter(Boolean))].join(', ');
    if (plants.length === 1 && plants[0].common) d.common = plants[0].common;
  }
  save('quotes', q);
  if (current.quote?.id !== q.id) return;
  const box = main.querySelector('.counter');
  if (box) box.outerHTML = countBlock(d);
  for (const k of ['n_trees', 'species', 'common']) {
    const el = main.querySelector(`[data-t="quote"][data-k="${k}"]`);
    if (el) el.value = d[k] || '';
  }
  quoteSuggest();
}

// Posizione fresca (si cammina da una pianta all'altra), senza bloccare il conteggio.
const freshPosition = () => new Promise((res) => {
  if (!navigator.geolocation) { res(null); return; }
  navigator.geolocation.getCurrentPosition((x) => res(x.coords), () => res(null),
    { enableHighAccuracy: true, maximumAge: 10000, timeout: 10000 });
});

// ---------------------------------------------------------------- indirizzo dalla posizione

async function addressFromGps(btn, t) {
  const label = btn.textContent;
  btn.disabled = true;
  btn.textContent = '📍 Rilevo la posizione…';
  const reset = () => { btn.disabled = false; btn.textContent = label; };
  const pos = await freshPosition();
  if (!pos) { reset(); alert('Posizione non disponibile: consenti l’accesso alla posizione e riprova all’aperto.'); return; }
  let r;
  try {
    r = await (await fetch(`api/geocode?lat=${pos.latitude}&lng=${pos.longitude}`)).json();
  } catch (e) {
    r = { ok: false, error: 'Il PC non risponde: l’indirizzo si cerca dal PC.' };
  }
  reset();
  if (!r.ok) { alert(r.error); return; }
  const { doc, coll, obj } = target(t);
  const [ka, kc, kp] = t === 'quote' ? ['site_address', 'site_comune', 'site_prov'] : ['address', 'comune', 'prov'];
  const found = `${r.address || '(via non trovata)'}, ${r.comune}${r.prov ? ` (${r.prov})` : ''}`;
  if ((obj[ka] || obj[kc]) && !confirm(`Sostituire l’indirizzo con: ${found}?`)) return;
  Object.assign(obj, { [ka]: r.address, [kc]: r.comune, [kp]: r.prov });
  save(coll, doc);
  flash(`Indirizzo: ${found}`);
  route();
}

let suggestTimer;
async function quoteSuggest() {
  clearTimeout(suggestTimer);
  suggestTimer = setTimeout(async () => {
    const box = main.querySelector('#q-suggest');
    const d = current.quote?.data;
    if (!box || !d) return;
    const n = Math.round(num(d.n_trees));
    if (!n) { box.textContent = 'Prezzo suggerito: indica il numero di piante.'; return; }
    try {
      const r = await (await fetch(`api/quotes/suggest?n=${n}`)).json();
      const near = r.history.filter((h) => h.piante).sort((a, b) => Math.abs(a.piante - n) - Math.abs(b.piante - n)).slice(0, 4);
      const esito = { accettato: '✅', rifiutato: '❌', inviato: '📨', '': '' };
      box.innerHTML = `Prezzo suggerito per ${n} piant${n === 1 ? 'a' : 'e'}: <b>${r.suggested} €</b>
        <button type="button" class="link" data-act="quote-use-price" data-v="${r.suggested}">usa</button><br>
        Simili: ${near.map((h) => `${esc(h.cliente)} ${h.anno} – ${h.piante} piant${h.piante === 1 ? 'a' : 'e'}, ${h.importo} € ${esito[h.esito] || ''}`).join(' · ')}`;
    } catch (e) {
      box.textContent = 'Prezzo suggerito non disponibile: il PC non risponde.';
    }
  }, 300);
}

async function quoteRegister(silent) {
  const q = current.quote;
  const box = main.querySelector('#q-register');
  if (box) box.innerHTML = '<p class="hint">Aggiornamento del registro offerte in corso…</p>';
  await syncAll();
  let r;
  try {
    r = await (await fetch(`api/quotes/${q.id}/register`, { method: 'POST' })).json();
  } catch (e) {
    r = { ok: false, error: 'il PC non risponde' };
  }
  // la scheda può essere stata ridisegnata nel frattempo: si aggiorna il preventivo aperto, non la copia vecchia
  const live = current.quote?.id === q.id ? current.quote : q;
  live.data.register = { ...r, at: new Date().toLocaleString('it-IT') };
  save('quotes', live);
  const now = current.quote?.id === q.id && main.querySelector('#q-register');
  if (now) {
    now.innerHTML = `<p class="hint">${r.ok ? `🗒️ Registro offerte aggiornato (foglio ${esc(r.sheet)}, riga ${esc(r.row)}).` : `⚠️ Registro non aggiornato: ${esc(r.error)}`}</p>`;
  }
  if (!silent || !r.ok) flash(r.ok ? 'Registro aggiornato' : 'Registro non aggiornato');
}

async function quoteWord(btn) {
  const q = current.quote;
  const box = main.querySelector('#q-result');
  btn.disabled = true;
  btn.textContent = 'Invio dei dati al PC…';
  const pending = await syncAll();
  try {
    const r = await (await fetch(`api/quotes/${q.id}/word`, { method: 'POST' })).json();
    if (r.ok) {
      const live = current.quote?.id === q.id ? current.quote : q;
      live.data.word_path = r.path;
      save('quotes', live);
      box.innerHTML = `<div class="missing ok">Preventivo creato: ${esc(r.name)}</div>`;
    } else box.innerHTML = `<div class="missing">${esc(r.error)}</div>`;
    if (pending) box.innerHTML += `<div class="missing">Attenzione: ${pending} elementi erano ancora sul telefono.</div>`;
  } catch (e) {
    box.innerHTML = '<div class="missing">Il PC non risponde: controlla che sia acceso e che Tailscale sia attivo.</div>';
  }
  btn.disabled = false;
  btn.textContent = 'Genera il Word del preventivo';
}

// Preventivo accettato -> nuova indagine con committente, sito e foto (come foto del contesto).
async function quoteMakeSite() {
  const q = current.quote;
  const d = q.data;
  const s = await create('sites', {
    name: d.site_name || d.client || '', created_at: Date.now(), client: d.client || '', client_title: d.client_title || '',
    client_address: d.client_address || '', address: d.site_address || '', comune: d.site_comune || '', prov: d.site_prov || '',
    kind: { 'Ente pubblico': 'Altro' }[d.site_kind] || d.site_kind || '', quote_id: q.id,
    census: !!d.census, tagging: !!(d.census && d.tagging),
    expectations: d.reason || '', context: d.area_where ? `Alberature presso ${d.area_where}.` : '',
  });
  for (const f of (await db.all('files')).filter((x) => x.data.quote_id === q.id && x.data.zone !== 'riconoscimento')) {
    f.data.site_id = s.id;
    f.data.group_id = '';
    f.data.zone = 'contesto';
    await db.put('files', f.id, f.data);
  }
  for (const [k, x] of (d.plants || []).entries()) {
    await create('trees', { site_id: s.id, number: String(k + 1), species: x.species || '', common: x.common || '',
      created_at: Date.now() + k, ...(x.lat ? { lat: x.lat, lng: x.lng, gps_acc: x.acc } : {}) });
  }
  d.site_id = s.id;
  await db.put('quotes', q.id, d);
  scheduleSync();
  location.hash = `#/site/${s.id}/${d.plants?.length ? 'piante' : 'dati'}`;
}

// ---------------------------------------------------------------- suggeritore della specie

// Elenco sotto il campo mentre si scrive: nome scientifico o comune, anche solo l'inizio di una parola ("tigl", "abete",
// "strob"). A campo vuoto propone le specie già usate, prima quelle di questo parco. Nel preventivo (specie separate
// da virgola) completa l'ultima. Sostituisce il datalist, che su iPhone si vede appena.
const fold = (x) => String(x || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
let suggestBox = null;
const hideSuggest = () => { suggestBox?.remove(); suggestBox = null; };

async function suggestSpecies(el) {
  const multi = el.dataset.t === 'quote';
  const q = fold(multi ? el.value.split(',').at(-1) : el.value).trim();
  const siteId = current.site?.id || current.tree?.data.site_id;
  const used = {};
  for (const t of await db.all('trees')) {
    if (t.data.species) used[t.data.species] = (used[t.data.species] || 0) + (t.data.site_id === siteId ? 100 : 1);
  }
  const known = new Map(SPECIES);
  for (const sp of Object.keys(used)) if (!known.has(sp)) known.set(sp, '');
  const score = (sp, com) => {
    if (!q) return used[sp] ? 0 : -1;
    const all = fold(`${sp} ${com}`);
    if (fold(sp).startsWith(q) || fold(com).startsWith(q)) return 3;
    if (all.split(/[\s'’().-]+/).some((w) => w.startsWith(q))) return 2;
    return all.includes(q) ? 1 : -1;
  };
  const list = [...known].map(([sp, com]) => [sp, com, score(sp, com), used[sp] || 0]).filter((x) => x[2] >= 0)
    .sort((a, b) => b[2] - a[2] || b[3] - a[3] || a[0].localeCompare(b[0])).slice(0, 8);
  if (document.activeElement !== el) return; // nel frattempo si è passati ad altro
  hideSuggest();
  if (!list.length || (list.length === 1 && fold(list[0][0]) === q)) return;
  suggestBox = document.createElement('ul');
  suggestBox.className = 'suggest';
  suggestBox.innerHTML = list.map(([sp, com, , n]) => `<li data-sp="${esc(sp)}"><i>${esc(sp)}</i>${com ? ` · ${esc(com)}` : ''}
    ${n >= 100 ? '<small>in questo parco</small>' : n ? '<small>già usata</small>' : ''}</li>`).join('');
  suggestBox.input = el;
  (el.closest('.row') || el.closest('label') || el).after(suggestBox);
}

// pointerdown e non click: il campo non perde il fuoco prima della scelta
document.addEventListener('pointerdown', (e) => {
  const li = e.target.closest('.suggest li');
  if (!li || !suggestBox) return;
  e.preventDefault();
  const el = suggestBox.input;
  const parts = el.value.split(',');
  parts[parts.length - 1] = `${parts.length > 1 ? ' ' : ''}${li.dataset.sp}`;
  el.value = el.dataset.t === 'quote' ? parts.join(',') : li.dataset.sp;
  hideSuggest();
  el.dataset.picked = '1';
  el.dispatchEvent(new Event('input', { bubbles: true })); // salva e compila il nome comune come se fosse scritto
  delete el.dataset.picked;
  el.blur();
});
main.addEventListener('focusin', (e) => { if (e.target.matches('[data-suggest]')) suggestSpecies(e.target); });
main.addEventListener('focusout', (e) => { if (e.target.matches('[data-suggest]')) setTimeout(() => { if (document.activeElement !== suggestBox?.input) hideSuggest(); }, 150); });

// ---------------------------------------------------------------- router

async function route() {
  if (gps && gps.hash !== location.hash) stopGps(); // un ridisegno della stessa pagina non interrompe la media
  if (mapFull && mapFull !== location.hash) mapFull = null;
  document.body.classList.toggle('map-full', !!mapFull);
  await flushSaves();
  const [, view, id, sub] = location.hash.split('/');
  if (view === 'site') await viewSite(id, sub);
  else if (view === 'tree') await viewTree(id, sub);
  else if (view === 'indagini') await viewHome();
  else if (view === 'preventivi') await viewQuotes();
  else if (view === 'quote') await viewQuote(id);
  else viewMenu();
}

// ---------------------------------------------------------------- eventi

const RERENDER = new Set(['type', 'fungus']);
let rulesTimer;

main.addEventListener('input', (e) => {
  const el = e.target;
  if (el.matches('[data-suggest]') && !el.dataset.picked) suggestSpecies(el);
  if (el.dataset.rv) { rvSet(el); return; }
  if (el.id === 'ana-q') { anaAdmin = false; anaSearch(el.value); return; }
  if (el.id === 'off-dist') { offset.dist = el.value; return; }
  if (el.id === 'count-sp') {
    countSp = el.value.trim();
    const add = main.querySelector('[data-act="count-add"]');
    if (add) add.textContent = `+1 ${countSp || 'pianta'}`;
    return;
  }
  if (el.dataset.filter !== undefined) {
    const q = el.value.toLowerCase();
    main.querySelectorAll('[data-search]').forEach((li) => { li.hidden = !li.dataset.search.includes(q); });
    return;
  }
  if (el.dataset.t) {
    const { doc, coll, obj } = target(el.dataset.t);
    const k = el.dataset.k;
    obj[k] = el.value;
    if (k === 'species') {
      const sp = SPECIES.find(([s]) => s === el.value);
      if (sp && (!obj.common || SPECIES.some(([, c]) => c === obj.common))) {
        obj.common = sp[1];
        main.querySelector('[data-k="common"]').value = sp[1];
      }
    }
    if (k === 'fungus') {
      const decay = DECAY_OF[FUNGI.find(([f]) => f === el.value)?.[1]];
      if (decay) obj.decay = decay;
    }
    // Diametro dalla circonferenza, finché il diametro non viene scritto a mano.
    const dk = { circ_1m: 'diam_130', circ_colletto: 'diam_base' }[k];
    if (dk && el.dataset.t === 'insp' && (!obj[dk] || obj[dk] === obj[`${dk}_auto`])) {
      obj[dk] = diamFromCirc(el.value);
      obj[`${dk}_auto`] = obj[dk];
      const inp = main.querySelector(`[data-t="insp"][data-k="${dk}"]`);
      if (inp) inp.value = obj[dk];
    }
    if (k === 'height' && el.dataset.t === 'insp') {
      const h = num(el.value);
      if (h) {
        obj.height_class = heightClass(h);
        main.querySelectorAll('[data-k="height_class"]').forEach((b) => b.classList.toggle('on', b.dataset.v === obj.height_class));
      }
    }
    save(coll, doc);
    updateCalc();
    if (el.dataset.t === 'quote' && k === 'n_trees') quoteSuggest();
    if (RERENDER.has(k) && el.tagName === 'SELECT') setTimeout(route, 450);
  }
  if (el.dataset.t === 'site' && ['comune', 'park', 'constraints'].includes(el.dataset.k)) {
    clearTimeout(rulesTimer);
    rulesTimer = setTimeout(() => loadRules(current.site), 1200);
  }
  if (el.dataset.teamK) {
    const row = current.site.data.team[Number(el.closest('[data-team]').dataset.team)];
    row[el.dataset.teamK] = el.value;
    save('sites', current.site);
  }
  if (el.dataset.groupK) {
    const sec = el.closest('[data-group]');
    db.get(sec.dataset.group).then((g) => { g.data[el.dataset.groupK] = el.value; save('groups', g); });
  }
});

main.addEventListener('change', async (e) => {
  const el = e.target;
  if (el.dataset.photo) {
    const { tree, insp, site } = current;
    const fromCamera = el.hasAttribute('capture');
    pickFrom = fromCamera ? 'camera' : 'gallery';
    const scope = el.dataset.scope; // foto del contesto ('site') o di un gruppo (id), senza pianta
    if (scope === 'quote') {
      const qids = await addFiles([...el.files], {
        quote_id: current.quote.id, zone: el.dataset.photo, kind: 'photo',
        ...(el.dataset.photo === 'riconoscimento' ? { organ: idOrgan, caption: ORGANS.find(([v]) => v === idOrgan)[1] } : {}),
      });
      await route();
      if (fromCamera && qids.length) {
        const collect = async () => (await Promise.all(qids.map(async (fid) => {
          const fd = await db.get(fid);
          const b = fd && await placedBlob(fd);
          return b && new File([b], `Preventivo_${fid.slice(0, 6)}.jpg`, { type: b.type || 'image/jpeg' });
        }))).filter(Boolean);
        if (IS_ANDROID) downloadPhotos(await collect());
        else offerSave(collect, 'Foto salvata nel preventivo');
      }
      return;
    }
    const ids = await addFiles([...el.files], scope
      ? { site_id: site.id, group_id: scope === 'site' ? '' : scope, zone: el.dataset.photo, kind: 'photo' }
      : {
        site_id: tree.data.site_id, tree_id: tree.id, inspection_id: insp.id,
        zone: el.dataset.photo, kind: el.dataset.kind || 'photo', evidence_id: el.dataset.ev || '',
        ...(el.dataset.photo === 'riconoscimento' ? { organ: idOrgan, caption: ORGANS.find(([v]) => v === idOrgan)[1] } : {}),
      });
    await route();
    // Le foto scattate in app non finiscono nel rullino. Android consente di scaricarle subito
    // (cartella Download, visibile in Galleria); iOS solo tramite il pannello Condividi, con un tocco.
    if (fromCamera && ids.length) {
      const collect = () => (scope ? collectSitePhotos(site.id, ids) : collectPhotos([tree.id], ids));
      if (IS_ANDROID) downloadPhotos(await collect());
      else offerSave(collect, scope ? 'Foto salvata nel parco' : 'Foto salvata nella scheda');
    }
  }
  if (el.dataset.act === 'pick-insp') location.hash = `#/tree/${current.tree.id}/${el.value}`;
  if (el.dataset.act === 'copy-from' && el.value) {
    const src = await db.get(el.value);
    if (confirm(`Copiare nella pianta ${current.tree.data.number} le informazioni della pianta ${src.data.number}?\n`
      + 'Si compilano solo i campi ancora vuoti; foto, posizione, misure, criticità e prove strumentali non vengono copiate.')) {
      await flushSaves();
      await copyInto(src, current.tree, current.insp);
      flash('Informazioni copiate');
    }
    route();
  }
  if (el.dataset.act === 'map-place') {
    mapPlace = el.value;
    mapMode = el.value ? 'place' : '';
    route();
  }
  if (el.dataset.act === 'link-tree' && el.value) linkTrees(current.tree.id, el.value, true);
});

document.addEventListener('click', async (e) => {
  const kindBtn = e.target.closest('#report-kind [data-kind]');
  if (kindBtn) {
    kindBtn.parentElement.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b === kindBtn));
    return;
  }
  if (e.target.matches?.('input[type="file"]')) return; // il tocco sull'etichetta è già stato gestito
  const el = e.target.closest('[data-act],[data-seg],[data-chip],[data-view],[data-jump],[data-goto]');
  if (!el) return;
  if (el.dataset.goto) {
    main.querySelector(`[data-evid="${el.dataset.goto}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    return;
  }
  if (el.dataset.act === 'share-ready') { shareFiles(); return; }
  if (el.dataset.act === 'close-savebar') { document.getElementById('savebar').hidden = true; return; }
  if (el.dataset.jump) {
    document.getElementById(`s-${el.dataset.jump}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    return;
  }
  if (el.dataset.seg === '_') { // scelta della vista, non un dato
    if (el.dataset.k === 'plants-mine') { plantsMine = el.dataset.v === 'mie'; route(); }
    if (el.dataset.k === 'rv-only') { rvOnlyIssues = el.dataset.v === 'si'; route(); }
    return;
  }
  if (el.dataset.seg) {
    const { doc, coll, obj } = target(el.dataset.seg);
    const k = el.dataset.k;
    obj[k] = obj[k] === el.dataset.v ? '' : el.dataset.v;
    el.parentElement.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.v === obj[k]));
    if (k === 'cpc' && CPC_RECHECK[obj.cpc] && !obj.next_check) {
      obj.next_check = String(new Date(obj.date || today()).getFullYear() + CPC_RECHECK[obj.cpc]);
    }
    // Nessun intervento richiesto: sintesi e annata coerenti; i dettagli restano salvati se si torna a "SI".
    if (k === 'int_required') intRequiredChanged(obj);
    if (k === 'position' && obj.position !== 'In gruppo / filare') obj.group_pos = '';
    if (el.dataset.seg === 'quote' && ['census', 'tagging', 'management_plan'].includes(k)) {
      obj[k] = el.dataset.v === 'SI'; // Sì/No: un secondo tocco non toglie la scelta
      if (k === 'census' && !obj.census) obj.tagging = false;
      setTimeout(route, 450); // mostra o nasconde le voci collegate e aggiorna la nota
    }
    save(coll, doc);
    if (el.dataset.seg === 'quote' && k === 'status') {
      main.querySelector('[data-reason]')?.toggleAttribute('hidden', obj.status !== 'rifiutato');
      if (obj.status && obj.status !== 'bozza') quoteRegister(true);
      setTimeout(route, 450);
      return;
    }
    updateCalc();
    if (['cpc', 'instrumental', 'vta', 'int_required', 'position'].includes(k)) setTimeout(route, 450);
    return;
  }
  if (el.dataset.chip) {
    const { doc, coll, obj } = target(el.dataset.ct || 'insp');
    const list = ((obj.chips ||= {})[el.dataset.chip] ||= []);
    const idx = list.indexOf(el.dataset.v);
    if (idx >= 0) list.splice(idx, 1); else list.push(el.dataset.v);
    el.classList.toggle('on', idx < 0);
    if (el.dataset.v === 'Altro') main.querySelector(`[data-other="${el.dataset.chip}"]`)?.toggleAttribute('hidden', idx >= 0);
    save(coll, doc);
    return;
  }
  if (el.dataset.view) { viewPhoto(el.dataset.view); return; }

  const act = el.dataset.act;
  if (act === 'zone-ok') { // "nulla da segnalare": voce Regolare e subito la fotocamera per documentarlo
    const z = el.dataset.zone;
    const list = (current.insp.data.chips[z] ||= []);
    if (!list.includes(OK_CHIP[z])) list.push(OK_CHIP[z]);
    save('inspections', current.insp);
    el.closest('section').querySelector(`[data-chip="${z}"][data-v="${OK_CHIP[z]}"]`)?.classList.add('on');
    updateCalc(); // "foto <zona>" resta tra le cose da completare finché la foto non c'è
    return;
  }
  if (act === 'copy-next') { pref('vta-copy-next', el.checked ? '1' : '0'); return; }
  if (act === 'copied-ok') { delete current.insp.data.copied_from; save('inspections', current.insp); el.parentElement.remove(); return; }
  if (act === 'voice') { if (recording) stopRecording(); else startRecording(); return; }
  if (act === 'voice-retry') { processVoice(el.dataset.id, current.insp.id); return; }
  if (act === 'voice-apply') { applyVoice(); return; }
  if (act === 'voice-close') { voiceRes = null; showVoice(); return; }
  if (act === 'guide') { guide = { step: 0, ids: [], taken: {} }; showGuide(); return; }
  if (act === 'tree-on-map') { mapFocus = current.tree.id; mapView = null; location.hash = `#/site/${current.tree.data.site_id}/mappa`; return; }
  if (act === 'rv-sort') { rvSort = el.dataset.v; route(); return; }
  if (act === 'rv-check') { runReviewCheck(current.site); return; }
  if (act === 'map-full') {
    mapFull = mapFull ? null : location.hash;
    document.body.classList.toggle('map-full', !!mapFull);
    main.querySelectorAll('.map-full-btn').forEach((b) => { b.outerHTML = mapFullBtn(); });
    setTimeout(() => curMap?.invalidateSize(), 60);
    return;
  }
  if (act === 'off-start') { offset = offset?.treeId === current.tree.id ? null : { treeId: current.tree.id }; route(); return; }
  if (act === 'off-cancel') { stopGps(); offset = null; route(); return; }
  if (act === 'off-gps') {
    gpsAverage('[data-act="off-gps"]', 'La tua posizione', (r) => { if (offset) { offset.from = r; route(); } });
    return;
  }
  if (act === 'off-aim') {
    if (!(await askSensors())) return;
    measure('aim', (v) => { if (offset) { offset.bearing = v.deg; route(); } });
    return;
  }
  if (act === 'off-save') {
    const dist = num(main.querySelector('#off-dist')?.value || offset.dist);
    if (!dist) { alert('Indica la distanza dal tronco in metri.'); return; }
    if (dist > 60 && !confirm(`Distanza di ${dist} m: oltre 30-40 m l'errore della bussola pesa. Salvare comunque?`)) return;
    const o = offset;
    const t = current.tree;
    // errore stimato: GPS del punto di stazione più ~5% della distanza (bussola entro circa 3°)
    Object.assign(t.data, destination(o.from, o.bearing, dist), {
      gps_acc: Math.round(o.from.acc + dist * 0.05), gps_n: o.from.n, gps_at: Date.now(), gps_method: 'distanza',
      gps_from: { lat: o.from.lat, lng: o.from.lng, acc: o.from.acc, bearing: o.bearing, dist },
    });
    save('trees', t);
    offset = null;
    flash('Posizione della pianta calcolata');
    setTimeout(route, 450);
    return;
  }
  if (act === 'map-mode') { mapMode = mapMode === el.dataset.v ? '' : el.dataset.v; mapPlace = ''; route(); return; }
  if (act === 'instr-import') { importInstruments(el); return; }
  if (act === 'rules-folder') {
    try {
      const r = await (await fetch(`api/rules/folder?comune=${encodeURIComponent(current.site.data.comune)}`, { method: 'POST' })).json();
      flash(r.ok ? 'Cartella creata sul PC' : r.error);
    } catch (err) { flash('Il PC non risponde'); }
    loadRules(current.site);
    return;
  }
  if (act === 'set-tech') {
    const n = prompt('Nome del tecnico che usa questo telefono (lo stesso nei dati del parco, per il lavoro in squadra)', tech());
    if (n !== null) { pref('vta-tecnico', n.trim()); route(); }
    return;
  }
  if (act === 'team-add') {
    const team = (current.site.data.team ||= []);
    const lastFrom = Math.max(0, ...team.map((m) => num(m.from)));
    team.push({ name: team.length ? '' : tech(), from: String(team.length ? lastFrom + 100 : 1) });
    save('sites', current.site);
    setTimeout(route, 450);
    return;
  }
  if (act === 'team-del') {
    current.site.data.team.splice(Number(el.dataset.n), 1);
    save('sites', current.site);
    setTimeout(route, 450);
    return;
  }
  if (act === 'new-quote') {
    const q = await create('quotes', { status: 'bozza', date: today(), created_at: Date.now(), client_title: 'Spettabile',
      client_status: 'Nuovo Cliente' });
    location.hash = `#/quote/${q.id}`;
    return;
  }
  if (act === 'quote-copy-addr') {
    const d = current.quote.data;
    const lines = (d.client_address || '').replace(/\u00a0/g, ' ').split(/\n|\s+(?=\d{5}\s)/).map((x) => x.trim()).filter(Boolean);
    const m = (lines[1] || '').match(/^(?:\d{5}\s+)?(.+?)\s*\((\w{2})\)/);
    d.site_address = lines[0] || '';
    if (m) { d.site_comune = m[1]; d.site_prov = m[2].toUpperCase(); }
    save('quotes', current.quote);
    setTimeout(route, 450);
    return;
  }
  if (act === 'ana-toggle') {
    anaOpen = el.checked;
    main.querySelector('#ana').hidden = !anaOpen;
    if (anaOpen) main.querySelector('#ana-q').focus();
    return;
  }
  if (act === 'ana-pick') { anaPick(anaResults[Number(el.dataset.i)]); return; }
  if (act === 'geo-addr') { addressFromGps(el, el.dataset.t); return; }
  if (act === 'count-pick') { countSp = el.dataset.v; countChanged(current.quote); return; }
  if (act === 'count-add') {
    const q = current.quote;
    const sp = (main.querySelector('#count-sp')?.value || countSp).trim();
    const k = SPECIES.find(([x]) => normSp(x) === normSp(sp));
    countSp = k ? k[0] : sp;
    const plant = { id: uuid(), species: countSp, common: k ? k[1] : '', t: Date.now() };
    (q.data.plants ||= []).push(plant);
    countChanged(q);
    flash(`${q.data.plants.length}ª pianta`);
    freshPosition().then((c) => {
      if (!c) return;
      Object.assign(plant, { lat: c.latitude, lng: c.longitude, acc: Math.round(c.accuracy) });
      countChanged(q);
    });
    return;
  }
  if (act === 'count-minus') {
    const q = current.quote;
    const i = (q.data.plants || []).map((x) => x.species || 'Specie da definire').lastIndexOf(el.dataset.v);
    if (i >= 0) q.data.plants.splice(i, 1);
    countChanged(q);
    return;
  }
  if (act === 'quote-use-price') {
    current.quote.data.price = el.dataset.v;
    main.querySelector('[data-t="quote"][data-k="price"]').value = el.dataset.v;
    save('quotes', current.quote);
    return;
  }
  if (act === 'quote-word') { quoteWord(el); return; }
  if (act === 'quote-register') { quoteRegister(false); return; }
  if (act === 'quote-make-site') { quoteMakeSite(); return; }
  if (act === 'quote-open-site') { location.hash = `#/site/${current.quote.data.site_id}/dati`; return; }
  if (act === 'del-quote' && confirm('Eliminare il preventivo? Il Word già creato resta nella cartella.')) {
    await db.remove(el.dataset.id); scheduleSync(); location.hash = '#/preventivi';
    return;
  }
  if (act === 'new-site') {
    const s = await create('sites', { name: '', created_at: Date.now() });
    location.hash = `#/site/${s.id}/dati`;
  } else if (act === 'new-tree') {
    const t = await newTree(el.dataset.site);
    location.hash = `#/tree/${t.id}`;
  } else if (act === 'next-tree') {
    // la successiva già esistente (nel proprio intervallo, in squadra), altrimenti una nuova, copiata se richiesto
    const { site, tree, insp } = current;
    const range = myRange(site);
    const trees = (await db.all('trees')).filter((t) => t.data.site_id === tree.data.site_id).sort(byNumber)
      .filter((t) => !range || t.id === tree.id || (parseInt(t.data.number, 10) >= range[0] && parseInt(t.data.number, 10) <= range[1]));
    const idx = trees.findIndex((t) => t.id === tree.id);
    if (trees[idx + 1]) location.hash = `#/tree/${trees[idx + 1].id}`;
    else {
      await flushSaves();
      const t = await newTree(tree.data.site_id);
      if (pref('vta-copy-next') === '1') {
        const n = await create('inspections', { tree_id: t.id, site_id: t.data.site_id, date: today(), vta: 'SI', chips: {} });
        await copyInto(tree, t, n);
      }
      location.hash = `#/tree/${t.id}`;
    }
  } else if (act === 'new-insp') {
    const { evidences, instr_rows: rows, ...rest } = structuredClone(current.insp.data);
    const n = await create('inspections', { ...rest, date: today(), evidences: [], instr_rows: [] });
    location.hash = `#/tree/${current.tree.id}/${n.id}`;
  } else if (act === 'add-ev') {
    const ev = { id: uuid(), zone: el.dataset.zone };
    current.insp.data.evidences.push(ev);
    await db.put('inspections', current.insp.id, current.insp.data);
    scheduleSync();
    await route();
    main.querySelector(`[data-evid="${ev.id}"]`)?.scrollIntoView({ block: 'center' });
  } else if (act === 'del-ev' && confirm('Rimuovere l\'evidenza? Le sue foto restano tra quelle della sezione.')) {
    const d = current.insp.data;
    d.evidences = d.evidences.filter((x) => x.id !== el.dataset.id);
    for (const f of (await db.all('files')).filter((x) => x.data.evidence_id === el.dataset.id)) {
      f.data.evidence_id = '';
      await db.put('files', f.id, f.data);
    }
    await db.put('inspections', current.insp.id, d);
    scheduleSync();
    route();
  } else if (act === 'add-row') {
    const d = current.insp.data;
    const prev = d.instr_rows.at(-1);
    d.instr_rows.push({ id: uuid(), d: prev?.d || '', h: prev?.h || '', n_mis: prev?.n_mis ? String(Number(prev.n_mis) + 1) : '' });
    await db.put('inspections', current.insp.id, d);
    scheduleSync();
    route();
  } else if (act === 'del-row' && confirm('Rimuovere la misura?')) {
    const d = current.insp.data;
    d.instr_rows = d.instr_rows.filter((x) => x.id !== el.dataset.id);
    await db.put('inspections', current.insp.id, d);
    scheduleSync();
    route();
  } else if (act === 'show-map') {
    mapShown = current.tree.id;
    route();
  } else if (act === 'gps') {
    captureGps(current.tree);
  } else if (['m-lean', 'm-lean-dir', 'm-exposure', 'm-row'].includes(act)) {
    if (!(await askSensors())) return;
    const { insp } = current;
    const done = () => { save('inspections', insp); route(); };
    if (act === 'm-lean') measure('lean', (v) => { insp.data.lean_deg = String(v); done(); });
    if (act === 'm-lean-dir') measure('lean_dir', (v) => { Object.assign(insp.data, { lean_dir: v.sector, lean_az: v.deg }); done(); });
    if (act === 'm-exposure') {
      const ev = insp.data.evidences.find((x) => x.id === el.dataset.id);
      measure('exposure', (v) => { Object.assign(ev, { exposure: v.sector, exposure_az: v.deg }); done(); });
    }
    if (act === 'm-row') {
      const row = insp.data.instr_rows.find((x) => x.id === el.dataset.id);
      measure('row', (v) => { Object.assign(row, { exp: v.sector, exp_az: v.deg }); done(); });
    }
  } else if (act === 'unlink') {
    linkTrees(current.tree.id, el.dataset.id, false);
  } else if (act === 'link-prev') {
    linkTrees(current.tree.id, el.dataset.id, true);
  } else if (act === 'organ') {
    idOrgan = el.dataset.v;
    el.parentElement.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b === el));
  } else if (act === 'identify') {
    identifySpecies(el);
  } else if (act === 'pick-species' && current.quote) {
    // preventivo: la specie toccata si aggiunge all'elenco (o si toglie, se c'era già)
    const d = current.quote.data;
    const list = speciesList(d.species);
    const on = !list.some((s) => normSp(s) === normSp(el.dataset.sp));
    d.species = (on ? [...list, el.dataset.sp] : list.filter((s) => normSp(s) !== normSp(el.dataset.sp))).join(', ');
    if (on && el.dataset.common && num(d.n_trees) === 1 && !d.common) d.common = el.dataset.common;
    if (on) {
      countSp = el.dataset.sp;
      const cs = main.querySelector('#count-sp');
      if (cs) cs.value = countSp;
      const add = main.querySelector('[data-act="count-add"]');
      if (add) add.textContent = `+1 ${countSp}`;
    }
    save('quotes', current.quote);
    main.querySelector('[data-t="quote"][data-k="species"]').value = d.species;
    const com = main.querySelector('[data-t="quote"][data-k="common"]');
    if (com) com.value = d.common || '';
    el.classList.toggle('on', on);
  } else if (act === 'pick-species') {
    const t = current.tree;
    t.data.species = el.dataset.sp;
    if (el.dataset.common) t.data.common = el.dataset.common;
    save('trees', t);
    main.querySelector('[data-t="tree"][data-k="species"]').value = t.data.species;
    main.querySelector('[data-t="tree"][data-k="common"]').value = t.data.common || '';
    main.querySelectorAll('.cand').forEach((b) => b.classList.toggle('on', b === el));
  } else if (act === 'make-report') {
    makeReport(el);
  } else if (act === 'learn') {
    learnNow(el);
  } else if (act === 'photocheck') {
    photoCheck(el);
  } else if (act === 'bench') {
    el.disabled = true;
    try { await fetch('api/bench', { method: 'POST' }); } catch (e) { alert('Il PC non risponde.'); }
    el.disabled = false;
    loadJobs('_bench');
  } else if (act === 'conclude') {
    concludeSite(el);
  } else if (act === 'conclude-retry') {
    el.disabled = true;
    el.textContent = 'Invio in corso…';
    concludeSite();
  } else if (act === 'conclude-close') {
    closeSite(el.dataset.force === '1');
  } else if (act === 'back-site') {
    location.hash = `#/site/${current.site.id}/piante`;
    route();
  } else if (act === 'save-phone') {
    offerSave(() => collectPhotos([current.tree.id]), `Foto della pianta ${current.tree.data.number} pronte`);
  } else if (act === 'save-phone-site') {
    const trees = (await db.all('trees')).filter((t) => t.data.site_id === current.site.id).sort(byNumber);
    offerSave(async () => [...await collectSitePhotos(current.site.id), ...await collectPhotos(trees.map((t) => t.id))], 'Foto del parco pronte');
  } else if (act === 'new-group') {
    await create('groups', { site_id: el.dataset.site, code: '', name: '', created_at: Date.now() });
    route();
  } else if (act === 'del-group' && confirm('Eliminare il gruppo?')) {
    await db.remove(el.dataset.id); scheduleSync(); route();
  } else if (act === 'del-tree' && confirm(`Eliminare la pianta ${current.tree.data.number}?`)) {
    await db.remove(current.tree.id); scheduleSync(); location.hash = `#/site/${current.tree.data.site_id}`;
  } else if (act === 'del-site' && confirm('Eliminare il parco? I dati restano archiviati sul PC.')) {
    await db.remove(el.dataset.id); scheduleSync(); location.hash = '#/indagini';
  } else if (act === 'close-viewer') {
    document.getElementById('viewer').hidden = true;
    route();
  } else if (act === 'del-file' && confirm('Eliminare la foto?')) {
    await db.remove(document.getElementById('viewer').dataset.id);
    document.getElementById('viewer').hidden = true;
    scheduleSync(); route();
  }
});

document.getElementById('viewer').addEventListener('input', async (e) => {
  if (e.target.dataset.caption === undefined) return;
  const f = await db.get(document.getElementById('viewer').dataset.id);
  f.data.caption = e.target.value;
  save('files', f);
});

// Sposta la foto in un'altra sezione o collegala a una criticità.
document.getElementById('viewer').addEventListener('change', async (e) => {
  const k = e.target.dataset.move;
  if (!k) return;
  const ov = document.getElementById('viewer');
  const f = await db.get(ov.dataset.id);
  f.data[k] = e.target.value;
  if (k === 'zone') f.data.evidence_id = '';
  await db.put('files', f.id, f.data);
  scheduleSync();
  if (k === 'zone') viewPhoto(f.id);
});

statusEl.addEventListener('click', sync);
window.addEventListener('hashchange', () => { route(); window.scrollTo(0, 0); });
window.addEventListener('online', sync);
window.addEventListener('offline', () => updateStatus('offline'));
document.addEventListener('visibilitychange', () => {
  if (document.hidden) return;
  sync();
  if (jobsSite && main.querySelector('#report-jobs')) loadJobs(jobsSite); // riprende i controlli delle relazioni
});
// Invio automatico solo con l'app in primo piano: ogni minuto se c'è qualcosa da inviare, altrimenti ogni 5 minuti.
let syncTicks = 0;
setInterval(async () => {
  if (!navigator.onLine || document.hidden) return;
  syncTicks += 1;
  const pending = (await db.dirtyDocs()).length + (await db.pendingBlobs()).length;
  const team = (current.site?.data.team || []).length > 1; // in squadra si vedono presto le piante dell'altro
  if (pending || team || syncTicks % 5 === 0) sync();
}, 60000);

// Alt + ↑/↓: pianta precedente o successiva nell'elenco a lato (schermo del PC).
document.addEventListener('keydown', (e) => {
  if (!e.altKey || !['ArrowUp', 'ArrowDown'].includes(e.key) || !current.tree) return;
  const links = [...main.querySelectorAll('.side a[href^="#/tree/"]')];
  const k = links.findIndex((a) => a.classList.contains('on')) + (e.key === 'ArrowDown' ? 1 : -1);
  if (links[k]) { e.preventDefault(); location.hash = links[k].getAttribute('href'); }
});

navigator.storage?.persist?.();
if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js');
route().then(sync);
