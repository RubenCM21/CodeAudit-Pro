"""Interfaz de linea de comandos: el mismo motor que usa la pagina web."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..datos import fuentes
from ..infraestructura import herramientas
from ..negocio.servicio_auditoria import ServicioAuditoria
from . import api
from .reportes import a_html, a_json, a_markdown

FORMATOS = {"md": a_markdown, "html": a_html, "json": a_json}


def _argumentos(argv):
    p = argparse.ArgumentParser(prog="auditar", description="Audita código: autoría IA, errores y malas prácticas.")
    p.add_argument("ruta", type=Path, help="archivo o carpeta")
    p.add_argument("-f", "--formato", choices=FORMATOS, default="md")
    p.add_argument("-o", "--salida", type=Path, help="archivo del reporte (si falta, se imprime)")
    p.add_argument("--sin-compilador", action="store_true", help="no usar javac, g++, ruff ni node")
    p.add_argument("--optimizado", type=Path, metavar="CARPETA",
                   help="escribir en esta carpeta el código con las correcciones verificadas")
    return p.parse_args(argv)


def _escribir_optimizado(ruta: Path, raiz: Path, codigo: str, destino: Path) -> None:
    relativa = ruta.relative_to(raiz) if raiz.is_dir() else Path(ruta.name)
    nuevo = api.optimizar({"ruta": ruta.name, "codigo": codigo})
    if not nuevo["aplicados"]:
        return
    salida = destino / relativa
    if salida.resolve() == ruta.resolve():
        raise ValueError("La carpeta de salida no puede sobrescribir los originales.")
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(nuevo["codigo"], encoding="utf-8")
    print(f"{salida}: {nuevo['aplicados']} correcciones (revise el diff antes de usarlo)", file=sys.stderr)


def main(argv=None) -> int:
    opciones = _argumentos(argv)
    servicio = ServicioAuditoria(None if opciones.sin_compilador else herramientas.verificar)
    resultados = []
    try:
        rutas = fuentes.localizar(opciones.ruta)
    except FileNotFoundError as fallo:
        print(fallo, file=sys.stderr)
        return 2
    for ruta in rutas:
        try:
            codigo = fuentes.leer(ruta)
            resultados.append(servicio.auditar(str(ruta), codigo))
            if opciones.optimizado:
                _escribir_optimizado(ruta, opciones.ruta, codigo, opciones.optimizado)
        except (ValueError, OSError) as fallo:
            print(f"Se omite {ruta}: {fallo}", file=sys.stderr)
    if not resultados:
        print("No hay archivos que auditar.", file=sys.stderr)
        return 2
    reporte = FORMATOS[opciones.formato](resultados)
    if opciones.salida:
        opciones.salida.write_text(reporte, encoding="utf-8")
        print(f"Reporte escrito en {opciones.salida}")
    else:
        print(reporte)
    return 0
