"""Bozze dei testi con l'IA (OpenRouter, modello Kimi di MoonshotAI).

L'IA non scrive da zero: riceve la bozza già composta dalle frasi standard (report_text.py), i dati del
rilievo e gli esempi di stile (templates/stile_esempi.txt), e la riscrive in prosa. Ogni risposta viene
controllata: se contiene numeri assenti dai dati o perde le parti [[da completare]], si torna alla bozza.

La chiave sta in env.txt (una riga "sk-or-…" oppure OPENROUTER_API_KEY=sk-or-…) e non viene mai registrata.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEY_FILE = ROOT / "env.txt"
CONFIG = ROOT / "config.json"
STYLE = ROOT / "templates" / "stile_esempi.txt"
SPECIES_CACHE = ROOT / "templates" / "descrizioni_specie.json"
URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "moonshotai/kimi-k3.1-pro"
_cache_lock = threading.Lock()

RULES = """Sei l'assistente di scrittura del Dott. Agr. Simone Faggiana, dottore agronomo che redige relazioni tecniche di \
valutazione della stabilità degli alberi (metodo V.T.A., protocollo S.I.A.).

Il tuo compito è riscrivere in prosa tecnica scorrevole una BOZZA già corretta nei contenuti, nello stile degli ESEMPI.

