"""Flujo de valores nulos: try incompleto, ramas sin else, switch y comprobaciones sin efecto."""
from __future__ import annotations

import re

from ...infraestructura.sintaxis import Node, ancestros, contiene, hijos, recorrer, texto
from .base import (BLOQUES, BUCLES, NULOS, TODOS, condicion, declaraciones, funcion_de,
                   hallazgo, regla, sale_del_flujo, sentencias)

CAMPO_DEREF = {
    "field_access": ("object",), "method_invocation": ("object",),
    "array_access": ("array",), "field_expression": ("argument",),
    "member_access_expression": ("expression",),
    "element_access_expression": ("expression",),
    "member_expression": ("object",), "subscript_expression": ("argument", "object"),
    "attribute": ("object",), "subscript": ("value",), "pointer_expression": ("argument",),
}
GRUPOS_SWITCH = ("switch_block_statement_group", "case_statement", "switch_section",
                 "switch_case", "switch_default")
CONTENEDORES_SWITCH = ("switch_block", "switch_body", "compound_statement")
TIPOS_REGLA = {"try": "ERR-NULO-TRY", "ramas": "ERR-NULO-RAMAS", "switch": "ERR-NULO-SWITCH"}
MENSAJES = {
    "ERR-NULO-DIRECTO": "'{v}' vale nulo y se usa sin haberle asignado un objeto.",
    "ERR-NULO-TRY": "'{v}' se inicia en nulo y solo se asigna dentro de un try cuyo catch "
                    "deja continuar: aquí puede seguir nulo.",
    "ERR-NULO-RAMAS": "'{v}' se inicia en nulo y no todas las ramas del if lo asignan "
                      "(falta un else que asigne o lance el error).",
    "ERR-NULO-SWITCH": "'{v}' se usa en una rama del switch donde sigue siendo nulo.",
}


def _es_deref(nodo: Node, nombre: str) -> bool:
    for campo in CAMPO_DEREF.get(nodo.type, ()):
        objeto = nodo.child_by_field_name(campo)
        if objeto is not None and objeto.type == "identifier" and texto(objeto) == nombre:
            if nodo.type == "pointer_expression":
                return texto(nodo).startswith("*")
            return "?." not in texto(nodo)[: len(nombre) + 3]
    return False


def _compara_nulo(expresion: str, nombre: str, operadores: str) -> bool:
    v, nulo = re.escape(nombre), "(?:null|nullptr|NULL|None|undefined)"
    patron = rf"(?<![\w.]){v}\s*(?:{operadores})\s*{nulo}|{nulo}\s*(?:{operadores})\s*{v}(?![\w.(])"
    return re.search(patron, expresion) is not None


def _afirma_no_nulo(expresion: str, nombre: str) -> bool:
    if _compara_nulo(expresion, nombre, r"!==?|is\s+not"):
        return True
    solo = rf"\(?\s*{re.escape(nombre)}\s*\)?"
    partes = [expresion] if "||" in expresion or " or " in expresion else re.split(r"&&|\sand\s", expresion)
    return any(re.fullmatch(solo, parte.strip()) for parte in partes)


def _guardado_por_ancestro(deref: Node, nombre: str) -> bool:
    for padre in ancestros(deref):
        if padre.type in ("binary_expression", "boolean_operator"):
            izquierda = padre.child_by_field_name("left")
            if izquierda is not None and not contiene(izquierda, deref):
                previo = texto(izquierda)
                if _afirma_no_nulo(previo, nombre) or _compara_nulo(previo, nombre, "==|is"):
                    return True
        if padre.type in ("if_statement", "conditional_expression", "ternary_expression"):
            prueba = condicion(padre)
            rama = padre.child_by_field_name("consequence")
            if prueba is not None and contiene(rama, deref) and _afirma_no_nulo(texto(prueba), nombre):
                return True
            if prueba is not None and _en_el_contrario(padre, prueba, deref, nombre):
                return True
    return False


def _en_el_contrario(padre: Node, prueba: Node, deref: Node, nombre: str) -> bool:
    """El uso esta en el 'else' de una condicion 'x == null'."""
    expresion = texto(prueba)
    if "&&" in expresion or " and " in expresion or not _compara_nulo(expresion, nombre, "==|is"):
        return False
    alternativas = padre.children_by_field_name("alternative")
    return any(contiene(a, deref) for a in alternativas)


