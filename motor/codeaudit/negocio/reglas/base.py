"""Registro de reglas y consultas comunes a todos los lenguajes."""
from __future__ import annotations

import re
from typing import Callable, Iterable

from ...infraestructura.sintaxis import (Node, Arbol, ancestros, contiene, hijos,
                                         linea, recorrer, texto)
from ...modelos import Hallazgo

REGLAS: list[Callable[[Arbol], Iterable[Hallazgo]]] = []

C_LIKE = ("java", "cpp", "csharp", "javascript", "typescript", "tsx")
JS = ("javascript", "typescript", "tsx")
TODOS = C_LIKE + ("python",)

FUNCIONES = ("method_declaration", "constructor_declaration", "function_definition",
             "function_declaration", "method_definition", "arrow_function",
             "function_expression", "local_function_statement")
CLASES = ("class_declaration", "class_specifier", "class_definition",
          "struct_specifier", "struct_declaration", "record_declaration")
BUCLES = ("for_statement", "enhanced_for_statement", "for_range_loop",
          "foreach_statement", "for_in_statement", "while_statement", "do_statement")
BLOQUES = ("block", "compound_statement", "statement_block", "constructor_body")
LLAMADAS = ("method_invocation", "call_expression", "invocation_expression", "call")
NUEVOS = ("object_creation_expression", "new_expression")
ASIGNACIONES = ("assignment_expression", "assignment")
NULOS = {"null", "nullptr", "NULL", "None", "undefined"}
SALIDAS = ("return_statement", "throw_statement", "raise_statement",
           "break_statement", "continue_statement")
CADENAS = ("string_literal", "string", "template_string", "verbatim_string_literal",
           "interpolated_string_expression", "raw_string_literal")


def regla(*lenguajes: str):
    """Registra una regla que aplica solo a los lenguajes indicados."""
    def envolver(funcion):
        def aplicar(arbol: Arbol):
            if arbol.lenguaje in lenguajes:
                yield from funcion(arbol)
        aplicar.__name__ = funcion.__name__
        REGLAS.append(aplicar)
        return funcion
    return envolver


def hallazgo(arbol: Arbol, clave: str, nodo: Node | int, mensaje: str,
             confianza: str = "alta") -> Hallazgo:
    numero = nodo if isinstance(nodo, int) else linea(nodo)
    return Hallazgo(clave, numero, mensaje, arbol.fragmento(numero), confianza)


def sin_parentesis(nodo: Node | None) -> Node | None:
    while nodo is not None and nodo.type in ("parenthesized_expression", "condition_clause"):
        internos = hijos(nodo)
        nodo = internos[-1] if internos else None
    return nodo


def condicion(nodo: Node) -> Node | None:
    return sin_parentesis(nodo.child_by_field_name("condition"))


def cuerpo(nodo: Node) -> Node | None:
    directo = nodo.child_by_field_name("body")
    if directo is not None:
        return directo
    bloques = [h for h in nodo.named_children if h.type in BLOQUES]
    return bloques[-1] if bloques else None


def sentencias(nodo: Node | None) -> list[Node]:
    """Sentencias de un bloque; si no es bloque, la propia sentencia."""
    if nodo is None:
        return []
    if nodo.type in ("else_clause", "else_statement"):
        return [s for h in hijos(nodo) for s in sentencias(h)]
    if nodo.type in BLOQUES:
        return hijos(nodo)
    return [nodo]


def nombre_llamada(nodo: Node) -> tuple[str, str]:
    """Devuelve (receptor, metodo) de una llamada en cualquier lenguaje."""
    if nodo.type == "method_invocation":
        return texto(nodo.child_by_field_name("object")), texto(nodo.child_by_field_name("name"))
    funcion = nodo.child_by_field_name("function")
    if funcion is None:
        return "", ""
    partes = re.split(r"\.|->|::", texto(funcion))
    return ".".join(partes[:-1]), partes[-1]


def argumentos(nodo: Node) -> list[Node]:
    lista = nodo.child_by_field_name("arguments")
    if lista is None:
        lista = next((h for h in nodo.named_children if h.type == "argument_list"), None)
    return [hijos(a)[-1] if a.type == "argument" and hijos(a) else a for a in hijos(lista)]


