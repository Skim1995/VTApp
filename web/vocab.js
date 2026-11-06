// Vocabolari della scheda di rilievo, ricavati dalle relazioni e dai censimenti già fatti.

export const SPECIES = [
  ['Acer campestre', 'Acero campestre'], ['Acer negundo', 'Acero americano'], ['Acer palmatum', 'Acero giapponese'],
  ['Acer platanoides', 'Acero riccio'], ["Acer platanoides 'Crimson King'", 'Acero riccio rosso'],
  ['Acer pseudoplatanus', 'Acero di monte'], ['Acer saccharinum', 'Acero argentato'],
  ['Aesculus hippocastanum', 'Ippocastano'], ['Ailanthus altissima', 'Ailanto'], ['Albizia julibrissin', 'Albizia'],
  ['Alnus glutinosa', 'Ontano nero'], ['Betula pendula', 'Betulla'], ['Calocedrus decurrens', 'Libocedro'],
  ['Carpinus betulus', 'Carpino bianco'], ['Castanea sativa', 'Castagno'], ['Catalpa bignonioides', 'Catalpa'],
  ['Cedrus atlantica', "Cedro dell'Atlante"], ["Cedrus atlantica 'Glauca'", "Cedro dell'Atlante glauco"],
  ['Cedrus deodara', "Cedro dell'Himalaya"], ['Cedrus libani', 'Cedro del Libano'], ['Celtis australis', 'Bagolaro'],
  ['Chamaecyparis lawsoniana', 'Cipresso di Lawson'], ['Cupressus arizonica', "Cipresso dell'Arizona"],
  ['Cupressus sempervirens', 'Cipresso comune'], ['Cupressus x leylandii', 'Cipresso di Leyland'],
  ['Eriobotrya japonica', 'Nespolo del Giappone'], ['Fagus sylvatica', 'Faggio'],
  ["Fagus sylvatica 'Pendula'", 'Faggio pendulo'], ["Fagus sylvatica 'Purpurea'", 'Faggio rosso'],
  ['Fraxinus excelsior', 'Frassino maggiore'], ['Fraxinus ornus', 'Orniello'], ['Ginkgo biloba', 'Ginkgo'],
  ['Gleditsia triacanthos', 'Spino di Giuda'], ['Juglans nigra', 'Noce nero'], ['Juglans regia', 'Noce comune'],
  ['Lagerstroemia indica', 'Lagerstroemia'], ['Larix decidua', 'Larice'], ['Liquidambar styraciflua', 'Liquidambar'],
  ['Liriodendron tulipifera', 'Albero dei tulipani'], ['Magnolia grandiflora', 'Magnolia sempreverde'],
  ['Magnolia x soulangeana', 'Magnolia di Soulange'], ['Morus alba', 'Gelso bianco'], ['Morus nigra', 'Gelso nero'],
  ['Picea abies', 'Abete rosso'], ['Picea pungens', 'Abete del Colorado'], ['Pinus nigra', 'Pino nero'],
  ['Pinus pinea', 'Pino domestico'], ['Pinus strobus', 'Pino strobo'], ['Pinus sylvestris', 'Pino silvestre'],
  ['Pinus wallichiana', "Pino dell'Himalaya"], ['Platanus x acerifolia', 'Platano comune'],
  ['Populus alba', 'Pioppo bianco'], ['Populus nigra', 'Pioppo nero'], ["Populus nigra 'Italica'", 'Pioppo cipressino'],
  ['Prunus avium', 'Ciliegio'], ["Prunus cerasifera 'Pissardii'", 'Mirabolano rosso'],
  ['Prunus laurocerasus', 'Lauroceraso'], ['Prunus serrulata', 'Ciliegio da fiore'], ['Quercus ilex', 'Leccio'],
  ['Quercus petraea', 'Rovere'], ['Quercus robur', 'Farnia'], ['Quercus rubra', 'Quercia rossa'],
  ['Robinia pseudoacacia', 'Robinia'], ['Salix alba', 'Salice bianco'], ['Salix babylonica', 'Salice piangente'],
  ['Sequoia sempervirens', 'Sequoia'], ['Sophora japonica', 'Sofora'], ["Sophora japonica 'Pendula'", 'Sofora pendula'],
  ['Taxus baccata', 'Tasso'], ['Thuja occidentalis', 'Tuia'], ['Tilia cordata', 'Tiglio selvatico'],
  ['Tilia platyphyllos', 'Tiglio nostrano'], ['Tilia tomentosa', 'Tiglio argentato'], ['Tilia x europaea', 'Tiglio comune'],
  ['Ulmus minor', 'Olmo campestre'], ['Ulmus pumila', 'Olmo siberiano'], ['Zelkova serrata', 'Zelkova'],
];

