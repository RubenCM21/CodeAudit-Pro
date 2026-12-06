"""Genera una version corregida del codigo a partir de los hallazgos.

Cada arreglo es una edicion pequeña y localizada. Hay dos niveles:
  segura  -> no cambia lo que el programa hace en el uso normal.
  revisar -> corrige el defecto, y por eso cambia el comportamiento: una persona debe confirmarlo.
Despues de aplicar, el resultado se vuelve a auditar; el cambio que introduce un error nuevo se descarta.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable

from ..infraestructura.sintaxis import Arbol, Node, hijos, linea, recorrer, texto
from .reglas.base import (ASIGNACIONES, JS, LLAMADAS, argumentos, cuerpo, declaraciones, nombre_llamada,
                          sentencias, tipos_declarados)

SEGURA, REVISAR = "segura", "revisar"


@dataclass(frozen=True)
class Edicion:
    inicio: int  # bytes UTF-8
    fin: int
    nuevo: str


@dataclass(frozen=True)
class Cambio:
    regla: str
    linea: int
    nivel: str
    descripcion: str
    ediciones: tuple[Edicion, ...]


Arreglo = Callable[[Arbol, set[int]], Iterable[Cambio]]
ARREGLOS: dict[str, Arreglo] = {}


def arreglo(*claves: str):
    def envolver(funcion):
        for clave in claves:
            ARREGLOS[clave] = lambda arbol, lineas, f=funcion, c=clave: f(arbol, lineas, c)
        return funcion
    return envolver


def _cambio(clave: str, nodo: Node, nivel: str, descripcion: str, *ediciones: Edicion) -> Cambio:
    return Cambio(clave, linea(nodo), nivel, descripcion, ediciones)


def _reemplazar(nodo: Node, nuevo: str) -> Edicion:
    return Edicion(nodo.start_byte, nodo.end_byte, nuevo)


def _insertar(posicion: int, nuevo: str) -> Edicion:
    return Edicion(posicion, posicion, nuevo)


def _en_lineas(arbol: Arbol, lineas: set[int], *tipos: str) -> list[Node]:
    return [n for n in arbol.nodos(*tipos) if linea(n) in lineas]


def _sangria(arbol: Arbol, nodo: Node) -> str:
    fila = arbol.lineas[nodo.start_point[0]]
    return fila[: len(fila) - len(fila.lstrip())]


def _unidad(arbol: Arbol) -> str:
    if any(ln.startswith("\t") for ln in arbol.lineas):
        return "\t"
    espacios = [len(ln) - len(ln.lstrip(" ")) for ln in arbol.lineas if ln.startswith(" ") and ln.strip()]
    return " " * (min(espacios) if espacios and min(espacios) in (2, 4) else 4)


def _operador(nodo: Node) -> Node | None:
    return next((h for h in nodo.children if not h.is_named), None)


# --- formato y estilo --------------------------------------------------------

@arreglo("MP-LLAVES")
def poner_llaves(arbol, lineas, clave):
    tipos = ("if_statement", "for_statement", "while_statement", "enhanced_for_statement",
             "foreach_statement", "for_range_loop", "for_in_statement")
    unidad = _unidad(arbol)
    datos = arbol.codigo.encode("utf-8")
    for nodo in arbol.nodos(*tipos):
        campos = ["consequence" if nodo.type == "if_statement" else "body"]
        if nodo.type == "if_statement":
            campos.append("alternative")
        for campo in campos:
            destino = nodo.child_by_field_name(campo)
            if destino is not None and destino.type in ("else_clause", "else_statement"):
                destino = next(iter(hijos(destino)), None)
            if destino is None or destino.type in ("block", "compound_statement", "statement_block",
                                                   "if_statement", "empty_statement"):
                continue
            if linea(nodo) not in lineas and linea(destino) not in lineas and destino.start_point[0] not in lineas:
                continue
            anterior = destino.start_byte  # fin de la cabecera, sin los espacios previos al cuerpo
            while anterior > 0 and datos[anterior - 1:anterior].isspace():
                anterior -= 1
            if any(c.end_byte == anterior for c in arbol.comentarios()):
                continue
            margen = _sangria(arbol, nodo)
            nuevo = " {\n" + margen + unidad + texto(destino) + "\n" + margen + "}"
            yield _cambio(clave, destino, SEGURA, "Se delimita el cuerpo con llaves.",
                          Edicion(anterior, destino.end_byte, nuevo))


@arreglo("MP-COMPARA-NONE")
def comparar_con_is(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "comparison_operator"):
        operador = _operador(nodo)
        if operador is not None and operador.type in ("==", "!=") and any(h.type == "none" for h in hijos(nodo)):
            nuevo = "is" if operador.type == "==" else "is not"
            # En estas bibliotecas "== None" se redefine y significa otra cosa.
            nivel = REVISAR if re.search(r"\b(sqlalchemy|numpy|pandas|peewee|django|polars)\b", arbol.codigo) else SEGURA
            yield _cambio(clave, nodo, nivel, f"Se compara con None usando '{nuevo}'.", _reemplazar(operador, nuevo))


@arreglo("MP-COMPARA-BOOLEANO")
def quitar_comparacion_booleana(arbol, lineas, clave):
    if arbol.lenguaje not in ("java", "csharp", "cpp"):
        return
    for nodo in _en_lineas(arbol, lineas, "binary_expression"):
        partes, operador = hijos(nodo), _operador(nodo)
        if len(partes) != 2 or operador is None or operador.type not in ("==", "!="):
            continue
        literal = next((p for p in partes if texto(p) in ("true", "false")), None)
        if literal is None:
            continue
        otro = partes[1] if literal is partes[0] else partes[0]
        negar = (texto(literal) == "false") == (operador.type == "==")
        base = texto(otro)
        if negar:
            base = "!" + (base if re.fullmatch(r"[\w.]+(\(\))?", base) else f"({base})")
        if arbol.lenguaje == "csharp" and ("?." in texto(otro)
                                           or re.search(rf"\bbool\?\s+{re.escape(texto(otro))}\b", arbol.codigo)):
            continue  # con bool? la comparacion es necesaria
        # Solo Java garantiza que el otro operando es booleano.
        yield _cambio(clave, nodo, SEGURA if arbol.lenguaje == "java" else REVISAR, "Se usa el booleano directamente.", _reemplazar(nodo, base))


def _booleano(nodo: Node | None) -> str:
    unicas = sentencias(nodo)
    if len(unicas) != 1 or unicas[0].type != "return_statement":
        return ""
    valor = next(iter(hijos(unicas[0])), None)
    return texto(valor) if valor is not None and texto(valor) in ("true", "false") else ""


@arreglo("MP-IF-BOOLEANO")
def devolver_condicion(arbol, lineas, clave):
    if arbol.lenguaje not in ("java", "csharp", "cpp"):
        return
    for nodo in _en_lineas(arbol, lineas, "if_statement"):
        condicion = nodo.child_by_field_name("condition")
        si = _booleano(nodo.child_by_field_name("consequence"))
        otro = nodo.child_by_field_name("alternative")
        siguiente = otro if otro is not None else nodo.next_named_sibling
        no = _booleano(siguiente)
        if condicion is None or not si or not no or si == no:
            continue
        expresion = texto(condicion).strip()
        while expresion.startswith("(") and expresion.endswith(")"):
            expresion = expresion[1:-1].strip()
        if si == "false":
            expresion = f"!({expresion})"
        fin = siguiente.end_byte if otro is None else nodo.end_byte
        yield _cambio(clave, nodo, SEGURA if arbol.lenguaje == "java" else REVISAR,
                      "Se devuelve la condición en lugar de un if.",
                      Edicion(nodo.start_byte, fin, f"return {expresion};"))


@arreglo("MP-NULL-CPP")
def usar_nullptr(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "null"):
        if texto(nodo) == "NULL":
            yield _cambio(clave, nodo, SEGURA, "NULL se reemplaza por nullptr.", _reemplazar(nodo, "nullptr"))


def _linea_completa(arbol: Arbol, numero: int) -> Edicion:
    previas = "".join(ln + "\n" for ln in arbol.lineas[: numero - 1])
    inicio = len(previas.encode("utf-8"))
    return Edicion(inicio, min(inicio + len((arbol.lineas[numero - 1] + "\n").encode("utf-8")),
                               len(arbol.codigo.encode("utf-8"))), "")


@arreglo("MP-COMENTARIO-OBVIO", "MP-CODIGO-COMENTADO")
def quitar_comentario(arbol, lineas, clave):
    nivel = SEGURA if clave == "MP-COMENTARIO-OBVIO" else REVISAR
    for nodo in arbol.comentarios():
        numero = linea(nodo)
        if numero in lineas and arbol.lineas[numero - 1].strip() == texto(nodo).strip():
            yield _cambio(clave, nodo, nivel, "Se elimina el comentario que no aporta.", _linea_completa(arbol, numero))


@arreglo("MP-IMPORT-SIN-USO")
def quitar_importacion(arbol, lineas, clave):
    for numero in sorted(lineas):
        fila = arbol.lineas[numero - 1].strip()
        if re.fullmatch(r"import\s+[\w.]+(\s+as\s+\w+)?|from\s+[\w.]+\s+import\s+\w+(\s+as\s+\w+)?|"
                        r"import\s+(static\s+)?[\w.]+;|using\s+[\w.]+;", fila):
            # En Python y C# una importacion puede tener efectos o aportar metodos de extension.
            yield Cambio(clave, numero, SEGURA if arbol.lenguaje == "java" else REVISAR,
                         "Se elimina la importación que no se usa.",
                         (_linea_completa(arbol, numero),))


def _admite_let(arbol: Arbol, declaracion: Node) -> bool:
    """let no admite redeclarar, usar antes ni salir del bloque: en esos casos no se toca."""
    bloque = declaracion.parent
    for variable in hijos(declaracion):
        nombre = texto(variable.child_by_field_name("name"))
        usos = [n for n in arbol.nodos("identifier", "shorthand_property_identifier") if texto(n) == nombre]
        declaradas = [n for n in arbol.nodos("variable_declarator") if texto(n.child_by_field_name("name")) == nombre]
        if len(declaradas) > 1 or any(n.start_byte < declaracion.start_byte or n.end_byte > bloque.end_byte
                                      for n in usos):
            return False
    return True


@arreglo("MP-VAR")
def var_por_let(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "variable_declaration"):
        palabra = next((h for h in nodo.children if h.type == "var"), None)
        if palabra is not None and _admite_let(arbol, nodo):
            yield _cambio(clave, nodo, REVISAR, "var pasa a let (revise usos antes de declarar).",
                          _reemplazar(palabra, "let"))


@arreglo("MP-IGUALDAD-LAXA")
def igualdad_estricta(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "binary_expression"):
        operador = _operador(nodo)
        if operador is not None and operador.type in ("==", "!=") \
                and not any(h.type in ("null", "undefined") for h in hijos(nodo)):
            yield _cambio(clave, nodo, REVISAR, "Comparación estricta.", _reemplazar(operador, operador.type + "="))


# --- logica ------------------------------------------------------------------

@arreglo("ERR-ARG-MUTABLE")
def argumento_mutable(arbol, lineas, clave):
    unidad = _unidad(arbol)
    for funcion in arbol.nodos("function_definition"):
        bloque = funcion.child_by_field_name("body")
        cuerpo_funcion = hijos(bloque)
        if not cuerpo_funcion or linea(cuerpo_funcion[0]) == linea(funcion):
            continue
        malos = []
        for parametro in hijos(funcion.child_by_field_name("parameters")):
            valor = parametro.child_by_field_name("value")
            if valor is not None and linea(parametro) in lineas \
                    and re.match(r"^(\[|\{|list\(|dict\(|set\()", texto(valor)):
                nombre = parametro.child_by_field_name("name") or next(iter(hijos(parametro)), None)
                malos.append((parametro, texto(nombre), valor))
        if not malos:
            continue
        primero = cuerpo_funcion[0]
        if texto(primero).lstrip("rRbB").startswith(('"""', "'''")) and len(cuerpo_funcion) > 1:
            primero = cuerpo_funcion[1]
        margen = _sangria(arbol, primero)
        guardas = "".join(f"if {n} is None:\n{margen}{unidad}{n} = {texto(v)}\n{margen}" for _, n, v in malos)
        ediciones = [_reemplazar(v, "None") for _, _, v in malos] + [_insertar(primero.start_byte, guardas)]
        yield _cambio(clave, malos[0][0], REVISAR, "El valor por defecto se crea en cada llamada.", *ediciones)


