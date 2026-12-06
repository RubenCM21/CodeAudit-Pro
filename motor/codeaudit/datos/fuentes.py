"""Repositorio de archivos fuente a analizar."""
from __future__ import annotations

from pathlib import Path

from ..infraestructura.sintaxis import EXTENSIONES

TAMANO_MAXIMO = 500_000
IGNORADAS = {".git", "node_modules", "venv", ".venv", "target", "build", "dist", "bin", "obj", "__pycache__"}


def localizar(ruta: Path) -> list[Path]:
    if ruta.is_file():
        return [ruta]
    if not ruta.is_dir():
        raise FileNotFoundError(f"No existe la ruta: {ruta}")
    return sorted(p for p in ruta.rglob("*")
                  if p.suffix.lower() in EXTENSIONES and p.is_file() and not p.is_symlink()
                  and not IGNORADAS & set(p.relative_to(ruta).parts))


def leer(ruta: Path) -> str:
    if ruta.stat().st_size > TAMANO_MAXIMO:
        raise ValueError(f"{ruta.name} supera {TAMANO_MAXIMO // 1000} KB")
    return ruta.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")