// Altre specie frequenti nel verde urbano, nei giardini e nei parchi lombardi; l'elenco resta in ordine alfabetico.
SPECIES.push(
  ['Abies alba', 'Abete bianco'], ['Abies concolor', 'Abete bianco del Colorado'], ['Abies nordmanniana', 'Abete del Caucaso'],
  ['Abies pinsapo', 'Abete di Spagna'], ['Acer opalus', 'Acero opalo'], ['Acer rubrum', 'Acero rosso'],
  ['Aesculus x carnea', 'Ippocastano rosso'], ['Betula utilis', "Betulla dell'Himalaya"], ["Carpinus betulus 'Fastigiata'", 'Carpino piramidale'],
  ['Celtis occidentalis', 'Bagolaro americano'], ['Cercidiphyllum japonicum', 'Albero del caramello'], ['Cercis siliquastrum', 'Albero di Giuda'],
  ['Cornus mas', 'Corniolo'], ['Corylus colurna', 'Nocciolo di Turchia'], ['Cryptomeria japonica', 'Criptomeria'],
  ['Ficus carica', 'Fico'], ['Fraxinus angustifolia', 'Frassino meridionale'], ['Fraxinus pennsylvanica', 'Frassino americano'],
  ['Ilex aquifolium', 'Agrifoglio'], ['Juniperus virginiana', 'Ginepro della Virginia'], ['Koelreuteria paniculata', 'Albero delle lanterne'],
  ['Laurus nobilis', 'Alloro'], ['Magnolia kobus', 'Magnolia kobus'], ['Malus domestica', 'Melo'],
  ['Metasequoia glyptostroboides', 'Metasequoia'], ['Olea europaea', 'Olivo'], ['Ostrya carpinifolia', 'Carpino nero'],
  ['Paulownia tomentosa', 'Paulonia'], ['Phoenix canariensis', 'Palma delle Canarie'], ['Picea omorika', 'Peccio di Serbia'],
  ['Pinus halepensis', "Pino d'Aleppo"], ['Pinus mugo', 'Pino mugo'], ['Pinus pinaster', 'Pino marittimo'],
  ['Platanus orientalis', 'Platano orientale'], ['Populus x canadensis', 'Pioppo ibrido'], ['Prunus padus', 'Pado'],
  ['Prunus serotina', 'Ciliegio tardivo'], ['Pseudotsuga menziesii', 'Douglasia'], ['Pterocarya fraxinifolia', 'Noce del Caucaso'],
  ['Pyrus calleryana', 'Pero da fiore'], ['Pyrus communis', 'Pero'], ['Quercus cerris', 'Cerro'],
  ['Quercus palustris', 'Quercia palustre'], ['Quercus pubescens', 'Roverella'], ["Robinia pseudoacacia 'Umbraculifera'", 'Robinia a palla'],
  ['Salix caprea', 'Salicone'], ['Sequoiadendron giganteum', 'Sequoia gigante'], ['Sorbus aucuparia', 'Sorbo degli uccellatori'],
  ['Sorbus torminalis', 'Ciavardello'], ['Taxodium distichum', 'Cipresso calvo'], ['Tilia americana', 'Tiglio americano'],
  ['Trachycarpus fortunei', 'Palma di San Pietro'], ['Tsuga canadensis', 'Tsuga'], ['Ulmus glabra', 'Olmo montano'],
  ['Ulmus x hollandica', 'Olmo olandese'],
);
SPECIES.sort((a, b) => a[0].localeCompare(b[0]));

