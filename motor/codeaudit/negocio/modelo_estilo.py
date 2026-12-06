"""Clasificador estadistico de estilo (regresion logistica), solo para Java.

Entrenado con GPTSniffer (codigo humano y de ChatGPT, 2023). Fuera de ese tipo de codigo su
fiabilidad cae: es una señal mas, nunca una prueba. Se entrena con herramientas/entrenar_estilo.py.
"""
from __future__ import annotations

import json
import math
import re
import statistics
from functools import lru_cache
from pathlib import Path

from ..infraestructura.sintaxis import Arbol, texto
from .reglas.base import declaraciones

PESOS = Path(__file__).resolve().parents[1] / "datos" / "modelo_estilo_java.json"
MINIMO_LINEAS = 10


def _media(valores) -> float:
    valores = list(valores)
    return statistics.mean(valores) if valores else 0.0


def _razon(parte: int, total: int) -> float:
    return parte / total if total else 0.0


def _de_comentarios(arbol: Arbol, utiles: list[str]) -> dict[str, float]:
    limpios = [re.sub(r"^(//+|/\*+)\s*|\*+/$", "", texto(n)).strip() for n in arbol.comentarios()]
    limpios = [c for c in limpios if c]
    return {
        "comentarios_por_linea": _razon(len(limpios), len(utiles)),
        "palabras_por_comentario": _media(len(c.split()) for c in limpios),
        "comentario_mayuscula": _razon(sum(c[0].isupper() for c in limpios), len(limpios)),
        "comentario_con_punto": _razon(sum(c.endswith(".") for c in limpios), len(limpios)),
        "comentario_al_final": _razon(sum(bool(re.search(r"[;{)]\s*//", ln)) for ln in utiles), len(utiles)),
    }


def _de_formato(lineas: list[str], utiles: list[str], codigo: str) -> dict[str, float]:
    largos = [len(ln.rstrip()) for ln in utiles]
    controles = re.findall(r"\b(?:if|for|while)\b[^\n]*\)\s*(\{)?", codigo)
    return {
        "lineas_en_blanco": _razon(len(lineas) - len(utiles), len(lineas)),
        "largo_medio": _media(largos),
        "largo_variacion": statistics.pstdev(largos) if largos else 0.0,
        "blancos_dobles": _razon(len(re.findall(r"\n[ \t]*\n[ \t]*\n", codigo)), len(lineas)),
        "llave_sola": _razon(sum(ln.strip() == "{" for ln in utiles), len(utiles)),
        "con_llaves": _razon(sum(bool(c) for c in controles), len(controles)),
        "control_sin_espacio": _razon(len(re.findall(r"\b(?:if|for|while|switch)\(", codigo)), len(utiles)),
        "asignacion_pegada": _razon(len(re.findall(r"\w=\w", codigo)), len(utiles)),
        "llave_pegada": _razon(len(re.findall(r"\)\{", codigo)), len(utiles)),
    }


def _de_nombres(arbol: Arbol, utiles: list[str], codigo: str) -> dict[str, float]:
    nombres = [n for n, _, _, _ in declaraciones(arbol.raiz) if n]
    return {
        "largo_identificador": _media(len(n) for n in nombres),
        "identificador_una_letra": _razon(sum(len(n) == 1 for n in nombres), len(nombres)),
        "identificador_compuesto": _razon(sum(bool(re.search(r"[a-z][A-Z]", n)) for n in nombres), len(nombres)),
        "identificador_con_digito": _razon(sum(bool(re.search(r"\d", n)) for n in nombres), len(nombres)),
        "declaraciones_por_linea": _razon(len(nombres), len(utiles)),
        "usa_this": _razon(codigo.count("this."), len(utiles)),
        "impresiones": _razon(len(re.findall(r"System\.out", codigo)), len(utiles)),
        "post_incremento": _razon(len(re.findall(r"\w\+\+", codigo)), len(utiles)),
    }


def caracteristicas(arbol: Arbol) -> dict[str, float]:
    """Rasgos de estilo. Se ignoran package/import: delatan el origen de cada muestra, no su estilo."""
    codigo = re.sub(r"(?m)^\s*(package|import)\b.*\n?", "", arbol.codigo).strip()
    limpio = Arbol(arbol.ruta, codigo, arbol.lenguaje)
    lineas = codigo.split("\n")
    utiles = [ln for ln in lineas if ln.strip()]
    return {**_de_comentarios(limpio, utiles), **_de_formato(lineas, utiles, codigo),
            **_de_nombres(limpio, utiles, codigo)}


@lru_cache(maxsize=1)
def _pesos() -> dict | None:
    return json.loads(PESOS.read_text(encoding="utf-8")) if PESOS.exists() else None


def predecir(arbol: Arbol) -> float | None:
    """Puntaje entre 0 (parece humano) y 1 (parece ChatGPT); None si no corresponde."""
    pesos = _pesos()
    utiles = sum(1 for ln in arbol.lineas if ln.strip())
    if pesos is None or arbol.lenguaje != "java" or not MINIMO_LINEAS <= utiles <= pesos["maximo_lineas"]:
        return None
    valores = caracteristicas(arbol)
    z = pesos["sesgo"] + sum(
        coef * (valores[nombre] - media) / escala
        for nombre, coef, media, escala in zip(pesos["nombres"], pesos["coeficientes"],
                                               pesos["medias"], pesos["escalas"], strict=True))
    return 1 / (1 + math.exp(-z))
