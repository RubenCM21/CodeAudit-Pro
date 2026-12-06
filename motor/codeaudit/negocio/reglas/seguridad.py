"""Errores de seguridad (mapeados a CWE)."""
from __future__ import annotations

import re

from ...infraestructura.sintaxis import Node, ancestros, recorrer, texto
from .base import (ASIGNACIONES, CADENAS, JS, LLAMADAS, NUEVOS, TODOS, argumentos, declaraciones,
                   es_literal, hallazgo, nombre_llamada, regla, tipo_creado)

SQL = re.compile(r"\b(select\s.+?\sfrom\b|insert\s+into\b|update\s+\w+\s+set\b|delete\s+from\b|"
                 r"where\s+[\w.]+\s*(=|like\b))", re.IGNORECASE | re.DOTALL)
NOMBRE_SECRETO = re.compile(r"(passw(or)?d|\bpwd|secret|api_?key|access_?token|auth_?token|contrasena|clave(?!s?_?primaria))",
                            re.IGNORECASE)
RELLENO = re.compile(r"(your|tu_|xxx|\*\*\*|changeme|example|ejemplo|<.*>|\$\{|^\s*$)", re.IGNORECASE)


def _partes_dinamicas(nodo: Node) -> bool:
    """Hay algun operando que no sea literal ni constante en MAYUSCULAS."""
    for interno in recorrer(nodo):
        if interno.type in ("interpolation", "template_substitution"):
            return True
        if interno.type == "identifier" and not texto(interno).isupper() \
                and interno.parent.type in ("binary_expression", "binary_operator", "argument_list",
                                            "argument", "method_invocation", "field_access", "tuple"):
            return True
    return False


@regla(*TODOS)
def inyeccion_sql(arbol):
    reportadas: set[int] = set()
    candidatos = arbol.nodos("binary_expression", "binary_operator", "template_string",
                             "interpolated_string_expression", "string", *LLAMADAS)
    for nodo in candidatos:
        if nodo.type in LLAMADAS and nombre_llamada(nodo)[1] not in ("format", "Format"):
            continue
        contenido = texto(nodo)
        if not SQL.search(contenido) or not _partes_dinamicas(nodo):
            continue
        numero = nodo.start_point[0] + 1
        if numero not in reportadas:
            reportadas.add(numero)
            yield hallazgo(arbol, "SEG-SQL", nodo,
                           "Consulta SQL armada con datos variables: use consultas parametrizadas.")


def _primer_argumento_dinamico(nodo: Node) -> bool:
    lista = argumentos(nodo)
    return bool(lista) and not es_literal(lista[0])


@regla(*TODOS)
def ejecucion_de_comandos_y_codigo(arbol):
    for nodo in arbol.nodos(*LLAMADAS, *NUEVOS):
        if nodo.type in NUEVOS:
            if tipo_creado(nodo) == "Function" and arbol.lenguaje in JS:
                yield hallazgo(arbol, "SEG-EVAL", nodo, "new Function ejecuta texto como código.")
            continue
        receptor, metodo = nombre_llamada(nodo)
        completo = f"{receptor}.{metodo}" if receptor else metodo
        if not _primer_argumento_dinamico(nodo):
            continue
        comando_node = arbol.lenguaje in JS and "child_process" in arbol.codigo and metodo in ("exec", "execSync") \
            and receptor in ("", "child_process", "cp")
        if comando_node:
            yield hallazgo(arbol, "SEG-CMD", nodo, "Comando del sistema armado con datos variables.")
        elif completo in ("eval", "exec") and arbol.lenguaje in ("python",) + JS:
            yield hallazgo(arbol, "SEG-EVAL", nodo, f"{completo}() sobre datos variables ejecuta código arbitrario.")
        elif completo in ("system", "std::system", "std.system", "os.system", "os.popen", "Process.Start") \
                or (metodo == "exec" and "Runtime" in receptor) \
                or (receptor == "subprocess" and "shell=True" in texto(nodo)):
            yield hallazgo(arbol, "SEG-CMD", nodo, "Comando del sistema armado con datos variables.")


@regla(*JS)
def inyeccion_html(arbol):
    for nodo in arbol.nodos("assignment_expression", "augmented_assignment_expression"):
        destino = texto(nodo.child_by_field_name("left"))
        valor = nodo.child_by_field_name("right")
        if destino.endswith((".innerHTML", ".outerHTML")) and not es_literal(valor):
            yield hallazgo(arbol, "SEG-XSS", nodo, "Se inserta HTML con datos variables: use textContent.")
    for nodo in arbol.nodos("call_expression"):
        if nombre_llamada(nodo) == ("document", "write") and _primer_argumento_dinamico(nodo):
            yield hallazgo(arbol, "SEG-XSS", nodo, "document.write con datos variables.")


def _pares_nombre_valor(arbol):
    for nombre, _, valor, nodo in declaraciones(arbol.raiz):
        yield nombre, valor, nodo
    for nodo in arbol.nodos(*ASIGNACIONES):
        if arbol.lenguaje != "python":
            yield texto(nodo.child_by_field_name("left")), nodo.child_by_field_name("right"), nodo


