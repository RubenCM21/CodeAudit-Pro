"""Reglas propias de cada lenguaje (Python, JavaScript/TypeScript, Java, C++ y C#)."""
from __future__ import annotations

import ast
import builtins
import re
import symtable

from ...infraestructura.sintaxis import ancestros, hijos, linea, recorrer, texto
from .base import (CADENAS, JS, LLAMADAS, TODOS, argumentos, declaraciones, funcion_de, hallazgo,
                   nombre_llamada, regla, tipos_declarados)

# --- JavaScript / TypeScript -------------------------------------------------


def operador_de(nodo) -> str:
    return next((h.type for h in nodo.children if not h.is_named), "")


@regla(*JS)
def igualdad_laxa(arbol):
    for nodo in arbol.nodos("binary_expression"):
        if operador_de(nodo) in ("==", "!=") and not any(h.type in ("null", "undefined") for h in hijos(nodo)):
            yield hallazgo(arbol, "MP-IGUALDAD-LAXA", nodo,
                           f"'{operador_de(nodo)}' convierte tipos antes de comparar: use '{operador_de(nodo)}='.")


@regla("typescript", "tsx")
def tipo_any(arbol):
    lineas = set()
    for nodo in arbol.nodos("predefined_type"):
        if texto(nodo) == "any" and linea(nodo) not in lineas:
            lineas.add(linea(nodo))
            yield hallazgo(arbol, "MP-TS-ANY", nodo, "'any' desactiva la comprobación de tipos: declare el tipo real.")


ASINCRONA = re.compile(r"^(?:(?:public|private|protected|static|override|export|default)\s+)*async\b")


@regla(*JS)
def promesa_sin_esperar(arbol):
    asincronas = {texto(n.child_by_field_name("name"))
                  for n in arbol.nodos("function_declaration", "method_definition")
                  if ASINCRONA.match(texto(n))}
    for nodo in arbol.nodos("expression_statement"):
        llamada = next(iter(hijos(nodo)), None)
        if llamada is None or llamada.type != "call_expression" or nodo.parent.type == "program":
            continue
        receptor, metodo = nombre_llamada(llamada)
        if (receptor in ("", "this") and (metodo == "fetch" or metodo in asincronas)) or receptor == "axios":
            yield hallazgo(arbol, "ERR-PROMESA-SIN-AWAIT", nodo,
                           f"La promesa de '{metodo}' no se espera ni se captura: el error se pierde y el orden "
                           "no está garantizado.")


@regla(*JS)
def declaracion_var(arbol):
    for nodo in arbol.nodos("variable_declaration"):
        yield hallazgo(arbol, "MP-VAR", nodo, "'var' tiene alcance de función y se eleva (hoisting).")


@regla(*JS)
def for_each_asincrono(arbol):
    for nodo in arbol.nodos("call_expression"):
        if nombre_llamada(nodo)[1] != "forEach":
            continue
        funcion = next(iter(argumentos(nodo)), None)
        if funcion is not None and any(h.type == "async" for h in funcion.children):
            yield hallazgo(arbol, "ERR-ASYNC-FOREACH", nodo,
                           "forEach no espera las funciones async: use for...of con await o Promise.all.")


@regla("java", "csharp", *JS)
def comparacion_con_nan(arbol):
    for nodo in arbol.nodos("binary_expression"):
        if operador_de(nodo) in ("==", "===", "!=", "!==") \
                and any(re.fullmatch(r"((Double|Float|Number|double|float)\.)?NaN", texto(h)) for h in hijos(nodo)):
            yield hallazgo(arbol, "ERR-NAN", nodo, "Comparar con NaN siempre da el mismo resultado: use isNaN.")


# --- C++ ---------------------------------------------------------------------


@regla("cpp")
def null_en_cpp(arbol):
    ruta = arbol.ruta.lower()
    if ruta.endswith(".c") or (ruta.endswith(".h")
                               and not re.search(r"\b(class|namespace|template)\b|std::", arbol.codigo)):
        return  # en C no existe nullptr
    vistas: set[int] = set()
    for nodo in arbol.nodos("null"):
        if texto(nodo) == "NULL" and linea(nodo) not in vistas:
            vistas.add(linea(nodo))
            yield hallazgo(arbol, "MP-NULL-CPP", nodo, "En C++ use nullptr: NULL es un entero disfrazado.")


# --- Java y C# ---------------------------------------------------------------

ENVOLTORIOS = {"Integer", "Long", "Double", "Float", "Short", "Byte", "Character", "BigInteger", "BigDecimal"}


@regla("java")
def referencias_numericas_con_igual(arbol):
    tipos = tipos_declarados(arbol)
    for nodo in arbol.nodos("binary_expression"):
        partes = hijos(nodo)
        if operador_de(nodo) in ("==", "!=") and len(partes) == 2 \
                and all(p.type == "identifier" and tipos.get(texto(p)) in ENVOLTORIOS for p in partes):
            yield hallazgo(arbol, "ERR-IGUAL-OBJETO", nodo,
                           "Se comparan referencias de objetos numéricos, no sus valores: use equals o compareTo.")


