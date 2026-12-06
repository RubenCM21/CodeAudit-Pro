"""Analisis de flujo de datos (taint) dentro de cada funcion.

Sigue un dato desde donde entra de fuera (fuente) a traves de asignaciones y concatenaciones hasta una
operacion peligrosa (sumidero). Si en el camino pasa por un saneador, deja de considerarse peligroso.

Alcance deliberado: una sola funcion a la vez, sin seguir llamadas entre archivos ni evaluar condiciones.
"""
from __future__ import annotations

import re

from ...infraestructura.sintaxis import Node, ancestros, hijos, linea, recorrer, texto
from .base import (ASIGNACIONES, FUNCIONES, JS, LLAMADAS, NUEVOS, TODOS, argumentos, hallazgo,
                   nombre_llamada, regla, tipo_creado)
from .seguridad import SQL, _partes_dinamicas

FUENTES = {
    "java": r"\.(getParameter(Values|Map|Names)?|getHeaders?|getHeaderNames|getQueryString|getCookies|"
            r"getInputStream|getReader|getTheParameter|getTheCookie|nextLine|readLine)\s*\(|\bargs\[",
    "javascript": r"\breq(uest)?\.(query|params|body|headers|cookies)\b|\bprocess\.argv\b|"
                  r"\b(window\.)?location\.(search|hash|href)\b|\bdocument\.(URL|cookie|referrer)\b",
    "python": r"\brequest\.(args|form|values|json|data|cookies|headers|GET|POST|query_params|get_json)\b|"
              r"\binput\s*\(|\bsys\.argv\b",
    "csharp": r"\bRequest\.(Query|Form|Headers|Cookies|QueryString|Params)\b|\bConsole\.ReadLine\s*\(",
    "cpp": r"\bargv\s*\[|\bgetenv\s*\(",
}
FUENTES["typescript"] = FUENTES["tsx"] = FUENTES["javascript"]

# Parametros que el marco de trabajo llena con datos de la peticion.
ANOTADO = re.compile(r"@(RequestParam|PathVariable|RequestBody|RequestHeader|CookieValue)\b|"
                     r"\[From(Query|Body|Route|Header|Form)\]")
SANEADOR = re.compile(r"(?i)(escape|encodefor|encodeuri|htmlspecialchars|sanitize|purify|quote$|^basename$|"
                      r"getfilename|parseint|parselong|parsedouble|parsefloat|parseboolean|tryparse|"
                      r"^int$|^float$|^number$|^uuid$|fromstring|^atoi$|^stoi$|^len$|^length$|^size$)")
SANEADOR_CON_CLASE = re.compile(r"(?i)\b(encode\.for|esapi|htmlutils\.htmlescape|stringescapeutils\.escape)")
ACUMULA = {"append", "add", "put", "push", "addElement", "insert", "Append", "Add", "push_back", "extend"}

DESCRIPCION = {
    "SEG-CMD": "un comando del sistema",
    "SEG-SQL": "una consulta SQL",
    "SEG-XSS": "la página HTML de respuesta",
    "SEG-RUTA": "la ruta de un archivo",
    "SEG-SSRF": "la dirección de una petición de red",
}
BUCLES_CON_VARIABLE = {"enhanced_for_statement": ("name", "value"), "for_statement": ("left", "right"),
                       "for_in_statement": ("left", "right"), "foreach_statement": ("left", "right"),
                       "for_range_loop": ("declarator", "right")}


def _clave(nodo: Node) -> tuple:
    return nodo.start_byte, nodo.end_byte, nodo.type


def _es_nombre_de_miembro(nodo: Node) -> bool:
    """El 'b' de a.b o de a.b() no es una variable."""
    padre = nodo.parent
    if padre is None:
        return False
    campo = {"method_invocation": "name", "attribute": "attribute", "field_access": "field",
             "member_access_expression": "name", "keyword_argument": "name"}.get(padre.type)
    if not campo or (padre.type == "field_access" and texto(padre).startswith("this.")):
        return False
    miembro = padre.child_by_field_name(campo)
    return miembro is not None and _clave(miembro) == _clave(nodo)