def tipo_creado(nodo: Node) -> str:
    tipo = nodo.child_by_field_name("type") or nodo.child_by_field_name("constructor")
    return re.split(r"[<(\[]", texto(tipo))[0].split(".")[-1].split("::")[-1]


def es_literal(nodo: Node) -> bool:
    if nodo.type in ("template_string", "interpolated_string_expression", "string"):
        return not any(h.type in ("interpolation", "template_substitution")
                       for h in nodo.named_children)
    return nodo.type.endswith("literal") or nodo.type in ("number", "integer", "float", "true", "false")


def funcion_de(nodo: Node) -> Node | None:
    return next((a for a in ancestros(nodo) if a.type in FUNCIONES), None)


def dentro_de_bucle(nodo: Node) -> bool:
    for anterior in ancestros(nodo):
        if anterior.type in FUNCIONES:
            return False
        if anterior.type in BUCLES:
            return contiene(cuerpo(anterior), nodo)
    return False


def declaraciones(raiz: Node):
    """Genera (nombre, tipo, valor, nodo) de variables, campos y parametros."""
    for nodo in recorrer(raiz):
        extractor = _EXTRACTORES.get(nodo.type)
        if extractor:
            yield from extractor(nodo)


def _nombre_declarador(nodo: Node | None) -> Node | None:
    while nodo is not None and nodo.type not in ("identifier", "field_identifier"):
        interno = nodo.child_by_field_name("declarator")
        nodo = interno or next(iter(hijos(nodo)), None)
    return nodo


def _declarador(nodo: Node):
    """variable_declarator de Java, C# y JavaScript."""
    nombre = nodo.child_by_field_name("name") or next(iter(hijos(nodo)), None)
    valor = nodo.child_by_field_name("value")
    if valor is None and nombre is not None:
        resto = [h for h in hijos(nodo) if h.start_byte > nombre.end_byte]
        valor = resto[-1] if resto else None
    tipo = nodo.parent.child_by_field_name("type") if nodo.parent else None
    if nombre is not None and nombre.type == "identifier":
        yield texto(nombre), texto(tipo), valor, nodo


def _declaracion_cpp(nodo: Node):
    tipo = texto(nodo.child_by_field_name("type"))
    for hijo in nodo.children_by_field_name("declarator"):
        if hijo.type == "function_declarator":
            continue
        valor = hijo.child_by_field_name("value") if hijo.type == "init_declarator" else None
        interno = hijo.child_by_field_name("declarator") if valor is not None else hijo
        nombre = _nombre_declarador(interno)
        sufijo = "*" if interno is not None and interno.type == "pointer_declarator" else ""
        if nombre is not None:
            yield texto(nombre), tipo + sufijo, valor, nodo


def _parametro(nodo: Node):
    nombre = nodo.child_by_field_name("name") or _nombre_declarador(
        nodo.child_by_field_name("declarator"))
    if nombre is not None:
        yield texto(nombre), texto(nodo.child_by_field_name("type")), None, nodo


def _asignacion_python(nodo: Node):
    izquierda = nodo.child_by_field_name("left")
    if izquierda is not None and izquierda.type == "identifier":
        yield (texto(izquierda), texto(nodo.child_by_field_name("type")),
               nodo.child_by_field_name("right"), nodo)


_EXTRACTORES = {
    "variable_declarator": _declarador,
    "declaration": _declaracion_cpp,
    "formal_parameter": _parametro,
    "parameter": _parametro,
    "parameter_declaration": _parametro,
    "assignment": _asignacion_python,
}


def tipos_declarados(arbol: Arbol) -> dict[str, str]:
    """Tipo aproximado de cada nombre; infiere cadenas en var/let/Python."""
    tipos: dict[str, str] = {}
    for nombre, tipo, valor, _ in declaraciones(arbol.raiz):
        if tipo in ("", "var", "auto") and valor is not None and valor.type in CADENAS:
            tipo = "String"
        if tipo:
            tipos.setdefault(nombre, tipo)
    return tipos


def usos(raiz: Node, nombre: str) -> list[Node]:
    return [n for n in recorrer(raiz)
            if n.type in ("identifier", "shorthand_property_identifier") and texto(n) == nombre]


def sale_del_flujo(nodo: Node | None) -> bool:
    return any(n.type in ("return_statement", "throw_statement", "raise_statement",
                          "break_statement", "continue_statement")
               for s in sentencias(nodo) for n in recorrer(s))
