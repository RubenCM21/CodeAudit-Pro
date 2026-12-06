"""Aplica las correcciones propuestas y comprueba cada una volviendo a analizar el codigo.

Trabaja en pasadas: cuando dos correcciones tocan el mismo tramo, la de menor prioridad se aplica
en la pasada siguiente, sobre el codigo ya corregido. Primero van errores y seguridad.
"""
from __future__ import annotations

import difflib
from collections import Counter

from ..datos import catalogo
from ..infraestructura.sintaxis import Arbol
from ..modelos import Hallazgo
from .correcciones import SEGURA, Cambio, aplicar, compatibles, proponer
from .diferencias import filas

GRAVES = ("error", "seguridad")
AL_FINAL = {"MP-LLAVES": 2, "MP-COMENTARIO-OBVIO": 1, "MP-CODIGO-COMENTADO": 1}
PASADAS, MAXIMO = 3, 250


def _prioridad(cambio: Cambio) -> tuple:
    ficha = catalogo.ficha(cambio.regla)
    return (ficha["tipo"] not in GRAVES, AL_FINAL.get(cambio.regla, 0), cambio.nivel != SEGURA, cambio.linea,
            cambio.regla)


def _graves(hallazgos: list[Hallazgo]) -> Counter:
    return Counter(h.regla for h in hallazgos if catalogo.ficha(h.regla)["tipo"] in GRAVES)


class _Pasada:
    """Una version del codigo y las comprobaciones que se hacen sobre ella."""

    def __init__(self, analizar, arbol: Arbol, hallazgos: list[Hallazgo]):
        self._analizar = analizar
        self.arbol = arbol
        self.hallazgos = hallazgos

    def motivo_de_rechazo(self, base: list[Cambio], nuevos: list[Cambio],
                          antes: list[Hallazgo]) -> tuple[str, list[Hallazgo]]:
        """Devuelve ('', hallazgos resultantes) si 'nuevos' se puede añadir a 'base'."""
        resultado = Arbol(self.arbol.ruta, aplicar(self.arbol.codigo, base + nuevos), self.arbol.lenguaje,
                          self.arbol.limites)
        if resultado.raiz.has_error and not self.arbol.raiz.has_error:
            return "produciría un error de sintaxis", []
        despues = self._analizar(resultado)
        aparecidos = _graves(despues) - _graves(antes)
        if aparecidos:
            return "introduciría otro hallazgo: " + ", ".join(sorted(aparecidos)), []
        previos, posteriores = Counter(h.regla for h in antes), Counter(h.regla for h in despues)
        lineas = Counter(regla for regla, _ in {(c.regla, c.linea) for c in nuevos})
        if any(previos[regla] - posteriores[regla] < cuantos for regla, cuantos in lineas.items()):
            return "al volver a analizar, el hallazgo seguía presente", []
        return "", despues

    def verificar(self, candidatos: list[Cambio]) -> tuple[list[Cambio], dict[Cambio, str]]:
        """Prueba en bloque y, si algo falla, parte el bloque hasta aislar el cambio culpable."""
        aceptados: list[Cambio] = []
        rechazados: dict[Cambio, str] = {}
        actuales = self.hallazgos
        pendientes = [candidatos] if candidatos else []
        while pendientes:
            grupo = pendientes.pop(0)
            motivo, despues = self.motivo_de_rechazo(aceptados, grupo, actuales)
            if not motivo:
                aceptados += grupo
                actuales = despues
            elif len(grupo) == 1:
                rechazados[grupo[0]] = motivo
            else:
                mitad = len(grupo) // 2
                pendientes[:0] = [grupo[:mitad], grupo[mitad:]]
        return aceptados, rechazados


class Optimizador:
    """analizar(arbol) -> hallazgos: la misma funcion de reglas que usa la auditoria."""

    def __init__(self, analizar):
        self._analizar = analizar

    @staticmethod
    def _identificar(arbol: Arbol, cambios: list[Cambio]) -> dict[Cambio, str]:
        """El identificador usa el texto de la linea, no su numero, para sobrevivir a otras ediciones."""
        veces: Counter = Counter()
        identificadores = {}
        for cambio in sorted(cambios, key=lambda c: (c.linea, c.regla)):
            clave = f"{cambio.regla}|{arbol.fragmento(cambio.linea)[:80]}"
            veces[clave] += 1
            identificadores[cambio] = f"{clave}|{veces[clave]}"
        return identificadores

    def optimizar(self, arbol: Arbol, hallazgos: list[Hallazgo], excluidos: set[str] | None = None) -> dict:
        """excluidos = identificadores que la persona desmarco; el resto de lo verificado se aplica."""
        excluidos = excluidos or set()
        registro: dict[str, dict] = {}
        actual, actuales = arbol, hallazgos
        for pasada in range(1, PASADAS + 1):
            todas = sorted(proponer(actual, actuales), key=_prioridad)[:MAXIMO]
            ids = self._identificar(actual, todas)
            nuevas = [c for c in todas if ids[c] not in registro or registro[ids[c]]["aplazado"]]
            elegibles = compatibles([c for c in nuevas if ids[c] not in excluidos])
            aceptados, rechazados = _Pasada(self._analizar, actual, actuales).verificar(elegibles)
            for cambio in nuevas:
                excluido = ids[cambio] in excluidos
                aplazado = not excluido and cambio not in elegibles
                registro[ids[cambio]] = {
                    "id": ids[cambio], "regla": cambio.regla, "linea": cambio.linea, "pasada": pasada,
                    "nivel": cambio.nivel, "descripcion": cambio.descripcion,
                    "original": actual.fragmento(cambio.linea), "aplicado": cambio in aceptados,
                    "excluido": excluido, "aplazado": aplazado,
                    "motivo": rechazados.get(cambio, "toca el mismo tramo que otra corrección" if aplazado else "")}
            if not aceptados:
                break
            actual = Arbol(arbol.ruta, aplicar(actual.codigo, aceptados), arbol.lenguaje, arbol.limites)
            actuales = self._analizar(actual)
        diferencia = "".join(difflib.unified_diff(
            arbol.codigo.splitlines(keepends=True), actual.codigo.splitlines(keepends=True),
            f"original/{arbol.ruta}", f"optimizado/{arbol.ruta}"))
        # Un cambio aplazado que sigue haciendo falta reaparece en una pasada posterior con su texto nuevo.
        lista = sorted((c for c in registro.values() if not c["aplazado"]),
                       key=lambda c: (c["pasada"], c["linea"], c["regla"]))
        return {"codigo": actual.codigo, "diff": diferencia, "filas": filas(arbol.codigo, actual.codigo),
                "cambios": lista,
                "aplicados": sum(c["aplicado"] for c in lista), "antes": len(hallazgos), "despues": len(actuales),
                "restantes": actuales}
