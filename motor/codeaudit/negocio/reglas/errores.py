"""Errores de logica y de ejecucion."""
from __future__ import annotations

import ast
import re

from ...infraestructura.sintaxis import Node, hijos, linea, recorrer, texto
from .base import (ASIGNACIONES, BLOQUES, C_LIKE, JS, LLAMADAS, SALIDAS,
                   TODOS, condicion, cuerpo, declaraciones, funcion_de, hallazgo,
                   nombre_llamada, regla, sale_del_flujo, tipos_declarados)

INMUTABLES = {"replace", "replaceAll", "trim", "strip", "lstrip", "rstrip", "toUpperCase",
              "toLowerCase", "upper", "lower", "substring", "Replace", "Trim", "ToUpper",
              "ToLower", "Substring", "concat"}
SOLO_DE_CADENA = {"strip", "lstrip", "rstrip", "toUpperCase", "toLowerCase", "trim"}
OPERACIONES_VALOR = {"BigDecimal": {"add", "subtract", "multiply", "divide"},
                     "BigInteger": {"add", "subtract", "multiply", "divide"},
                     "LocalDate": {"plusDays", "minusDays", "plusMonths"},
                     "LocalDateTime": {"plusDays", "plusHours", "minusDays"}}
ENTEROS = {"int", "long", "short", "Integer", "Long"}
MUTADORES = {"remove", "add", "Remove", "Add", "append", "pop", "insert", "push",
             "erase", "push_back", "splice", "clear", "Clear"}


def _binarios(arbol, *operadores):
    for nodo in arbol.nodos("binary_expression", "binary_operator", "comparison_operator"):
        partes = hijos(nodo)
        if len(partes) < 2:
            continue
        operador = nodo.text[partes[0].end_byte - nodo.start_byte:partes[1].start_byte - nodo.start_byte]
        operador = operador.decode().strip()
        if operador in operadores:
            yield nodo, operador, partes[0], partes[1]


def usa_macros(arbol) -> bool:
    """Con macros de C/C++ el analizador sintactico no es fiable: decide el compilador."""
    return arbol.lenguaje == "cpp" and re.search(
        r"(?m)^\s*#\s*(if|ifdef|ifndef|define)\b|^\s*[A-Z][A-Z0-9_]{5,}\b", arbol.codigo) is not None


def _sintaxis_python(arbol):
    """En Python manda el propio interprete (solo analiza; no ejecuta nada)."""
    try:
        ast.parse(arbol.codigo)
    except SyntaxError as fallo:
        numero = min(max(fallo.lineno or 1, 1), len(arbol.lineas))
        yield hallazgo(arbol, "ERR-SINTAXIS", numero, f"Error de sintaxis: {fallo.msg}.")
    except (ValueError, RecursionError):
        yield hallazgo(arbol, "ERR-SINTAXIS", 1, "El archivo no se puede analizar como Python.")


@regla(*TODOS)
def sintaxis(arbol):
    if arbol.lenguaje == "python":
        yield from _sintaxis_python(arbol)
        return
    if not arbol.raiz.has_error or usa_macros(arbol):
        return
    reportadas: set[int] = set()
    for nodo in recorrer(arbol.raiz):
        if (nodo.type == "ERROR" or nodo.is_missing) and linea(nodo) not in reportadas:
            reportadas.add(linea(nodo))
            detalle = f"falta '{nodo.type}'" if nodo.is_missing else "construcción no reconocida"
            yield hallazgo(arbol, "ERR-SINTAXIS", nodo, f"Posible error de sintaxis: {detalle}.")
        if len(reportadas) == 5:
            return


