"""Recursos sin cerrar, memoria, conexiones, red e hilos."""
from __future__ import annotations

import re

from ...infraestructura.sintaxis import Node, ancestros, hijos, recorrer, texto, linea
from .base import (LLAMADAS, NUEVOS, TODOS, argumentos, declaraciones, dentro_de_bucle,
                   funcion_de, hallazgo, nombre_llamada, regla, tipo_creado, usos)

CERRABLES = {
    "java": ({"FileInputStream", "FileOutputStream", "FileReader", "FileWriter", "BufferedReader",
              "BufferedWriter", "PrintWriter", "ObjectInputStream", "ObjectOutputStream", "Socket"},
             {"getConnection", "prepareStatement", "createStatement", "executeQuery", "prepareCall"}),
    "csharp": ({"SqlConnection", "SqlCommand", "SqlDataReader", "StreamReader", "StreamWriter",
                "FileStream", "MySqlConnection", "NpgsqlConnection", "OleDbConnection"},
               {"ExecuteReader", "OpenText"}),
    "python": (set(), {"open", "connect", "socket"}),
    "cpp": (set(), {"fopen"}),
}
CONSULTAS = {"executeQuery", "executeUpdate", "ExecuteReader", "ExecuteNonQuery", "ExecuteScalar",
             "execute", "findById", "findOne", "findByPk"}
CONEXIONES = {"getConnection", "connect", "createConnection"}
RED = re.compile(r"^(fetch|axios(\.\w+)?|requests\.(get|post|put|delete)|.*[Hh]ttp[Cc]lient\.\w+|"
                 r".*\.(GetAsync|PostAsync|GetStringAsync))$")


def _abre_recurso(arbol, valor: Node) -> bool:
    tipos, metodos = CERRABLES[arbol.lenguaje]
    while valor is not None and valor.type in ("cast_expression", "await_expression", "await"):
        valor = hijos(valor)[-1]
    if valor is None:
        return False
    if valor.type in NUEVOS:
        return tipo_creado(valor) in tipos
    if valor.type in LLAMADAS:
        receptor, metodo = nombre_llamada(valor)
        if arbol.lenguaje == "python" and metodo == "connect":
            return receptor in ("sqlite3", "psycopg2", "pymysql", "mysql.connector")
        if arbol.lenguaje == "python" and metodo == "open":
            return receptor in ("", "io", "codecs")
        return metodo in metodos
    return False


def _gestionado(nodo: Node) -> bool:
    """try-with-resources, using, with."""
    for actual in (nodo, *ancestros(nodo)):
        if actual.type in ("resource", "resource_specification", "using_statement",
                           "with_item", "with_clause"):
            return True
        if actual.type == "local_declaration_statement":
            return any(h.type == "using" for h in actual.children)
        if actual.type.endswith("block") or actual.type == "compound_statement":
            return False
    return False


def _cierre(alcance: Node, nombre: str) -> str:
    patron = re.compile(rf"\b{re.escape(nombre)}\??(\.|->)(close|Close|Dispose)\s*\(|fclose\s*\(\s*{re.escape(nombre)}\b")
    for nodo in recorrer(alcance):
        if nodo.type == "finally_clause" and patron.search(texto(nodo)):
            return "finally"
    return "fuera" if patron.search(texto(alcance)) else "ninguno"


def _escapa(alcance: Node, nombre: str) -> bool:
    """El objeto se devuelve o se guarda fuera: lo cierra otro."""
    cuerpo = texto(alcance)
    v = re.escape(nombre)
    return re.search(rf"(return\s+{v}\s*[;\n)]|this\.\w+\s*=\s*{v}\b|self\.\w+\s*=\s*{v}\b)", cuerpo) is not None


def _se_entrega(alcance: Node, nombre: str) -> bool:
    return any(n.type == "argument_list" and any(texto(a) == nombre for a in hijos(n)) for n in recorrer(alcance))


@regla("java", "csharp", "python", "cpp")
def recurso_sin_cerrar(arbol):
    for nombre, _, valor, nodo in declaraciones(arbol.raiz):
        if valor is None or not _abre_recurso(arbol, valor) or _gestionado(nodo):
            continue
        alcance = funcion_de(nodo) or arbol.raiz
        estado = _cierre(alcance, nombre)
        if estado == "finally" or _escapa(alcance, nombre):
            continue
        if estado == "ninguno" and _se_entrega(alcance, nombre):
            yield hallazgo(arbol, "ERR-RECURSO", nodo,
                           f"'{nombre}' no se cierra aquí y se entrega a otra función: confirme quién lo cierra.",
                           "media")
        elif estado == "ninguno":
            yield hallazgo(arbol, "ERR-RECURSO", nodo, f"'{nombre}' se abre y nunca se cierra.")
        else:
            yield hallazgo(arbol, "ERR-RECURSO", nodo,
                           f"'{nombre}' se cierra, pero no en finally: si algo falla antes, queda abierto.",
                           "media")


@regla("cpp")
def memoria_dinamica(arbol):
    for nombre, tipo, valor, nodo in declaraciones(arbol.raiz):
        if valor is None or valor.type != "new_expression" or not tipo.endswith("*"):
            continue
        alcance = funcion_de(nodo)
        if alcance is None:
            continue
        contenido = texto(alcance)
        v = re.escape(nombre)
        liberado = re.search(rf"delete\s*(\[\s*\])?\s*{v}\b", contenido)
        es_arreglo = any(h.type == "new_declarator" for h in valor.named_children)
        if liberado:
            if es_arreglo != bool(liberado.group(1)):
                donde = alcance.start_point[0] + 1 + contenido[: liberado.start()].count("\n")
                yield hallazgo(arbol, "ERR-MEM-DELETE", donde,
                               f"'{nombre}' (reservada en la línea {linea(nodo)}) se libera con una forma que no "
                               "corresponde: new[] va con delete[] y new con delete.")
            continue
        transferido = re.search(rf"(return\s+{v}\b|[(,]\s*{v}\s*[,)]|=\s*{v}\s*;)", contenido)
        if not transferido:
            yield hallazgo(arbol, "ERR-MEM-FUGA", nodo,
                           f"Memoria reservada para '{nombre}' sin delete: fuga. Use std::unique_ptr o vector.")