@regla("csharp")
def async_void(arbol):
    for metodo in arbol.nodos("method_declaration", "local_function_statement"):
        tipo = texto(metodo.child_by_field_name("returns") or metodo.child_by_field_name("type"))
        asincrono = any(texto(h) == "async" for h in metodo.children)
        parametros = texto(metodo.child_by_field_name("parameters"))
        if asincrono and tipo == "void" and "EventArgs" not in parametros:
            yield hallazgo(arbol, "MP-ASYNC-VOID", metodo,
                           "async void no permite esperar ni capturar errores: devuelva Task.")


# --- Python ------------------------------------------------------------------

PREDEFINIDOS = set(dir(builtins)) | {
    "__file__", "__name__", "__doc__", "__spec__", "__package__", "__path__", "__builtins__", "__loader__",
    "__module__", "__qualname__", "__class__", "__annotations__", "__cached__", "__dict__", "__debug__",
    "WindowsError", "reveal_type", "get_ipython", "display"}
PYTHON2 = {"unicode", "basestring", "xrange", "raw_input", "long", "unichr", "reduce", "execfile", "file"}


def _arbol_python(arbol):
    try:
        return ast.parse(arbol.codigo)
    except (SyntaxError, ValueError, RecursionError):
        return None


def _nombres_sin_definir(codigo: str) -> set[str]:
    definidos: set[str] = set()
    usados: set[str] = set()
    pendientes = [symtable.symtable(codigo, "codigo", "exec")]
    modulo = pendientes[0]
    while pendientes:
        tabla = pendientes.pop()
        pendientes.extend(tabla.get_children())
        for simbolo in tabla.get_symbols():
            nombre = simbolo.get_name()
            ligado = simbolo.is_assigned() or simbolo.is_imported() or simbolo.is_namespace() \
                or simbolo.is_parameter()
            if ligado and (tabla is modulo or simbolo.is_declared_global()):
                definidos.add(nombre)
            if simbolo.is_referenced() and (simbolo.is_global() or (tabla is modulo and not ligado)):
                usados.add(nombre)
    return usados - definidos - PREDEFINIDOS


@regla("python")
def nombres_sin_definir(arbol):
    modulo = _arbol_python(arbol)
    if modulo is None or re.search(r"(?m)^\s*from\s+\S+\s+import\s+\*|\b(globals|exec|eval)\s*\(|\bsys\.modules\b|"
                                   r"except\s+\(?\s*NameError", arbol.codigo):
        return  # los nombres pueden crearse en ejecucion
    faltan = _nombres_sin_definir(arbol.codigo)
    if re.search(r"sys\.version_info|\bPY2\b|\bis_py2\b|sys\.version\b", arbol.codigo):
        faltan -= PYTHON2  # ramas de compatibilidad que solo corren en Python 2
    if not faltan:
        return
    usos: dict[str, int] = {}
    for nodo in ast.walk(modulo):
        if isinstance(nodo, ast.Name) and isinstance(nodo.ctx, ast.Load) and nodo.id in faltan:
            usos[nodo.id] = min(nodo.lineno, usos.get(nodo.id, nodo.lineno))
    for nombre, numero in sorted(usos.items(), key=lambda par: par[1])[:10]:
        detalle = " (nombre de Python 2)" if nombre in PYTHON2 else ""
        yield hallazgo(arbol, "ERR-NOMBRE-INDEFINIDO", numero,
                       f"'{nombre}' no está definido ni importado en este archivo{detalle}.",
                       "media" if nombre in PYTHON2 else "alta")


@regla("python")
def definiciones_repetidas(arbol):
    modulo = _arbol_python(arbol)
    if modulo is None:
        return
    for cuerpo in [modulo.body] + [c.body for c in ast.walk(modulo) if isinstance(c, ast.ClassDef)]:
        vistas: dict[str, int] = {}
        for nodo in cuerpo:
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)) and not nodo.decorator_list \
                    and nodo.name != "_":
                if nodo.name in vistas:
                    yield hallazgo(arbol, "ERR-REDEFINICION", nodo.lineno,
                                   f"'{nodo.name}' reemplaza a la definición de la línea {vistas[nodo.name]}.")
                vistas[nodo.name] = nodo.lineno


@regla("python")
def assert_con_tupla(arbol):
    for nodo in arbol.nodos("assert_statement"):
        primero = next(iter(hijos(nodo)), None)
        if primero is not None and primero.type == "tuple" and len(hijos(primero)) >= 2:
            yield hallazgo(arbol, "ERR-ASSERT-TUPLA", nodo,
                           "assert sobre una tupla no vacía siempre es verdadero: quite los paréntesis.")


@regla("python")
def comparacion_con_none(arbol):
    for nodo in arbol.nodos("comparison_operator"):
        if operador_de(nodo) in ("==", "!=") and any(h.type == "none" for h in hijos(nodo)):
            yield hallazgo(arbol, "MP-COMPARA-NONE", nodo, "Compare con None usando 'is' o 'is not'.")


