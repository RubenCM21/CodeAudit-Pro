"""Metricas estructurales: complejidad (McCabe), Halstead e indice de mantenibilidad."""
from __future__ import annotations

import math

from ..infraestructura.sintaxis import COMENTARIOS, Arbol, Node, hijos, linea, texto
from .reglas.base import CLASES, FUNCIONES
from .reglas.diseno import complejidad, profundidad

CIERRES = {")", "]", "}", '"', "'", "`", ";"}
ENTEROS_DE_TEXTO = {"string", "string_literal", "template_string", "character_literal", "char_literal",
                    "verbatim_string_literal", "raw_string_literal"}


def _hojas(raiz: Node):
    pila = [raiz]
    while pila:
        nodo = pila.pop()
        if nodo.type in COMENTARIOS:
            continue
        if nodo.type in ENTEROS_DE_TEXTO or not nodo.children:
            yield nodo
        else:
            pila.extend(nodo.children)


def volumen_halstead(raiz: Node) -> float:
    """V = N * log2(n), con operadores = simbolos y palabras clave; operandos = nombres y literales."""
    unicos: set[tuple[bool, str]] = set()
    total = 0
    for hoja in _hojas(raiz):
        contenido = texto(hoja)
        if contenido in CIERRES or not contenido:
            continue
        unicos.add((hoja.is_named, contenido))
        total += 1
    return total * math.log2(len(unicos)) if len(unicos) > 1 else 0.0


def indice_mantenibilidad(volumen: float, ciclomatica: int, lineas: int) -> int:
    """Formula de Oman y Hagemeister en la escala 0-100 usada por Visual Studio."""
    bruto = 171 - 5.2 * math.log(max(volumen, 1)) - 0.23 * ciclomatica - 16.2 * math.log(max(lineas, 1))
    return max(0, min(100, round(bruto * 100 / 171)))


def _nombre(funcion: Node) -> str:
    directo = funcion.child_by_field_name("name") or funcion.child_by_field_name("declarator")
    if directo is None and funcion.parent is not None:
        directo = funcion.parent.child_by_field_name("name")
    return texto(directo).split("(")[0].strip()[:60] or "(anónima)"


def _parametros(funcion: Node) -> int:
    lista = funcion.child_by_field_name("parameters")
    declarador = funcion.child_by_field_name("declarator")
    if lista is None and declarador is not None:
        lista = declarador.child_by_field_name("parameters")
    return len([p for p in hijos(lista) if texto(p) not in ("self", "cls")])


def medir(arbol: Arbol) -> dict:
    con_comentario: set[int] = set()
    for nodo in arbol.comentarios():
        con_comentario.update(range(nodo.start_point[0], nodo.end_point[0] + 1))
    lineas = arbol.codigo.rstrip("\n").split("\n")
    blancas = sum(1 for ln in lineas if not ln.strip())
    solo_comentario = sum(1 for i, ln in enumerate(lineas)
                          if i in con_comentario and ln.strip().startswith(("#", "//", "/*", "*")))
    funciones = []
    for funcion in arbol.nodos(*FUNCIONES):
        largo = funcion.end_point[0] - funcion.start_point[0] + 1
        if largo < 2 and funcion.type in ("arrow_function", "function_expression"):
            continue
        ciclo, volumen = complejidad(funcion), volumen_halstead(funcion)
        funciones.append({"nombre": _nombre(funcion), "linea": linea(funcion), "lineas": largo,
                          "complejidad": ciclo, "anidamiento": profundidad(funcion),
                          "parametros": _parametros(funcion),
                          "mantenibilidad": indice_mantenibilidad(volumen, ciclo, largo)})
    codigo = max(len(lineas) - blancas - solo_comentario, 0)
    volumen = volumen_halstead(arbol.raiz)
    ciclomatica = sum(f["complejidad"] for f in funciones) or complejidad(arbol.raiz)
    promedio = ciclomatica / len(funciones) if funciones else ciclomatica
    mi = (round(sum(f["mantenibilidad"] * f["lineas"] for f in funciones) / sum(f["lineas"] for f in funciones))
          if funciones else indice_mantenibilidad(volumen, ciclomatica, codigo))
    return {"lineas": len(lineas), "codigo": codigo, "comentarios": solo_comentario, "blancas": blancas,
            "funciones": len(funciones), "clases": len(arbol.nodos(*CLASES)),
            "complejidad_media": round(promedio, 1),
            "complejidad_maxima": max((f["complejidad"] for f in funciones), default=ciclomatica),
            "volumen_halstead": round(volumen), "mantenibilidad": mi,
            "detalle_funciones": sorted(funciones, key=lambda f: -f["complejidad"])[:60]}