@arreglo("ERR-IS-LITERAL")
def is_por_igual(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "comparison_operator"):
        operadores = [h for h in nodo.children if h.type in ("is", "is not")]
        for op in operadores:
            nuevo = "==" if op.type == "is" else "!="
            yield _cambio(clave, nodo, REVISAR, "Los literales se comparan por valor.", _reemplazar(op, nuevo))


@arreglo("ERR-IGUAL-CADENA", "ERR-IGUAL-OBJETO")
def comparar_contenido(arbol, lineas, clave):
    if arbol.lenguaje != "java":
        return
    for nodo in _en_lineas(arbol, lineas, "binary_expression"):
        partes, operador = hijos(nodo), _operador(nodo)
        if len(partes) != 2 or operador is None or operador.type not in ("==", "!="):
            continue
        izquierda, derecha = texto(partes[0]), texto(partes[1])
        if derecha.startswith('"'):
            nuevo = f"{derecha}.equals({izquierda})"
        elif izquierda.startswith('"'):
            nuevo = f"{izquierda}.equals({derecha})"
        else:
            nuevo = f"java.util.Objects.equals({izquierda}, {derecha})"
        if operador.type == "!=":
            nuevo = "!" + nuevo
        yield _cambio(clave, nodo, REVISAR, "Se compara el contenido, no la referencia.", _reemplazar(nodo, nuevo))