export const CHIPS = {
  radici: ['Non visibili', 'Regolari', 'Affioranti', 'Danneggiate', 'Tagliate / scavi', 'Coperte da pavimentazione',
    'Anastomosi', 'Sollevamento zolla', 'Carpofori', 'Suolo compattato'],
  colletto: ['Regolare', 'Contrafforti', 'Ovalizzato', 'Corteccia inclusa', 'Ferite', 'Vecchi tagli', 'Cavità',
    'Carie', 'Carpofori', 'Essudati', 'Marciume', 'Distacchi corticali'],
  tronco: ['Regolare', 'Inclinato', 'Sinuoso', 'Biforcato / codominanti', 'Corteccia inclusa', 'Capitozzato',
    'Legno di reazione', 'Ferite', 'Cavità', 'Fessurazioni', 'Distacchi corticali', 'Essudati', 'Carpofori',
    'Edera', 'Legature / tiranti'],
  chioma: ['Regolare', 'Compatta', 'Asimmetrica / sbilanciata', 'Già contenuta', 'Ricacci da capitozzatura',
    'Secco interno', 'Secco pericolante / monconi', 'In riduzione / rada', 'Disseccamenti', 'Rami su strada',
    'Rami su edifici / gronde', 'Parassiti'],
  bersagli: ['Strada', 'Marciapiede', 'Parcheggio', 'Edifici', 'Recinzione / confine', 'Area giochi',
    'Viale interno', 'Prato', 'Impianti / tubazioni', 'Proprietà confinante'],
  inclinazione: ['Ripresa della verticalità', 'Verso il bersaglio', 'Inclinazione recente', 'Sollevamento zolla',
    'Fessurazioni nel suolo', 'Legno di reazione'],
  stazione: ['Pavimentazione impermeabile', 'Pavimentazione drenante', 'Scavi / lavori recenti', 'Suolo compattato',
    'Ristagno idrico', 'Pendenza', 'Spazio radicale limitato', 'Riporto di terreno', 'Sottoservizi', 'Tappeto erboso'],
  anamnesi: ['Capitozzature', 'Potature drastiche', 'Tagli di grosso diametro', 'Consolidamenti esistenti',
    'Legature / tiranti', 'Ferite da lavori', 'Cedimenti pregressi', 'Danni da eventi meteo', 'Trapianto',
    'Trattamenti fitosanitari'],
  limiti: ['Chioma alta non visibile', 'Colletto coperto', 'Radici sotto pavimentazione', 'Edera / rampicanti',
    'Accesso limitato', 'Vegetazione fitta', 'Luce / meteo sfavorevoli'],
  interventi: ['Rimozione secco', 'Rimozione monconi', 'Potatura di contenimento', 'Tagli di ritorno',
    'Diradamento chioma', 'Alleggerimento branca', 'Selezione ricacci', 'Rimonda', 'Innalzamento chioma',
    'Consolidamento dinamico', 'Rimozione / sostituzione legature', 'Rimozione edera', 'Concimazione palo iniettore',
    'Decompattazione suolo', 'Pacciamatura', 'Irrigazione di soccorso', 'Trattamento fitosanitario',
    'Indagine strumentale', 'Monitoraggio', 'Abbattimento', 'Sostituzione / nuovo impianto', 'Estirpazione ceppaia', 'Altro'],
  // Dati del parco: perché è stato chiesto il sopralluogo e cosa si aspetta il committente.
  motivo: ['Verifica periodica', 'Dopo un evento meteo', 'Timore / segnalazione dei residenti', 'Lavori o cantiere vicino',
    'Richiesta del Comune / ente', 'Contenzioso con confinanti', 'Compravendita / perizia', 'Piano di gestione del verde'],
  aspettative: ['Conservare le piante', 'Messa in sicurezza', 'Ridurre ombreggiamento / ingombro',
    'Risolvere interferenze con edifici o impianti', 'Valutare abbattimenti', 'Sostituzioni / nuovi impianti',
    'Piano di manutenzione pluriennale', 'Preventivo degli interventi', 'Contenere i costi'],
};

export const ACCESS = ['Agevole', 'Limitata', 'Difficile (no piattaforma)'];

export const EXPOSURE = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO', 'Tutto intorno'];
export const SEVERITY = ['Lieve', 'Moderata', 'Grave'];
export const VIGOR = ['Buono', 'Discreto', 'Scarso', 'Compromesso', 'Morto'];
export const FOLIAGE = ['Normale', 'Clorotico', 'Necrotico', 'Defogliato'];
export const DENSITY = ['Normale', 'Rada', 'Molto rada'];
export const STAGE = ['Giovane', 'Adulto', 'Maturo', 'Senescente'];
export const WIND = ['Protetto', 'Parzialmente esposto', 'Esposto', 'Isolamento recente'];
export const POSITION = ['Isolato', 'In gruppo / filare'];
export const GROUP_POSITION = ['Centrale', 'Periferica'];
export const ACOUSTIC = [['Regolare', 'Regolare'], ['Positiva', 'Positiva (suono anomalo)'], ['Non eseguita', 'Non eseguita']];