class Seguimiento:
    """Variables contaminadas de una funcion: nombre -> linea donde entro el dato."""

    def __init__(self, arbol):
        self.fuente = re.compile(FUENTES[arbol.lenguaje])
        self.sucias: dict[str, int] = {}
        # Consultas armadas por concatenacion: la regla de SQL ya las señala donde se construyen.
        self.consultas: set[str] = set()

    def origen(self, nodo: Node | None) -> int | None:
        """Linea de entrada del dato externo que contiene la expresion, o None si no lleva ninguno."""
        if nodo is None:
            return None
        if nodo.type in LLAMADAS or nodo.type in NUEVOS:
            receptor, metodo = nombre_llamada(nodo) if nodo.type in LLAMADAS else ("", tipo_creado(nodo))
            if metodo and (SANEADOR.search(metodo) or SANEADOR_CON_CLASE.search(f"{receptor}.{metodo}")):
                return None
        if nodo.type in ("identifier", "shorthand_property_identifier"):
            return None if _es_nombre_de_miembro(nodo) else self.sucias.get(texto(nodo))
        if nodo.type in ("subscript_expression", "subscript", "element_access_expression", "array_access",
                         "member_expression", "attribute", "member_access_expression") \
                and self.fuente.search(texto(nodo)):
            return linea(nodo)
        if nodo.type in LLAMADAS and self.fuente.search(texto(nodo).split("(")[0] + "("):
            return linea(nodo)
        if nodo.type in ("binary_expression", "binary_operator", "comparison_operator") \
                and next((h.type for h in nodo.children if not h.is_named), "") in ("==", "!=", "===", "!==",
                                                                                   "<", ">", "<=", ">=", "in"):
            return None
        for hijo in nodo.children:
            if hijo.type in FUNCIONES or hijo.type == "lambda_expression":
                continue
            encontrado = self.origen(hijo)
            if encontrado:
                return encontrado
        return None

    def asignar(self, destino: str, valor: Node | None, acumula: bool, directa: bool) -> None:
        if valor is not None and SQL.search(texto(valor)) and _partes_dinamicas(valor):
            self.consultas.add(destino)
        entrada = self.origen(valor)
        if entrada:
            self.sucias[destino] = entrada
        elif not acumula and directa:
            self.sucias.pop(destino, None)


def _nombre_simple(nodo: Node | None) -> str:
    """Nombre de la variable a la que se asigna (x, this.x, x[i] o declaradores de C++)."""
    while nodo is not None:
        if nodo.type in ("identifier", "field_identifier"):
            return texto(nodo)
        if nodo.type in ("field_access", "member_access_expression", "member_expression", "attribute"):
            return texto(nodo).split(".")[-1] if texto(nodo).startswith(("this.", "self.")) else ""
        interno = nodo.child_by_field_name("declarator") or nodo.child_by_field_name("argument") \
            or nodo.child_by_field_name("object") or nodo.child_by_field_name("value")
        nodo = interno or next(iter(hijos(nodo)), None)
    return ""


def _directa(nodo: Node) -> bool:
    """La sentencia se ejecuta siempre: no esta dentro de una rama ni de un bucle."""
    for anterior in ancestros(nodo):
        if anterior.type in FUNCIONES:
            return True
        if anterior.type.startswith(("if_", "for_", "while_", "switch", "case", "catch", "else", "try_")) \
                or anterior.type in ("enhanced_for_statement", "foreach_statement", "do_statement"):
            return False
    return True


