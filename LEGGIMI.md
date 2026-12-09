# VTA Rilievi – app per i sopralluoghi

L'app per l'iPhone gira sul PC dell'ufficio. Ogni dato e ogni foto vengono salvati prima sul telefono, poi inviati al PC quando c'è rete.

- `avvia.bat`: avvia il server tramite il custode, senza finestre (vedi "Accensione e custode del server"); `ferma.bat` lo ferma.
- `data\vta.db`: tutti i dati (parchi, piante, valutazioni).
- `data\files\`: foto e referti strumentali.

- `Archivio foto\`: copia ordinata e leggibile di tutte le foto:
  `Parco\Pianta 012 - Quercus robur\2026-10-27\P012_03_colletto_Carpofori.jpg`.
  Si aggiorna da sola a ogni invio dal telefono; se cambi numero, specie o data, i file vengono spostati.
  Per salvarla altrove (es. nella cartella del cliente sul NAS), modifica `archivio_foto` in `config.json`.

Per il backup basta copiare l'intera cartella `data`.

Sul telefono le foto restano salvate dentro l'app anche dopo l'invio. Per averne una copia nel rullino o in File usa
"Salva le foto di questa pianta sul telefono" (oppure "Salva tutte le foto" dall'elenco piante), poi
"Salva immagini" nel pannello Condividi: i nomi sono gli stessi dell'archivio sul PC.

**Posizione e data nelle foto.** Safari toglie posizione e data dalle foto passate all'app. Per questo, prima di salvarle
nel rullino, l'app riscrive nei metadati della foto la posizione registrata allo scatto e l'ora dello scatto (senza
ricomprimere l'immagine).
- Nell'app Foto le ritrovi sulla mappa, cercando il luogo (es. "Varese") e al giorno giusto.
- Lo stesso vale per le copie in `Archivio foto` sul PC, apribili su una mappa o in Google Earth. L'originale in
  `data\files` resta com'è.
- La posizione è quella del telefono allo scatto (precisione di qualche decina di metri), non quella esatta della pianta.
- Le foto scelte dalla galleria restano come sono: la posizione dell'app sarebbe quella del caricamento. Se le hai scattate
  con la Fotocamera dell'iPhone, la posizione ce l'hanno già.

## Menù iniziale: Indagini e Preventivi

All'apertura l'app mostra due voci:
- **Indagini**: parchi, piante, rilievi e relazioni (l'app di prima);
- **Preventivi**: preventivi per le indagini di stabilità, intestati al Dott. Agr. Simone Faggiana.

### Preventivi

Si crea un preventivo dopo il sopralluogo con "+ Nuovo preventivo". La scheda raccoglie:
- **Stato:** bozza, inviato, accettato o rifiutato (con la motivazione), data dell'offerta e del sopralluogo.
- **Committente:** titolo (Spettabile, Egregio…), nominativo e indirizzo. Servono anche i dati del registro: tipologia,
  nuovo o già cliente, origine del contatto, codice cliente e note.
- **Sito:** tipo, nome, indirizzo, comune e provincia. Il pulsante "Uguale all'indirizzo del committente" li copia.
- **Alberature:**
  - numero di piante e specie;
  - descrizione nell'oggetto (vuota = automatica, ad esempio "agglomerato di essenze ad alto fusto");
  - dove si trovano e motivo o criticità segnalate;
  - testo delle aree di intervento;
  - foto (le prime due vanno nella figura del punto 2) con didascalia.
- **Servizi inclusi:** censimento, piano di gestione del verde e numero di analisi strumentali comprese.
- **Corrispettivo:** importo + EPAP 4%, fatturazione e pagamento.

Il **prezzo suggerito** parte dallo storico dei preventivi VTA (quelli in `Contratti - Preventivi\SIMONE FAGGIANA` e
quelli fatti con l'app). Per ogni numero di piante si prende la mediana, la si rende crescente (più piante non costano
meno) e si interpola. Accanto compaiono i preventivi più simili con il loro esito. "usa" copia il prezzo; puoi cambiarlo
sempre.

**Genera il Word del preventivo** compila il modello `templates\modello_preventivo_vta.docx`, copia del preventivo
di un condominio, del 2026, che puoi sostituire. Rispetto all'originale (conservato accanto come "… - originale ….docx"),
il modello ha tre correzioni:
- niente riferimenti a infestanti, infestazioni e soglie, presi dai preventivi di disinfestazione;
- al punto 7 il destinatario dell'accettazione è il Dott. Agr. Simone Faggiana e non Biosistemi;
- c'è la sezione "3d. Limiti della valutazione", richiamata nelle clausole 1341-1342, ripresa dal preventivo
  di censimento del 2024.

Vengono compilati:
- data e destinatario;
- oggetto;
- obiettivi;
- aree con le foto;
- corrispettivo con l'importo in lettere;
- intestazione delle pagine.

Il file va in `Z:\Contratti - Preventivi\SIMONE FAGGIANA\ANNO <anno>\INDAGINI DI STABILITA'\<NOME> - Indagine di
stabilità.docx` e non sovrascrive mai un file esistente (V2, V3…). La cartella si cambia con `preventivi_dir` in
`config.json`, il luogo della data con `luogo_preventivi` (predefinito Gallarate).

**Registro offerte**: quando il preventivo passa a Inviato, Accettato o Rifiutato, l'app aggiorna
`REGISTRO OFFERTE - DOTT. FAGGIANA.xlsx`. Puoi farlo anche a mano con "Aggiorna il registro offerte".
- La riga va nel foglio dell'anno, come "Consulenza Verde Urbano".
- Per un condominio la ragione sociale è il condominio e l'amministratore finisce nelle note.
- Ai cambi di stato si aggiorna la stessa riga, senza crearne una nuova.
- La scrittura passa da Excel, così convalide e formattazioni del registro restano intatte.
- Se il registro è aperto da qualcun altro, l'app lo segnala: riprova più tardi.

**Preventivo accettato**: "Crea l'indagine da questo preventivo" apre una nuova scheda parco con committente, sito e
motivo già compilati. Le foto del preventivo diventano foto del contesto.

## Scheda del parco e della pianta

- **Dati del parco**: riquadro *Incarico e aspettative della committenza* (motivo della richiesta, cosa si aspetta il
  committente, richieste specifiche, informazioni fornite, tempistiche) e riquadro *Contesto* (contesto e frequentazione,
  storia del sito, suolo e morfologia, accessibilità per i mezzi, vincoli) con le **foto del contesto**. Nella relazione
  la richiesta e le aspettative seguono gli obiettivi; il contesto entra nella descrizione del sito.
- **Gruppi**: ogni gruppo ha le sue **foto** e le *Note per il preventivo* (mezzi, accessi, smaltimento…). Le foto del
  gruppo compaiono nella relazione parco dopo la mappa del gruppo; le note vanno solo nell'Excel (foglio Gruppi).
  Nell'archivio: `Parco\Contesto\Contesto_01.jpg` e `Parco\Gruppo II° Faggi\Gruppo II°_01.jpg`.
- **Ordine della scheda pianta** (lo stesso dell'analisi nella relazione): pianta, foto, misure, contesto, radici,
  colletto, tronco, chioma, stato vegetativo, criticità, prove, CPC, interventi.
- **Diametro automatico**: scrivendo la circonferenza (in m o in cm) il diametro si compila da solo (C/π), anche per i
  fusti multipli (1,4+0,9 → 45+29). Se il diametro viene corretto a mano, resta quello scritto.
- **Posizione**: per le piante "In gruppo / filare" si indica se sono in posizione centrale o periferica.
- **Prova acustica**: si registra nella sezione Colletto e il suo esito entra nel paragrafo del colletto.
- **Interventi richiesti? SI/NO**: con NO sintesi e annata diventano "Nessun intervento" e restano solo prossimo
  controllo e appunti; tornando a SI si recuperano i valori precedenti.
- **Altro** tra gli interventi: compare un campo per scriverlo; nella relazione e nell'Excel si usa il testo scritto.
- **🔍 Riconosci la specie dalle foto** (sotto il nome comune): scegli la parte (foglia o aghi, frutto o pigna,
  corteccia, fiore, portamento), scatta da vicino fino a 5 foto e tocca "Riconosci la specie". In pochi secondi
  **Pl@ntNet** propone le specie probabili con un punteggio. Pl@ntNet guarda solo le foto e non sa dove ci si trova: le
  specie vengono riordinate con le segnalazioni GBIF (archivio pubblico delle osservazioni) entro 50 km dalla pianta e in
  Italia. Quelle con meno di 3 segnalazioni in Italia (es. *Pinus torreyana*) finiscono in fondo, attenuate ma visibili:
  le piante dei giardini sono poco segnalate, quindi è un indizio e non un divieto. Dopo circa mezzo minuto l'IA, che
  conosce anche la località, dà per ciascuna un giudizio (probabile, possibile, da escludere) con i caratteri da
  verificare, può proporre altre specie e l'elenco si riordina di conseguenza. Le segnalazioni GBIF già chieste restano
  in `data\gbif_cache.json`, così le specie già viste tornano subito; GBIF viene atteso al massimo 10 secondi.
  Lo stesso riquadro c'è nei **Preventivi** (riquadro Alberature): la specie toccata si aggiunge all'elenco delle specie
  del preventivo (toccandola di nuovo si toglie). Queste foto non vanno nel Word del preventivo e non passano
  nell'indagine creata dal preventivo. Tocca quella giusta per compilare specie e nome
  comune: non viene mai inserita da sola. Serve la connessione. Le foto restano nella scheda (sezione "Riconoscimento
  specie") e non entrano nella relazione. Pl@ntNet ha 500 riconoscimenti gratuiti al giorno: il numero rimasto compare
  sotto i risultati. La chiave sta in `env.txt` su una riga che termina con "plant" (la chiave di OpenRouter deve
  restare sulla prima riga). Le foto di tutta la pianta danno risultati deboli: meglio i dettagli.

## Preventivi: anagrafica, indirizzo e conta delle piante

- **Censimento e cartellinatura** (Servizi inclusi): "La valutazione comprende il censimento arboreo?" Sì/No. Con il
  censimento compaiono anche "Con cartellinatura?" e l'altezza minima delle piante censite (predefinita 3 m). Nel Word,
  come nel preventivo di censimento del 2024, il censimento è il primo obiettivo dell'elenco e ha un paragrafo nel metodo.
  Compare anche in documentazione fornita, oggetto e corrispettivo; la cartellinatura aggiunge il cartellino
  plastificato con identificativo numerico. Il piano di gestione aggiunge l'allegato tecnico alla documentazione.
  L'indagine creata da un preventivo con cartellinatura lo ricorda nella lista delle piante: il numero della scheda è
  quello del cartellino, e i cartellini con QR sono nell'Excel di fine sopralluogo.

- **Cliente già in anagrafica**: nel riquadro Committente spunta la casella e scrivi parte del nome, del comune,
  dell'amministratore o il codice. La ricerca avviene sul PC in `Z:\Registri\ANAGRAFE CLIENTI - NON SPOSTARE` (ferma al
  2022) e nei registri offerte (aziendale R-720-04 e del Dott. Faggiana, per i clienti più recenti), più i preventivi
  già fatti con l'app. I file vengono solo letti. Toccando un cliente si compilano committente, indirizzo (con il CAP
  cercato sulla mappa), codice, tipologia e "Già Cliente". Per un **condominio** si compilano invece il sito e il codice,
  il committente diventa l'amministratore e l'app propone di cercare il suo studio, per averne l'indirizzo se è tra i
  clienti. Nell'anagrafica la colonna "Num. telefono" contiene spesso il referente: viene usata come telefono solo se è
  un numero.
- **📍 Usa la posizione attuale** (Sito del preventivo e Dati del parco): compila via, comune e provincia dal GPS del
  telefono. La ricerca dell'indirizzo la fa il PC con OpenStreetMap, a cui vanno solo le coordinate.
- **🔢 Conta delle piante** (riquadro Alberature): scegli la specie (anche toccandola nei risultati del riconoscimento) e
  tocca **+1** davanti a ogni pianta; "−1" toglie l'ultima di quella specie. Numero di piante, specie e prezzo suggerito
  si aggiornano da soli e l'oggetto del preventivo riporta le quantità ("nr. 3 *Picea abies* e nr. 2 *Pinus strobus*").
  Ogni pianta tiene la posizione GPS: quando il preventivo è accettato, "Crea l'indagine" crea già le schede numerate con
  specie e posizione.

## Revisione al PC prima della relazione

Sul PC si apre l'app nel browser, all'indirizzo `http://localhost:8765` oppure a quello di Tailscale. I dati sono gli
stessi del telefono e si sincronizzano allo stesso modo.
- **Schermo largo**: oltre i 1100 px la pagina usa tutta la larghezza. Scheda pianta, Dati, Gruppi e preventivo sono su
  due colonne (tre su schermi molto larghi). Su telefono resta tutto come prima.
