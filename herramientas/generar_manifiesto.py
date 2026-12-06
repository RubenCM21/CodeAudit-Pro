"""Genera motor/manifiesto.json: la lista de archivos del motor que descarga el navegador.

Los __init__.py van incrustados: GitHub Pages (sin .nojekyll) no publica archivos que empiezan por "_".
Ejecutar despues de agregar, quitar o cambiar un __init__.py u otro archivo del motor:
    python herramientas/generar_manifiesto.py
"""
from __future__ import annotations

import json
from pathlib import Path

MOTOR = Path(__file__).resolve().parent.parent / "motor"
SOLO_CONSOLA = {"codeaudit/infraestructura/herramientas.py", "codeaudit/presentacion/cli.py"}


def contenido() -> dict:
    rutas = sorted(p.relative_to(MOTOR).as_posix() for p in (MOTOR / "codeaudit").rglob("*")
                   if p.suffix in (".py", ".json") and "__pycache__" not in p.parts)
    paquetes = [r for r in rutas if r.endswith("/__init__.py")]
    return {"archivos": [r for r in rutas if r not in SOLO_CONSOLA and r not in paquetes],
            "paquetes": {r: (MOTOR / r).read_text(encoding="utf-8") for r in paquetes}}


def main() -> None:
    datos = contenido()
    (MOTOR / "manifiesto.json").write_text(json.dumps(datos, indent=1) + "\n", encoding="utf-8")
    print(f"{len(datos['archivos'])} archivos y {len(datos['paquetes'])} paquetes")


if __name__ == "__main__":
    main()
