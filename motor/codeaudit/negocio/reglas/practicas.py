"""Malas practicas: excepciones, registro, formato, encapsulamiento, codigo sin uso y comentarios."""
from __future__ import annotations

import re

from ...infraestructura.sintaxis import Node, ancestros, hijos, linea, recorrer, texto
from .base import (ASIGNACIONES, C_LIKE, CADENAS, JS, LLAMADAS, TODOS, argumentos,
                   cuerpo, declaraciones, dentro_de_bucle, funcion_de, hallazgo,
                   nombre_llamada, regla, sentencias, tipos_declarados, usos)

GENERICAS = {"Exception", "Throwable", "RuntimeException", "System.Exception", "BaseException",
             "ApplicationException", "java.lang.Exception"}
REGISTRO = re.compile(r"(?i)(^|\.)(log|logger|logging|_logger|Log)$")
NIVELES = {"trace", "debug", "info", "warn", "warning", "error", "fatal", "critical", "severe",
           "LogError", "LogInformation", "LogWarning", "LogDebug"}


def _capturas(arbol):
    """(nodo, tipo capturado, variable, bloque) para catch / except."""
    for nodo in arbol.nodos("catch_clause", "except_clause"):
        bloque = nodo.child_by_field_name("body") or next(
            (h for h in nodo.named_children if h.type in ("block", "compound_statement", "statement_block")), None)
        cabecera = nodo.text[: bloque.start_byte - nodo.start_byte].decode() if bloque else texto(nodo)
        cabecera = re.sub(r"^\s*(catch|except)\s*\*?", "", cabecera).strip().strip("():").strip()
        yield nodo, *_tipo_y_variable(arbol.lenguaje, cabecera), bloque


def _tipo_y_variable(lenguaje: str, cabecera: str) -> tuple[str, str]:
    if lenguaje == "python":
        tipo, _, variable = cabecera.partition(" as ")
        return tipo.strip(), variable.strip()
    if lenguaje in JS:
        return "", cabecera.split(":")[0].strip()
    partes = cabecera.replace("const ", "").replace("&", " ").replace("final ", "").split()
    if len(partes) >= 2:
        return " ".join(partes[:-1]), partes[-1]
    return cabecera, ""


@regla(*TODOS)
def captura_vacia_o_generica(arbol):
    for nodo, tipo, _, bloque in _capturas(arbol):
        vacio = all(s.type in ("pass_statement", "continue_statement") or texto(s) == "..."
                    for s in sentencias(bloque))
        if vacio:
            yield hallazgo(arbol, "MP-CATCH-VACIO", nodo, "Bloque catch vacío: oculta el error real.")
        generico = tipo in GENERICAS or tipo == "..." or (
            tipo == "" and arbol.lenguaje in ("python", "csharp"))
        if generico and not any(n.type in ("throw_statement", "raise_statement") for n in recorrer(nodo)):
            yield hallazgo(arbol, "MP-CATCH-GENERICO", nodo,
                           f"Se captura un error genérico ({tipo or 'todos'}) y no se relanza.", "media")


@regla("java", "csharp", "python", *JS)
def registro_sin_pila(arbol):
    for nodo, _, variable, bloque in _capturas(arbol):
        if not variable or bloque is None:
            continue
        contenido = texto(bloque)
        v = re.escape(variable)
        solo_mensaje = re.search(rf"\b{v}\??\.(getMessage|getLocalizedMessage)\(\)|\b{v}\??\.(Message|message)\b|"
                                 rf"str\(\s*{v}\s*\)|\bprint\([^)]*\{{?\b{v}\b", contenido)
        if arbol.lenguaje == "java":
            solo_mensaje = solo_mensaje or re.search(rf"System\.(out|err)\.print\w*\([^;]*\b{v}\b", contenido)
        con_pila = re.search(rf"printStackTrace|exc_info|logging\.exception|logger\.exception|traceback|"
                             rf"\.stack\b|StackTrace|\b{v}\.ToString\(\)|throw\b|raise\b|"
                             rf"(?i:log\w*)\.\w+\([^;]*,\s*{v}\s*\)|LogError\(\s*{v}\b|"
                             rf"console\.\w+\([^;]*\b{v}\s*[,)]", contenido)
        if solo_mensaje and not con_pila:
            yield hallazgo(arbol, "MP-LOG-SIN-PILA", nodo,
                           "Se registra solo el mensaje: se pierde la pila de errores.")


