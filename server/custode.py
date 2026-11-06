"""Custode del server VTA: lo tiene acceso e registra perché si ferma.

Si avvia all'accesso a Windows (collegamento "VTA server" in Esecuzione automatica) con pythonw, quindi senza finestra
da chiudere per sbaglio. Ogni 30 s controlla che il server risponda su http://127.0.0.1:8765:
- se è spento, lo avvia (anch'esso senza finestra);
- se il processo termina, scrive nel registro il codice di uscita e lo riavvia;
- se non risponde per 3 controlli di fila (90 s), lo considera bloccato e lo riavvia.
Registri: data/custode.log (avvii, arresti con il codice di uscita, blocchi, riavvii) e data/server.log (quello che
scrive il server, compresi gli errori Python con il dettaglio). Sono due file perché il server, che tiene aperto il suo,
sovrascriverebbe le righe del custode. Oltre i 5 MB si rinnovano (la copia precedente resta in .log.1).
Un solo custode alla volta: un secondo si chiude subito.
"""
import os
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "data" / "custode.log"
SERVER_LOG = ROOT / "data" / "server.log"
PORT = 8765
LOCK_PORT = 8799  # porta locale usata solo come blocco: si libera da sola se il custode termina
CHECK = 30
MAX_FAILS = 3


def rotate(path):
    if path.exists() and path.stat().st_size > 5_000_000:
        path.replace(path.with_suffix(".log.1"))


def log(msg):
    LOG.parent.mkdir(exist_ok=True)
    rotate(LOG)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] custode: {msg}\n")


def answers():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/ai", timeout=10):
            return True
    except Exception:
        return False


def port_busy():
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=2).close()
        return True
    except OSError:
        return False


def start():
    python = Path(sys.executable).with_name("python.exe")  # il server scrive su stdout: python, ma senza finestra
    rotate(SERVER_LOG)  # solo qui: mentre il server è acceso il file è in uso
    out = SERVER_LOG.open("ab")
    out.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] avvio del server\n".encode())
    out.flush()
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    return subprocess.Popen([str(python), "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", str(PORT), "--no-access-log"],
                            cwd=ROOT / "server", stdout=out, stderr=subprocess.STDOUT, env=env,
                            creationflags=subprocess.CREATE_NO_WINDOW)


def main():
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        return  # c'è già un custode
    log("avviato")
    proc, fails = None, 0
    while True:
        if proc and proc.poll() is not None:
            why = {0: "chiuso normalmente", 1: "terminato con un errore: vedi server.log", 4294967295: "terminato dall'esterno",
                   3221225786: "chiuso con Ctrl+C o dalla chiusura della sessione"}.get(proc.returncode, "vedi server.log")
            log(f"il server si è fermato (codice di uscita {proc.returncode}, {why}): lo riavvio")
            proc = None
        if answers():
            fails = 0
        elif proc is None and not port_busy():
            proc = start()
            log(f"server avviato (processo {proc.pid})")
            time.sleep(20)  # tempo di avvio: lettura dell'anagrafica e degli indici
            continue
        else:
            fails += 1
            if fails >= MAX_FAILS:
                if proc:
                    log(f"il server non risponde da {CHECK * MAX_FAILS} s: lo considero bloccato e lo riavvio")
                    proc.kill()
                    proc.wait()
                    proc = None
                else:
                    log(f"la porta {PORT} è occupata da un server avviato a mano che non risponde da {CHECK * MAX_FAILS} s")
                fails = 0
        time.sleep(CHECK)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # il custode non deve sparire in silenzio
        log(f"errore del custode: {e!r}")
        raise