@regla("cpp")
def variable_sin_inicializar(arbol):
    primitivos = {"int", "long", "float", "double", "char", "bool", "short", "unsigned"}
    for nombre, tipo, valor, nodo in declaraciones(arbol.raiz):
        alcance = funcion_de(nodo)
        if valor is not None or tipo not in primitivos or nodo.type != "declaration" or alcance is None:
            continue
        despues = [u for u in usos(alcance, nombre) if u.start_byte > nodo.end_byte]
        if not despues:
            continue
        padre = despues[0].parent
        compuesta = padre.type == "assignment_expression" and texto(padre.child_by_field_name("operator")) != "="
        lectura = compuesta and padre.child_by_field_name("left") == despues[0]
        lectura = lectura or padre.type in ("return_statement", "update_expression") or (
            padre.type == "binary_expression" and ">>" not in texto(padre))
        if lectura:
            yield hallazgo(arbol, "ERR-NO-INIT", despues[0], f"'{nombre}' se lee sin haber sido inicializada.")


def _llamadas_en_bucle(arbol):
    for nodo in arbol.nodos(*LLAMADAS, *NUEVOS):
        if dentro_de_bucle(nodo):
            yield nodo


@regla(*TODOS)
def operaciones_costosas_en_bucle(arbol):
    for nodo in _llamadas_en_bucle(arbol):
        if nodo.type in NUEVOS:
            creado = tipo_creado(nodo)
            if creado.endswith("Connection"):
                yield hallazgo(arbol, "MP-CONEXION-BUCLE", nodo, "Se abre una conexión en cada vuelta.")
            elif creado in ("Thread", "thread"):
                yield hallazgo(arbol, "MP-HILOS-SIN-POOL", nodo,
                               "Se crea un hilo por vuelta; use un pool segun el número de núcleos.", "media")
            continue
        receptor, metodo = nombre_llamada(nodo)
        completo = f"{receptor}.{metodo}" if receptor else metodo
        if metodo in CONEXIONES and (receptor or metodo != "connect"):
            yield hallazgo(arbol, "MP-CONEXION-BUCLE", nodo, "Se abre una conexión en cada vuelta.")
        elif metodo in CONSULTAS:
            yield hallazgo(arbol, "MP-CONSULTA-BUCLE", nodo,
                           f"'{completo}' dentro de un bucle: una consulta por elemento (N+1).", "media")
        elif RED.match(completo):
            yield hallazgo(arbol, "MP-RED-BUCLE", nodo,
                           f"'{completo}' dentro de un bucle: comunicacion 'ruidosa'; agrupe los datos.", "media")
        elif completo == "threading.Thread" or completo == "std::thread":
            yield hallazgo(arbol, "MP-HILOS-SIN-POOL", nodo, "Se crea un hilo por vuelta; use un pool.", "media")


@regla("python")
def peticion_sin_tiempo_limite(arbol):
    for nodo in arbol.nodos("call"):
        receptor, metodo = nombre_llamada(nodo)
        if receptor == "requests" and metodo in ("get", "post", "put", "delete", "patch"):
            if not any(texto(a).startswith(("timeout", "**")) for a in argumentos(nodo)):
                yield hallazgo(arbol, "MP-HTTP-SIN-TIMEOUT", nodo,
                               "Llamada de red sin timeout: puede colgar el programa.")


def _nombre_liberado(nodo: Node) -> str:
    if nodo.type == "delete_expression":
        internos = hijos(nodo)
        objetivo = internos[-1] if internos else None
    elif nombre_llamada(nodo)[1] == "free":
        objetivo = next(iter(argumentos(nodo)), None)
    else:
        return ""
    return texto(objetivo) if objetivo is not None and objetivo.type == "identifier" else ""


def _desreferencia(uso: Node) -> bool:
    padre = uso.parent
    if padre.type == "field_expression":
        return padre.child_by_field_name("argument") == uso and "->" in texto(padre)
    if padre.type == "pointer_expression":
        return texto(padre).startswith("*")
    if padre.type == "subscript_expression":
        return padre.child_by_field_name("argument") == uso
    return padre.type == "delete_expression"


@regla("cpp")
def uso_despues_de_liberar(arbol):
    for nodo in arbol.nodos("delete_expression", "call_expression"):
        nombre = _nombre_liberado(nodo)
        sentencia = nodo.parent
        if not nombre or sentencia is None or sentencia.type != "expression_statement" \
                or sentencia.parent.type != "compound_statement":
            continue
        for siguiente in hijos(sentencia.parent):
            if siguiente.start_byte <= sentencia.start_byte:
                continue
            if re.match(rf"{re.escape(nombre)}\s*=[^=]", texto(siguiente)):
                break
            uso = next((u for u in usos(siguiente, nombre) if _desreferencia(u)), None)
            if uso is not None:
                yield hallazgo(arbol, "ERR-USO-LIBERADO", uso,
                               f"'{nombre}' se usa después de liberarlo en la línea {linea(nodo)}.")
                break
            if siguiente.type in ("return_statement", "throw_statement"):
                break