export const FUNGI = [
  ['Armillaria spp.', 'carie bianca radicale'], ['Ganoderma spp.', 'carie bianca'],
  ['Meripilus giganteus', 'carie bianca radicale'], ['Inonotus hispidus', 'carie bianca'],
  ['Inonotus dryadeus', 'carie bianca radicale'], ['Fomes fomentarius', 'carie bianca'],
  ['Phellinus spp.', 'carie bianca'], ['Perenniporia fraxinea', 'carie bianca'],
  ['Kretzschmaria deusta', 'carie soffice'], ['Laetiporus sulphureus', 'carie bruna'],
  ['Fistulina hepatica', 'carie bruna'], ['Polyporus squamosus', 'carie bianca'],
  ['Rigidoporus ulmarius', 'carie bianca'], ['Heterobasidion annosum', 'carie bianca'],
  ['Phaeolus schweinitzii', 'carie bruna'], ['Fomitopsis pinicola', 'carie bruna'],
  ['Pleurotus ostreatus', 'carie bianca'], ['Da determinare', ''],
];

export const INSECTS = ['Cerambyx cerdo', 'Zeuzera pyrina', 'Cossus cossus', 'Anoplophora spp.', 'Scolitidi (Scolytinae)',
  'Popillia japonica', 'Takahashia japonica', 'Phyllaphis fagi', 'Corythucha ciliata', 'Cameraria ohridella',
  'Hyphantria cunea', 'Thaumetopoea pityocampa', 'Da determinare'];

const ALL_ZONES = ['radici', 'colletto', 'tronco', 'chioma'];