@regla("python")
def argumento_calculado_al_definir(arbol):
    modulo = _arbol_python(arbol)
    if modulo is None:
        return
    variables = re.compile(r"(datetime\.(datetime\.)?(now|utcnow|today)|date\.today|time\.time|uuid\.uuid4|uuid4|"
                           r"random\.\w+)$")
    for funcion in ast.walk(modulo):
        if not isinstance(funcion, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for valor in funcion.args.defaults + [d for d in funcion.args.kw_defaults if d is not None]:
            if isinstance(valor, ast.Call) and variables.search(ast.unparse(valor.func)):
                yield hallazgo(arbol, "ERR-ARG-CALCULADO", valor.lineno,
                               f"'{ast.unparse(valor)}' se evalúa una sola vez, al definir la función.")


BLOQUEANTES = re.compile(r"^(time\.sleep|requests\.(get|post|put|patch|delete|request)|urllib\.request\.urlopen|"
                         r"subprocess\.(run|call|check_output))$")


@regla("python")
def llamada_bloqueante_en_async(arbol):
    for nodo in arbol.nodos("call"):
        if not BLOQUEANTES.match(texto(nodo.child_by_field_name("function"))):
            continue
        funcion = funcion_de(nodo)
        if funcion is not None and any(h.type == "async" for h in funcion.children):
            yield hallazgo(arbol, "MP-BLOQUEO-ASYNC", nodo,
                           "Llamada bloqueante dentro de async: detiene todo el bucle de eventos.")


# --- Seguridad adicional -----------------------------------------------------

NOMBRE_SENSIBLE = re.compile(r"(?i)(token|secret|passw|contrasena|clave|otp\b|\bpin\b|session_?id|salt|nonce|"
                             r"codigo_?verificacion|reset_?code|api_?key)")
NOMBRE_DE_SECRETO = re.compile(NOMBRE_SENSIBLE.pattern + r"|remember_?me|csrf|sesion_?id|session_?key")
ALEATORIO_DEBIL = re.compile(r"\b(Math\.random|random\.(random|randint|randrange|choice|choices)|new\s+Random|rand)\s*\(")


@regla(*TODOS)
def aleatorio_predecible(arbol):
    parejas = [(nombre, valor, nodo) for nombre, _, valor, nodo in declaraciones(arbol.raiz)]
    parejas += [(texto(n.child_by_field_name("left")), n.child_by_field_name("right"), n)
                for n in arbol.nodos("assignment_expression")]
    vistas: set[int] = set()
    derivadas: set[tuple[int, str]] = set()  # variables que llevan un valor del generador debil, por funcion
    for nombre, valor, nodo in sorted(parejas, key=lambda p: p[2].start_byte):
        if valor is None:
            continue
        funcion = funcion_de(nodo)
        ambito = funcion.start_byte if funcion is not None else -1
        heredado = any((ambito, texto(n)) in derivadas for n in recorrer(valor) if n.type == "identifier")
        if not heredado and not ALEATORIO_DEBIL.search(texto(valor)):
            continue
        derivadas.add((ambito, nombre))
        if NOMBRE_DE_SECRETO.search(nombre) and linea(nodo) not in vistas:
            vistas.add(linea(nodo))
            yield hallazgo(arbol, "SEG-ALEATORIO", nodo,
                           f"'{nombre}' sale de un generador predecible: use uno criptográfico.")


@regla("python", "java", *JS)
def hash_rapido_para_claves(arbol):
    for nodo in arbol.nodos(*LLAMADAS):
        contenido = texto(nodo)
        funcion = nombre_llamada(nodo)
        rapido = (funcion[0] == "hashlib" and funcion[1] in ("sha256", "sha512", "sha224", "sha384")) \
            or (funcion[1] == "update" and "createHash(" in funcion[0]) \
            or (funcion[1] == "digest" and arbol.lenguaje == "java" and bool(argumentos(nodo)))
        if rapido and NOMBRE_SENSIBLE.search(" ".join(texto(a) for a in argumentos(nodo))) \
                and re.search(r"(?i)passw|contrasena|clave|pwd", contenido):
            yield hallazgo(arbol, "SEG-HASH-CLAVE", nodo,
                           "Un hash rápido no sirve para contraseñas: use bcrypt, scrypt, Argon2 o PBKDF2.")


@regla("python")
def inseguridades_python(arbol):
    for nodo in arbol.nodos("call"):
        receptor, metodo = nombre_llamada(nodo)
        contenido = texto(nodo)
        if receptor == "jwt" and metodo == "decode" \
                and re.search(r"verify\s*=\s*False|verify_signature[\"']\s*:\s*False", contenido):
            yield hallazgo(arbol, "SEG-JWT", nodo, "Se lee el token JWT sin verificar la firma.")
        if receptor == "tempfile" and metodo == "mktemp":
            yield hallazgo(arbol, "SEG-TEMPORAL", nodo, "tempfile.mktemp permite que otro cree el archivo antes.")
        if metodo == "chmod" and re.search(r"0o?[0-7]?7[0-7][67]\b|0o?[0-7]?[0-7][0-7][2367]\b", contenido):
            yield hallazgo(arbol, "SEG-PERMISOS", nodo, "Se da permiso de escritura a cualquier usuario.")
