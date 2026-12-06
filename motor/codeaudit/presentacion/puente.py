"""Puente con el navegador (Pyodide): recibe y entrega texto JSON."""
from __future__ import annotations

import base64
import json

from ..datos import catalogo
from ..datos.paquete import desempaquetar
from ..infraestructura import serializado, sintaxis
from ..negocio.lenguaje import NOMBRES, detectar
from . import api


def configurar(parsear) -> None:
    """parsear(codigo, lenguaje) -> JSON del arbol construido por web-tree-sitter."""
    sintaxis.usar_proveedor(lambda codigo, lenguaje: serializado.construir(json.loads(parsear(codigo, lenguaje)), codigo))


def total_reglas() -> int:
    return len(catalogo.reglas())


def _lenguajes(datos: dict) -> list[str]:
    """Gramaticas que hara falta cargar antes de ejecutar la accion."""
    archivos = datos.get("archivos") or [{"ruta": datos.get("ruta"), "lenguaje": datos.get("lenguaje"),
                                          "codigo": datos.get("codigo") or datos.get("antes")}]
    encontrados = {a.get("lenguaje") or detectar(a.get("ruta") or "", a.get("codigo") or "") for a in archivos}
    return sorted(encontrados - {"general"})


def _desempaquetar(datos: dict) -> dict:
    return desempaquetar(base64.b64decode(datos["zip"]))


def _detectar(datos: dict) -> dict:
    lenguaje = detectar(datos.get("ruta") or "", datos.get("codigo") or "")
    return {"lenguaje": lenguaje, "nombre": NOMBRES[lenguaje]}


ACCIONES = {"lenguajes": _lenguajes, "analizar": api.analizar, "optimizar": api.optimizar, "comparar": api.comparar,
            "catalogo": lambda _: api.catalogo_reglas(), "desempaquetar": _desempaquetar, "detectar": _detectar}


def ejecutar(accion: str, datos_json: str) -> str:
    try:
        resultado = ACCIONES[accion](json.loads(datos_json))
    except ValueError as fallo:
        return json.dumps({"ok": False, "error": str(fallo)}, ensure_ascii=False)
    return json.dumps({"ok": True, "datos": resultado}, ensure_ascii=False)
