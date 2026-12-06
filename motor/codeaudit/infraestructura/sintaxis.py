"""Analizador sintactico (tree-sitter) y utilidades sobre el arbol.

El mismo motor corre en dos entornos. En consola usa la libreria nativa de tree-sitter;
en el navegador, el arbol lo construye web-tree-sitter y llega serializado (ver serializado.py).
"""
from __future__ import annotations

import importlib
from collections import defaultdict
from functools import lru_cache
from typing import Any, Callable

Node = Any  # nodo de tree-sitter nativo o NodoSerializado: ambos ofrecen la misma interfaz
_proveedor: Callable[[str, str], Node] | None = None

GRAMATICAS = {
    "java": ("tree_sitter_java", "language"),
    "cpp": ("tree_sitter_cpp", "language"),
    "csharp": ("tree_sitter_c_sharp", "language"),
    "python": ("tree_sitter_python", "language"),
    "javascript": ("tree_sitter_javascript", "language"),
    "typescript": ("tree_sitter_typescript", "language_typescript"),
    "tsx": ("tree_sitter_typescript", "language_tsx"),
}

EXTENSIONES = {
    ".java": "java", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp",
    ".h": "cpp", ".c": "cpp", ".cs": "csharp", ".py": "python",
    ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".jsx": "javascript", ".ts": "typescript", ".tsx": "tsx",
}

COMENTARIOS = {"comment", "line_comment", "block_comment"}


def usar_proveedor(proveedor: Callable[[str, str], Node] | None) -> None:
    """Sustituye el analizador nativo por otro que devuelva el nodo raiz."""
    global _proveedor
    _proveedor = proveedor


@lru_cache(maxsize=None)
def _gramatica(lenguaje: str):
    from tree_sitter import Language
    modulo, funcion = GRAMATICAS[lenguaje]
    return Language(getattr(importlib.import_module(modulo), funcion)())


def _raiz(codigo: str, lenguaje: str) -> Node:
    if _proveedor is not None:
        return _proveedor(codigo, lenguaje)
    from tree_sitter import Parser
    return Parser(_gramatica(lenguaje)).parse(codigo.encode("utf-8")).root_node


def texto(nodo: Node | None) -> str:
    return "" if nodo is None else nodo.text.decode("utf-8", "replace")


def linea(nodo: Node) -> int:
    return nodo.start_point[0] + 1


def recorrer(nodo: Node):
    pila = [nodo]
    while pila:
        actual = pila.pop()
        yield actual
        pila.extend(reversed(actual.children))


def hijos(nodo: Node | None) -> list[Node]:
    """Hijos con nombre, sin comentarios."""
    if nodo is None:
        return []
    return [h for h in nodo.named_children if h.type not in COMENTARIOS]


def ancestros(nodo: Node):
    actual = nodo.parent
    while actual is not None:
        yield actual
        actual = actual.parent


def contiene(padre: Node | None, hijo: Node) -> bool:
    if padre is None:
        return False
    return padre.start_byte <= hijo.start_byte and hijo.end_byte <= padre.end_byte


class Arbol:
    """Codigo fuente ya analizado, con los nodos indexados por tipo."""

    def __init__(self, ruta: str, codigo: str, lenguaje: str, limites: dict | None = None):
        self.limites = limites or {}
        self.ruta = ruta
        self.codigo = codigo
        self.lenguaje = lenguaje
        self.lineas = codigo.split("\n")
        self.raiz = _raiz(codigo, lenguaje)
        self._por_tipo: dict[str, list[Node]] = defaultdict(list)
        for nodo in recorrer(self.raiz):
            if nodo.is_named:
                self._por_tipo[nodo.type].append(nodo)

    def nodos(self, *tipos: str) -> list[Node]:
        encontrados = [n for t in tipos for n in self._por_tipo.get(t, [])]
        return sorted(encontrados, key=lambda n: n.start_byte)

    def comentarios(self) -> list[Node]:
        return self.nodos(*COMENTARIOS)

    def fragmento(self, numero: int) -> str:
        if 0 < numero <= len(self.lineas):
            return self.lineas[numero - 1].strip()[:160]
        return ""
