"""Fachada para la interfaz web: recibe y devuelve solo datos serializables."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict

from ..datos import catalogo
from ..datos.ejemplos_reglas import CASOS
from ..infraestructura.sintaxis import Arbol
from ..modelos import Hallazgo, ResultadoArchivo
from ..negocio.detector_ia import EXPLICACIONES
from ..negocio.diferencias import filas
from ..negocio.lenguaje import NOMBRES, detectar
from ..negocio.metricas import medir
from ..negocio.optimizador import Optimizador
from ..negocio.puntaje import calificar
from ..negocio.servicio_auditoria import ServicioAuditoria
from .reportes import LIMITE_IA

VERSION = "12.0"
MAX_ARCHIVOS, MAX_ARCHIVO, MAX_TOTAL = 40, 400_000, 2_000_000
ESTRICTO = {"lineas_funcion": 30, "complejidad": 7, "anidamiento": 2, "parametros": 4,
            "lineas_clase": 200, "metodos_clase": 15, "importaciones": 12, "tipos": 15}


def _normalizar(codigo: str) -> str:
    return codigo.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")


def _enfoque(solicitud: dict) -> str:
    valor = (solicitud.get("contexto") or {}).get("enfoque", "equilibrado")
    return valor if valor in ("estricto", "equilibrado", "pragmatico") else "equilibrado"


def _filtrar(hallazgos: list[Hallazgo], enfoque: str) -> list[Hallazgo]:
    if enfoque != "pragmatico":
        return hallazgos
    return [h for h in hallazgos
            if not (catalogo.ficha(h.regla)["tipo"] == "practica" and catalogo.ficha(h.regla)["severidad"] == "baja")]


def _calificacion(hallazgos: list[Hallazgo], lineas: int) -> dict:
    fichas = [(h.regla, catalogo.ficha(h.regla)["tipo"], catalogo.ficha(h.regla)["severidad"]) for h in hallazgos]
    return calificar(fichas, lineas, any(h.regla in ("ERR-SINTAXIS", "COMP-ERROR") for h in hallazgos))


def _conteo(hallazgos: list[Hallazgo]) -> dict:
    tipos = Counter(catalogo.ficha(h.regla)["tipo"] for h in hallazgos)
    return {"errores": tipos["error"], "seguridad": tipos["seguridad"], "practicas": tipos["practica"]}


def _para_mostrar(codigo: str) -> str:
    """Quita la envoltura de clase y metodo que solo sirve para que el ejemplo compile."""
    lineas = codigo.rstrip().split("\n")
    for prefijo in ("class Muestra {", "void metodo("):
        if lineas and lineas[0].startswith(prefijo) and lineas[-1] == "}":
            lineas = lineas[1:-1]
    return "\n".join(lineas)


def ficha_completa(regla: str) -> dict:
    datos = dict(catalogo.ficha(regla))
    if regla in CASOS:
        lenguaje, mal, bien = CASOS[regla]
        datos["ejemplo"] = {"lenguaje": NOMBRES.get(lenguaje, lenguaje), "mal": _para_mostrar(mal),
                            "bien": _para_mostrar(bien)}
    return datos


def catalogo_reglas() -> dict:
    return {clave: ficha_completa(clave) for clave in catalogo.reglas()}


def _servicio(externos: dict) -> ServicioAuditoria:
    """externos: resultados de compiladores y linters que ejecuto el servidor local."""
    if not externos:
        return ServicioAuditoria()

    def verificador(_lenguaje, nombre, _codigo):
        datos = externos.get(nombre) or {}
        hallazgos = [Hallazgo(h["regla"], int(h["linea"]), str(h["mensaje"])[:400], "", h.get("confianza", "alta"),
                              h.get("origen", "herramienta"))
                     for h in datos.get("hallazgos", []) if h.get("regla") in catalogo.reglas()]
        return hallazgos, [str(a)[:300] for a in datos.get("avisos", [])]

    return ServicioAuditoria(verificador=verificador)


def _hallazgo(h: Hallazgo, numero: int, arbol: Arbol) -> dict:
    inicio = max(1, h.linea - 2)
    contexto = [[n, arbol.lineas[n - 1][:200]] for n in range(inicio, min(len(arbol.lineas), h.linea + 2) + 1)]
    return {"id": f"h{numero}", **asdict(h), "contexto": contexto}


def _ia(resultado: ResultadoArchivo) -> dict:
    datos = asdict(resultado.ia)
    for senal in datos["senales"] + datos["evidencia_directa"]:
        porque, alternativa, mejora = EXPLICACIONES.get(senal["clave"], ("", "", ""))
        senal.update(porque=porque, alternativa=alternativa, mejora=mejora)
    datos["limite"] = LIMITE_IA
    return datos


def _contar_lineas(codigo: str) -> int:
    """Mismo conteo que usa el informe, para que las notas de antes y después coincidan."""
    return len(codigo.rstrip("\n").split("\n"))


def _optimizacion(servicio: ServicioAuditoria, arbol: Arbol, hallazgos: list[Hallazgo], enfoque: str,
                  excluidos: set[str]) -> dict:
    optimizador = Optimizador(lambda a: _filtrar(servicio.analizar_reglas(a), enfoque))
    propios = _filtrar([h for h in hallazgos if h.origen == "reglas"], enfoque)
    datos = optimizador.optimizar(arbol, propios, excluidos)
    restantes = datos.pop("restantes")
    datos["puntaje_antes"] = _calificacion(propios, _contar_lineas(arbol.codigo))
    datos["puntaje_despues"] = _calificacion(restantes, _contar_lineas(datos["codigo"]))
    return datos


def _auditar_archivo(servicio: ServicioAuditoria, ruta: str, codigo: str, lenguaje: str, enfoque: str) -> dict:
    limites = ESTRICTO if enfoque == "estricto" else None
    resultado = servicio.auditar(ruta, codigo, lenguaje, limites)
    arbol = Arbol(ruta, codigo, resultado.lenguaje, limites)
    hallazgos = _filtrar(resultado.hallazgos, enfoque)
    return {"ruta": ruta, "lenguaje": resultado.lenguaje, "lenguaje_nombre": NOMBRES[resultado.lenguaje],
            "lineas": resultado.lineas, "codigo": codigo,
            "hallazgos": [_hallazgo(h, i, arbol) for i, h in enumerate(hallazgos, 1)],
            "ocultos": len(resultado.hallazgos) - len(hallazgos),
            "conteo": _conteo(hallazgos), "puntaje": _calificacion(hallazgos, resultado.lineas),
            "metricas": medir(arbol), "ia": _ia(resultado),
            "optimizacion": _optimizacion(servicio, arbol, resultado.hallazgos, enfoque, set()),
            "avisos": resultado.avisos}


def analizar(solicitud: dict) -> dict:
    """solicitud = {archivos: [{ruta, codigo, lenguaje?}], contexto?: {enfoque}, externos?: {ruta: {...}}}"""
    archivos = solicitud.get("archivos") or []
    if not archivos:
        raise ValueError("No hay código que analizar.")
    if len(archivos) > MAX_ARCHIVOS:
        raise ValueError(f"Se admiten como máximo {MAX_ARCHIVOS} archivos por análisis.")
    if sum(len(a.get("codigo", "")) for a in archivos) > MAX_TOTAL:
        raise ValueError("El proyecto supera 2 MB de texto.")
    enfoque = _enfoque(solicitud)
    servicio = _servicio(solicitud.get("externos") or {})
    informes, omitidos = [], []
    for archivo in archivos:
        ruta = str(archivo.get("ruta") or "codigo")[:240]
        codigo = _normalizar(str(archivo.get("codigo", "")))
        lenguaje = archivo.get("lenguaje") or detectar(ruta, codigo)
        if not codigo.strip():
            omitidos.append({"ruta": ruta, "motivo": "está vacío"})
        elif len(codigo) > MAX_ARCHIVO:
            omitidos.append({"ruta": ruta, "motivo": "supera 400 KB"})
        elif lenguaje not in NOMBRES or lenguaje == "general":
            omitidos.append({"ruta": ruta, "motivo": "no se reconoció un lenguaje con analizador local (Java, Python, "
                                                     "JavaScript, TypeScript, C, C++ y C#). Elígelo en «Lenguaje» "
                                                     "o usa la modalidad con IA."})
        else:
            informes.append(_auditar_archivo(servicio, ruta, codigo, lenguaje, enfoque))
    return {"version": VERSION, "enfoque": enfoque, "archivos": informes, "omitidos": omitidos,
            "resumen": _resumen(informes),
            "fichas": {h["regla"]: ficha_completa(h["regla"]) for i in informes for h in i["hallazgos"]}}


def _resumen(informes: list[dict]) -> dict:
    lineas = sum(i["lineas"] for i in informes)
    general = round(sum(i["puntaje"]["general"] * i["lineas"] for i in informes) / lineas) if lineas else 0
    return {"archivos": len(informes), "lineas": lineas, "general": general,
            **{clave: sum(i["conteo"][clave] for i in informes) for clave in ("errores", "seguridad", "practicas")},
            "corregibles": sum(i["optimizacion"]["aplicados"] for i in informes),
            "ia": dict(Counter(i["ia"]["nivel"] for i in informes))}


def optimizar(solicitud: dict) -> dict:
    """Vuelve a construir el codigo optimizado sin los cambios que la persona desmarco."""
    ruta = str(solicitud.get("ruta") or "codigo")[:240]
    codigo = _normalizar(str(solicitud.get("codigo", "")))
    enfoque = _enfoque(solicitud)
    limites = ESTRICTO if enfoque == "estricto" else None
    arbol = Arbol(ruta, codigo, solicitud.get("lenguaje") or detectar(ruta, codigo), limites)
    servicio = ServicioAuditoria()
    return _optimizacion(servicio, arbol, servicio.analizar_reglas(arbol), enfoque,
                         set(solicitud.get("excluidos") or []))


def comparar(solicitud: dict) -> dict:
    """Compara dos versiones de un archivo (por ejemplo, la que propone un LLM)."""
    ruta = str(solicitud.get("ruta") or "codigo")[:240]
    antes = _normalizar(str(solicitud.get("antes", "")))
    despues = _normalizar(str(solicitud.get("despues", "")))
    lenguaje = solicitud.get("lenguaje") or detectar(ruta, antes)
    servicio = ServicioAuditoria()
    versiones = []
    for codigo in (antes, despues):
        arbol = Arbol(ruta, codigo, lenguaje)
        hallazgos = servicio.analizar_reglas(arbol)
        versiones.append((hallazgos, _calificacion(hallazgos, _contar_lineas(codigo))))
    (previos, nota_antes), (nuevos, nota_despues) = versiones
    antes_n, despues_n = Counter(h.regla for h in previos), Counter(h.regla for h in nuevos)
    return {"antes": {"conteo": _conteo(previos), "puntaje": nota_antes},
            "despues": {"conteo": _conteo(nuevos), "puntaje": nota_despues},
            "filas": filas(antes, despues),
            "resueltos": sorted((antes_n - despues_n).elements()),
            "introducidos": sorted((despues_n - antes_n).elements()),
            "rompe_sintaxis": any(h.regla == "ERR-SINTAXIS" for h in nuevos)
            and not any(h.regla == "ERR-SINTAXIS" for h in previos)}