@regla("java", "csharp", "python", *JS)
def retorno_ignorado(arbol):
    tipos = tipos_declarados(arbol)
    for sentencia in arbol.nodos("expression_statement"):
        llamada = next(iter(hijos(sentencia)), None)
        if llamada is None or llamada.type not in LLAMADAS:
            continue
        receptor, metodo = nombre_llamada(llamada)
        tipo = tipos.get(receptor, "")
        es_cadena = tipo.lower() in ("string", "str") or (
            metodo in SOLO_DE_CADENA and arbol.lenguaje in ("python",) + JS and receptor)
        if (es_cadena and metodo in INMUTABLES) or metodo in OPERACIONES_VALOR.get(tipo, ()):
            yield hallazgo(arbol, "ERR-RETORNO-IGNORADO", llamada,
                           f"'{receptor}.{metodo}()' devuelve un valor nuevo y se descarta; "
                           f"'{receptor}' no cambia.")


@regla("java")
def compara_cadenas_con_operador(arbol):
    tipos = tipos_declarados(arbol)
    for nodo, operador, izquierda, derecha in _binarios(arbol, "==", "!="):
        lados = (izquierda, derecha)
        if any(texto(x) == "null" for x in lados):
            continue
        if any(x.type == "string_literal" or tipos.get(texto(x)) == "String" for x in lados):
            yield hallazgo(arbol, "ERR-IGUAL-CADENA", nodo,
                           f"'{operador}' compara referencias, no contenido; use equals().")


@regla(*C_LIKE)
def asignacion_en_condicion(arbol):
    for nodo in arbol.nodos("if_statement", "while_statement", "do_statement"):
        prueba = nodo.child_by_field_name("condition")
        if prueba is not None and prueba.type in ("parenthesized_expression", "condition_clause"):
            prueba = next(iter(hijos(prueba)), None)
        if prueba is not None and prueba.type == "assignment_expression" \
                and texto(prueba.child_by_field_name("operator")) in ("", "="):
            yield hallazgo(arbol, "ERR-ASIGNA-CONDICION", nodo,
                           "La condición asigna (=) en lugar de comparar (==).")


def _vacio(nodo: Node | None) -> bool:
    if nodo is None:
        return False
    if nodo.type in ("empty_statement", ";"):
        return True
    return nodo.type == "expression_statement" and not nodo.named_children


@regla(*C_LIKE)
def punto_y_coma_suelto(arbol):
    for nodo in arbol.nodos("if_statement", "while_statement", "for_statement"):
        es_if = nodo.type == "if_statement"
        objetivo = nodo.child_by_field_name("consequence" if es_if else "body")
        siguiente = nodo.next_named_sibling
        con_bloque = siguiente is not None and siguiente.type in ("block", "compound_statement", "statement_block")
        if _vacio(objetivo) and texto(objetivo) == ";" and (es_if or con_bloque):
            yield hallazgo(arbol, "ERR-PUNTOYCOMA", nodo,
                           "Un ';' deja vacío el cuerpo: lo siguiente se ejecuta siempre.",
                           "alta" if es_if else "media")


@regla(*C_LIKE)
def limite_de_arreglo(arbol):
    patron = re.compile(r"(\.length(\(\))?|\.Length|\.Count(\(\))?|\.size\(\))$")
    for nodo in arbol.nodos("for_statement"):
        prueba = condicion(nodo)
        if prueba is None or prueba.type != "binary_expression":
            continue
        partes = hijos(prueba)
        if "<=" in texto(prueba) and len(partes) == 2 and patron.search(texto(partes[1])):
            if f"[{texto(partes[0])}]" in texto(cuerpo(nodo)):
                yield hallazgo(arbol, "ERR-LIMITE", nodo,
                               "El índice llega hasta el tamaño (<=): la última vuelta sale del arreglo.")


@regla("python")
def rango_excedido(arbol):
    for nodo in arbol.nodos("for_statement"):
        iterable = texto(nodo.child_by_field_name("right"))
        if re.match(r"range\(\s*len\(.+\)\s*\+\s*1\s*\)$", iterable):
            yield hallazgo(arbol, "ERR-LIMITE", nodo, "range(len(...) + 1) incluye un índice inexistente.")


@regla(*TODOS)
def division_por_cero(arbol):
    for nodo, _, _, derecha in _binarios(arbol, "/", "%", "//"):
        if derecha.type.endswith(("literal", "integer", "number")) and texto(derecha) == "0":
            yield hallazgo(arbol, "ERR-DIV-CERO", nodo, "División entre la constante cero.")