- **Elenco delle piante a lato della scheda**: numero, specie, colore della classe CPC e numero di cose da completare
  (✓ se la scheda è completa). Un clic apre la pianta; con **Alt + ↑ / ↓** si passa alla precedente o alla successiva.
- **Scheda "Revisione" del parco**: tutte le piante in una tabella.
  - Si correggono direttamente specie, Ø 130, altezza, CPC, impatto, urgenza, interventi sì/no, sintesi, annata e
    prossimo controllo. Il rischio si ricalcola subito e le modifiche si salvano da sole.
  - L'ultima colonna riporta per ogni pianta le mancanze e gli avvisi di coerenza calcolati dal PC: gli stessi di
    "Concludi sopralluogo", in rosso gli errori.
  - Le colonne con ↕ ordinano la tabella (per esempio per rischio o per avvisi), e "Solo da sistemare" nasconde le
    piante a posto.
  - Il numero apre la scheda completa. In fondo c'è il riquadro per generare la relazione Word.

## Inserimento veloce in campo

- **Copia di una scheda**: in fondo alla scheda, la spunta "Nella nuova pianta copia le informazioni di questa" fa sì che
  "Pianta successiva" crei la nuova pianta già compilata. In alto, "Crea copia di…" copia da una pianta a scelta del parco.
  Si compilano solo i campi vuoti. Non si copiano foto, posizione, circonferenze, diametri, altezza, inclinazione,
  criticità, prove strumentali e appunti. Un riquadro azzurro ricorda di verificare CPC, impatto e interventi copiati.