@regla("java", "csharp", "python", *JS)
def errores_genericos_y_relanzados(arbol):
    for nodo in arbol.nodos("throw_statement", "raise_statement"):
        contenido = texto(nodo)
        if re.match(r"(throw\s+new|raise)\s+(Exception|RuntimeException|Throwable|ApplicationException|BaseException)\b",
                    contenido):
            yield hallazgo(arbol, "MP-ERROR-GENERICO", nodo,
                           "Se lanza un error genérico: use una excepción que diga que fallo.")
        elif arbol.lenguaje in JS and re.match(r"throw\s*['\"`]", contenido):
            yield hallazgo(arbol, "MP-ERROR-GENERICO", nodo, "Se lanza un texto en vez de un Error (sin pila).")
    for _, _, variable, bloque in _capturas(arbol):
        if not variable or bloque is None or arbol.lenguaje == "python":
            continue
        for lanzado in (n for n in recorrer(bloque) if n.type == "throw_statement"):
            contenido = texto(lanzado)
            if arbol.lenguaje == "csharp" and re.match(rf"throw\s+{re.escape(variable)}\s*;", contenido):
                yield hallazgo(arbol, "MP-RELANZA-PIERDE", lanzado, "'throw ex;' reinicia la pila; use 'throw;'.")
            elif "new " in contenido and not re.search(rf"\b{re.escape(variable)}\b\s*[,)}}]", contenido):
                yield hallazgo(arbol, "MP-RELANZA-PIERDE", lanzado,
                               "Se lanza otra excepción sin la causa original.")


def _es_cadena(nodo: Node | None, tipos: dict[str, str]) -> bool:
    if nodo is None:
        return False
    if nodo.type in CADENAS:
        return True
    return tipos.get(texto(nodo), "").lower() in ("string", "str", "std::string")


@regla(*TODOS)
def concatenaciones(arbol):
    tipos = tipos_declarados(arbol)
    for nodo in arbol.nodos("assignment_expression", "augmented_assignment_expression", "augmented_assignment"):
        izquierda, derecha = nodo.child_by_field_name("left"), nodo.child_by_field_name("right")
        operador = texto(nodo.child_by_field_name("operator"))
        acumula = operador == "+=" or (operador in ("", "=") and texto(derecha).startswith(f"{texto(izquierda)} +"))
        if acumula and arbol.lenguaje != "cpp" and dentro_de_bucle(nodo) \
                and (_es_cadena(izquierda, tipos) or _es_cadena(derecha, tipos)):
            yield hallazgo(arbol, "MP-CONCAT-BUCLE", nodo,
                           "Concatenar texto en un bucle crea objetos en cada vuelta; use StringBuilder o join.")
    for nodo in arbol.nodos(*LLAMADAS):
        receptor, metodo = nombre_llamada(nodo)
        if metodo not in NIVELES or not REGISTRO.search(receptor):
            continue
        primero = next(iter(argumentos(nodo)), None)
        if primero is None:
            continue
        concatena = primero.type in ("binary_expression", "binary_operator") and '"' in texto(primero)
        interpola = any(h.type in ("interpolation", "template_substitution") for h in primero.named_children)
        if concatena or interpola:
            yield hallazgo(arbol, "MP-LOG-CONCAT", nodo,
                           "El mensaje se arma aunque el nivel este apagado; use parametros del logger.")


@regla(*C_LIKE)
def bloques_sin_llaves(arbol):
    bloques = ("block", "compound_statement", "statement_block")
    for nodo in arbol.nodos("if_statement", "for_statement", "while_statement", "enhanced_for_statement",
                            "foreach_statement", "for_range_loop", "for_in_statement"):
        es_if = nodo.type == "if_statement"
        objetivo = nodo.child_by_field_name("consequence" if es_if else "body")
        if objetivo is not None and objetivo.type not in bloques + (";", "empty_statement") and texto(objetivo) != ";":
            yield hallazgo(arbol, "MP-LLAVES", nodo, f"{texto(nodo).split('(')[0].strip()} sin llaves {{}}.")
        otro = nodo.child_by_field_name("alternative") if es_if else None
        if otro is not None and otro.type == "else_clause":
            otro = next(iter(hijos(otro)), None)
        if otro is not None and otro.type not in bloques + ("if_statement",):
            yield hallazgo(arbol, "MP-LLAVES", otro, "else sin llaves {}.")