TAMANOS = {"python": r"^len\((?P<n>[\w.]+)\)$", "javascript": r"^(?P<n>[\w.]+)\.length$",
           "typescript": r"^(?P<n>[\w.]+)\.length$", "tsx": r"^(?P<n>[\w.]+)\.length$",
           "java": r"^(?P<n>[\w.]+)\.(length|size\(\)|length\(\))$",
           "csharp": r"^(?P<n>[\w.]+)\.(Count|Length|Count\(\))$", "cpp": r"^(?P<n>[\w.]+)\.size\(\)$"}
GUARDAS = ("if_statement", "elif_clause", "conditional_expression", "ternary_expression", "while_statement",
           "assert_statement", "if_clause")


def _hay_guarda(funcion: Node, nombre: str) -> bool:
    corto = nombre.split(".")[-1]
    patron = re.compile(rf"\b{re.escape(corto)}\b")
    if "ZeroDivisionError" in texto(funcion):
        return True
    for nodo in recorrer(funcion):
        if nodo.type not in GUARDAS:
            continue
        prueba = nodo.child_by_field_name("condition")
        if prueba is None:
            partes = hijos(nodo)
            prueba = nodo if nodo.type in ("assert_statement", "if_clause", "conditional_expression") else (
                partes[0] if partes else None)
        if prueba is not None and patron.search(texto(prueba)):
            return True
    return False


@regla(*TODOS)
def division_por_tamano_vacio(arbol):
    """Promedios y proporciones que fallan (o dan NaN) con una coleccion vacia."""
    patron = re.compile(TAMANOS[arbol.lenguaje])
    declarados = {nombre: nodo for nombre, _, _, nodo in declaraciones(arbol.raiz)}
    for nodo, _, _, derecha in _binarios(arbol, "/", "%", "//"):
        medida = patron.match(texto(derecha))
        funcion = funcion_de(nodo)
        if not medida or funcion is None:
            continue
        nombre = medida["n"]
        corto = nombre.split(".")[-1]
        cabecera = texto(funcion).split("\n")[0]
        es_parametro = re.search(rf"[(,]\s*(?:[\w<>\[\]*&.]+\s+)?{re.escape(corto)}\s*(?:[,):=]|$)", cabecera)
        es_campo = corto in declarados and funcion_de(declarados[corto]) is None
        if (es_parametro or es_campo) and not _hay_guarda(funcion, nombre):
            yield hallazgo(arbol, "ERR-DIV-VACIO", nodo,
                           f"Si '{nombre}' está vacío se divide entre cero y no hay comprobación previa.", "media")


@regla("java", "cpp", "csharp")
def retorno_con_division_entera(arbol):
    tipos = tipos_declarados(arbol)
    for nodo in arbol.nodos("return_statement"):
        valor = next(iter(hijos(nodo)), None)
        funcion = funcion_de(nodo)
        if valor is None or valor.type != "binary_expression" or len(hijos(valor)) != 2 or funcion is None:
            continue
        retorno = texto(funcion.child_by_field_name("type") or funcion.child_by_field_name("returns"))
        izquierda, derecha = hijos(valor)
        enteros = all(tipos.get(texto(x)) in ENTEROS or texto(x).endswith((".length", ".Length", ".size()", ".Count"))
                      or x.type in ("decimal_integer_literal", "integer_literal") for x in (izquierda, derecha))
        operador = texto(valor)[len(texto(izquierda)):].lstrip()[:1]
        if enteros and operador == "/" and retorno.lower() in ("float", "double", "decimal"):
            yield hallazgo(arbol, "ERR-DIV-ENTERA", nodo,
                           "Se dividen dos enteros y recién después se convierte: se pierden los decimales.")


