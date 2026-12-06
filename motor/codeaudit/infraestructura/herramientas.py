"""Compiladores y linters instalados. Nunca ejecutan el codigo analizado."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..modelos import Hallazgo

TIEMPO_MAXIMO = 60
# Rechaza rutas absolutas, con ".." o armadas por macro: el compilador podria mostrar archivos ajenos al analisis.
INCLUDE_PELIGROSO = re.compile(r'(?m)^[ \t]*(?:#|%:)[ \t]*include(?:_next)?\b(?![ \t]*(?:<(?![/\\]|[A-Za-z]:)'
                               r'(?![^>\n]*\.\.)[^>\n]+>|"(?![/\\]|[A-Za-z]:)(?![^"\n]*\.\.)[^"\n]+"))')


def _ejecutar(orden: list[str], carpeta: str) -> subprocess.CompletedProcess:
    return subprocess.run(orden, capture_output=True, text=True, timeout=TIEMPO_MAXIMO,
                          cwd=carpeta, check=False)


def _desde_salida(salida: str, patron: str, origen: str) -> list[Hallazgo]:
    encontrados = []
    for coincidencia in re.finditer(patron, salida, re.MULTILINE):
        es_error = "error" in coincidencia["tipo"]
        encontrados.append(Hallazgo("COMP-ERROR" if es_error else "COMP-AVISO",
                                    int(coincidencia["linea"]), coincidencia["mensaje"].strip(),
                                    origen=origen))
    return encontrados[:20]


def _javac(copia: Path, carpeta: str):
    salida = _ejecutar(["javac", "-proc:none", "-implicit:none", "-Xlint:all", "-encoding", "utf-8",
                        "-d", carpeta, str(copia)], carpeta).stderr
    return _desde_salida(salida, r"^.*?\.java:(?P<linea>\d+): (?P<tipo>error|warning): (?P<mensaje>.+)$", "javac")


def _gcc(copia: Path, carpeta: str):
    if INCLUDE_PELIGROSO.search(copia.read_text(errors="replace")):
        raise ValueError("no se compila: incluye rutas fuera de la carpeta")
    compilador = "gcc" if copia.suffix == ".c" else "g++"
    norma = "-std=c17" if copia.suffix == ".c" else "-std=c++17"
    salida = _ejecutar([compilador, "-fsyntax-only", "-Wall", "-Wextra", norma, str(copia)], carpeta).stderr
    return _desde_salida(salida, r"^.*?:(?P<linea>\d+):\d+: (?P<tipo>error|warning|fatal error): (?P<mensaje>.+)$",
                         compilador)


def _ruff(copia: Path, carpeta: str):
    salida = _ejecutar(["ruff", "check", "--isolated", "--no-cache", "--select", "E9,F,B",
                        "--output-format", "json", str(copia)], carpeta).stdout
    return [Hallazgo("LINT-AVISO", a["location"]["row"], f"{a['code']}: {a['message']}", origen="ruff")
            for a in json.loads(salida or "[]") if a["code"] != "F401"][:20]


def _node(copia: Path, carpeta: str):
    resultado = _ejecutar(["node", "--check", str(copia)], carpeta)
    if resultado.returncode == 0:
        return []
    fila = re.search(r":(\d+)\n", resultado.stderr)
    motivo = re.search(r"^\w*Error: (.+)$", resultado.stderr, re.MULTILINE)
    if motivo and "import statement outside a module" in motivo[1]:
        return []
    return [Hallazgo("COMP-ERROR", int(fila[1]) if fila else 1,
                     motivo[1] if motivo else "node rechaza el archivo", origen="node")]


VERIFICADORES = {"java": ("javac", _javac), "cpp": ("g++", _gcc), "python": ("ruff", _ruff),
                 "javascript": ("node", _node)}


SUFIJOS = {"java": (".java",), "cpp": (".cpp", ".cc", ".cxx", ".c", ".h", ".hpp"), "python": (".py",),
           "javascript": (".js", ".mjs", ".cjs", ".jsx")}


def nombre_de_copia(lenguaje: str, nombre: str, codigo: str) -> str:
    """El compilador necesita la extension correcta y, en Java, el nombre de la clase publica."""
    seguro = re.sub(r"[^\w.\-]", "_", Path(nombre).name)
    if lenguaje == "java":
        publica = re.search(r"(?m)^\s*public\s+(?:(?:final|abstract|sealed)\s+)*(?:class|interface|enum|record)\s+(\w+)",
                            codigo)
        return f"{publica[1] if publica else Path(seguro).stem.lstrip('-') or 'Fuente'}.java"
    if Path(seguro).suffix.lower() in SUFIJOS[lenguaje]:
        return seguro.lstrip("-") or f"fuente{SUFIJOS[lenguaje][0]}"
    return f"fuente{SUFIJOS[lenguaje][0]}"


def verificar(lenguaje: str, nombre: str, codigo: str) -> tuple[list[Hallazgo], list[str]]:
    """Corre la herramienta del lenguaje sobre una copia en una carpeta temporal."""
    if lenguaje not in VERIFICADORES:
        return [], [f"Sin compilador configurado para {lenguaje}; se usaron solo las reglas propias."]
    programa, funcion = VERIFICADORES[lenguaje]
    if not shutil.which(programa):
        return [], [f"No se encontró '{programa}': instálelo para añadir su verificación."]
    if programa == "node" and Path(nombre).suffix == ".jsx":
        return [], []
    with tempfile.TemporaryDirectory() as carpeta:
        copia = Path(carpeta) / nombre_de_copia(lenguaje, nombre, codigo)
        copia.write_text(codigo, encoding="utf-8")
        try:
            encontrados = funcion(copia, carpeta)
        except (subprocess.TimeoutExpired, ValueError, OSError) as fallo:
            return [], [f"{programa}: {fallo}"]
    aviso = []
    if programa == "javac" and any("cannot find symbol" in h.mensaje for h in encontrados):
        aviso = ["javac analizó el archivo aislado: los 'cannot find symbol' pueden ser dependencias que faltan."]
    return encontrados, aviso