def _asignacion(nodo: Node):
    """Devuelve (destino, valor, acumula) si el nodo guarda un valor en una variable."""
    if nodo.type == "variable_declarator":
        nombre = nodo.child_by_field_name("name") or next(iter(hijos(nodo)), None)
        valor = nodo.child_by_field_name("value")
        if valor is None and nombre is not None:
            valor = next((h for h in reversed(hijos(nodo)) if h.start_byte > nombre.end_byte), None)
        if nombre is None or valor is None:
            return None
        if nombre.type != "identifier":  # const { a, b } = req.query
            return [texto(n) for n in recorrer(nombre)
                    if n.type in ("identifier", "shorthand_property_identifier_pattern")], valor, False
        return [texto(nombre)], valor, False
    if nodo.type == "init_declarator":
        return [_nombre_simple(nodo.child_by_field_name("declarator"))], nodo.child_by_field_name("value"), False
    if nodo.type in ASIGNACIONES or nodo.type in ("augmented_assignment", "augmented_assignment_expression"):
        izquierda = nodo.child_by_field_name("left")
        operador = next((h.type for h in nodo.children if not h.is_named), "=")
        acumula = operador not in ("=", ":=") or (izquierda is not None and izquierda.type in (
            "subscript_expression", "subscript", "element_access_expression", "array_access"))
        nombres = [texto(n) for n in recorrer(izquierda) if n.type == "identifier"] \
            if izquierda is not None and izquierda.type in ("pattern_list", "tuple_pattern") \
            else [_nombre_simple(izquierda)]
        return nombres, nodo.child_by_field_name("right"), acumula
    return None


def _primero(lista: list) -> list:
    return lista[:1]


def _sumideros(arbol, nodo: Node, tipos: dict[str, str]):
    """Devuelve (regla, argumentos) si la llamada o construccion es una operacion peligrosa."""
    lenguaje = arbol.lenguaje
    lista = argumentos(nodo)
    if nodo.type in NUEVOS:
        creado = tipo_creado(nodo)
        if creado == "ProcessBuilder" or creado == "ProcessStartInfo":
            yield "SEG-CMD", lista
        elif creado in ("File", "FileInputStream", "FileOutputStream", "FileReader", "FileWriter",
                        "RandomAccessFile", "StreamReader", "StreamWriter", "FileStream"):
            yield "SEG-RUTA", lista
        elif creado in ("URL", "URI") and lenguaje == "java":
            if not (len(lista) == 1 and texto(lista[0]).startswith('"file:')):
                yield "SEG-SSRF", _primero(lista)
        return
    receptor, metodo = nombre_llamada(nodo)
    completo = f"{receptor}.{metodo}" if receptor else metodo
    raiz = receptor.split(".")[0].split("(")[0]
    tipo = tipos.get(raiz, "")
    if lenguaje == "java":
        if metodo == "exec" and ("Runtime" in receptor or tipo == "Runtime"):
            yield "SEG-CMD", lista
        elif metodo == "command" and tipo == "ProcessBuilder":
            yield "SEG-CMD", lista
        elif metodo in ("executeQuery", "executeUpdate", "execute", "prepareStatement", "prepareCall", "addBatch",
                        "queryForObject", "queryForList", "queryForMap", "createQuery", "createNativeQuery"):
            yield "SEG-SQL", _primero(lista)
        elif metodo in ("println", "print", "write", "format", "printf", "append") \
                and ("getWriter" in receptor or tipo in ("PrintWriter", "ServletOutputStream")):
            yield "SEG-XSS", lista
        elif receptor in ("Files", "Paths", "Path") or receptor.endswith((".Files", ".Paths")):
            yield "SEG-RUTA", _primero(lista) if receptor != "Paths" else lista
    elif lenguaje in JS:
        modulo_de_comandos = "child_process" in arbol.codigo
        if modulo_de_comandos and metodo in ("exec", "execSync") and raiz in ("", "child_process", "cp"):
            yield "SEG-CMD", _primero(lista)
        elif metodo in ("query", "execute", "raw"):
            yield "SEG-SQL", _primero(lista)
        elif raiz in ("res", "response") and metodo in ("send", "write", "end") \
                and not (lista and lista[0].type == "object"):
            yield "SEG-XSS", _primero(lista)
        elif (raiz == "fs" and re.match(r"(read|write|append|unlink|createRead|createWrite|open|rm|stat|readdir)",
                                       metodo)) or (raiz == "res" and metodo in ("sendFile", "download")):
            yield "SEG-RUTA", _primero(lista)
        elif completo in ("fetch", "axios", "axios.get", "axios.post", "http.get", "https.get"):
            yield "SEG-SSRF", _primero(lista)
    elif lenguaje == "python":
        if completo in ("os.system", "os.popen") or (raiz == "subprocess" and "shell=True" in texto(nodo)):
            yield "SEG-CMD", _primero(lista)
        elif metodo in ("execute", "executemany", "executescript", "raw"):
            yield "SEG-SQL", _primero(lista)
        elif completo in ("open", "os.remove", "os.unlink", "os.listdir", "send_file", "shutil.rmtree"):
            yield "SEG-RUTA", _primero(lista)
        elif raiz in ("requests", "httpx") or completo in ("urlopen", "urllib.request.urlopen"):
            yield "SEG-SSRF", _primero(lista)
    elif lenguaje == "csharp":
        if completo == "Process.Start":
            yield "SEG-CMD", lista
        elif metodo in ("ExecuteSqlRaw", "FromSqlRaw") or tipo == "SqlCommand":
            yield "SEG-SQL", _primero(lista)
        elif raiz in ("File", "Directory"):
            yield "SEG-RUTA", _primero(lista)
    elif lenguaje == "cpp":
        if completo in ("system", "std::system", "popen"):
            yield "SEG-CMD", _primero(lista)
        elif completo in ("fopen", "open", "remove", "std::remove"):
            yield "SEG-RUTA", _primero(lista)
        elif metodo in ("mysql_query", "sqlite3_exec"):
            yield "SEG-SQL", lista[1:2]