- **Suggeritore della specie** (scheda pianta, preventivo, conta delle piante): mentre scrivi compare l'elenco delle
  specie, cercando anche nel nome comune e nell'inizio delle parole ("tigl", "abete", "strob"). A campo vuoto
  propone prima le specie già usate nel parco. Nel preventivo completa l'ultima specie dopo la virgola. L'elenco ha
  132 specie (in `webocab.js`); le specie scritte a mano in altre schede vengono proposte anche se non sono nell'elenco.
- **Nulla da segnalare**: in radici, colletto, tronco e chioma vuoti il pulsante "✓ Nulla da segnalare · 📷 foto" segna
  la voce Regolare e apre subito la fotocamera. La foto della zona resta obbligatoria: finché manca compare tra le cose da
  completare, sul telefono e in "Concludi sopralluogo".
- **Nota vocale** (🎙️ in cima alla scheda): parli, tocchi Ferma, e il PC trascrive la nota con **Microsoft
  MAI-Transcribe 2**. Il modello revisore (Claude Opus 5.5) propone poi in quale campo va ogni informazione, scegliendo
  solo tra le voci dell'app. Entrambi passano da OpenRouter.
  - Le proposte riguardano solo i campi ancora vuoti, e tu le confermi una per una. Ciò che è già compilato non viene
    mai sovrascritto: le voci rapide si possono solo aggiungere, e i campi già pieni sono elencati a parte.
  - La registrazione e la trascrizione restano nella scheda, sotto gli appunti. Senza rete, la nota si elabora dopo con
    "Trascrivi e smista nei campi".
  - Modelli in `config.json`: `ai_audio_model` per la trascrizione e `ai_reviewer_model` per lo smistamento.
