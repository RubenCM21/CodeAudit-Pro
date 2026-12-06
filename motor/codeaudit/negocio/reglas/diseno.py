"""Acoplamiento, complejidad, duplicacion, capas y pruebas."""
from __future__ import annotations

import re

from ...infraestructura.sintaxis import Node, ancestros, hijos, linea, recorrer, texto
from .base import (BUCLES, CLASES, FUNCIONES, NUEVOS, TODOS, cuerpo, declaraciones,
                   funcion_de, hallazgo, regla, tipo_creado)

LIMITES = {"lineas_funcion": 50, "complejidad": 10, "anidamiento": 3, "parametros": 5,
           "lineas_clase": 300, "metodos_clase": 20, "importaciones": 15, "tipos": 20,
           "duplicado": 6}
DECISIONES = ("if_statement", "elif_clause", "conditional_expression", "ternary_expression",
              "catch_clause", "except_clause", "switch_block_statement_group", "switch_section",
              "case_statement", "switch_case") + BUCLES
ANIDAN = ("if_statement", "switch_statement", "switch_expression", "try_statement") + BUCLES


def _nombre(nodo: Node) -> str:
    directo = nodo.child_by_field_name("name") or nodo.child_by_field_name("declarator")
    return texto(directo).split("(")[0] or "(anonima)"


def complejidad(funcion: Node) -> int:
    total = 1
    for nodo in recorrer(funcion):
        if nodo.is_named and nodo.type in DECISIONES:
            total += 1
        elif not nodo.is_named and nodo.type in ("&&", "||", "and", "or"):
            total += 1
    return total


def profundidad(nodo: Node, nivel: int = 0) -> int:
    es_else_if = nodo.type == "if_statement" and nodo.parent is not None \
        and nodo.parent.type in ("if_statement", "else_clause")
    if nodo.type in ANIDAN and not es_else_if:
        nivel += 1
    return max([nivel] + [profundidad(h, nivel) for h in nodo.named_children if h.type not in FUNCIONES])


@regla(*TODOS)
def tamano_y_complejidad(arbol):
    limites = {**LIMITES, **arbol.limites}
    for funcion in arbol.nodos(*FUNCIONES):
        nombre = _nombre(funcion)
        largo = funcion.end_point[0] - funcion.start_point[0] + 1
        parametros = funcion.child_by_field_name("parameters")
        declarador = funcion.child_by_field_name("declarator")
        if parametros is None and declarador is not None:
            parametros = declarador.child_by_field_name("parameters")
        medidas = (
            ("MP-FUNCION-LARGA", largo, "lineas_funcion", "lineas"),
            ("MP-COMPLEJIDAD", complejidad(funcion), "complejidad", "de complejidad ciclomatica"),
            ("MP-ANIDAMIENTO", profundidad(funcion), "anidamiento", "niveles de anidamiento"),
            ("MP-PARAMETROS", len([p for p in hijos(parametros) if texto(p) not in ("self", "cls")]),
             "parametros", "parametros"),
        )
        for clave, valor, limite, unidad in medidas:
            if valor > limites[limite]:
                yield hallazgo(arbol, clave, funcion,
                               f"'{nombre}' tiene {valor} {unidad} (límite {limites[limite]}).")
    for clase in arbol.nodos(*CLASES):
        largo = clase.end_point[0] - clase.start_point[0] + 1
        metodos = [h for h in hijos(cuerpo(clase)) if h.type in FUNCIONES]
        if largo > limites["lineas_clase"] or len(metodos) > limites["metodos_clase"]:
            yield hallazgo(arbol, "MP-CLASE-GRANDE", clase,
                           f"'{_nombre(clase)}': {largo} lineas y {len(metodos)} métodos; hace demasiado.")