@regla(*TODOS)
def secretos_en_el_codigo(arbol):
    for nombre, valor, nodo in _pares_nombre_valor(arbol):
        if valor is None or valor.type not in CADENAS or not NOMBRE_SECRETO.search(nombre):
            continue
        contenido = texto(valor).lstrip("rbfu@$").strip("\"'`")
        if len(contenido) >= 4 and not RELLENO.search(contenido) and es_literal(valor) \
                and not re.search(r"(?i)^(password|clave|token|secret)$|[ :?]", contenido):
            yield hallazgo(arbol, "SEG-SECRETO", nodo, f"Credencial escrita en el código ('{nombre}').")
    for nodo in arbol.nodos(*CADENAS):
        if re.search(r"(?i)\b(password|pwd)=[^;{}\"'\s]{3,};", texto(nodo)):
            yield hallazgo(arbol, "SEG-SECRETO", nodo, "Cadena de conexión con la contraseña incluida.")


@regla(*TODOS)
def criptografia_debil_y_tls(arbol):
    for nodo in arbol.nodos(*LLAMADAS):
        contenido = texto(nodo)
        if re.search(r"getInstance\(\s*\"(MD5|SHA-?1|DES)\b|\bMD5\.Create|\bSHA1\.Create|"
                     r"hashlib\.(md5|sha1)\(|createHash\(\s*['\"](md5|sha1)", contenido.split("{")[0]):
            if nombre_llamada(nodo)[1] in ("getInstance", "Create", "md5", "sha1", "createHash"):
                yield hallazgo(arbol, "SEG-CRIPTO", nodo, "Algoritmo criptográfico debil (MD5/SHA-1/DES).", "media")
        if arbol.lenguaje == "python" and re.search(r"\bverify\s*=\s*False\b", contenido) \
                and nombre_llamada(nodo)[0] in ("requests", "session"):
            yield hallazgo(arbol, "SEG-TLS", nodo, "Se desactiva la verificación del certificado TLS.")
    for nodo in arbol.nodos("pair"):
        if re.match(r"rejectUnauthorized\s*:\s*false", texto(nodo)):
            yield hallazgo(arbol, "SEG-TLS", nodo, "Se desactiva la verificación del certificado TLS.")


@regla("python", "java")
def deserializacion_insegura(arbol):
    for nodo in arbol.nodos(*LLAMADAS):
        receptor, metodo = nombre_llamada(nodo)
        lectura_propia = any(texto(a.child_by_field_name("name")) in ("readObject", "readResolve", "readExternal")
                             for a in ancestros(nodo) if a.type == "method_declaration")
        inseguro = (receptor == "pickle" and metodo in ("load", "loads")) \
            or (metodo == "readObject" and receptor and not lectura_propia) \
            or (receptor == "yaml" and metodo == "load" and "SafeLoader" not in texto(nodo))
        if inseguro:
            yield hallazgo(arbol, "SEG-DESERIAL", nodo,
                           "Deserializar datos no confiables puede ejecutar código.", "media")


@regla("cpp")
def funciones_sin_limite_de_bufer(arbol):
    for nodo in arbol.nodos("call_expression"):
        metodo = nombre_llamada(nodo)[1]
        if metodo in ("gets", "strcpy", "strcat", "sprintf", "vsprintf") or (
                metodo == "scanf" and re.search(r"\"[^\"]*%s", texto(nodo))):
            yield hallazgo(arbol, "SEG-BUFFER", nodo,
                           f"'{metodo}' no controla el tamaño del búfer (desbordamiento).")


ENTRADA_WEB = re.compile(r"\b(req|request)\.(query|params|body|args|form|values|getParameter)\b")
ETIQUETA = re.compile(r"<[a-zA-Z!/]")
ESCAPA = re.compile(r"(?i)(escape|encode|sanitize|purify)")


@regla("javascript", "typescript", "tsx", "java", "python")
def html_reflejado(arbol):
    """HTML armado en el servidor con datos de la peticion."""
    if arbol.lenguaje == "python":
        valores = [h for n in arbol.nodos("return_statement") for h in n.named_children]
    else:
        valores = []
        for nodo in arbol.nodos(*LLAMADAS):
            receptor, metodo = nombre_llamada(nodo)
            salida = (arbol.lenguaje == "java" and metodo in ("println", "print", "write")
                      and ("getWriter" in receptor or receptor == "out")) \
                or (arbol.lenguaje != "java" and metodo in ("send", "write", "end")
                    and receptor.split(".")[0] in ("res", "response"))
            if salida:
                valores.extend(argumentos(nodo)[:1])
    for valor in valores:
        contenido = texto(valor)
        if ENTRADA_WEB.search(contenido) and ETIQUETA.search(contenido) and not ESCAPA.search(contenido):
            yield hallazgo(arbol, "SEG-XSS", valor,
                           "La respuesta HTML incluye datos de la petición sin escapar (XSS reflejado).")


@regla("cpp")
def formato_controlado_por_datos(arbol):
    constantes = {nombre for nombre, _, valor, _ in declaraciones(arbol.raiz)
                  if valor is not None and valor.type in CADENAS}
    posicion = {"printf": 0, "fprintf": 1, "snprintf": 2, "syslog": 1}
    for nodo in arbol.nodos("call_expression"):
        metodo = nombre_llamada(nodo)[1]
        lista = argumentos(nodo)
        if metodo not in posicion or len(lista) <= posicion[metodo]:
            continue
        formato = lista[posicion[metodo]]
        nombre = texto(formato)
        if formato.type in ("identifier", "field_expression", "subscript_expression") \
                and not nombre.isupper() and nombre not in constantes:
            yield hallazgo(arbol, "SEG-FORMATO", nodo,
                           f"'{nombre}' se usa como cadena de formato de {metodo}: pase \"%s\" y el dato aparte.")