- **Foto guidate** (📸): una foto per passo, nell'ordine pianta intera, verso i bersagli, radici, colletto, tronco e
  chioma. Ogni foto finisce nella sezione giusta; alla fine si possono salvare tutte nel rullino.
- **Voci rapide più usate per prime**: l'ordine dei pulsanti si basa sulle schede già fatte, e quelle del parco aperto
  pesano di più. L'ordine si aggiorna entrando nel parco, mai mentre compili. "Altro" resta in fondo.
- **Planimetria** (scheda del parco, e "Planimetria" nella barra della pianta): il GPS del telefono può sbagliare di
  20-30 m, quindi i punti si correggono sull'ortofoto.
  - "✋ Sposta i punti": trascini i numeri nel punto giusto.
  - "➕ Nuova pianta dove tocco": crea piante numerate toccando l'ortofoto, utile per un censimento rapido.
  - "📍 Colloca una pianta senza posizione": la metti sull'ortofoto.
  - Le schede da completare hanno il bordo giallo. La posizione corretta vale anche per le mappe della relazione.
- **Posizione più precisa** (scheda pianta):
  - "📍 Rileva posizione GPS" ora fa la **media delle letture** per un massimo di 1 minuto. Si può salvare prima
    toccando di nuovo il pulsante. Le letture molto peggiori della migliore si scartano. Da fermi cala l'errore casuale,
    ma non lo spostamento dovuto ai rimbalzi del segnale sotto le chiome.
  - "📐 Da un punto a distanza (sotto chioma)": ti metti in un punto libero da cui vedi il tronco (meglio 5-15 m) e
    rilevi lì la tua posizione. Poi punti l'iPhone verso il tronco con la bussola e scrivi la distanza (a passi o con un
    distanziometro). L'app calcola la posizione della pianta e indica un errore stimato: GPS del punto più circa il 5%
    della distanza. Con la bussola stai lontano da auto, recinzioni e pali metallici.
  - Sotto le coordinate è indicato com'è stata ottenuta la posizione: media di N letture, da un punto a distanza, o
    spostata a mano.
- **Mappa a schermo intero**: "⛶ Schermo intero" sulla planimetria e sulla mappa della pianta. I comandi (Sposta i
  punti, Nuova pianta dove tocco, Colloca) restano in basso. Si esce con "✕ Esci dallo schermo intero".
- **Lavoro in squadra** (Dati del parco): per ogni tecnico si indica il numero da cui parte, per esempio Simone dal 1 e
  Marco dal 101. Ogni telefono numera le nuove piante nel proprio intervallo, quindi due telefoni senza rete non usano lo
  stesso numero.
  - Il nome del tecnico si imposta una volta per telefono, nel menu iniziale.
  - La lista delle piante mostra l'avanzamento di ciascuno e il filtro "Solo le mie".
  - In squadra il telefono si sincronizza ogni minuto.
  - Se due schede hanno comunque lo stesso numero, lo segnalano sia la scheda sia "Concludi sopralluogo".
  - Due persone non devono compilare insieme la stessa pianta: vince l'ultima modifica.
- **Cartellini**: l'Excel di fine sopralluogo ha il foglio "Cartellini" con numero, genere e specie e un QR che apre la
  scheda della pianta nell'app. Si stampa e si ritaglia lungo le linee tratteggiate. L'indirizzo nel QR è quello di
  Tailscale (`app_url` in `config.json`).
- **Prove strumentali in qualsiasi formato**: i file ricevuti vanno nella cartella `Prove strumentali` del parco
  (`Archivio foto\<Parco>\Prove strumentali`), con il numero della pianta nel nome (`P12_R1.pdf`, `Albero 12.csv`)
  o in una sottocartella `Pianta 12`. Poi si tocca "Importa le prove strumentali" nella lista delle piante.
  - PDF, JPG e PNG vengono allegati alla scheda e finiscono nell'allegato strumentale della relazione.
  - Dai profili numerici (CSV, TXT, RGP/JSON, XLSX) l'app ricava il grafico dell'ampiezza. In ascissa usa la profondità
    se il file ha quella colonna, altrimenti il numero della misura.
  - I formati non leggibili (per esempio i progetti del tomografo) vengono segnalati: vanno esportati in PDF o immagine.
  - Ogni file si importa una sola volta e l'originale non viene modificato. La prova risulta "Eseguita".