def _booleano_devuelto(rama: Node | None) -> str:
    lista = sentencias(rama)
    if len(lista) != 1:
        return ""
    encontrado = re.fullmatch(r"(return|[\w.]+\s*=)\s*(true|false|True|False)\s*;?", texto(lista[0]).strip())
    return f"{encontrado.group(1).replace(' ', '')}|{encontrado.group(2).lower()}" if encontrado else ""


@regla(*TODOS)
def if_innecesario_y_booleanos(arbol):
    for nodo in arbol.nodos("if_statement"):
        otro = nodo.child_by_field_name("alternative") or nodo.next_named_sibling
        si = _booleano_devuelto(nodo.child_by_field_name("consequence"))
        no = _booleano_devuelto(otro)
        if si and no and si.split("|")[0] == no.split("|")[0] and si != no:
            yield hallazgo(arbol, "MP-IF-BOOLEANO", nodo, "Devuelva o asigne la condición directamente.")
    for nodo in arbol.nodos("binary_expression", "comparison_operator"):
        if re.search(r"(==|!=|===|!==)\s*(true|false|True|False)\b|^\s*(true|false|True|False)\s*(==|!=)", texto(nodo)) \
                and not any(h.type in ("binary_expression", "boolean_operator") for h in nodo.named_children):
            yield hallazgo(arbol, "MP-COMPARA-BOOLEANO", nodo, "Comparación innecesaria con true/false.")


@regla(*TODOS)
def asignaciones_de_nulo_y_reasignaciones(arbol):
    for nombre, _, valor, nodo in declaraciones(arbol.raiz):
        if valor is not None and texto(valor) in ("null", "nullptr", "NULL") and nodo.type != "assignment":
            yield hallazgo(arbol, "MP-ASIGNA-NULL", nodo, f"'{nombre}' se inicia en nulo.", "media")
    conteo: dict[tuple, list[Node]] = {}
    for nodo in arbol.nodos(*ASIGNACIONES):
        izquierda = nodo.child_by_field_name("left")
        derecha = nodo.child_by_field_name("right")
        simple = izquierda is not None and izquierda.type == "identifier"
        if arbol.lenguaje != "python" and simple and texto(derecha) in ("null", "nullptr", "NULL"):
            yield hallazgo(arbol, "MP-ASIGNA-NULL", nodo, f"Se asigna nulo a '{texto(izquierda)}'.", "media")
        ambito = funcion_de(nodo)
        if ambito is not None and izquierda.type == "identifier" and texto(nodo.child_by_field_name("operator")) in ("", "="):
            conteo.setdefault((ambito.start_byte, texto(izquierda)), []).append(nodo)
    for (_, nombre), lista in conteo.items():
        if len(lista) >= 5:
            yield hallazgo(arbol, "MP-REASIGNA", lista[4], f"'{nombre}' se reasigna {len(lista)} veces.", "media")


@regla("java", "python", "cpp")
def importaciones_comodin(arbol):
    for nodo in arbol.nodos("import_declaration"):
        if "*" in texto(nodo):
            yield hallazgo(arbol, "MP-IMPORT-COMODIN", nodo, "Importe solo las clases que usa.")
    for nodo in arbol.nodos("wildcard_import"):
        yield hallazgo(arbol, "MP-IMPORT-COMODIN", nodo, "'import *' oculta de donde sale cada nombre.")
    for nodo in arbol.nodos("using_declaration"):
        if texto(nodo).startswith("using namespace"):
            yield hallazgo(arbol, "MP-IMPORT-COMODIN", nodo, "'using namespace' trae todo el espacio de nombres.")


def _modificadores(nodo: Node) -> str:
    return " ".join(texto(h) for h in nodo.children if h.type in ("modifiers", "modifier"))


@regla("java", "csharp")
def campos_publicos(arbol):
    for nodo in arbol.nodos("field_declaration"):
        marcas = _modificadores(nodo)
        if "public" in marcas.split() and not re.search(r"\b(final|const|readonly)\b", marcas):
            yield hallazgo(arbol, "MP-CAMPO-PUBLICO", nodo, "Atributo público: rompe el encapsulamiento.")