// Criticità rilevabili e dettagli da compilare per ciascun tipo: [chiave, etichetta, tipo, opzioni].
// Tipi: num (numero), text, seg (scelta singola), select (elenco), area (testo lungo).
export const CRITICITA = {
  'Carpoforo (fungo)': { zones: ALL_ZONES, fields: [
    ['fungus', 'Specie fungina', 'select', FUNGI.map(([f, d]) => [f, d ? `${f} – ${d}` : f])],
    ['fungus_other', 'Altra specie / note di identificazione', 'text'],
    ['decay', 'Tipo di carie', 'seg', ['Bianca', 'Bruna', 'Soffice', 'Non determinata']],
    ['state', 'Stato del carpoforo', 'seg', ['Fresco / attivo', 'Vecchio / secco', 'Perenne', 'Resti']],
    ['site', 'Inserzione', 'seg', ['Base / colletto', 'Radici', 'Su ferita', 'In cavità', 'Su tronco', 'Su branca']],
    ['count', 'N° carpofori', 'num'], ['size', 'Dimensioni [cm]', 'text'],
    ['circ_pct', 'Estensione [% circ.]', 'num'],
  ] },
  'Carie / legno degradato': { zones: ALL_ZONES, fields: [
    ['decay', 'Tipo di carie', 'seg', ['Bianca', 'Bruna', 'Soffice', 'Non determinata']],
    ['texture', 'Consistenza', 'seg', ['Spugnosa', 'Fibrosa', 'Friabile', 'Cubettata']],
    ['depth', 'Profondità [cm]', 'num'], ['circ_pct', 'Estensione [% circ.]', 'num'],
  ] },
  'Cavità': { zones: ALL_ZONES, fields: [
    ['opening', 'Apertura [cm]', 'text'], ['depth', 'Profondità [cm]', 'num'],
    ['wall', 'Parete residua t [cm]', 'num'], ['circ_pct', 'Apertura [% circ.]', 'num'],
    ['content', 'Contenuto', 'seg', ['Vuota', 'Legno degradato', 'Acqua', 'Nidi / animali']],
    ['callus', 'Callo di chiusura', 'seg', ['Assente', 'In formazione', 'Chiusa']],
  ] },
  'Ferita / scortecciatura': { zones: ALL_ZONES, fields: [
    ['size', 'Dimensioni h×l [cm]', 'text'], ['circ_pct', 'Estensione [% circ.]', 'num'],
    ['origin', 'Origine', 'select', ['Meccanica / urti', 'Potatura', 'Lavori / scavi', 'Fulmine', 'Animali', 'Gelo / colpo di sole', 'Sconosciuta']],
    ['healing', 'Cicatrizzazione', 'seg', ['Assente', 'Parziale', 'Buona']],
    ['wood', 'Legno esposto', 'seg', ['Sano', 'Alterato', 'Cariato']],
  ] },
  'Fessurazione / crepa': { zones: ALL_ZONES, fields: [
    ['length', 'Lunghezza [cm]', 'num'], ['width', 'Apertura [mm]', 'num'],
    ['direction', 'Andamento', 'seg', ['Longitudinale', 'Trasversale', 'Elicoidale']],
    ['through', 'Passante', 'seg', ['No', 'Sì', 'Non determinabile']],
    ['activity', 'Attività', 'seg', ['Stabile / chiusa', 'Attiva / aperta', 'Non determinabile']],
  ] },
  'Corteccia inclusa / codominanza': { zones: ['colletto', 'tronco', 'chioma'], fields: [
    ['stems', 'N° fusti / branche', 'num'], ['angle', 'Angolo di inserzione [°]', 'num'],
    ['length', 'Lunghezza inclusione [cm]', 'num'],
    ['signs', 'Segni associati', 'seg', ['Nessuno', 'Rigonfiamenti', 'Fessure', 'Essudati']],
  ] },
  'Essudati': { zones: ALL_ZONES, fields: [
    ['kind', 'Tipo', 'seg', ['Flusso batterico', 'Resina', 'Gommosi', 'Macchie scure (Phytophthora?)']],
    ['size', 'Estensione [cm]', 'text'],
  ] },
  'Insetti / fori': { zones: ALL_ZONES, fields: [
    ['signs', 'Segni', 'seg', ['Fori di sfarfallamento', 'Rosume', 'Gallerie', 'Defogliazione', 'Melata / fumaggine']],
    ['insect', 'Specie', 'select', INSECTS], ['insect_other', 'Altra specie / note', 'text'],
    ['count', 'N° fori / focolai', 'num'],
  ] },
  'Secco / monconi / rami pericolanti': { zones: ['tronco', 'chioma'], fields: [
    ['diam', 'Diametro max [cm]', 'num'], ['count', 'Numero', 'num'],
    ['over_target', 'Sopra un bersaglio', 'seg', ['No', 'Sì']],
  ] },
  'Danno radicale': { zones: ['radici', 'colletto'], fields: [
    ['cut_pct', 'Radici tagliate [%]', 'num'], ['cut_dist', 'Distanza dal colletto [m]', 'num'],
    ['cause', 'Causa', 'select', ['Scavi', 'Pavimentazione', 'Calpestio / compattazione', 'Sottoservizi', 'Sconosciuta']],
    ['soil', 'Zolla', 'seg', ['Stabile', 'Sollevata', 'Fessure nel suolo']],
  ] },
  'Legature / tiranti / corpi estranei': { zones: ['tronco', 'chioma', 'colletto'], fields: [
    ['kind', 'Tipo', 'text'],
    ['status', 'Stato', 'seg', ['Efficiente', 'Lasca', 'Rotta', 'Inglobata']],
  ] },
  'Edera / rampicanti': { zones: ['colletto', 'tronco', 'chioma'], fields: [
    ['cover', 'Copertura [%]', 'num'], ['where', 'Interessa', 'seg', ['Fusto', 'Fusto e chioma']],
  ] },
  Altro: { zones: ALL_ZONES, fields: [] },

  // Criticità ambientali: interferenze dell'albero con manufatti, impianti e contesto.
  'Radici che sollevano / rompono pavimentazioni': { zones: ['ambiente'], fields: [
    ['structure', 'Manufatto', 'select', ['Marciapiede', 'Viale / vialetto', 'Parcheggio', 'Strada', 'Cordolo', 'Area giochi', 'Altro']],
    ['damage', 'Danno', 'seg', ['Sollevamento', 'Fessure', 'Rottura', 'Spostamento']],
    ['lift', 'Sollevamento [cm]', 'num'], ['span', 'Estensione [m]', 'num'],
    ['owner', 'Proprietà del manufatto', 'seg', ['Condominio / privata', 'Pubblica', 'Confinante']],
    ['trip', 'Rischio inciampo', 'seg', ['No', 'Sì']],
  ] },
  'Danni a muretti / recinzioni / confini': { zones: ['ambiente'], fields: [
    ['structure', 'Manufatto', 'select', ['Muretto', 'Muro di confine', 'Recinzione', 'Cancello', 'Altro']],
    ['damage', 'Danno', 'seg', ['Fessure', 'Inclinazione', 'Rottura', 'Spostamento']],
    ['span', 'Estensione [m]', 'num'],
    ['owner', 'Proprietà del manufatto', 'seg', ['Condominio / privata', 'Pubblica', 'Confinante']],
    ['cause', 'Causa', 'seg', ['Radici', 'Fusto / colletto', 'Rami']],
  ] },
  'Interferenza con edifici': { zones: ['ambiente'], fields: [
    ['structure', 'Elemento', 'select', ['Tetto / gronde', 'Facciata / balconi', 'Finestre', 'Fondazioni', 'Box / tettoie']],
    ['clearance', 'Distanza minima [m]', 'num'],
    ['damage', 'Stato', 'seg', ['Contatto', 'Sfregamento', 'Danni visibili', 'Ostruzione gronde']],
  ] },
  'Interferenza con linee aeree': { zones: ['ambiente'], fields: [
    ['line', 'Linea', 'select', ['Elettrica', 'Telefonica / dati', 'Illuminazione pubblica', 'Altro']],
    ['clearance', 'Distanza dai conduttori [m]', 'num'],
    ['damage', 'Stato', 'seg', ['Vicina', 'A contatto', 'Inglobata']],
  ] },
  'Interferenza con sottoservizi': { zones: ['ambiente'], fields: [
    ['line', 'Impianto', 'select', ['Gas', 'Acqua', 'Fognatura / scarichi', 'Elettrico interrato', 'Irrigazione', 'Altro']],
    ['clearance', 'Distanza dal colletto [m]', 'num'],
    ['damage', 'Stato', 'seg', ['Vicino', 'Radici a contatto', 'Danni / ostruzioni']],
  ] },
  'Visibilità / segnaletica / illuminazione': { zones: ['ambiente'], fields: [
    ['structure', 'Elemento', 'select', ['Visibilità stradale / incrocio', 'Segnaletica', 'Semaforo', 'Illuminazione pubblica', 'Passo carraio']],
    ['damage', 'Entità', 'seg', ['Parziale', 'Totale']],
  ] },
  'Rami su proprietà confinante / strada': { zones: ['ambiente'], fields: [
    ['structure', 'Dove', 'seg', ['Proprietà confinante', 'Strada pubblica', 'Marciapiede']],
    ['span', 'Sporgenza [m]', 'num'], ['clearance', 'Altezza libera [m]', 'num'],
  ] },
  'Distanza dal confine': { zones: ['ambiente'], fields: [
    ['clearance', 'Distanza dal confine [m]', 'num'],
    ['owner', 'Confinante', 'seg', ['Privato', 'Pubblico']],
    ['old', 'Pianta presente da oltre 20 anni (usucapione)', 'seg', ['Sì', 'No', 'Non noto']],
  ] },
  'Caduta di frutti / aghi / resina / melata': { zones: ['ambiente'], fields: [
    ['kind', 'Tipo', 'seg', ['Frutti', 'Aghi / foglie', 'Resina', 'Melata', 'Polline']],
    ['structure', 'Su', 'seg', ['Auto / parcheggio', 'Percorsi pedonali', 'Piscina / terrazzi', 'Gronde']],
  ] },
  'Ristagno idrico / drenaggio': { zones: ['ambiente'], fields: [
    ['span', 'Area interessata [m²]', 'num'],
    ['cause', 'Causa', 'seg', ['Pavimentazione', 'Compattazione', 'Pendenza', 'Scarichi']],
  ] },
  'Altra criticità ambientale': { zones: ['ambiente'], fields: [] },
};