@regla(*TODOS)
def acoplamiento(arbol):
    importaciones = arbol.nodos("import_declaration", "import_statement", "import_from_statement",
                                "using_directive", "preproc_include")
    if len(importaciones) > LIMITES["importaciones"]:
        yield hallazgo(arbol, "MP-ACOPLA-IMPORTS", importaciones[0],
                       f"{len(importaciones)} importaciones: acoplamiento alto.", "media")
    basicos = {"String", "Integer", "Long", "Double", "Boolean", "Object", "List", "Map", "Set",
               "ArrayList", "HashMap", "Exception"}
    for clase in arbol.nodos(*CLASES):
        tipos = {texto(n) for n in recorrer(clase) if n.type == "type_identifier"} - basicos
        if len(tipos) > LIMITES["tipos"]:
            yield hallazgo(arbol, "MP-ACOPLA-TIPOS", clase,
                           f"La clase depende de {len(tipos)} tipos distintos.", "media")
    for nodo in arbol.nodos(*NUEVOS):
        creado = tipo_creado(nodo)
        if re.search(r"(Service|Repository|DAO|Dao|Gateway)$", creado) and any(
                a.type in CLASES for a in ancestros(nodo)) and not re.search(r"(?i)test|factory|main", arbol.ruta):
            yield hallazgo(arbol, "MP-SIN-INTERFAZ", nodo,
                           f"'new {creado}()' fija la implementación; reciba una interfaz por constructor.", "media")


def _lineas_normalizadas(arbol):
    omitir = {linea(c) for c in arbol.comentarios() if arbol.lineas[c.start_point[0]].strip() == texto(c).strip()}
    for numero, contenido in enumerate(arbol.lineas, 1):
        limpia = re.sub(r"\s+", " ", contenido).strip()
        trivial = len(limpia) < 5 or limpia.startswith(("import ", "from ", "using ", "#include", "*", "//", "/*", "@"))
        if numero not in omitir and not trivial:
            yield numero, limpia


@regla(*TODOS)
def codigo_duplicado(arbol):
    utiles = list(_lineas_normalizadas(arbol))
    ancho = LIMITES["duplicado"]
    vistos: dict[str, int] = {}
    cubierto = -1
    for i in range(len(utiles) - ancho + 1):
        bloque = "\n".join(texto_linea for _, texto_linea in utiles[i:i + ancho])
        primero = vistos.setdefault(bloque, i)
        if primero != i and i - primero >= ancho:
            if i > cubierto:
                yield hallazgo(arbol, "MP-DUPLICADO", utiles[i][0],
                               f"Bloque repetido (igual al de la línea {utiles[primero][0]}): aplique DRY.")
            cubierto = i + ancho - 1


@regla(*TODOS)
def numeros_magicos(arbol):
    permitidos = {"0", "1", "2", "7", "10", "12", "24", "60", "100", "1000", "0.0", "1.0", "-1"}
    vistos: set[str] = set()
    for nodo in arbol.nodos("decimal_integer_literal", "decimal_floating_point_literal", "number_literal",
                            "integer_literal", "real_literal", "number", "integer", "float"):
        valor = texto(nodo)
        padre = nodo.parent
        if valor.rstrip("LlFfDdMm") in permitidos or valor in vistos or funcion_de(nodo) is None:
            continue
        if padre.type in ("binary_expression", "binary_operator", "comparison_operator"):
            declaracion = arbol.lineas[nodo.start_point[0]]
            if not re.search(r"\b(const|final|constexpr)\b|^\s*[A-Z_]{3,}\s*=", declaracion):
                vistos.add(valor)
                yield hallazgo(arbol, "MP-NUMERO-MAGICO", nodo,
                               f"El número {valor} no tiene nombre: declárelo como constante.", "media")


def _alcance_corto(nombre: str, nodo) -> bool:
    """Una letra es aceptable en un alcance pequeno (15 lineas o menos)."""
    funcion = funcion_de(nodo)
    return len(nombre) == 1 and funcion is not None and funcion.end_point[0] - funcion.start_point[0] < 15