@arreglo("ERR-RETORNO-IGNORADO")
def asignar_resultado(arbol, lineas, clave):
    for sentencia in _en_lineas(arbol, lineas, "expression_statement"):
        llamada = next(iter(hijos(sentencia)), None)
        if llamada is None or llamada.type not in LLAMADAS:
            continue
        receptor = nombre_llamada(llamada)[0]
        constante = re.search(rf"\b(const|final|readonly)\s+([\w<>\[\]]+\s+)?{re.escape(receptor or '_')}\b",
                              arbol.codigo)
        if re.fullmatch(r"[A-Za-z_]\w*", receptor or "") and not constante:
            yield _cambio(clave, sentencia, REVISAR, f"El resultado se guarda de nuevo en '{receptor}'.",
                          _insertar(llamada.start_byte, f"{receptor} = "))


@arreglo("ERR-PUNTOYCOMA")
def quitar_punto_y_coma(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "if_statement", "for_statement", "while_statement"):
        destino = nodo.child_by_field_name("consequence" if nodo.type == "if_statement" else "body")
        if destino is not None and texto(destino) == ";":
            yield _cambio(clave, nodo, REVISAR, "Se quita el ';' que dejaba el cuerpo vacío.", _reemplazar(destino, ""))


@arreglo("ERR-ASIGNA-CONDICION")
def comparar_en_condicion(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "assignment_expression"):
        operador = _operador(nodo)
        if operador is not None and operador.type == "=" and nodo.parent is not None \
                and nodo.parent.type in ("parenthesized_expression", "condition_clause", "if_statement"):
            nuevo = "===" if arbol.lenguaje in JS else "=="
            yield _cambio(clave, nodo, REVISAR, "Se compara en lugar de asignar.", _reemplazar(operador, nuevo))


