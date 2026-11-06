// Posizione e data di scatto dentro le foto salvate nel rullino.
// Safari toglie GPS e data dalle foto passate a una pagina web: senza questi dati l'app Foto non le mostra sulla mappa
// e le data al giorno del salvataggio. Qui si riscrive il blocco EXIF del JPEG con la posizione registrata dall'app allo
// scatto e l'ora dello scatto, senza ricomprimere l'immagine. Se la foto ha già una posizione (es. scattata con la
// Fotocamera dell'iPhone e scelta dalla galleria) resta com'è; l'orientamento eventualmente presente viene conservato.

const BYTE = 1, ASCII = 2, SHORT = 3, LONG = 4, RATIONAL = 5;

const pad = (n) => String(n).padStart(2, '0');
const exifTime = (t) => {
  const d = new Date(t);
  return `${d.getFullYear()}:${pad(d.getMonth() + 1)}:${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
};

// Valori grezzi di un campo (little endian)
function raw(type, values) {
  if (type === ASCII) return [...new TextEncoder().encode(`${values}\0`)];
  const out = [];
  for (const v of values) {
    if (type === BYTE) out.push(v & 255);
    else if (type === SHORT) out.push(v & 255, (v >> 8) & 255);
    else if (type === LONG) for (let k = 0; k < 4; k++) out.push((v >>> (8 * k)) & 255);
    else if (type === RATIONAL) for (const n of v) for (let k = 0; k < 4; k++) out.push((n >>> (8 * k)) & 255);
  }
  return out;
}

const dms = (deg) => {
  const a = Math.abs(deg);
  const d = Math.floor(a);
  const m = Math.floor((a - d) * 60);
  const s = Math.round(((a - d) * 60 - m) * 60 * 10000);
  return [[d, 1], [m, 1], [s, 10000]];
};

// TIFF con IFD0 (orientamento, data, puntatori), IFD Exif (data di scatto) e IFD GPS.
function tiff({ orientation, time, lat, lng, acc }) {
  const t = exifTime(time);
  const ifd0 = [];
  if (orientation) ifd0.push([0x0112, SHORT, [orientation]]);
  ifd0.push([0x0132, ASCII, t], [0x8769, LONG, [0]], [0x8825, LONG, [0]]);
  const exif = [[0x9003, ASCII, t], [0x9004, ASCII, t]];
  const gps = [[0x0000, BYTE, [2, 3, 0, 0]], [0x0001, ASCII, lat >= 0 ? 'N' : 'S'], [0x0002, RATIONAL, dms(lat)],
    [0x0003, ASCII, lng >= 0 ? 'E' : 'W'], [0x0004, RATIONAL, dms(lng)]];
  if (acc) gps.push([0x001f, RATIONAL, [[Math.round(acc * 10), 10]]]);
  const blocks = [ifd0, exif, gps].map((entries) => entries.map(([tag, type, v]) => ({ tag, type, data: raw(type, v), count: type === ASCII ? raw(type, v).length : type === RATIONAL ? v.length : v.length })));
  // posizioni: IFD seguito dai suoi dati (allineati a 2 byte)
  let off = 8;
  const at = blocks.map((es) => {
    const start = off;
    const data = es.reduce((n, e) => n + (e.data.length > 4 ? e.data.length + (e.data.length % 2) : 0), 0);
    off += 2 + es.length * 12 + 4 + data;
    return start;
  });
  blocks[0].find((e) => e.tag === 0x8769).data = raw(LONG, [at[1]]);
  blocks[0].find((e) => e.tag === 0x8825).data = raw(LONG, [at[2]]);
  const out = [0x49, 0x49, 0x2a, 0x00, 8, 0, 0, 0];
  blocks.forEach((es, b) => {
    let data = at[b] + 2 + es.length * 12 + 4;
    const tail = [];
    out.push(...raw(SHORT, [es.length]));
    for (const e of es) {
      out.push(...raw(SHORT, [e.tag]), ...raw(SHORT, [e.type]), ...raw(LONG, [e.count]));
      if (e.data.length <= 4) out.push(...e.data, ...Array(4 - e.data.length).fill(0));
      else {
        out.push(...raw(LONG, [data]));
        tail.push(...e.data);
        if (e.data.length % 2) tail.push(0);
        data += e.data.length + (e.data.length % 2);
      }
    }
    out.push(0, 0, 0, 0, ...tail);
  });
  return new Uint8Array(out);
}

// Legge dal blocco EXIF esistente: orientamento, presenza del GPS.
function readExif(b, start, len) {
  const t = start + 10; // dopo marker, lunghezza ed "Exif\0\0"
  const le = b[t] === 0x49;
  const u16 = (o) => (le ? b[o] | (b[o + 1] << 8) : (b[o] << 8) | b[o + 1]);
  const u32 = (o) => (le ? (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0 : ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0);
  const ifd = t + u32(t + 4);
  const out = {};
  if (ifd + 2 > start + len) return out;
  for (let k = 0, n = u16(ifd); k < n; k++) {
    const e = ifd + 2 + k * 12;
    const tag = u16(e);
    if (tag === 0x0112) out.orientation = u16(e + 8);
    if (tag === 0x8825) out.gps = true;
  }
  return out;
}

// blob JPEG -> blob JPEG con posizione e data di scatto (o lo stesso blob se non serve o non è un JPEG).
export async function withPlace(blob, { lat, lng, acc, time }) {
  if (lat == null || lng == null || !blob) return blob;
  const b = new Uint8Array(await blob.arrayBuffer());
  if (b[0] !== 0xff || b[1] !== 0xd8) return blob;
  let p = 2;
  let insertAt = 2;
  let old = null;
  while (p + 4 <= b.length && b[p] === 0xff) {
    const marker = b[p + 1];
    if (marker === 0xda || marker === 0xd9) break; // inizio dell'immagine compressa
    const len = (b[p + 2] << 8) | b[p + 3];
    const isExif = marker === 0xe1 && b[p + 4] === 0x45 && b[p + 5] === 0x78 && b[p + 6] === 0x69 && b[p + 7] === 0x66;
    if (isExif) old = { start: p, len: len + 2 };
    if (marker === 0xe0) insertAt = p + 2 + len; // dopo l'eventuale JFIF
    p += 2 + len;
  }
  const prev = old ? readExif(b, old.start, old.len) : {};
  if (prev.gps) return blob; // posizione già presente: si lascia la foto com'è
  const body = tiff({ orientation: prev.orientation, time: time || Date.now(), lat, lng, acc });
  const seg = new Uint8Array(4 + 6 + body.length);
  seg.set([0xff, 0xe1, ((seg.length - 2) >> 8) & 255, (seg.length - 2) & 255, 0x45, 0x78, 0x69, 0x66, 0, 0]);
  seg.set(body, 10);
  const parts = old
    ? [b.subarray(0, old.start), seg, b.subarray(old.start + old.len)]
    : [b.subarray(0, insertAt), seg, b.subarray(insertAt)];
  return new Blob(parts, { type: 'image/jpeg' });
}