- **Regolamenti comunali e dei parchi**: in `DOCUMENTI COMUNI E PARCHI` (archivio delle relazioni) ci sono le cartelle
  `COMUNI\<Comune>`, `PARCHI E AREE PROTETTE\<Parco>` e `NORMATIVA REGIONALE E NAZIONALE`.
  - Nei Dati del parco si sceglie il parco o l'area protetta, e l'app mostra quali documenti userà per la relazione.
  - Se manca la cartella del comune, l'app offre di crearla.
  - L'IA cita i brani pertinenti in caso di abbattimenti e di potature.
  - Varese è in `COMUNI` e Campo dei Fiori in `PARCHI E AREE PROTETTE`. Il nome della cartella può riportare la data
    di aggiornamento ("VARESE AGGIORNATO AL 30-09-2026"): l'app la ignora nell'abbinamento.

## Batteria

Il lavoro pesante è tutto sul PC (relazioni, IA, riconoscimento, anagrafica, indirizzi); il telefono raccoglie i dati e
li invia. Per consumare meno:
- mentre una relazione è in preparazione il telefono controlla lo stato sempre più di rado (da 5 secondi fino a 1
  minuto) e smette quando l'app è in background; riprende quando la riapri;
- l'invio automatico avviene solo con l'app in primo piano: ogni minuto se c'è qualcosa da inviare, altrimenti ogni 5
  minuti; dopo una modifica parte dopo 4 secondi, raggruppando più modifiche;
- la mappa satellitare della pianta si apre solo toccando "🗺️ Mostra sulla mappa";
- le caselle delle foto usano le miniature (del telefono o del PC), mai l'originale a piena risoluzione;
- il controllo di coerenza parte solo se la scheda è cambiata;
- il riconoscimento della specie usa le foto già arrivate sul PC, senza rispedirle.

## Primo collegamento dell'iPhone (una volta sola)

Il telefono raggiunge il PC tramite **Tailscale**, una rete privata cifrata. Il PC non viene esposto su internet. Il collegamento serve anche perché l'iPhone abiliti GPS e uso offline: funzionano solo su indirizzi `https`.

1. **PC**: scarica e installa Tailscale da https://tailscale.com/download/windows ed esegui l'accesso (anche con un account Google o Microsoft).
2. **iPhone**: installa l'app *Tailscale* dall'App Store, accedi con **lo stesso account** e attiva la VPN.
3. Nel pannello web di Tailscale apri https://login.tailscale.com/admin/dns e attiva **MagicDNS** e **HTTPS Certificates**.
4. **PC**: fai doppio clic su `avvia.bat`. Poi apri PowerShell e lancia:
   ```
   tailscale serve --bg 8765
   ```
   Il comando mostra un indirizzo del tipo `https://<nome-del-pc>.xxxx.ts.net`.
5. **iPhone**: apri quell'indirizzo in **Safari**, poi *Condividi → Aggiungi alla schermata Home*. Da qui in avanti apri l'app dall'icona **SF VTA**.
6. Al primo rilievo GPS consenti l'accesso alla posizione.

## In campo

- Il PC deve restare acceso e non andare in sospensione: *Impostazioni → Sistema → Alimentazione → Sospensione: Mai*.
- Senza rete l'app continua a funzionare. In alto compare il numero di elementi "da inviare", che partono da soli quando torna il segnale. Puoi anche toccare l'indicatore per forzare l'invio.
- **Prima di disinstallare l'app o cancellare i dati di Safari controlla che l'indicatore dica "Sincronizzato".**

## Fine sopralluogo

Nell'elenco piante del parco tocca **"Concludi sopralluogo e invia al PC"**.

1. **Invio**: l'app manda al PC tutto ciò che è rimasto sul telefono e, se serve, ritenta una volta.
2. **Verifica sul PC**, partendo da ciò che c'è sul PC:
   - controlla che ogni dato e ogni foto siano arrivati;
   - controlla cosa manca nei dati del parco e in ogni scheda: informazioni (GPS, misure, descrizioni, CPC, impatto, interventi, dettagli delle criticità) e foto (generale, sezioni con difetti, criticità, referti strumentali).
3. **Scelta**: se manca qualcosa puoi *tornare indietro e verificare*, con un link diretto a ogni scheda, oppure *chiudere comunque*.
4. **Chiusura**: il PC crea nella cartella del parco (dentro `Archivio foto`) questi file:
   - `Rilievo <Parco> <data>.xlsx`: fogli Piante, Criticità, Prove strumentali, Gruppi e Committente;
   - `Posizioni piante.kml`, da aprire con Google Earth;
   - `dati.json`, la copia completa dei dati.

   La chiusura si può ripetere dopo aver completato le schede.

Foto sul telefono: su iPhone, dopo ogni scatto in app, tocca "Salva foto nel rullino". Su Android le foto
scattate in app vengono salvate da sole nella cartella Download, visibile in Galleria.

## Relazione Word

