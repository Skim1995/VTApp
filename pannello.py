"""Pannello del server (icona sul desktop): lo accende, mostra il QR per il telefono e il link per il PC, lo spegne.

Si apre con pythonw, senza finestra nera. All'apertura, se il server è spento, lo accende tramite il custode.
Chiudere il pannello NON spegne il server: si spegne solo con il pulsante "Spegni il server" (o con ferma.bat).
Lo stesso file c'è nella VTA-App e in Pest Proofing: cambiano solo nome, porta e indirizzo, letti qui sotto e da config.json.
"""
import json
import socket
import subprocess
import sys
import threading
import tkinter as tk
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import messagebox

ROOT = Path(__file__).resolve().parent
IS_VTA = (ROOT / "server" / "report.py").exists()
NAME = "VTA Rilievi" if IS_VTA else "Pest Proofing"
PORT = 8765 if IS_VTA else 8766
# L'indirizzo Tailscale per il telefono sta in config.json ("app_url"), fuori dal repository pubblico.
PHONE_DEFAULT = f"http://localhost:{PORT}"
COLOR = "#2f5d34" if IS_VTA else "#1f4e79"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def phone_url():
    try:
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    return (cfg.get("app_url") or PHONE_DEFAULT).rstrip("/") + "/"


def listening():
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=1).close()
        return True
    except OSError:
        return False


def answers():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/", timeout=3):
            return True
    except Exception:  # noqa: BLE001
        return False


def start_server():
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(pythonw if pythonw.exists() else sys.executable), str(ROOT / "server" / "custode.py")],
                     cwd=ROOT, close_fds=True,
                     creationflags=NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0)
                     | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))


def stop_server():
    subprocess.run(["cmd", "/c", str(ROOT / "ferma.bat")], cwd=ROOT, creationflags=NO_WINDOW,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Panel:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(NAME)
        self.root.configure(bg="white")
        self.root.resizable(False, False)
        try:
            self.root.iconbitmap(str(ROOT / "icona.ico"))
        except tk.TclError:
            pass
        self.busy = False
        url = phone_url()
        self.local = f"http://localhost:{PORT}/"

        tk.Label(self.root, text=NAME, font=("Segoe UI", 18, "bold"), fg="white", bg=COLOR, pady=10).pack(fill="x")
        self.state = tk.Label(self.root, font=("Segoe UI", 13, "bold"), bg="white", pady=8)
        self.state.pack()

        body = tk.Frame(self.root, bg="white", padx=24)
        body.pack()
        try:
            import qrcode
            from PIL import ImageTk
            self.qr = ImageTk.PhotoImage(qrcode.make(url, box_size=7, border=2).convert("RGB"))
            tk.Label(body, image=self.qr, bg="white").pack()
        except Exception:  # noqa: BLE001 - senza libreria QR resta l'indirizzo scritto
            pass
        tk.Label(body, text="Inquadra con la fotocamera del telefono\n(Tailscale attivo sul telefono)",
                 font=("Segoe UI", 10), fg="#555", bg="white").pack()
        tk.Label(body, text=url, font=("Segoe UI", 10, "bold"), fg="#333", bg="white").pack(pady=(2, 12))

        tk.Label(body, text="Sul PC:", font=("Segoe UI", 10), fg="#555", bg="white").pack()
        link = tk.Label(body, text=f"Apri {self.local}", font=("Segoe UI", 12, "underline"), fg="#1a5fb4", bg="white",
                        cursor="hand2")
        link.pack()
        link.bind("<Button-1>", lambda _e: webbrowser.open(self.local))

        btns = tk.Frame(self.root, bg="white", pady=14)
        btns.pack()
        self.toggle = tk.Button(btns, font=("Segoe UI", 11), width=20, command=self.on_toggle)
        self.toggle.pack(side="left", padx=6)
        tk.Button(btns, text="Chiudi questa finestra", font=("Segoe UI", 11), width=20,
                  command=self.root.destroy).pack(side="left", padx=6)
        tk.Label(self.root, text="Chiudendo questa finestra il server resta acceso.\nPer spegnerlo usa \"Spegni il server\".",
                 font=("Segoe UI", 9), fg="#777", bg="white").pack(pady=(0, 12))

        self.refresh()
        if not listening():
            self.on_toggle()

    def show(self, text, color, button, enabled=True):
        self.state.config(text=text, fg=color)
        self.toggle.config(text=button, state="normal" if enabled else "disabled")

    def refresh(self):
        if not self.busy:
            if listening():
                self.show("● Server acceso", "#2e7d32", "Spegni il server")
            else:
                self.show("○ Server spento", "#888", "Accendi il server")
        self.root.after(3000, self.refresh)

    def on_toggle(self):
        if self.busy:
            return
        on = listening()
        if on and not messagebox.askyesno(NAME, f"Spegnere il server {NAME}?\nTelefono e PC non potranno più inviare dati "
                                                "finché non lo riaccendi."):
            return
        self.busy = True
        self.show("… Spengo il server" if on else "… Accendo il server", "#b26a00", "Attendi…", enabled=False)
        threading.Thread(target=self.work, args=(on,), daemon=True).start()

    def work(self, on):
        if on:
            stop_server()
        else:
            start_server()
            for _ in range(40):
                if answers():
                    break
                threading.Event().wait(1)
            else:
                self.root.after(0, lambda: messagebox.showwarning(
                    NAME, f"Il server non risponde. Guarda il registro:\n{ROOT / 'data' / 'server.log'}"))
        self.busy = False

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Panel().run()
