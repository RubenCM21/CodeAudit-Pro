#!/usr/bin/env python3
"""Audita un archivo o carpeta desde la consola: python auditar.py RUTA [-f md|html|json] [-o salida]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "motor"))

from codeaudit.presentacion.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
