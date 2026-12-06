@echo off
rem CodeAudit Pro en modo local (Windows). Crea el entorno la primera vez.
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv || python -m venv .venv || goto :error
  .venv\Scripts\python -m pip install --quiet -r requirements.txt || goto :error
)
.venv\Scripts\python servidor.py %*
goto :eof
:error
echo No se pudo preparar el entorno. Instala Python 3.10 o superior desde python.org.
pause