@regla(*TODOS)
def nombres(arbol):
    declarados = [(n, d) for n, _, _, d in declaraciones(arbol.raiz)]
    declarados += [(_nombre(f), f) for f in arbol.nodos("method_declaration", "function_definition",
                                                       "function_declaration")]
    vistos: set[str] = set()
    for nombre, nodo in declarados:
        pobre = re.fullmatch(r"(?i)(tmp|temp|aux|dato|data|val|var|obj|foo|bar|variable)\d*|[a-z]\d+|[abcdfghlopqrstuvw]", nombre)
        if pobre and nombre not in vistos and not _alcance_corto(nombre, nodo):
            vistos.add(nombre)
            yield hallazgo(arbol, "MP-NOMBRE-POBRE", nodo, f"'{nombre}' no dice que contiene.", "media")
    propios = {n for n, _ in declarados if not n.isupper() and not n.startswith("__")}
    serpiente = sorted(n for n in propios if re.search(r"[a-z]_[a-z]", n))
    camello = sorted(n for n in propios if re.match(r"[a-z]+[A-Z]", n))
    if len(serpiente) >= 2 and len(camello) >= 2:
        yield hallazgo(arbol, "MP-ESTILO-MIXTO", 1,
                       f"Se mezclan estilos de nombres: {serpiente[0]} y {camello[0]}.")
    con_tab = any(ln.startswith("\t") for ln in arbol.lineas)
    if con_tab and any(ln.startswith("    ") for ln in arbol.lineas):
        yield hallazgo(arbol, "MP-ESTILO-MIXTO", 1, "Sangría mezclada: tabuladores y espacios.")


@regla(*TODOS)
def decimales_para_dinero(arbol):
    dinero = re.compile(r"(?i)(monto|precio|saldo|importe|sueldo|salario|amount|price|balance|salary)")
    for nombre, tipo, _, nodo in declaraciones(arbol.raiz):
        if tipo in ("float", "double", "Float", "Double") and dinero.search(nombre):
            yield hallazgo(arbol, "MP-DINERO-DECIMAL", nodo,
                           f"'{nombre}' guarda dinero en {tipo}: use BigDecimal, decimal o céntimos enteros.")


@regla(*TODOS)
def capas_de_la_arquitectura(arbol):
    presentacion = re.compile(r"(Controller|Servlet|View|Form|Page|Window|ManagedBean|Bean)$")
    sql = re.compile(r"\b(select\s.+?\sfrom|insert\s+into|update\s+\w+\s+set|delete\s+from)\b|"
                     r"\b(createStatement|prepareStatement|SqlCommand|executeQuery|cursor\.execute)\b",
                     re.IGNORECASE | re.DOTALL)
    for clase in arbol.nodos(*CLASES):
        if not presentacion.search(_nombre(clase)):
            continue
        contenido = texto(clase)
        if sql.search(contenido):
            yield hallazgo(arbol, "MP-CAPAS-SQL", clase,
                           f"'{_nombre(clase)}' (presentacion) accede a la base de datos: muévalo a un Repository.")
        if re.search(r"\b\w+(Repository|DAO|Dao)\b", contenido):
            yield hallazgo(arbol, "MP-CAPAS-SALTO", clase,
                           f"'{_nombre(clase)}' usa la capa de datos sin pasar por un Service.", "media")


@regla(*TODOS)
def pruebas_sin_asercion(arbol):
    comprueba = re.compile(r"(?i)\b(assert\w*|expect\w*|verify\w*|fail|should\w*)\b|\.Verify|Assert\.")
    for funcion in arbol.nodos("method_declaration", "function_definition"):
        nombre = _nombre(funcion)
        anotada = re.search(r"@Test\b|\[(Test|Fact|TestMethod)\]", texto(funcion))
        parece = anotada or re.match(r"test[A-Z_]", nombre)
        interior = cuerpo(funcion)
        if parece and interior is not None and not comprueba.search(texto(interior)):
            yield hallazgo(arbol, "MP-PRUEBA-SIN-ASERCION", funcion,
                           f"La prueba '{nombre}' no comprueba ningun resultado.")