@arreglo("ERR-LIMITE")
def limite_estricto(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "binary_expression", "binary_operator", "comparison_operator"):
        operador = _operador(nodo)
        if operador is not None and operador.type == "<=" \
                and re.search(r"\.(length|size\(\)|Count|Length)\b", texto(nodo)):
            yield _cambio(clave, nodo, REVISAR, "El índice no debe llegar al tamaño.", _reemplazar(operador, "<"))


@arreglo("ERR-DIV-ENTERA", "ERR-DESBORDE")
def ampliar_tipo(arbol, lineas, clave):
    if arbol.lenguaje not in ("java", "csharp", "cpp"):
        return
    tipo, signos = ("double", ("/",)) if clave == "ERR-DIV-ENTERA" else ("long", ("*", "+"))
    hechas: set[int] = set()
    for nodo in _en_lineas(arbol, lineas, "binary_expression"):
        operador = _operador(nodo)
        if operador is not None and operador.type in signos and linea(nodo) not in hechas:
            hechas.add(linea(nodo))
            izquierda = hijos(nodo)[0]
            yield _cambio(clave, nodo, REVISAR, f"Se convierte a {tipo} antes de operar.",
                          _insertar(izquierda.start_byte, f"({tipo}) "))


@arreglo("SEG-FORMATO")
def fijar_formato(arbol, lineas, clave):
    posicion = {"printf": 0, "fprintf": 1, "snprintf": 2, "syslog": 1}
    for nodo in _en_lineas(arbol, lineas, "call_expression"):
        metodo = nombre_llamada(nodo)[1]
        lista = argumentos(nodo)
        if metodo in posicion and len(lista) > posicion[metodo]:
            dato = lista[posicion[metodo]]
            if dato.type in ("identifier", "field_expression", "subscript_expression"):
                yield _cambio(clave, nodo, REVISAR, "El dato se imprime con un formato fijo.",
                              _insertar(dato.start_byte, '"%s", '))


