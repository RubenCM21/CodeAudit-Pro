"""Repositorio del catalogo de reglas."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

RUTA = Path(__file__).with_name("reglas.json")


@lru_cache(maxsize=1)
def reglas() -> dict[str, dict]:
    with RUTA.open(encoding="utf-8") as archivo:
        return json.load(archivo)


def ficha(clave: str) -> dict:
    return reglas()[clave]