@regla("cpp")
def atributos_publicos_cpp(arbol):
    for clase in arbol.nodos("class_specifier"):
        publico = False
        for nodo in hijos(cuerpo(clase)):
            if nodo.type == "access_specifier":
                publico = texto(nodo).startswith("public")
            elif publico and nodo.type == "field_declaration" and "const" not in texto(nodo) \
                    and "(" not in texto(nodo):
                yield hallazgo(arbol, "MP-CAMPO-PUBLICO", nodo, "Atributo público en una clase.")


MUTABLE = re.compile(r"(\[\]$|^(List|ArrayList|Map|HashMap|Set|HashSet|Date|Collection|Dictionary)\b)")


@regla("java", "csharp")
def referencias_internas_expuestas(arbol):
    for metodo in arbol.nodos("constructor_declaration", "method_declaration"):
        nombre = texto(metodo.child_by_field_name("name"))
        es_entrada = metodo.type == "constructor_declaration" or nombre.lower().startswith("set")
        mutables = {n for n, t, _, _ in declaraciones(metodo.child_by_field_name("parameters") or metodo)
                    if MUTABLE.search(t)}
        for nodo in recorrer(metodo):
            if es_entrada and nodo.type == "assignment_expression" \
                    and texto(nodo.child_by_field_name("right")) in mutables:
                yield hallazgo(arbol, "MP-PARAM-SIN-COPIA", nodo,
                               f"Se guarda el parámetro mutable '{texto(nodo.child_by_field_name('right'))}' sin copiarlo.")
    campos = {n: t for n, t, _, d in declaraciones(arbol.raiz) if d.parent and d.parent.type.startswith("field")}
    for nodo in arbol.nodos("return_statement"):
        devuelto = next(iter(hijos(nodo)), None)
        nombre = texto(devuelto).removeprefix("this.")
        if MUTABLE.search(campos.get(nombre, "")):
            yield hallazgo(arbol, "MP-DEVUELVE-INTERNO", nodo,
                           f"Se devuelve la coleccion interna '{nombre}': pueden modificarla desde fuera.", "media")


@regla("java", "csharp")
def constructores_sin_uso(arbol):
    for clase in arbol.nodos("class_declaration"):
        propios = [h for h in hijos(cuerpo(clase)) if h.type == "constructor_declaration"]
        for constructor in propios:
            vacio = not sentencias(cuerpo(constructor))
            sin_parametros = not hijos(constructor.child_by_field_name("parameters"))
            if vacio and sin_parametros and len(propios) == 1 and "private" not in _modificadores(constructor):
                yield hallazgo(arbol, "MP-CONSTRUCTOR-INUTIL", constructor,
                               "Constructor vacío que el compilador ya genera.")


@regla("java", "python", *JS)
def importaciones_sin_uso(arbol):
    identificadores = {texto(n) for n in arbol.nodos("identifier", "type_identifier", "jsx_identifier")
                       if not any(a.type.startswith("import") for a in ancestros(n))}
    for nodo in arbol.nodos("import_declaration", "import_statement", "import_from_statement"):
        contenido = texto(nodo)
        if "*" in contenido or "__future__" in contenido:
            continue
        if arbol.lenguaje == "python" and any(a.type in ("if_statement", "try_statement") for a in ancestros(nodo)):
            continue  # importaciones condicionales: suelen reexportarse por compatibilidad
        for nombre in _nombres_importados(arbol.lenguaje, contenido):
            if nombre not in identificadores and not re.search(rf"@{nombre}\b|\{{@link {nombre}", arbol.codigo) \
                    and not arbol.ruta.endswith("__init__.py"):
                yield hallazgo(arbol, "MP-IMPORT-SIN-USO", nodo, f"Se importa '{nombre}' y no se usa.", "media")


def _nombres_importados(lenguaje: str, contenido: str) -> list[str]:
    if lenguaje == "java":
        return [contenido.rstrip(";").split(".")[-1].strip()]
    if lenguaje == "python":
        lista = contenido.split("import", 1)[1].strip(" ()\n")
        return [p.split(" as ")[-1].strip().split(".")[0] for p in lista.split(",") if p.strip()]
    clausula = re.match(r"import\s+(type\s+)?(.*?)\s+from\b", contenido, re.DOTALL)
    if not clausula:
        return []
    piezas = re.split(r"[{},]", clausula.group(2))
    return [p.split(" as ")[-1].strip() for p in piezas if p.strip()]