@arreglo("ERR-PROMESA-SIN-AWAIT")
def esperar_promesa(arbol, lineas, clave):
    funciones = ("function_declaration", "method_definition", "arrow_function", "function_expression")
    for nodo in _en_lineas(arbol, lineas, "call_expression"):
        if nodo.parent.type != "expression_statement":
            continue
        funcion = nodo.parent.parent
        while funcion is not None and funcion.type not in funciones:
            funcion = funcion.parent
        if funcion is not None and any(h.type == "async" for h in funcion.children):
            yield _cambio(clave, nodo, REVISAR, "Se espera la promesa con await.",
                          _insertar(nodo.start_byte, "await "))


@arreglo("ERR-NAN")
def usar_es_nan(arbol, lineas, clave):
    funcion = {"java": "Double.isNaN", "csharp": "double.IsNaN"}.get(arbol.lenguaje, "Number.isNaN")
    for nodo in _en_lineas(arbol, lineas, "binary_expression"):
        partes, operador = hijos(nodo), _operador(nodo)
        if len(partes) != 2 or operador is None:
            continue
        otro = partes[1] if texto(partes[0]).endswith("NaN") else partes[0]
        nuevo = ("!" if operador.type.startswith("!") else "") + f"{funcion}({texto(otro)})"
        yield _cambio(clave, nodo, REVISAR, "Se comprueba NaN con la función adecuada.", _reemplazar(nodo, nuevo))


@arreglo("ERR-ASSERT-TUPLA")
def quitar_parentesis_assert(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "assert_statement"):
        tupla = next(iter(hijos(nodo)), None)
        if tupla is not None and tupla.type == "tuple":
            yield _cambio(clave, nodo, REVISAR, "assert vuelve a evaluar la condición.",
                          _reemplazar(tupla, ", ".join(texto(h) for h in hijos(tupla))))