Regole vincolanti:
1. Il contenuto di ogni blocco deve restare quello della BOZZA di quel blocco. I DATI servono solo a verificare: non \
aggiungere informazioni presenti nei DATI ma assenti dal blocco della bozza, non spostare informazioni da un blocco \
all'altro e non aggiungere difetti, cause, diagnosi, misure, specie, patogeni, bersagli, interventi, periodi o date.
2. Riporta invariati tutti i numeri, le classi di propensione al cedimento (A, B, C, C/D, D), i valori di impatto e di \
rischio, le annate e le date.
3. Puoi spiegare brevemente il significato tecnico di un difetto già presente (come fanno gli esempi, ad esempio cosa \
indica il legno di reazione), senza trarne conclusioni nuove.
4. Mantieni identiche le parti racchiuse tra [[ e ]]: sono informazioni da completare a mano.
5. Scrivi i nomi scientifici in corsivo con la sintassi *Genere specie*; usa **grassetto** solo dove lo usa la bozza.
6. Niente titoli, elenchi puntati o commenti rivolti a me: restituisci solo il testo.
7. Italiano tecnico e impersonale, come negli esempi (si rileva, si evidenzia, si prescrive).
8. Prosa discorsiva per parte della pianta, come negli esempi: collega le osservazioni in un unico discorso invece di elencarle difetto per difetto, e non descrivere lo stesso difetto in più punti.
9. Mantieni la prudenza della bozza: ciò che è osservato da terra resta un'osservazione (si rileva, si osserva, non si evidenziano), senza trasformarlo in una certezza sulle condizioni interne o sull'evoluzione futura.
"""


def config():
    return json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}


def _key():
    if not KEY_FILE.exists():
        return ""
    for line in KEY_FILE.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        value = line.split("=", 1)[1] if "=" in line else line
        return value.strip().strip("\"'")
    return ""


def available():
    return bool(_key()) and config().get("ai", True) is not False


def model():
    return config().get("ai_model", DEFAULT_MODEL)


def reviewer_model():
    """Modello di una famiglia diversa per la verifica indipendente ("" in config.json per disattivarla)."""
    return config().get("ai_reviewer_model", "anthropic/claude-opus-5.5")


def audio_model():
    """Modello che trascrive le note vocali (endpoint di trascrizione di OpenRouter)."""
    return config().get("ai_audio_model", "microsoft/mai-transcribe-2")


def transcribe(wav, timeout=180, attempts=3):
    """Trascrizione di una registrazione WAV: testo."""
    import base64
    body = json.dumps({"model": audio_model(),
                       "input_audio": {"data": base64.b64encode(wav).decode(), "format": "wav"}}).encode("utf-8")
    last = ""
    for n in range(attempts):
        if n:
            time.sleep(5 * n)
        req = urllib.request.Request(URL.replace("/chat/completions", "/audio/transcriptions"), data=body, method="POST",
                                     headers={"Authorization": f"Bearer {_key()}", "Content-Type": "application/json",
                                              "HTTP-Referer": "https://localhost/vta-rilievi", "X-Title": "VTA Rilievi"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = f"OpenRouter {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"
            if e.code in (400, 401, 402, 403):
                raise RuntimeError(last) from None
            continue
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = f"rete: {e}"
            continue
        if (out.get("text") or "").strip():
            return out["text"].strip()
        last = f"trascrizione vuota: {str(out)[:200]}"
    raise RuntimeError(f"trascrizione non riuscita ({last})")


def status():
    return {"available": available(), "model": model(), "reviewer": reviewer_model()}


STYLE_EXCLUDE = set()  # banco di prova: parole chiave degli esempi da nascondere (la relazione da riprodurre)


def _system():
    import learn
    style = STYLE.read_text(encoding="utf-8") if STYLE.exists() else ""
    if STYLE_EXCLUDE:
        style = "\n".join(b for b in re.split(r"(?m)^(?====)", style)
                          if not any(k in b.split("\n", 1)[0].upper() for k in STYLE_EXCLUDE))
    prefs = learn.preferences()
    prefs = f"\nPREFERENZE DEL TECNICO (da rispettare sempre, salvo conflitto con le regole precedenti):\n{prefs}\n" if prefs else ""
    return f"{RULES}{prefs}\nESEMPI DI STILE (solo riferimento di stile, non fonte di dati):\n\n{style}"


def chat(user, max_tokens=32000, timeout=900, attempts=8, model_id=None, system=None, images=None, audio=None,
         reasoning=None):
    """Una richiesta al modello. Il tempo non è un limite: ragionamento alto e nuovi tentativi con attese crescenti
    (fino a ~1 ora complessiva) se OpenRouter è sovraccarico o la risposta arriva incompleta.

    model_id: altro modello (es. il revisore); system: istruzioni di sistema diverse da regole + esempi di stile;
    images: immagini PNG (bytes) da allegare, per la trascrizione dei documenti scansionati;
    audio: registrazione WAV (bytes) da allegare, per le note vocali; reasoning: livello di ragionamento diverso.
    """
    import base64
    content = user
    if images or audio:
        content = [{"type": "text", "text": user}] + [
            {"type": "image_url", "image_url": {"url": f"data:image/{'jpeg' if b[:2] == bytes([0xFF, 0xD8]) else 'png'};base64,"
                                                      + base64.b64encode(b).decode()}} for b in images or []]
        if audio:
            content.append({"type": "input_audio", "input_audio": {"data": base64.b64encode(audio).decode(), "format": "wav"}})
    body = json.dumps({
        "model": model_id or model(),
        "messages": [{"role": "system", "content": system if system is not None else _system()},
                     {"role": "user", "content": content}],
        "max_tokens": max_tokens,
        "temperature": 0.2,
        "reasoning": {"effort": reasoning or config().get("ai_reasoning", "high")},
    }).encode("utf-8")
    last = ""
    for n in range(attempts):
        if n:
            time.sleep(min(600, 15 * 2 ** n))
        req = urllib.request.Request(URL, data=body, method="POST", headers={
            "Authorization": f"Bearer {_key()}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://localhost/vta-rilievi",
            "X-Title": "VTA Rilievi",
        })
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = f"OpenRouter {e.code}: {e.read().decode('utf-8', 'replace')[:300]}"
            if e.code in (401, 402, 403):  # chiave non valida o credito esaurito: inutile riprovare
                raise RuntimeError(last) from None
            continue
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = f"rete: {e}"
            continue
        if "choices" not in out:
            last = f"risposta senza testo: {str(out)[:300]}"
            continue
        choice = out["choices"][0]
        text = (choice["message"].get("content") or "").strip()
        if choice.get("finish_reason") == "length" or not text:
            last = f"risposta incompleta (finish_reason={choice.get('finish_reason')})"
            continue
        return text
    raise RuntimeError(f"nessuna risposta valida dopo {attempts} tentativi ({last})")


# ---------------------------------------------------------------- controlli

NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text):
    return {n.replace(",", ".") for n in NUM.findall(text)}


LOG = ROOT / "data" / "ai_log.txt"


def log(msg):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(msg.rstrip() + "\n")


def _check(output, draft_text, facts_text, extra=""):
    """Motivo per cui il testo va scartato, oppure '' se supera i controlli.

    extra: appunti e conoscenze di riferimento, che ammettono altri numeri (es. "art. 892") ma non contano per la lunghezza.
    """
    allowed = _numbers(draft_text) | _numbers(facts_text) | _numbers(extra) | {"1", "2", "3", "4"}  # formula n. 1, tabelle 2-4
    extra = sorted(_numbers(output) - allowed)
    lost = [p for p in re.findall(r"\[\[.+?\]\]", draft_text, re.S) if p not in output]
    reasons = []
    if extra:
        reasons.append(f"contiene numeri assenti dai dati: {', '.join(extra)}")
    if lost:
        reasons.append(f"ha perso le parti da completare: {'; '.join(lost)}")
    if len(output) < 0.5 * len(draft_text):
        reasons.append("è molto più breve della bozza: probabilmente omette informazioni")
    return "; ".join(reasons)


def _facts(data):
    def clean(d):
        if isinstance(d, dict):
            return {k: clean(v) for k, v in d.items()
                    if v not in ("", None, [], {}) and not k.endswith("_id") and k not in ("id", "created_at", "lat", "lng", "gps_at")}
        if isinstance(d, list):
            return [clean(x) for x in d]
        return d
    return json.dumps(clean(data), ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- riscrittura a blocchi

def _blocks(text, names):
    out = {}
    for part in re.split(r"^\s*§§\s*", text, flags=re.M):
        if not part.strip():
            continue
        name, _, body = part.partition("\n")
        name = name.strip().strip("*: ")
        if name in names:
            out[name] = [p.strip() for p in re.split(r"\n\s*\n", body.strip()) if p.strip()]
    return out


def _as_blocks(blocks):
    return "\n\n".join(f"§§ {name}\n" + "\n\n".join(paras) for name, paras in blocks.items())


FORMAT = ("Rispondi ripetendo per ogni blocco la riga '§§ nome' seguita dai paragrafi, separati da una riga vuota, "
          "senza altro testo.")


VERIFY_SYSTEM = ("Sei un revisore tecnico indipendente di relazioni di valutazione della stabilità degli alberi "
                 "(metodo V.T.A., protocollo S.I.A.). Verifichi testi scritti da un altro modello: sei rigoroso, concreto "
                 "e rispondi solo nel formato JSON richiesto.")


def _json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group())
    except json.JSONDecodeError:
        return None


def verify(blocks_text, draft, notes, knowledge, facts_text):
    """Verifica indipendente (modello di un'altra famiglia): {blocco: {"esito", "problemi", "testo_corretto"}}."""
    nl = "\n"
    out = chat("Verifica ogni blocco del TESTO DA VERIFICARE confrontandolo con la BOZZA (contenuto obbligatorio), con gli "
               "APPUNTI DEL TECNICO (anch'essi validi) e con i DATI DEL RILIEVO. Il testo deve riportare tutte e sole le "
               "informazioni della bozza e degli appunti; sono ammesse solo brevi spiegazioni tecniche coerenti con le "
               "CONOSCENZE DI RIFERIMENTO. Segnala come problema: fatti, cause, diagnosi, misure o prescrizioni aggiunte; "
               "numeri, classi, annate o date modificate; informazioni omesse; difetti attribuiti alla parte sbagliata della "
               "pianta; spiegazioni tecniche errate o non supportate dalle conoscenze; errori di italiano o di terminologia."
               f"{nl}{nl}DATI DEL RILIEVO:{nl}{facts_text}{nl}{nl}CONOSCENZE DI RIFERIMENTO:{nl}{knowledge or '(nessuna)'}"
               f"{nl}{nl}BOZZA:{nl}{nl}{draft}{nl}{nl}APPUNTI DEL TECNICO:{nl}{notes or '(nessuno)'}{nl}{nl}"
               f"TESTO DA VERIFICARE:{nl}{nl}{blocks_text}{nl}{nl}"
               'Rispondi solo con JSON: {"blocchi": {"<nome blocco>": {"esito": "ok" oppure "da_correggere", '
               '"problemi": ["..."], "testo_corretto": "testo completo corretto del blocco, paragrafi separati da una riga '
               'vuota; vuoto se esito ok"}}}',
               model_id=reviewer_model(), system=VERIFY_SYSTEM)
    data = _json(out) or {}
    return data.get("blocchi", {})


def rewrite(kind, facts, blocks, hint="", rounds=3, notes="", examples="", knowledge="", corrections=""):
    """blocks: {nome: [paragrafi]} -> ({nome: [paragrafi riscritti]}, {nome: motivo dell'ultimo scarto}, {nome: verifica}).

    notes: appunti liberi del tecnico, da integrare nei blocchi pertinenti (valgono quanto la bozza).
    examples: passaggi più simili dall'archivio del tecnico, solo come riferimento di stile e lessico.
    knowledge: sezioni della base di conoscenze, per spiegare brevemente fatti già presenti e citare le norme.
    Per ogni tentativo: (1) riscrittura, (2) revisione dello stesso modello, (3) verifica indipendente con un modello di
    un'altra famiglia, che può correggere il testo, (4) controlli automatici. I blocchi scartati vengono ritentati
    spiegando il motivo; dopo `rounds` tentativi resta la bozza.
    """
    blocks = {k: v for k, v in blocks.items() if v}
    facts_text = _facts(facts)
    nl = "\n"
    notes_part = (f"{nl}{nl}APPUNTI DEL TECNICO (informazioni valide quanto la bozza): integrali, riformulati, nei blocchi "
                  f"pertinenti senza ripeterli e senza aggiungere altro:{nl}{notes}") if notes else ""
    examples_part = (f"{nl}{nl}PASSAGGI SIMILI DALLE RELAZIONI DEL TECNICO (solo riferimento di stile e lessico, non fonte "
                     f"di dati):{nl}{examples}") if examples else ""
    if not corrections:
        import learn
        corrections = learn.similar(next(iter(blocks), ""), " ".join(" ".join(v) for v in blocks.values()))
    corrections_part = (f"{nl}{nl}CORREZIONI CHE IL TECNICO HA FATTO IN PASSATO A TESTI SIMILI (adotta le stesse preferenze "
                        f"di forma; non copiarne i fatti):{nl}{corrections}") if corrections else ""
    examples_part += corrections_part
    knowledge_part = (f"{nl}{nl}CONOSCENZE DI RIFERIMENTO (verificate dal tecnico): usale solo per spiegare in una frase un "
                      f"fatto già presente nella bozza o per citare la norma pertinente, indicandone l'articolo; mai per "
                      f"aggiungere difetti, diagnosi o prescrizioni:{nl}{knowledge}") if knowledge else ""
    out, feedback, checks = {}, {}, {}
    for _ in range(rounds):
        todo = {k: v for k, v in blocks.items() if k not in out}
        if not todo:
            break
        warn = "".join(f"{nl}ATTENZIONE, il tentativo precedente per il blocco '{k}' è stato scartato perché {r}. "
                       "Evita l'errore." for k, r in feedback.items() if k in todo)
        draft = _as_blocks(todo)
        first = chat(f"TIPO DI TESTO: {kind}{nl}{hint}{nl}{nl}DATI DEL RILIEVO (servono a verificare):{nl}{facts_text}"
                     f"{examples_part}{knowledge_part}{nl}{nl}BOZZA DA RISCRIVERE, divisa in blocchi:{nl}{nl}{draft}{notes_part}"
                     f"{nl}{nl}Riscrivi ogni blocco mantenendone l'ordine e tutto il contenuto.{warn}{nl}{FORMAT}")
        candidate = _blocks(first, todo)
        if not candidate:
            log(f"--- risposta non nel formato a blocchi:{nl}{first[:2000]}{nl}")
            for k in todo:
                feedback[k] = "la risposta non rispettava il formato a blocchi"
            continue
        review = chat("Sei il revisore tecnico della relazione. Confronta il TESTO RISCRITTO con i DATI, con la BOZZA "
                      "e con gli eventuali APPUNTI DEL TECNICO, frase per frase, e correggilo dove: riporta fatti, cause, "
                      "diagnosi, misure o prescrizioni non presenti nel blocco corrispondente della bozza né negli appunti "
                      "(anche se presenti nei dati: vanno rimossi); modifica numeri, classi, annate o date; omette informazioni "
                      "della bozza o degli appunti; attribuisce a una parte della pianta un difetto rilevato su un'altra; "
                      "contiene errori di italiano o di terminologia arboricolturale. Le brevi spiegazioni tecniche sono ammesse "
                      "solo se coerenti con le conoscenze di riferimento. Mantieni lo stile. Se un blocco è già corretto, "
                      f"riportalo identico.{knowledge_part}{nl}{nl}DATI DEL RILIEVO:{nl}{facts_text}{nl}{nl}BOZZA ORIGINALE:{nl}{nl}"
                      f"{draft}{notes_part}{nl}{nl}TESTO RISCRITTO DA REVISIONARE:{nl}{nl}{_as_blocks(candidate)}{nl}{nl}{FORMAT}")
        reviewed = _blocks(review, todo) or candidate
        texts = {k: reviewed.get(k) or candidate.get(k) for k in todo if reviewed.get(k) or candidate.get(k)}
        if reviewer_model() and texts:
            try:
                verdicts = verify(_as_blocks(texts), draft, notes, knowledge, facts_text)
            except Exception as e:
                verdicts = {}
                log(f"--- verifica indipendente non riuscita: {e}{nl}")
            for k, v in verdicts.items():
                if k not in texts or not isinstance(v, dict):
                    continue
                checks[k] = {"esito": v.get("esito", ""), "problemi": v.get("problemi") or []}
                fixed = (v.get("testo_corretto") or "").strip()
                if v.get("esito") == "da_correggere" and fixed:
                    texts[k] = [p.strip() for p in re.split(r"\n\s*\n", fixed) if p.strip()]
                    checks[k]["corretto"] = True
        for name in todo:
            paras = texts.get(name)
            if not paras:
                feedback[name] = "il blocco mancava nella risposta"
                continue
            reason = _check(nl.join(paras), nl.join(todo[name]), facts_text, notes + nl + knowledge)
            if reason:
                feedback[name] = reason
                log(f"--- scartato blocco '{name}' ({kind}): {reason}{nl}" + (nl + nl).join(paras) + nl)
            else:
                out[name] = paras
    reasons = {name: feedback.get(name, "nessuna risposta valida") for name in blocks if name not in out}
    for name, r in reasons.items():
        log(f"--- blocco '{name}' ({kind}) lasciato nella versione standard dopo {rounds} tentativi: {r}{nl}")
    return out, reasons, checks


def interpretation(facts, draft, knowledge=""):
    """Proposta di interpretazione diagnostica (2-4 frasi) dei difetti già descritti: significato biomeccanico, cause
    probabili, evoluzione attesa e coerenza con la classe attribuita. È solo una proposta, evidenziata nel Word: il
    tecnico la conferma o la elimina. Verificata dal revisore indipendente; "" se scartata."""
    facts_text = _facts(facts)
    nl = "\n"
    text = chat("Scrivi un breve paragrafo (da 2 a 4 frasi) di INTERPRETAZIONE DIAGNOSTICA dell'esemplare, come la scriverebbe "
                "il dottore agronomo dopo la descrizione dei difetti: significato biomeccanico dei difetti già descritti, "
                "cause più probabili, evoluzione attesa e coerenza con la classe di propensione al cedimento attribuita. "
                "Vincoli: solo difetti e fatti presenti nel TESTO o nei DATI; nessun nuovo difetto, patogeno, misura o "
                "prescrizione; nessun numero che non compaia nei dati; linguaggio prudente (si ritiene, è verosimile, "
                "potrebbe), perché è una proposta che il tecnico deve confermare; spiegazioni coerenti con le CONOSCENZE DI "
                "RIFERIMENTO. Restituisci solo il paragrafo."
                f"{nl}{nl}DATI DEL RILIEVO:{nl}{facts_text}{nl}{nl}CONOSCENZE DI RIFERIMENTO:{nl}{knowledge or '(nessuna)'}"
                f"{nl}{nl}TESTO DELLA RELAZIONE (analisi e conclusioni):{nl}{draft}").strip()
    if reviewer_model():
        v = _json(chat("Verifica questa INTERPRETAZIONE DIAGNOSTICA proposta per un albero. Deve basarsi solo sui difetti e sui "
                       "fatti del TESTO e dei DATI, essere tecnicamente corretta secondo le CONOSCENZE DI RIFERIMENTO e la "
                       "letteratura arboricolturale consolidata, prudente nei toni e coerente con la classe attribuita. "
                       "Correggila se serve; scartala se non è possibile renderla corretta senza inventare."
                       f"{nl}{nl}DATI DEL RILIEVO:{nl}{facts_text}{nl}{nl}CONOSCENZE DI RIFERIMENTO:{nl}{knowledge or '(nessuna)'}"
                       f"{nl}{nl}TESTO:{nl}{draft}{nl}{nl}INTERPRETAZIONE:{nl}{text}{nl}{nl}"
                       'Rispondi solo con JSON: {"esito": "ok" oppure "da_correggere" oppure "da_scartare", "problemi": ["..."], '
                       '"testo_corretto": "paragrafo corretto, vuoto se ok o da scartare"}',
                       model_id=reviewer_model(), system=VERIFY_SYSTEM)) or {}
        if v.get("esito") == "da_scartare":
            log(f"--- interpretazione scartata dal revisore: {v.get('problemi')}{nl}{text}{nl}")
            return ""
        if v.get("esito") == "da_correggere" and (v.get("testo_corretto") or "").strip():
            text = v["testo_corretto"].strip()
    text = " ".join(text.split())
    reason = _check(text, "", facts_text + nl + draft, knowledge)
    if reason:
        log(f"--- interpretazione scartata: {reason}{nl}{text}{nl}")
        return ""
    return text.replace("[[", "").replace("]]", "")


def botanical(species, common=""):
    """Descrizione botanica della specie (1 paragrafo), verificata da un secondo passaggio e salvata in
    descrizioni_specie.json (correggibile a mano, viene riutilizzata)."""
    cache = json.loads(SPECIES_CACHE.read_text(encoding="utf-8")) if SPECIES_CACHE.exists() else {}
    if species in cache:
        return cache[species]
    user = (f"Scrivi un paragrafo di descrizione botanica della specie *{species}*{f' ({common})' if common else ''}, "
            "come nella sezione 'Descrizione del sito' degli esempi (relazione su una singola pianta): famiglia o genere, portamento e "
            "dimensioni a maturità, foglie, corteccia, fiori e frutti. Solo informazioni botaniche generali e consolidate, "
            "massimo 120 parole, nessun riferimento all'esemplare rilevato. Inizia con il nome comune tra virgolette se noto.")
    text = chat(user).strip()
    # verifica botanica affidata al revisore indipendente (altra famiglia di modelli)
    text = chat("Verifica con rigore botanico la seguente descrizione della specie "
                f"*{species}*{f' ({common})' if common else ''}: famiglia, portamento, dimensioni, foglie, corteccia, "
                "fiori e frutti devono essere corretti per questa specie (o cultivar). Correggi ogni imprecisione, elimina "
                "le affermazioni incerte, mantieni stile, lingua italiana e lunghezza; scrivi i nomi scientifici in corsivo "
                "con la sintassi *Genere specie*. Restituisci solo il paragrafo corretto.\n\n" + text,
                model_id=reviewer_model() or None, system="" if reviewer_model() else None).strip()
    if len(text) < 80:
        raise RuntimeError(f"descrizione botanica troppo breve per {species}")
    with _cache_lock:  # più specie in parallelo: rileggi e aggiungi, senza perdere le altre
        cache = json.loads(SPECIES_CACHE.read_text(encoding="utf-8")) if SPECIES_CACHE.exists() else {}
        cache[species] = text
        SPECIES_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return text


def run_all(jobs, workers=3, progress=None):
    """jobs: {chiave: callable} eseguiti in parallelo; errori -> None (si usa la bozza standard).
    progress(fatti, totale) viene chiamata a ogni testo completato."""
    results, errors = {}, []
    done = [0]
    lock = threading.Lock()

    def safe_call(k, f):
        try:
            return k, f()
        except Exception as e:  # rete, credito, risposta non valida: la relazione esce comunque
            errors.append(f"{k}: {e}")
            log(f"--- errore {k}: {e}\n")
            return k, None
        finally:
            with lock:
                done[0] += 1
                if progress:
                    progress(done[0], len(jobs))

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for k, v in ex.map(lambda kv: safe_call(*kv), jobs.items()):
            results[k] = v
    return results, errors