@regla("java", "csharp", "cpp", "python", *JS)
def variables_y_metodos_sin_uso(arbol):
    for nombre, _, _, nodo in declaraciones(arbol.raiz):
        alcance = funcion_de(nodo)
        local = nodo.type in ("variable_declarator", "declaration", "assignment")
        if alcance is None or not local or nombre == "_" or _gestionado_o_miembro(nodo) or _es_guarda_raii(arbol, nodo):
            continue
        if len(usos(alcance, nombre)) == 1:
            yield hallazgo(arbol, "MP-VAR-SIN-USO", nodo, f"La variable '{nombre}' no se usa.", "media")
    for metodo in arbol.nodos("method_declaration"):
        if "private" not in _modificadores(metodo).split() or "@" in _modificadores(metodo):
            continue
        nombre = texto(metodo.child_by_field_name("name"))
        if len(re.findall(rf"\b{re.escape(nombre)}\b", arbol.codigo)) == 1:
            yield hallazgo(arbol, "MP-PRIVADO-SIN-USO", metodo, f"El método privado '{nombre}' no se usa.", "media")


PRIMITIVOS = {"int", "double", "float", "char", "bool", "long", "short", "unsigned", "string", "std::string"}


def _es_guarda_raii(arbol, nodo: Node) -> bool:
    """En C++ un objeto sin mas usos puede existir por su constructor o destructor."""
    if arbol.lenguaje != "cpp":
        return False
    declaracion = nodo if nodo.type == "declaration" else nodo.parent
    return texto(declaracion.child_by_field_name("type")) not in PRIMITIVOS


def _gestionado_o_miembro(nodo: Node) -> bool:
    return any(a.type in ("field_declaration", "resource_specification", "using_statement",
                          "field_declaration_list", "class_body", "global_statement")
               for a in (nodo.parent, nodo.parent.parent if nodo.parent else None) if a is not None)


@regla(*TODOS)
def comentarios(arbol):
    codigo = re.compile(r"(;\s*$|[{}]\s*$|^\s*(if|for|while|return|int|var|const|let|def|public|private|"
                        r"System\.out|Console\.|print|cout)\b.*[(=:;{])")
    anterior = -2
    for nodo in arbol.comentarios():
        limpio = re.sub(r"^(//+|#+|/\*+)|\*+/$", "", texto(nodo).strip()).strip()
        if re.search(r"\b(TODO|FIXME|HACK|XXX)\b", limpio):
            yield hallazgo(arbol, "MP-PENDIENTE", nodo, "Tarea pendiente sin resolver.")
        elif not texto(nodo).startswith("/**") and codigo.search(limpio):
            if linea(nodo) != anterior + 1:
                yield hallazgo(arbol, "MP-CODIGO-COMENTADO", nodo, "Código comentado: el historial ya lo guarda.", "media")
            anterior = linea(nodo)
        elif comentario_obvio(arbol, nodo, limpio):
            yield hallazgo(arbol, "MP-COMENTARIO-OBVIO", nodo, "El comentario solo repite lo que dice el código.", "media")


VACIAS = set("the and for this that with from into then each all new una uno los las del que para por con "
             "este esta cada si se".split())


def _palabras(contenido: str) -> set[str]:
    separado = re.sub(r"([a-z])([A-Z])", r"\1 \2", contenido).replace("_", " ")
    return {p.lower() for p in re.findall(r"[A-Za-zÁÉÍÓÚáéíóúñ]{3,}", separado)} - VACIAS


def comentario_obvio(arbol, nodo: Node, limpio: str) -> bool:
    siguiente = nodo.end_point[0] + 1
    if texto(nodo).startswith(("/**", "///", "/*!", "//!")) or siguiente >= len(arbol.lineas) or "\n" in limpio or arbol.lineas[nodo.start_point[0]].strip() != texto(nodo).strip():
        return False
    dichas, hechas = _palabras(limpio), _palabras(arbol.lineas[siguiente])
    return 2 <= len(dichas) <= 7 and len(dichas & hechas) / len(dichas) >= 0.6