def _guardado_por_salida(deref: Node, nombre: str) -> bool:
    """Un 'if (x == null) return/throw' anterior protege el uso."""
    actual = deref
    for padre in ancestros(deref):
        for previo in padre.named_children:
            if previo.end_byte > actual.start_byte or previo.type != "if_statement":
                continue
            prueba = texto(condicion(previo))
            rama = previo.child_by_field_name("consequence")
            if (_compara_nulo(prueba, nombre, "==|is") or prueba.strip().strip("()") in (f"!{nombre}", f"not {nombre}")) \
                    and (sale_del_flujo(rama) or _asigna(rama, nombre)):
                return True
        actual = padre
    return False


def _protegido(deref: Node, nombre: str) -> bool:
    return _guardado_por_ancestro(deref, nombre) or _guardado_por_salida(deref, nombre)


def _importa(nodo: Node, nombre: str) -> bool:
    """En Python, 'import x' tambien asigna x."""
    return nodo.type in ("import_statement", "import_from_statement") \
        and re.search(rf"\bimport\b[^#]*\b{re.escape(nombre)}\b", texto(nodo)) is not None


def _asigna(raiz: Node, nombre: str) -> list[Node]:
    encontradas = []
    for nodo in recorrer(raiz):
        if _importa(nodo, nombre):
            encontradas.append(nodo)
        if nodo.type in ("assignment_expression", "assignment"):
            izquierda = nodo.child_by_field_name("left")
            derecha = nodo.child_by_field_name("right")
            if texto(izquierda) == nombre and texto(derecha) not in NULOS:
                encontradas.append(nodo)
        elif nodo.type == "binary_expression" and texto(nodo.child_by_field_name("operator")) == ">>":
            if texto(nodo.child_by_field_name("right")) == nombre:
                encontradas.append(nodo)
    return encontradas


def _ramas(nodo_if: Node):
    """Ramas de una cadena if / else if / else; None marca la falta de else."""
    yield nodo_if.child_by_field_name("consequence")
    alternativas = nodo_if.children_by_field_name("alternative")
    if not alternativas:
        yield None
    for alternativa in alternativas:
        interna = alternativa
        if alternativa.type == "else_clause":
            interna = alternativa.child_by_field_name("body") or next(iter(hijos(alternativa)), None)
        if interna is not None and interna.type == "if_statement":
            yield from _ramas(interna)
        elif alternativa.type == "elif_clause":
            yield alternativa.child_by_field_name("consequence")
        else:
            yield interna
    if alternativas and alternativas[-1].type == "elif_clause":
        yield None


def _rama_cubre(rama: Node | None, nombre: str) -> bool:
    return rama is not None and (bool(_asigna(rama, nombre)) or sale_del_flujo(rama))


def _riesgo_de(padre: Node, asignacion: Node, nombre: str) -> str | None:
    if padre.type == "if_statement":
        if contiene(condicion(padre), asignacion):
            return None
        return None if all(_rama_cubre(r, nombre) for r in _ramas(padre)) else "ramas"
    if padre.type == "try_statement":
        capturas = [h for h in padre.named_children if h.type in ("catch_clause", "except_clause")]
        cuerpo_try = padre.child_by_field_name("body")
        insegura = contiene(cuerpo_try, asignacion) and not all(sale_del_flujo(_cuerpo_catch(c)) for c in capturas)
        return "try" if insegura and capturas else None
    if padre.type in GRUPOS_SWITCH:
        return "switch"
    return "bucle" if padre.type in BUCLES else None


def _cuerpo_catch(captura: Node) -> Node | None:
    return captura.child_by_field_name("body") or next(
        (h for h in captura.named_children if h.type == "block"), None)


def _riesgo(asignacion: Node, deref: Node, nombre: str) -> str | None:
    """None si la asignacion siempre ocurre antes del uso; si no, el motivo."""
    peor = None
    for padre in ancestros(asignacion):
        if contiene(padre, deref) and padre.type not in ("if_statement", "try_statement"):
            break
        if contiene(padre, deref) and _misma_rama(padre, asignacion, deref):
            break
        peor = _riesgo_de(padre, asignacion, nombre) or peor
    return peor


def _misma_rama(padre: Node, asignacion: Node, deref: Node) -> bool:
    return any(contiene(h, asignacion) and contiene(h, deref) for h in padre.named_children)