Nell'elenco piante del parco, riquadro **📄 Relazione Word**: scegli il tipo e tocca "Genera relazione Word". Il file viene
creato nella cartella del parco come `Relazione … <data> V1.docx`. Ogni generazione crea una nuova versione (V2, V3…) e non
sovrascrive mai quelle già modificate.

Tipi di relazione:

- **Giardino / poche piante**: formato delle relazioni su una o poche piante. Contiene P × I = R, l'analisi da radici a chioma per ogni pianta con
  le foto in griglia, la tabella del rischio colorata, le conclusioni per ogni pianta e l'allegato strumentale con tabella
  t/R e referti.
- **Parco a gruppi**: formato delle relazioni sui parchi condominiali. Contiene gruppi omogenei, criticità ambientali, l'Allegato 1 (interventi per
  annata, interventi periodici, abbattimenti, rivalutazioni per anno) e l'Allegato 2 (una scheda di rilievo per pianta, con
  foto, criticità e pagina strumentale).
- **Automatica**: parco a gruppi solo se nel parco hai creato almeno due gruppi; altrimenti giardino, qualunque sia il
  numero di piante.

Se scegli comunque "Parco a gruppi" senza aver creato gruppi:
- spariscono la tabella dei gruppi e i paragrafi che la introducono;
- il capitolo 3 parla dell'area verde (condominiale, giardino…);
- la sezione 2.2 descrive solo quello che è stato fatto (mappatura, prove acustiche, eventuali prove strumentali);
- la tabella 2 riporta solo i periodi degli interventi prescritti davvero (potature, rimozione del secco, edera, legature…).

Le **note per la relazione** del parco sono considerate appunti: con l'IA vengono sviluppate in prosa (punto 3.2 nel parco,
prima dei saluti nella relazione giardino). Gli appunti scritti su più righe diventano frasi dello stesso paragrafo.
Le circonferenze scritte in centimetri (es. 214) vengono riportate in metri (2,14 m).

**Prima pagina**: il destinatario mantiene l'allineamento del modello anche se il nome va su più righe, e l'oggetto resta
accanto al riquadro "Sede legale". L'indirizzo del committente su una riga ("V.le Carlo Noè, 32  21013 Gallarate") viene
diviso su due righe, via e CAP con comune, come nel modello.

**Schede di rilievo**:
- fascia verde con numero e specie;
- dati principali in griglia, con classe CPC, impatto e rischio colorati;
- parti della pianta in quattro riquadri e interventi;
- foto della stessa misura con didascalia;
- criticità con la gravità a colori.

Ogni scheda è pensata per stare in una pagina.

All'apertura Word chiede di aggiornare i campi: rispondi **Sì**, così sommario e numeri di figura si aggiornano.
Le parti da completare a mano (descrizione botanica, immagine della posizione…) sono **evidenziate in giallo**.