@regla("java", "cpp", "csharp")
def aritmetica_entera(arbol):
    tipos = tipos_declarados(arbol)
    for nombre, tipo, valor, nodo in declaraciones(arbol.raiz):
        if valor is None or valor.type != "binary_expression" or len(hijos(valor)) != 2:
            continue
        izquierda, derecha = hijos(valor)
        enteros = all(tipos.get(texto(x)) in ENTEROS or texto(x).endswith((".length", ".Length", ".size()"))
                      or x.type in ("decimal_integer_literal", "integer_literal") for x in (izquierda, derecha))
        operador = texto(valor)[len(texto(izquierda)):].lstrip()[:1]
        if enteros and operador == "/" and tipo.lower() in ("float", "double", "decimal"):
            yield hallazgo(arbol, "ERR-DIV-ENTERA", nodo,
                           f"'{nombre}' es {tipo}, pero se dividen enteros: se pierden los decimales.")
        constantes = all(re.fullmatch(r"\d+|[A-Z][A-Z0-9_]+", texto(x)) for x in (izquierda, derecha))
        if enteros and not constantes and operador == "*" and tipo in ("long", "Long", "long long", "int64_t"):
            yield hallazgo(arbol, "ERR-DESBORDE", nodo,
                           "Se multiplica en int y recien después se amplia a long: puede desbordar.", "media")


@regla(*TODOS)
def codigo_inalcanzable(arbol):
    for bloque in arbol.nodos(*BLOQUES):
        lista = hijos(bloque)
        for previa, siguiente in zip(lista, lista[1:], strict=False):
            etiqueta = siguiente.type in ("labeled_statement", "case_statement", "function_declaration") \
                or siguiente.type.startswith("preproc")
            if previa.type in SALIDAS and not etiqueta:
                yield hallazgo(arbol, "ERR-INALCANZABLE", siguiente,
                               "Código que nunca se ejecuta: está después de salir del bloque.")
                break


def _cadena_condiciones(nodo_if: Node):
    yield condicion(nodo_if)
    for alternativa in nodo_if.children_by_field_name("alternative"):
        interna = alternativa
        if alternativa.type == "else_clause":
            interna = next(iter(hijos(alternativa)), None)
        if alternativa.type == "elif_clause":
            yield condicion(alternativa)
        elif interna is not None and interna.type == "if_statement":
            yield from _cadena_condiciones(interna)


@regla(*TODOS)
def ramas_repetidas(arbol):
    for nodo in arbol.nodos("if_statement"):
        vistas: set[str] = set()
        for prueba in _cadena_condiciones(nodo):
            clave = re.sub(r"\s+", "", texto(prueba))
            if clave and clave in vistas and nodo.parent.type not in ("if_statement", "else_clause"):
                yield hallazgo(arbol, "ERR-COND-DUPLICADA", prueba,
                               "La condición ya se evaluó antes: esta rama nunca se ejecuta.")
            vistas.add(clave)
        si, no = nodo.child_by_field_name("consequence"), nodo.child_by_field_name("alternative")
        if si is not None and no is not None:
            otra = texto(no).removeprefix("else").strip()
            if re.sub(r"\s+", "", texto(si)) == re.sub(r"\s+", "", otra):
                yield hallazgo(arbol, "ERR-RAMAS-IGUALES", nodo, "Las dos ramas del if hacen lo mismo.")


@regla(*TODOS)
def autoasignacion_y_autocomparacion(arbol):
    simples = ("identifier", "field_access", "member_access_expression", "member_expression", "attribute")
    for nodo in arbol.nodos(*ASIGNACIONES):
        izquierda, derecha = nodo.child_by_field_name("left"), nodo.child_by_field_name("right")
        operador = nodo.child_by_field_name("operator")
        reexporta = arbol.lenguaje == "python" and funcion_de(nodo) is None  # 'str = str' de compatibilidad
        if derecha is not None and izquierda.type in simples and texto(izquierda) == texto(derecha) \
                and texto(operador) in ("", "=") and not reexporta:
            yield hallazgo(arbol, "ERR-AUTOASIGNA", nodo,
                           f"'{texto(izquierda)}' se asigna a si misma (falta this. o self.?).")
    for nodo, _, izquierda, derecha in _binarios(arbol, "==", "!=", "<", ">", "<=", ">=", "==="):
        if izquierda.type in simples and texto(izquierda) == texto(derecha):
            yield hallazgo(arbol, "ERR-AUTOCOMPARA", nodo, "Se compara un valor consigo mismo.", "media")


