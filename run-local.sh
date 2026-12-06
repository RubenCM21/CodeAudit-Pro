#!/usr/bin/env sh
# CodeAudit Pro en modo local (Linux o macOS). Crea el entorno la primera vez.
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet -r requirements.txt
fi
exec .venv/bin/python servidor.py "$@"