def _lecturas_cpp(nodo: Node):
    """cin >> x, getline(cin, x), scanf y gets escriben en sus variables datos externos."""
    if nodo.type == "binary_expression" and re.match(r"(std::)?cin\s*>>", texto(nodo)):
        return [_nombre_simple(nodo.child_by_field_name("right"))]
    if nodo.type == "call_expression":
        metodo, lista = nombre_llamada(nodo)[1], argumentos(nodo)
        if metodo == "getline" and len(lista) > 1:
            return [_nombre_simple(lista[1])]
        if metodo in ("gets", "fgets") and lista:
            return [_nombre_simple(lista[0])]
        if metodo == "scanf":
            return [_nombre_simple(a) for a in lista[1:]]
    return []


def _ambitos(arbol):
    """Cada funcion no anidada en otra y, en Python y JavaScript, el codigo suelto del archivo."""
    for nodo in arbol.nodos(*FUNCIONES):
        if not any(a.type in FUNCIONES for a in ancestros(nodo)):
            yield nodo, False
    if arbol.lenguaje in ("python",) + JS:
        yield arbol.raiz, True


def _nodos_del_ambito(ambito: Node, suelto: bool):
    pila = [ambito]
    while pila:
        actual = pila.pop()
        yield actual
        pila.extend(h for h in reversed(actual.children) if not (suelto and h.type in FUNCIONES))