@arreglo("ERR-FALLTHROUGH")
def agregar_break(arbol, lineas, clave):
    for caso in _en_lineas(arbol, lineas, "switch_block_statement_group", "case_statement", "switch_case",
                           "switch_section"):
        propias = [h for h in hijos(caso) if h.type.endswith("statement")]
        if propias:
            ultima = propias[-1]
            separador = " " if ultima.start_point[0] == caso.start_point[0] else "\n" + _sangria(arbol, ultima)
            yield _cambio(clave, caso, REVISAR, "Se evita caer en el caso siguiente.",
                          _insertar(ultima.end_byte, separador + "break;"))


@arreglo("ERR-MEM-DELETE")
def delete_correcto(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "delete_expression"):
        objetivo = hijos(nodo)[-1] if hijos(nodo) else None
        if objetivo is None:
            continue
        nuevo = f"delete {texto(objetivo)}" if "[" in texto(nodo) else f"delete[] {texto(objetivo)}"
        yield _cambio(clave, nodo, REVISAR, "delete debe corresponder a la forma de new.", _reemplazar(nodo, nuevo))


@arreglo("MP-HTTP-SIN-TIMEOUT")
def agregar_timeout(arbol, lineas, clave):
    if arbol.lenguaje != "python":
        return
    for nodo in _en_lineas(arbol, lineas, "call"):
        if nombre_llamada(nodo)[0] != "requests" or "timeout" in texto(nodo):
            continue
        lista = nodo.child_by_field_name("arguments")
        coma = ", " if hijos(lista) and not texto(lista)[:-1].rstrip().endswith(",") else ""
        yield _cambio(clave, nodo, REVISAR, "La petición deja de esperar para siempre (falla a los 10 s).",
                      _insertar(lista.end_byte - 1, coma + "timeout=10"))


# --- excepciones -------------------------------------------------------------

def _importar(arbol: Arbol, modulo: str) -> list[Edicion]:
    """Python: agrega 'import modulo' despues de la cabecera si todavia no esta."""
    if re.search(rf"(?m)^\s*import\s+([\w.]+\s*,\s*)*{modulo}\b", arbol.codigo):
        return []
    posicion, nuevo = None, f"import {modulo}\n"
    for sentencia in hijos(arbol.raiz):
        es_cabecera = sentencia.type in ("import_statement", "import_from_statement", "future_import_statement") \
            or texto(sentencia).startswith(('"""', "'''"))
        if not es_cabecera:
            break
        posicion = sentencia.end_byte + 1  # justo despues de la ultima linea de la cabecera
    if posicion is None:
        primera = next(iter(hijos(arbol.raiz)), None)
        posicion = primera.start_byte if primera is not None else 0
        nuevo += "\n\n"
    return [_insertar(min(posicion, len(arbol.codigo.encode())), nuevo)]


@arreglo("MP-CATCH-VACIO")
def registrar_error(arbol, lineas, clave):
    importado = False
    for nodo in _en_lineas(arbol, lineas, "catch_clause", "except_clause"):
        if arbol.lenguaje == "python":
            bloque = next((h for h in nodo.named_children if h.type == "block"), None)
            vacias = hijos(bloque)
            if len(vacias) != 1 or vacias[0].type != "pass_statement":
                continue
            ediciones = [_reemplazar(vacias[0], 'logging.exception("Error no controlado")')]
            if re.match(r"except\s*:", texto(nodo)):
                inicio = nodo.start_byte
                ediciones.append(Edicion(inicio, inicio + len("except"), "except Exception"))
            if not importado:
                ediciones += _importar(arbol, "logging")
                importado = True
            yield _cambio(clave, nodo, REVISAR, "El error queda registrado.", *ediciones)
            continue
        bloque = nodo.child_by_field_name("body") or next(
            (h for h in nodo.named_children if h.type in ("block", "compound_statement", "statement_block")), None)
        if bloque is None or hijos(bloque):
            continue
        cabecera = arbol.codigo.encode()[nodo.start_byte:bloque.start_byte].decode()
        nombre = re.search(r"([A-Za-z_]\w*)\s*\)\s*$", cabecera)
        variable = nombre.group(1) if nombre else ""
        sentencia = {
            "java": f'java.util.logging.Logger.getGlobal().log(java.util.logging.Level.WARNING, '
                    f'"Error no controlado", {variable});',
            "csharp": f"System.Console.Error.WriteLine({variable});",
            "cpp": 'std::cerr << "Error no controlado\\n";',
        }.get(arbol.lenguaje, f'console.error("Error no controlado", {variable});')
        if not variable and arbol.lenguaje in ("java", "csharp") + JS:
            continue
        margen = _sangria(arbol, nodo)
        yield _cambio(clave, nodo, REVISAR, "El error queda registrado.",
                      _reemplazar(bloque, "{\n" + margen + _unidad(arbol) + sentencia + "\n" + margen + "}"))