def _viene_de_otra_vuelta(asignaciones: list[Node], declaracion: Node, deref: Node) -> bool:
    """El uso esta en un bucle que asigna la variable: pudo asignarse en la vuelta anterior."""
    repetibles = BUCLES + ("arrow_function", "function_expression", "lambda_expression", "lambda")
    bucles = (a for a in ancestros(deref) if a.type in repetibles and not contiene(a, declaracion))
    return any(contiene(bucle, a) for bucle in bucles for a in asignaciones)


def _fuera_de_su_bloque(arbol, declaracion: Node, uso: Node) -> bool:
    """Otro identificador con el mismo nombre en un bloque distinto."""
    if arbol.lenguaje == "python":
        return False
    bloque = next((a for a in ancestros(declaracion) if a.type in BLOQUES), None)
    return bloque is not None and not contiene(bloque, uso)


def _clasificar(alcance: Node, declaracion: Node, deref: Node, nombre: str) -> str | None:
    asignaciones = _asigna(alcance, nombre)
    previas = [a for a in asignaciones if declaracion.start_byte < a.start_byte < deref.start_byte]
    if not previas and _viene_de_otra_vuelta(asignaciones, declaracion, deref):
        return None
    if not previas:
        return "ERR-NULO-DIRECTO"
    motivos = [_riesgo(a, deref, nombre) for a in previas]
    if None in motivos:
        return None
    return next((TIPOS_REGLA[m] for m in motivos if m in TIPOS_REGLA), None)


@regla(*TODOS)
def uso_de_nulo(arbol):
    vistos = set()
    for nombre, _, valor, declaracion in declaraciones(arbol.raiz):
        if valor is None or texto(valor) not in NULOS:
            continue
        alcance = funcion_de(declaracion) or arbol.raiz
        if arbol.lenguaje == "cpp" and _quiza_por_referencia(alcance, nombre):
            continue
        usos = [n for n in recorrer(alcance)
                if n.start_byte > declaracion.end_byte and _es_deref(n, nombre) and not _protegido(n, nombre)
                and not _fuera_de_su_bloque(arbol, declaracion, n)]
        if not usos or (nombre, alcance.start_byte) in vistos:
            continue
        vistos.add((nombre, alcance.start_byte))
        clave = _clasificar(alcance, declaracion, usos[0], nombre)
        if clave:
            yield hallazgo(arbol, clave, usos[0], MENSAJES[clave].format(v=nombre))


def _quiza_por_referencia(alcance: Node, nombre: str) -> bool:
    """En C++ una llamada puede reasignar un puntero recibido por referencia."""
    return any(n.type == "argument_list" and any(texto(a) in (nombre, f"&{nombre}") for a in hijos(n))
               for n in recorrer(alcance))


def _nombre_comparado_con_nulo(prueba: str) -> str | None:
    nulo = r"(?:null|nullptr|NULL|None)"
    for patron in (rf"^\s*([A-Za-z_]\w*)\s*(?:==|===|is)\s*{nulo}\s*$",
                   rf"^\s*{nulo}\s*(?:==|===)\s*([A-Za-z_]\w*)\s*$"):
        encontrado = re.match(patron, prueba)
        if encontrado:
            return encontrado.group(1)
    return None


@regla(*TODOS)
def chequeo_de_nulo_sin_efecto(arbol):
    for nodo in arbol.nodos("if_statement"):
        nombre = _nombre_comparado_con_nulo(texto(condicion(nodo)))
        rama = nodo.child_by_field_name("consequence")
        if not nombre or nodo.child_by_field_name("alternative") or sale_del_flujo(rama):
            continue
        if rama is not None and _asigna(rama, nombre):
            continue
        alcance = funcion_de(nodo) or arbol.raiz
        posterior = any(_es_deref(n, nombre) and not _protegido(n, nombre)
                        for n in recorrer(alcance) if n.start_byte > nodo.end_byte)
        if posterior:
            vacio = all(s.type == "pass_statement" for s in sentencias(rama))
            yield hallazgo(arbol, "ERR-NULO-CHEQUEO", nodo,
                           f"Se detecta que '{nombre}' es nulo, pero no se detiene la ejecución "
                           "y después se usa.", "alta" if vacio else "media")