// Tipi di criticità ammessi per zona (per le proposte delle note vocali).
export const CRITICITA_ZONES = Object.fromEntries([...ALL_ZONES, 'ambiente'].map((z) => [z,
  Object.entries(CRITICITA).filter(([, c]) => c.zones.includes(z)).map(([k]) => k)]));

export const ZONE_LABELS = {
  generale: 'Generale', radici: 'Radici', colletto: 'Colletto', tronco: 'Tronco', chioma: 'Chioma',
  ambiente: 'Ambiente / manufatti', strumentale: 'Strumentale', riconoscimento: 'Riconoscimento specie',
};

// Parti fotografate per il riconoscimento della specie (codici di Pl@ntNet).
export const ORGANS = [['leaf', 'Foglia / aghi'], ['fruit', 'Frutto / pigna'], ['bark', 'Corteccia'], ['flower', 'Fiore'],
  ['habit', 'Portamento']];

export const DECAY_OF = { 'carie bianca': 'Bianca', 'carie bianca radicale': 'Bianca', 'carie bruna': 'Bruna', 'carie soffice': 'Soffice' };

// Diametro equivalente [cm] da "44+21+29" (fusti multipli) o "71*110" (sezione ovale).
export function diameter(s) {
  const v = String(s || '').replace(/,/g, '.');
  const nums = v.split(/[+*x]/).map(parseFloat).filter((n) => n > 0);
  if (!nums.length) return 0;
  if (v.includes('+')) return Math.sqrt(nums.reduce((a, n) => a + n * n, 0));
  return nums.reduce((a, n) => a + n, 0) / nums.length;
}