Prima dei saluti finali entrambe le relazioni riportano un paragrafo fisso che invita il committente a verificare la polizza
(responsabilità civile per alberi d'alto fusto, caduta di alberi anche per eventi atmosferici, franchigie) e a conservare
relazione e documentazione degli interventi. Il testo non passa dall'IA e si modifica in `server\report_text.py`
(`INSURANCE_TEXT`).

### Bozze con l'IA (Kimi K3.1 Pro via OpenRouter)

Con l'opzione "Bozze dei testi con IA" attiva, l'IA riscrive in prosa, nel tuo stile, i testi composti dalle frasi standard.
Lavora su: analisi e conclusioni di ogni pianta, descrizione del sito, descrizione botanica delle specie e testi dei gruppi.

- **Fonte dei fatti**: soltanto i dati del rilievo. Ogni testo viene controllato: se contiene numeri non presenti nei dati
  o perde le parti gialle da completare, viene scartato e resta la frase standard. I motivi finiscono in `data\ai_log.txt`.
- **Stile**: si basa sugli esempi in `templates\stile_esempi.txt` (estratti da relazioni già consegnate).
  Puoi modificarli o aggiungerne altri.
- **Descrizioni botaniche**: vengono salvate in `templates\descrizioni_specie.json` e riutilizzate. Puoi correggerle lì una
  volta per tutte.
- **Chiave**: si trova in `env.txt`. Il modello si cambia in `config.json` con `"ai_model"`. Per disattivare l'IA:
  `"ai": false`.
- **Accuratezza prima della velocità**: il ragionamento del modello è al livello alto (`"ai_reasoning"` in `config.json`).
  Per ogni testo l'IA fa una riscrittura e poi una revisione puntuale, confrontando ogni frase con i dati. Se un controllo
  fallisce, riprova fino a 3 volte spiegando al modello l'errore; in caso di sovraccarico di OpenRouter attende e riprova.
  Le descrizioni botaniche vengono verificate da un secondo passaggio.
- **Generazione in background**: la relazione viene messa in coda sul PC. Puoi chiudere l'app e ritrovarla nel riquadro
  "Relazioni richieste", con l'avanzamento ("Testi con IA: 5 di 14…"). Se il PC si riavvia, il lavoro riparte da solo.
- **Costi**: circa 2 $ per milione di token in ingresso e 10 $ in uscita. Con revisione e ragionamento alto si arriva a
  qualche decina di centesimi per una relazione di poche piante.

### Cosa usa l'IA e come controllarla

- **Appunti, anamnesi, limiti**: gli "Appunti per la relazione" della scheda vengono integrati dall'IA nei paragrafi
  pertinenti. Senza IA, o se l'integrazione non riesce, restano nella relazione come paragrafo giallo da integrare a mano.
  Anche l'anamnesi (interventi ed eventi pregressi) e i limiti dell'ispezione entrano nel testo.
- **Esempi dal tuo archivio**: per ogni pianta l'IA riceve i tuoi passaggi più simili per specie, difetti e classe, presi
  dalle relazioni nella cartella "Indagini di stabilità" e dal censimento più recente. L'archivio sta in
  `templates\corpus_stile.json` e si ricostruisce ogni 7 giorni, quindi le relazioni nuove entrano da sole. La cartella si
  cambia in `config.json` con `"archivio_relazioni"`.
- **Coerenza tecnica**: regole del protocollo SIA e controlli sui dati. Ad esempio: classe D senza abbattimento,
  ricontrollo oltre i limiti della classe, capitozzatura prescritta, fungo con tipo di carie errato, carpofori al colletto
  in classe A/B, impatto alto senza bersagli, altezza fuori classe. Gli avvisi compaiono nella scheda della pianta (con il
  telefono collegato), nella verifica di fine sopralluogo (punto 4) e nel registro di revisione.
- **Registro di revisione**: accanto a ogni relazione viene creato `… - registro di revisione.docx`, documento di lavoro da
  non consegnare. Contiene gli avvisi di coerenza, gli appunti con l'indicazione se sono stati integrati, e per ogni blocco
  la bozza standard a confronto con il testo IA (o il motivo per cui è rimasto standard).

### Base di conoscenze e verifica indipendente

- **Base di conoscenze** (`knowledge\`). Contiene `patogeni.md` (18 funghi e tipi di carie), `specie.md` (comportamento
  meccanico di 22 generi), `difetti.md` (legno di reazione, corteccia inclusa, codominanza, capitozzatura, cavità…),
  `protocollo_sia.md` e `normativa.md` (artt. 892, 894, 896, 2051 c.c., art. 29 CdS, organismi
  da quarantena, autorizzazioni). Sono file di testo modificabili: ogni sezione `## ` è un'unità che l'IA può citare.
  L'IA li usa solo per spiegare brevemente fatti già rilevati e per citare la norma, mai per aggiungere diagnosi.
- **Regolamenti di comuni e parchi**: vengono indicizzati i PDF di "DOCUMENTI COMUNI E PARCHI" e quelli con nome
  "regolamento/normativa/…" nelle cartelle dei clienti. Si usano quando il comune del sito corrisponde; per i parchi,
  quando il parco è indicato nel campo "Vincoli" del sito. I PDF scansionati vengono trascritti una volta dal revisore
  (`knowledge\ocr\`).
- **Verifica indipendente**: dopo la scrittura (Kimi) e la sua revisione, un modello di un'altra famiglia (Claude Opus 5.5,
  `"ai_reviewer_model"` in `config.json`; vuoto per disattivarla) controlla ogni blocco rispetto a bozza, appunti, dati e
  conoscenze, e corregge il testo se serve. Esiti, problemi e fonti usate compaiono nel registro di revisione. Anche le
  descrizioni botaniche sono verificate dal revisore.
- **Sintesi dei risultati (relazione parco)**: all'inizio delle conclusioni c'è un riepilogo calcolato dai dati
  (distribuzione delle classi, abbattimenti, urgenze, interventi per annata, criticità ricorrenti, rivalutazioni),
  riscritto dall'IA.

### Apprendimento, controllo foto, banco di prova

- **Apprendimento dalle correzioni**: per ogni relazione generata si salva un'istantanea dei testi. Se correggi il Word,
  sovrascrivendolo o salvandolo come nuova versione nella stessa cartella (es. "… V1 DEF.docx"), il programma confronta
  i paragrafi ogni 6 ore oppure subito con "🧠 Impara dalle mie correzioni". Le correzioni (`templates\correzioni.json`)
  vengono mostrate all'IA come esempi mentre scrive testi simili. Con almeno 8 correzioni da almeno 2 relazioni,
  l'IA ne ricava anche regole generali in `templates\preferenze.md` (sezione automatica). Nello stesso file puoi
  scrivere le tue regole, che il programma non modifica mai.
- **Controllo foto e note**: nella relazione con IA, e con "🔍 Controlla foto e note" nella scheda della pianta, il
  revisore guarda le foto e segnala:
  - difetti visibili ma non registrati;
  - criticità registrate che la foto collegata non mostra;
  - foto in sezioni sbagliate;
  - foto inutilizzabili.
  
  Sono solo avvisi: non modifica nulla.
- **Banco di prova** (pagina iniziale dell'app): riscrive con l'agente cinque relazioni passate partendo dai soli dati
  di scheda, nascondendo all'IA la relazione da riprodurre, e il revisore assegna punteggi da 1 a 10 (fedeltà,
  completezza, stile, terminologia). Il revisore vede anche la descrizione del sito dell'originale, così luoghi, date e
  bersagli non vengono scambiati per invenzioni. L'interpretazione diagnostica proposta ha un voto a parte. Il confronto
  con la prova precedente si fa sugli stessi casi. Il risultato va in `data\banco_prova\` (Word di confronto e
  `storico.json`). I dati ricavati da ogni relazione stanno in `data\banco_prova\casi\` e si possono correggere a mano per
  rendere la prova più precisa (ad esempio le classi P/I/R, che negli originali sono celle colorate e non vengono lette).
  L'elenco delle relazioni usate è in `templates\banco_prova.json`; una relazione che riprende il testo di un'altra va esclusa.
  Dura circa 25 minuti.

### Come sono costruiti i testi dell'analisi

- **Una parte della pianta, un paragrafo**: radici, colletto, fusto e chioma riuniscono voci rapide, note e criticità
  di quella parte. Una voce rapida già descritta da una criticità (es. "Carpofori" e la criticità "Carpoforo") non si
  ripete.
- **Rimandi alle figure**: ogni paragrafo rimanda alla foto della sua parte, con il numero che Word darà alla figura
  (es. "figura 4B"). Le foto delle criticità stanno nella figura della loro parte della pianta.
- **Conclusioni**:
  - classi A e B motivate con l'assenza di difetti significativi;
  - impatto con la categoria di tabella 2 pertinente ai bersagli indicati (manufatti, strade o entrambe);
  - cadenza degli interventi separata dalla rivalutazione;
  - senza "prossimo controllo", la rivalutazione usa il limite S.I.A. della classe (A 5 anni, B 3, C 2, C/D 1);
  - con abbattimento e sostituzione, la motivazione del valore paesaggistico e funzionale.
- **Interpretazione diagnostica proposta**: con l'IA, per le piante con difetti, l'agente propone 2-4 frasi su
  significato biomeccanico, cause probabili ed evoluzione dei difetti già rilevati. Il revisore indipendente le verifica.
  Nel Word compaiono **evidenziate in giallo** dopo l'analisi della pianta, da confermare, correggere o eliminare. Per
  disattivarle: `"ai_interpretazione": false` in `config.json`.

### Mappe

La figura iniziale (relazione parco), la posizione (relazione singola) e ogni gruppo sono mappe satellitari indicative.
Mostrano i punti delle piante (numero e colore della classe CPC), le linee del bosco, il nord, la scala e la legenda.
- **Fonte**: in Lombardia l'ortofoto AGEA della Regione (Geoportale, pixel di 20 cm; si usa il volo più recente
  disponibile), altrove Esri World Imagery. La fonte è indicata sulla mappa e in didascalia.
- **Inquadratura**: stretta sulle piante, con un margine e un lato minimo di 70 m, così i punti non si sovrappongono. Se
  due piante sono comunque troppo vicine, il numero viene spostato accanto con una linea di richiamo al punto esatto.
- Se nessuna pianta ha la posizione, la mappa viene centrata sull'indirizzo del sito.
- Le immagini scaricate restano in `data\tiles`.

I modelli sono in `templates\` (copie di due relazioni già consegnate). Puoi sostituirli con versioni più
recenti, purché mantengano gli stessi titoli di capitolo.

## Accensione e custode del server

Il server non si avvia più con una finestra da lasciare aperta. Lo gestisce un **custode** (`server\custode.py`) che
gira senza finestre:
- **Si accende a mano**, per non consumare il PC quando non serve:
  - l'icona **VTA Rilievi** sul desktop apre il pannello (`pannello.py`); se il server è spento lo accende subito;
  - il pannello mostra il QR da inquadrare con il telefono, l'indirizzo e il link per aprire l'app sul PC;
  - "Spegni il server" lo spegne; chiudendo il pannello il server resta acceso;
  - l'app Pest Proofing ha la sua icona e i due server sono indipendenti.
- **Avvio automatico all'accesso a Windows**: è stato tolto. Il collegamento è conservato in
  `C:\VTA-App\VTA server (avvio automatico).lnk`. Per ripristinarlo:
  1. premi Win+R e scrivi `shell:startup`;
  2. copia il collegamento nella cartella che si apre.
- **Controlli:** ogni 30 secondi verifica che il server risponda.
  - Se il server è spento, lo avvia.
  - Se il processo termina, lo riavvia entro circa un minuto.
  - Se non risponde per 90 secondi, lo considera bloccato e lo riavvia.
- **Registri** in `data\`:
  - `custode.log` riporta ogni avvio e arresto, con il codice di uscita e una spiegazione (per esempio "terminato
    dall'esterno" o "terminato con un errore").
  - `server.log` contiene quello che scrive il server, compresi gli errori con il dettaglio.

  Se il server si ferma di nuovo, il motivo è lì. Oltre i 5 MB i file si rinnovano (la copia precedente resta in `.log.1`).
- `avvia.bat` avvia il custode a mano (se è già attivo non succede nulla); `ferma.bat` ferma custode e server, per
  esempio prima di aggiornare il programma. Non usare più `python -m uvicorn` a mano: occuperebbe la porta.
