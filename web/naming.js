// Nomi delle foto catalogate: uguali sul telefono e sul PC (vedi server/catalog.py).
const clean = (s) => String(s ?? '').replace(/[<>:"/\\|?*\x00-\x1f]/g, '-').replace(/\s+/g, ' ').trim();

export const treeCode = (n) => (/^\d+$/.test(String(n)) ? String(n).padStart(3, '0') : clean(n) || 'X');

export function photoNames(files, tree, insp) {
  const evTypes = Object.fromEntries((insp?.data.evidences || []).map((e) => [e.id, e.type]));
  const code = treeCode(tree.data.number);
  return Object.fromEntries(files
    .slice().sort((a, b) => a.data.created_at - b.data.created_at)
    .map((f, i) => {
      const ext = f.data.kind === 'pdf' ? 'pdf' : f.data.ext || 'jpg';
      const ev = f.data.evidence_id && evTypes[f.data.evidence_id];
      const parts = [`P${code}`, String(i + 1).padStart(2, '0'), f.data.zone, ev].filter(Boolean);
      return [f.id, clean(parts.join('_')) + '.' + ext];
    }));
}

// Foto del parco non legate a una pianta: Contesto_01.jpg, Gruppo II°_01.jpg (cartelle "Contesto" e "Gruppo II° Faggi").
export const groupLabel = (g) => clean(g ? `Gruppo ${g.data.code || g.data.name || ''}` : 'Contesto');

export function sitePhotoNames(files, groups) {
  const byId = Object.fromEntries(groups.map((g) => [g.id, g]));
  const seen = {};
  return Object.fromEntries(files
    .slice().sort((a, b) => a.data.created_at - b.data.created_at)
    .map((f) => {
      const label = groupLabel(byId[f.data.group_id]);
      seen[label] = (seen[label] || 0) + 1;
      return [f.id, `${label}_${String(seen[label]).padStart(2, '0')}.${f.data.ext || 'jpg'}`];
    }));
}

export const folderName =(site, tree, insp) => [
  clean(site?.data.name || 'Senza nome'),
  clean(`Pianta ${treeCode(tree.data.number)} - ${tree.data.species || 'specie da definire'}`),
  insp?.data.date || 'senza data',
].join('/');