// Diametro [cm] dalla circonferenza, in metri o in centimetri (≥ 15 = cm, come nella relazione): "1,40" -> "45".
// Fusti multipli: "1,4+0,9" -> "45+29", così il diametro equivalente si calcola come per il Ø 130.
export function diamFromCirc(s) {
  const parts = String(s || '').replace(/,/g, '.').split('+').map(parseFloat).filter((n) => n > 0);
  if (!parts.length) return '';
  return parts.map((c) => Math.round((c >= 15 ? c : c * 100) / Math.PI)).join('+');
}

// Spessore minimo di parete sana secondo Mattheck: t >= 0,32 R.
export const tLimit = (d) => (d ? Math.round(0.32 * d / 2) : '');

export const ZONES = [['radici', 'Radici'], ['colletto', 'Colletto'], ['tronco', 'Tronco'], ['chioma', 'Chioma']];

export const HEIGHT_CLASSES = ['<6', '6-12', '12-16', '16-23', '>23'];

export const CPC = [
  ['A', 'Trascurabile'], ['B', 'Bassa'], ['C', 'Moderata'], ['C/D', 'Elevata'], ['D', 'Estrema'],
];

// Controllo visivo massimo secondo le classi SIA, in anni.
export const CPC_RECHECK = { A: 5, B: 3, C: 2, 'C/D': 1, D: 0 };

export const IMPACT = [
  [1, 'Aree difficilmente frequentate'], [2, 'Aree frequentate sporadicamente'], [3, 'Aree frequentate saltuariamente'],
  [4, 'Aree frequentate in casi particolari'], [5, 'Area mediamente frequentata'],
  [6, 'Aree a forte concentrazione in certe ore'], [7, 'Aree di solito frequentate tutto il giorno'],
  [8, 'Aree molto frequentate'], [9, 'Aree altamente frequentate'], [10, 'Aree ad altissima frequentazione'],
];

const LEVELS = ['Trascurabile', 'Basso', 'Moderato', 'Elevato', 'Estremo'];
const MATRIX = [
  [0, 1, 1, 2, 2],
  [1, 1, 2, 2, 2],
  [1, 2, 2, 3, 3],
  [2, 2, 3, 3, 4],
  [2, 3, 3, 4, 4],
];

export const impactLevel = (i) => (i ? LEVELS[Math.ceil(i / 2) - 1] : '');

export function risk(cpc, impact) {
  const p = CPC.findIndex(([c]) => c === cpc);
  if (p < 0 || !impact) return '';
  return LEVELS[MATRIX[p][Math.ceil(impact / 2) - 1]];
}

export const SYNTHESIS = ['Nessun intervento', 'Potatura', 'Rimozione secco', 'Potatura e altre gestioni',
  'Rimozione secco e altre gestioni', 'Consolidamento', 'Concimazione / cure colturali', 'Monitoraggio',
  'Abbattimento', 'Abbattimento e sostituzione'];

export const CADENCE = ['//', 'Annuale', 'Ogni 2 anni', 'Ogni 2-3 anni', 'Ogni 3 anni', 'Ogni 3-4 anni', 'Ogni 5 anni'];

// Annate di intervento (ottobre-settembre), a partire da quella in corso.
export function seasons(n = 5) {
  const d = new Date();
  const y = d.getMonth() >= 8 ? d.getFullYear() : d.getFullYear() - 1;
  return Array.from({ length: n }, (_, i) => `${y + i}-${String(y + i + 1).slice(2)}`);
}