@regla(*TODOS)
def flujo_de_datos_externos(arbol):
    if arbol.lenguaje not in FUENTES:
        return
    entrada_posible = re.compile(f"{FUENTES[arbol.lenguaje]}|{ANOTADO.pattern}|\\bcin\\b|\\bscanf\\b|\\bgets\\b")
    if not entrada_posible.search(arbol.codigo):
        return
    reportados: set[tuple[str, int]] = set()
    for ambito, suelto in _ambitos(arbol):
        seguimiento = Seguimiento(arbol)
        tipos: dict[str, str] = {}
        eventos = []
        for nodo in _nodos_del_ambito(ambito, suelto):
            if nodo.type in ("formal_parameter", "parameter"):
                nombre = nodo.child_by_field_name("name")
                declarado = nodo.child_by_field_name("type")
                if nombre is not None:
                    tipos[texto(nombre)] = texto(declarado).split("<")[0].split(".")[-1]
                    if ANOTADO.search(texto(nodo)):
                        seguimiento.sucias[texto(nombre)] = linea(nodo)
            elif nodo.type in ("local_variable_declaration", "variable_declaration", "field_declaration"):
                declarado = texto(nodo.child_by_field_name("type")).split("<")[0].split(".")[-1]
                for hijo in hijos(nodo):
                    if hijo.type == "variable_declarator":
                        nombre = hijo.child_by_field_name("name") or next(iter(hijos(hijo)), None)
                        valor = texto(hijo)
                        real = declarado
                        if declarado == "var":
                            creado = re.search(r"new\s+([\w.]+)", valor)
                            real = creado[1].split(".")[-1] if creado else declarado
                        tipos[texto(nombre)] = real
            if _asignacion(nodo) or nodo.type in LLAMADAS or nodo.type in NUEVOS \
                    or nodo.type in BUCLES_CON_VARIABLE or (arbol.lenguaje == "cpp" and nodo.type == "binary_expression") \
                    or (arbol.lenguaje == "python" and nodo.type == "return_statement"):
                campos = BUCLES_CON_VARIABLE.get(nodo.type)
                fin = nodo.end_byte
                if campos:
                    recorrido = nodo.child_by_field_name(campos[1])
                    if recorrido is None:
                        continue
                    fin = recorrido.end_byte
                eventos.append((fin, nodo.start_byte, nodo))
        for _, _, nodo in sorted(eventos, key=lambda e: (e[0], -e[1])):
            yield from _procesar(arbol, nodo, seguimiento, tipos, reportados)


def _procesar(arbol, nodo, seguimiento, tipos, reportados):
    campos = BUCLES_CON_VARIABLE.get(nodo.type)
    if campos:
        variable, recorrido = (nodo.child_by_field_name(c) for c in campos)
        entrada = seguimiento.origen(recorrido)
        if entrada and variable is not None:
            seguimiento.sucias[_nombre_simple(variable)] = entrada
        return
    guardado = _asignacion(nodo)
    if guardado:
        nombres, valor, acumula = guardado
        destino = nodo.child_by_field_name("left")
        if destino is not None and texto(destino).endswith((".innerHTML", ".outerHTML")):
            yield from _informar(arbol, "SEG-XSS", nodo, seguimiento.origen(valor), reportados)
        for nombre in filter(None, nombres):
            seguimiento.asignar(nombre, valor, acumula, _directa(nodo))
        return
    if arbol.lenguaje == "cpp":
        for nombre in filter(None, _lecturas_cpp(nodo)):
            seguimiento.sucias[nombre] = linea(nodo)
    if nodo.type == "return_statement":
        valor = next(iter(hijos(nodo)), None)
        if valor is not None and re.search(r"<[a-zA-Z!/]", texto(valor)):
            yield from _informar(arbol, "SEG-XSS", nodo, seguimiento.origen(valor), reportados)
        return
    if nodo.type not in LLAMADAS and nodo.type not in NUEVOS:
        return
    if nodo.type in LLAMADAS:
        receptor, metodo = nombre_llamada(nodo)
        if metodo in ACUMULA and receptor and "." not in receptor:
            for argumento in argumentos(nodo):
                entrada = seguimiento.origen(argumento)
                if entrada:
                    seguimiento.sucias[receptor] = entrada
    for clave, lista in _sumideros(arbol, nodo, tipos):
        if clave == "SEG-SQL" and lista and texto(lista[0]) in seguimiento.consultas:
            continue
        entrada = next(filter(None, map(seguimiento.origen, lista)), None)
        yield from _informar(arbol, clave, nodo, entrada, reportados)


def _informar(arbol, clave, nodo, entrada, reportados):
    numero = linea(nodo)
    if not entrada or (clave, numero) in reportados:
        return
    reportados.add((clave, numero))
    origen = "en esta misma línea" if entrada == numero else f"en la línea {entrada}"
    yield hallazgo(arbol, clave, nodo,
                   f"Un dato externo que entra {origen} llega a {DESCRIPCION[clave]} sin validación visible.")
