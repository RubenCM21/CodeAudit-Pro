"""Reconstruye en Python el arbol que produce web-tree-sitter en el navegador.

El navegador envia un arreglo plano (8 enteros por nodo, en preorden) y aqui se arma una
estructura con la misma interfaz que usa el motor sobre los nodos nativos de tree-sitter.
Las posiciones llegan en unidades UTF-16 (JavaScript) y se convierten a bytes UTF-8.
"""
from __future__ import annotations

from array import array

CAMPOS_POR_NODO = 8
CON_NOMBRE, FALTANTE = 1, 2


class NodoSerializado:
    __slots__ = ("type", "is_named", "is_missing", "has_error", "start_byte", "end_byte",
                 "start_point", "end_point", "parent", "children", "campo", "_fuente", "_posicion")

    @property
    def text(self) -> bytes:
        return self._fuente[self.start_byte:self.end_byte]

    @property
    def named_children(self) -> list["NodoSerializado"]:
        return [h for h in self.children if h.is_named]

    def child_by_field_name(self, nombre: str):
        return next((h for h in self.children if h.campo == nombre), None)

    def children_by_field_name(self, nombre: str) -> list["NodoSerializado"]:
        return [h for h in self.children if h.campo == nombre]

    @property
    def next_named_sibling(self):
        if self.parent is None:
            return None
        return next((h for h in self.parent.children[self._posicion + 1:] if h.is_named), None)

    def __repr__(self) -> str:
        return f"<Nodo {self.type} {self.start_point}-{self.end_point}>"


def _posiciones_utf8(codigo: str):
    """Indice UTF-16 -> desplazamiento en bytes UTF-8 (identidad si todo es ASCII)."""
    if codigo.isascii():
        return range(len(codigo) + 1)
    tabla = array("l", [0])
    total = 0
    for caracter in codigo:
        punto = ord(caracter)
        ancho = 1 if punto < 0x80 else 2 if punto < 0x800 else 3 if punto < 0x10000 else 4
        if punto >= 0x10000:  # ocupa dos unidades UTF-16
            tabla.append(total)
        total += ancho
        tabla.append(total)
    return tabla


def construir(datos: dict, codigo: str) -> NodoSerializado:
    """datos = {"tipos": [str], "campos": [str], "nodos": [int, ...]}."""
    tipos, campos, plano = datos["tipos"], datos["campos"], datos["nodos"]
    fuente = codigo.encode("utf-8")
    posiciones = _posiciones_utf8(codigo)
    ultimo = len(posiciones) - 1
    raiz = None
    pendientes: list[list] = []  # [nodo, hijos que faltan]
    creados: list[NodoSerializado] = []
    for i in range(0, len(plano), CAMPOS_POR_NODO):
        tipo, campo, marcas, inicio, fin, fila_inicial, fila_final, total_hijos = plano[i:i + CAMPOS_POR_NODO]
        nodo = NodoSerializado()
        nodo.type = tipos[tipo]
        nodo.campo = campos[campo] if campo >= 0 else None
        nodo.is_named = bool(marcas & CON_NOMBRE)
        nodo.is_missing = bool(marcas & FALTANTE)
        nodo.has_error = nodo.is_missing or nodo.type == "ERROR"
        nodo.start_byte = posiciones[min(inicio, ultimo)]
        nodo.end_byte = posiciones[min(fin, ultimo)]
        nodo.start_point = (fila_inicial, 0)
        nodo.end_point = (fila_final, 0)
        nodo.children = []
        nodo._fuente = fuente
        nodo._posicion = 0
        if pendientes:
            padre = pendientes[-1]
            nodo.parent = padre[0]
            nodo._posicion = len(padre[0].children)
            padre[0].children.append(nodo)
            padre[1] -= 1
        else:
            nodo.parent = None
            raiz = nodo
        creados.append(nodo)
        if total_hijos:
            pendientes.append([nodo, total_hijos])
        while pendientes and pendientes[-1][1] == 0:
            pendientes.pop()
    for nodo in reversed(creados):  # propagar errores de hijos a padres
        if nodo.has_error and nodo.parent is not None:
            nodo.parent.has_error = True
    return raiz
