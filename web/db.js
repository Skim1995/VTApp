// Archivio locale sul telefono (IndexedDB): documenti, file (foto/PDF) e metadati di sync.
const DB_NAME = 'vta';
let dbp;

function open() {
  dbp ||= new Promise((res, rej) => {
    const r = indexedDB.open(DB_NAME, 1);
    r.onupgradeneeded = () => {
      const d = r.result;
      d.createObjectStore('docs', { keyPath: 'id' }).createIndex('collection', 'collection');
      d.createObjectStore('blobs');
      d.createObjectStore('meta');
    };
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
  return dbp;
}

const wrap = (req) => new Promise((res, rej) => { req.onsuccess = () => res(req.result); req.onerror = () => rej(req.error); });

async function store(name, mode = 'readonly') {
  return (await open()).transaction(name, mode).objectStore(name);
}

export async function all(collection) {
  const docs = await wrap((await store('docs')).index('collection').getAll(collection));
  return docs.filter((d) => !d.deleted);
}

export async function get(id) {
  return wrap((await store('docs')).get(id));
}

export async function put(collection, id, data) {
  const doc = { collection, id, data, updated_at: Date.now(), deleted: false, dirty: 1 };
  await wrap((await store('docs', 'readwrite')).put(doc));
  return doc;
}

export async function remove(id) {
  const doc = await get(id);
  if (!doc) return;
  Object.assign(doc, { deleted: true, updated_at: Date.now(), dirty: 1 });
  await wrap((await store('docs', 'readwrite')).put(doc));
}

export async function dirtyDocs() {
  const docs = await wrap((await store('docs')).getAll());
  return docs.filter((d) => d.dirty);
}

// Segna come sincronizzati solo i documenti non modificati nel frattempo.
export async function markClean(sent) {
  const s = await store('docs', 'readwrite');
  for (const d of sent) {
    const cur = await wrap(s.get(d.id));
    if (cur && cur.updated_at === d.updated_at) { cur.dirty = 0; await wrap(s.put(cur)); }
  }
}

export async function applyRemote(doc) {
  const s = await store('docs', 'readwrite');
  const cur = await wrap(s.get(doc.id));
  if (cur && cur.updated_at > doc.updated_at) return false;
  await wrap(s.put({ collection: doc.collection, id: doc.id, data: doc.data, updated_at: doc.updated_at, deleted: doc.deleted, dirty: 0 }));
  // Vero solo per modifiche arrivate da altrove, non per l'eco di quanto appena inviato.
  return !cur || cur.updated_at < doc.updated_at;
}

// `uploaded: true` per i blob che restano solo sul telefono (es. miniature).
export async function putBlob(id, blob, uploaded = false) {
  await wrap((await store('blobs', 'readwrite')).put({ blob, uploaded }, id));
}

export async function getBlob(id) {
  return wrap((await store('blobs')).get(id));
}

export async function pendingBlobs() {
  const s = await store('blobs');
  const [keys, vals] = await Promise.all([wrap(s.getAllKeys()), wrap(s.getAll())]);
  return keys.map((k, i) => ({ id: k, ...vals[i] })).filter((b) => !b.uploaded);
}

export async function markUploaded(id) {
  const s = await store('blobs', 'readwrite');
  const cur = await wrap(s.get(id));
  if (cur) { cur.uploaded = true; await wrap(s.put(cur, id)); }
}

export async function meta(key, value) {
  if (value === undefined) return wrap((await store('meta')).get(key));
  return wrap((await store('meta', 'readwrite')).put(value, key));
}