# --- seguridad ---------------------------------------------------------------

LECTURA_ENTORNO = {"python": 'os.environ["{n}"]', "java": 'System.getenv("{n}")',
                   "csharp": 'System.Environment.GetEnvironmentVariable("{n}")', "cpp": 'std::getenv("{n}")'}


@arreglo("SEG-SECRETO")
def secreto_a_entorno(arbol, lineas, clave):
    importado = False
    for nombre, _, valor, nodo in declaraciones(arbol.raiz):
        if linea(nodo) not in lineas or valor is None or not texto(valor).lstrip("rbfu@$").startswith(('"', "'", "`")):
            continue
        variable = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", nombre).upper()
        plantilla = LECTURA_ENTORNO.get(arbol.lenguaje, "process.env.{n}")
        ediciones = [_reemplazar(valor, plantilla.format(n=variable))]
        if arbol.lenguaje == "python" and not importado:
            ediciones += _importar(arbol, "os")
            importado = True
        yield _cambio(clave, nodo, REVISAR,
                      f"La credencial se lee de la variable de entorno {variable}. Además, cámbiela: ya quedó expuesta.",
                      *ediciones)


@arreglo("SEG-TLS")
def verificar_certificado(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "keyword_argument"):
        if re.fullmatch(r"verify\s*=\s*False", texto(nodo)):
            lista = nodo.parent
            posicion = next(i for i, h in enumerate(lista.children) if h.start_byte == nodo.start_byte)
            anterior = lista.children[posicion - 1]
            inicio = anterior.start_byte if anterior.type == "," else nodo.start_byte
            yield _cambio(clave, nodo, REVISAR, "Se vuelve a verificar el certificado.",
                          Edicion(inicio, nodo.end_byte, ""))


@arreglo("SEG-DESERIAL")
def yaml_seguro(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "call"):
        if nombre_llamada(nodo) == ("yaml", "load") and len(argumentos(nodo)) == 1:
            funcion = nodo.child_by_field_name("function")
            yield _cambio(clave, nodo, REVISAR, "Se usa el cargador seguro de YAML.",
                          _reemplazar(funcion, "yaml.safe_load"))


@arreglo("SEG-CRIPTO")
def algoritmo_fuerte(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, *LLAMADAS):
        funcion = nodo.child_by_field_name("function")
        if funcion is not None and re.fullmatch(r"hashlib\.(md5|sha1)", texto(funcion)):
            yield _cambio(clave, nodo, REVISAR, "Se usa SHA-256 (los valores guardados cambiarán).",
                          _reemplazar(funcion, "hashlib.sha256"))
        for arg in argumentos(nodo):
            if nombre_llamada(nodo)[1] == "getInstance" and re.fullmatch(r'"(MD5|SHA-?1)"', texto(arg)):
                yield _cambio(clave, nodo, REVISAR, "Se usa SHA-256 (los valores guardados cambiarán).",
                              _reemplazar(arg, '"SHA-256"'))


