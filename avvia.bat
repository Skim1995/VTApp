@echo off
rem Avvia il custode del server VTA (porta 8765): tiene acceso il server senza finestre, lo riavvia se si ferma
rem o si blocca, e scrive data\custode.log e data\server.log. All'accesso a Windows parte da solo (collegamento "VTA server"
rem in Esecuzione automatica). Per fermare custode e server: ferma.bat.
start "" pythonw "%~dp0server\custode.py"
echo Server VTA avviato in background. Registri: %~dp0data\custode.log e server.log
ping -n 4 127.0.0.1 >nul