@regla(*TODOS)
def igualdad_con_decimales(arbol):
    for nodo, _, izquierda, derecha in _binarios(arbol, "==", "!=", "==="):
        for lado in (izquierda, derecha):
            if re.fullmatch(r"0+\.0*[fFdD]?", texto(lado)):
                continue
            if lado.type in ("decimal_floating_point_literal", "real_literal", "float") or (
                    lado.type in ("number_literal", "number") and re.fullmatch(r"\d+\.\d+f?", texto(lado))):
                yield hallazgo(arbol, "ERR-FLOAT-IGUAL", nodo,
                               "Comparar decimales con == falla por redondeo; use una tolerancia.", "media")
                break


def _modifica(raiz: Node, nombres: set[str]) -> bool:
    for nodo in recorrer(raiz):
        if nodo.type in ASIGNACIONES + ("augmented_assignment", "augmented_assignment_expression"):
            if texto(nodo.child_by_field_name("left")).split("[")[0].split(".")[0] in nombres:
                return True
        elif nodo.type in ("update_expression", "postfix_unary_expression", "prefix_unary_expression"):
            if texto(nodo).strip("+-!") in nombres:
                return True
        elif nodo.type in LLAMADAS:
            if nombres & set(re.findall(r"[A-Za-z_]\w*", texto(nodo))):
                return True
        elif nodo.type == "binary_expression" and ">>" in texto(nodo):
            return True
    return False


def _otro_puede_modificar(bucle: Node, interior: Node, nombres: set[str]) -> bool:
    """Una llamada puede cambiar campos o globales que no son locales de la funcion."""
    funcion = funcion_de(bucle)
    if funcion is None or not any(n.type in LLAMADAS for n in recorrer(interior)):
        return False
    return bool(nombres - {nombre for nombre, _, _, _ in declaraciones(funcion)})


@regla(*TODOS)
def bucle_sin_salida(arbol):
    for nodo in arbol.nodos("while_statement"):
        prueba, interior = condicion(nodo), cuerpo(nodo)
        if prueba is None or interior is None or sale_del_flujo(interior):
            continue
        if texto(prueba) in ("true", "True", "1"):
            if not re.search(r"\b(exit|abort|yield|await|sleep)\b", texto(interior)):
                yield hallazgo(arbol, "ERR-BUCLE-INFINITO", nodo, "Bucle sin break ni return.", "media")
            continue
        if any(n.type in LLAMADAS for n in recorrer(prueba)):
            continue
        nombres = {texto(n) for n in recorrer(prueba) if n.type == "identifier"}
        if nombres and not _modifica(interior, nombres) and not _otro_puede_modificar(nodo, interior, nombres):
            yield hallazgo(arbol, "ERR-BUCLE-INFINITO", nodo,
                           f"El cuerpo nunca cambia {', '.join(sorted(nombres))}: no termina.", "media")


def _casos(arbol):
    """(sentencias del caso, siguiente caso) en Java, C++ y JavaScript."""
    for nodo in arbol.nodos("switch_block_statement_group", "case_statement", "switch_case"):
        siguiente = nodo.next_named_sibling
        while siguiente is not None and siguiente.type.endswith("comment"):
            siguiente = siguiente.next_named_sibling
        marca = nodo.child_by_field_name("value")
        propias = [h for h in hijos(nodo) if h.type != "switch_label" and h != marca]
        yield nodo, propias, siguiente


def _termina(sentencia: Node) -> bool:
    """La sentencia siempre sale del flujo (incluye if/else donde ambas ramas salen)."""
    if sentencia.type in BLOQUES:
        interiores = hijos(sentencia)
        return bool(interiores) and _termina(interiores[-1])
    if sentencia.type == "if_statement":
        si, no = sentencia.child_by_field_name("consequence"), sentencia.child_by_field_name("alternative")
        if no is not None and no.type == "else_clause":
            no = next(iter(hijos(no)), None)
        return si is not None and no is not None and _termina(si) and _termina(no)
    return sentencia.type in SALIDAS + ("yield_statement",)