@arreglo("SEG-XSS")
def texto_sin_html(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "assignment_expression"):
        destino = nodo.child_by_field_name("left")
        if texto(destino).endswith(".innerHTML") and "<" not in texto(nodo.child_by_field_name("right")):
            yield _cambio(clave, nodo, REVISAR, "El valor se inserta como texto, no como HTML.",
                          _reemplazar(destino, texto(destino)[: -len("innerHTML")] + "textContent"))


@arreglo("SEG-BUFFER")
def lectura_acotada(arbol, lineas, clave):
    arreglos = set(re.findall(r"\bchar\s+(\w+)\s*\[", arbol.codigo))
    for nodo in _en_lineas(arbol, lineas, "call_expression"):
        nombre, args = nombre_llamada(nodo)[1], argumentos(nodo)
        if not args or texto(args[0]) not in arreglos:
            continue
        destino = texto(args[0])
        if nombre == "gets":
            nuevo = f"fgets({destino}, sizeof({destino}), stdin)"
        elif nombre == "strcpy" and len(args) == 2:
            nuevo = f'snprintf({destino}, sizeof({destino}), "%s", {texto(args[1])})'
        else:
            continue
        yield _cambio(clave, nodo, REVISAR, "La copia respeta el tamaño del destino.", _reemplazar(nodo, nuevo))


@arreglo("SEG-ALEATORIO")
def aleatorio_seguro(arbol, lineas, clave):
    for nodo in _en_lineas(arbol, lineas, "object_creation_expression"):
        if arbol.lenguaje == "java" and texto(nodo) == "new Random()":
            yield _cambio(clave, nodo, REVISAR, "Se usa un generador criptográfico.",
                          _reemplazar(nodo, "new java.security.SecureRandom()"))
    for nodo in _en_lineas(arbol, lineas, "call"):
        if texto(nodo.child_by_field_name("function")) == "random.choice":
            yield _cambio(clave, nodo, REVISAR, "Se usa un generador criptográfico.",
                          _reemplazar(nodo.child_by_field_name("function"), "secrets.choice"),
                          *_importar(arbol, "secrets"))


# --- aplicacion --------------------------------------------------------------

def proponer(arbol: Arbol, hallazgos) -> list[Cambio]:
    por_regla: dict[str, set[int]] = {}
    for h in hallazgos:
        por_regla.setdefault(h.regla, set()).add(h.linea)
    propuestas: list[Cambio] = []
    for clave, lineas in por_regla.items():
        if clave in ARREGLOS:
            try:
                propuestas += list(ARREGLOS[clave](arbol, lineas))
            except Exception:  # un arreglo defectuoso no debe tumbar la auditoria
                continue
    return sorted(propuestas, key=lambda c: (c.linea, c.regla))


def _se_cruzan(a: Edicion, b: Edicion) -> bool:
    if a.inicio == a.fin or b.inicio == b.fin:  # insercion: solo choca si cae dentro de un reemplazo
        punto, otro = (a.inicio, b) if a.inicio == a.fin else (b.inicio, a)
        return otro.inicio < punto < otro.fin
    return a.inicio < b.fin and b.inicio < a.fin


def compatibles(cambios: list[Cambio]) -> list[Cambio]:
    """Descarta los cambios que tocan el mismo tramo que otro ya aceptado."""
    aceptados: list[Cambio] = []
    ocupadas: list[Edicion] = []
    for cambio in cambios:
        if not any(_se_cruzan(e, o) for e in cambio.ediciones for o in ocupadas):
            aceptados.append(cambio)
            ocupadas += cambio.ediciones
    return aceptados


def aplicar(codigo: str, cambios: list[Cambio]) -> str:
    datos = codigo.encode("utf-8")
    ediciones = sorted((e for c in cambios for e in c.ediciones), key=lambda e: (e.inicio, e.fin), reverse=True)
    for e in ediciones:
        datos = datos[: e.inicio] + e.nuevo.encode("utf-8") + datos[e.fin:]
    return datos.decode("utf-8", "replace")