@regla(*C_LIKE)
def caso_sin_break(arbol):
    if arbol.lenguaje == "csharp":
        return
    for nodo, propias, siguiente in _casos(arbol):
        if not propias or siguiente is None:
            continue
        hasta_el_siguiente = arbol.codigo.encode()[nodo.start_byte:siguiente.start_byte].decode(errors="replace")
        intencional = re.search(r"(?i)fall(s)?[ -]?through", hasta_el_siguiente)
        if not intencional and not _termina(propias[-1]) and "->" not in texto(nodo).split("\n")[0]:
            yield hallazgo(arbol, "ERR-FALLTHROUGH", nodo,
                           "El case no termina en break/return: continua en el siguiente.", "media")


@regla(*TODOS)
def modifica_coleccion_recorrida(arbol):
    for nodo in arbol.nodos("enhanced_for_statement", "foreach_statement", "for_range_loop",
                            "for_in_statement", "for_statement"):
        coleccion = texto(nodo.child_by_field_name("value") or nodo.child_by_field_name("right"))
        if not re.fullmatch(r"[A-Za-z_][\w.]*", coleccion):
            continue
        for llamada in recorrer(cuerpo(nodo) or nodo):
            if llamada.type in LLAMADAS:
                receptor, metodo = nombre_llamada(llamada)
                if receptor == coleccion and metodo in MUTADORES and not sale_del_flujo(cuerpo(nodo)):
                    yield hallazgo(arbol, "ERR-MODIFICA-ITERANDO", llamada,
                                   f"Se modifica '{coleccion}' mientras se recorre.")


@regla("java")
def equals_sin_hashcode(arbol):
    for clase in arbol.nodos("class_declaration"):
        metodos = {}
        for metodo in hijos(cuerpo(clase)):
            if metodo.type == "method_declaration":
                metodos[texto(metodo.child_by_field_name("name"))] = metodo
        parametros = {nombre: hijos(m.child_by_field_name("parameters")) for nombre, m in metodos.items()}
        if "hashCode" in metodos and parametros["hashCode"]:
            del metodos["hashCode"]  # hashCode(x) no redefine Object.hashCode()
        if "equals" in metodos and len(parametros["equals"]) != 1:
            del metodos["equals"]
        if ("equals" in metodos) != ("hashCode" in metodos):
            presente = "equals" if "equals" in metodos else "hashCode"
            if presente == "equals" and "Object" not in texto(metodos[presente].child_by_field_name("parameters")):
                continue
            yield hallazgo(arbol, "ERR-HASH-EQUALS", metodos[presente],
                           f"Se redefine {presente} sin su pareja: falla en HashMap y HashSet.")


@regla(*TODOS)
def return_en_finally(arbol):
    for nodo in arbol.nodos("finally_clause"):
        for interno in recorrer(nodo):
            if interno.type == "return_statement":
                yield hallazgo(arbol, "ERR-FINALLY-RETURN", interno,
                               "return dentro de finally oculta la excepción en curso.")


@regla("python")
def trampas_de_python(arbol):
    for nodo in arbol.nodos("default_parameter", "typed_default_parameter"):
        valor = nodo.child_by_field_name("value")
        if valor is not None and (valor.type in ("list", "dictionary", "set")
                                  or texto(valor) in ("list()", "dict()", "set()")):
            yield hallazgo(arbol, "ERR-ARG-MUTABLE", nodo,
                           "Valor por defecto mutable: se comparte entre llamadas.")
    for nodo in arbol.nodos("comparison_operator"):
        partes = hijos(nodo)
        if re.search(r"\bis\b", texto(nodo)) and any(p.type in ("string", "integer", "float") for p in partes):
            yield hallazgo(arbol, "ERR-IS-LITERAL", nodo, "'is' compara identidad, no valor; use ==.")
