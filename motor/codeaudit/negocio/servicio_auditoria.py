"""Servicio principal: coordina reglas, herramientas y deteccion de IA."""
from __future__ import annotations

import re
from dataclasses import replace
from typing import Callable

from ..datos import catalogo
from ..infraestructura.sintaxis import Arbol
from ..modelos import Hallazgo, ResultadoArchivo
from .detector_ia import analizar_ia
from .lenguaje import detectar as detectar_lenguaje
from .reglas import REGLAS
from .reglas.errores import usa_macros

ORDEN = {"alta": 0, "media": 1, "baja": 2}
SUELTAS = {"expression_statement", "local_variable_declaration", "if_statement", "try_statement",
           "for_statement", "while_statement", "switch_expression", "declaration"}
Verificador = Callable[[str, str, str], tuple[list[Hallazgo], list[str]]]
Modelo = Callable[[str], dict]


def es_fragmento(arbol: Arbol) -> bool:
    """Sentencias sueltas en Java o C++, que ningun compilador aceptaria."""
    if arbol.lenguaje not in ("java", "cpp"):
        return False
    sueltas = SUELTAS - ({"declaration"} if arbol.lenguaje == "cpp" else set())
    return any(h.type in sueltas for h in arbol.raiz.named_children)


class ServicioAuditoria:
    """Las dependencias externas se inyectan para poder sustituirlas en pruebas."""

    def __init__(self, verificador: Verificador | None = None, modelo: Modelo | None = None):
        self._verificador = verificador
        self._modelo = modelo

    def analizar_reglas(self, arbol: Arbol) -> list[Hallazgo]:
        """Solo las reglas propias; lo usa el optimizador para comprobar cada correccion."""
        return self._ordenar(self._aplicar_reglas(arbol, []))

    def auditar(self, nombre: str, codigo: str, lenguaje: str | None = None,
                limites: dict | None = None) -> ResultadoArchivo:
        if not codigo.strip():
            raise ValueError("El archivo está vacío: no hay nada que auditar.")
        lenguaje = lenguaje or detectar_lenguaje(nombre, codigo)
        if lenguaje == "general":
            raise ValueError("No se reconoce el lenguaje: indíquelo o use una extensión conocida.")
        arbol = Arbol(nombre, codigo, lenguaje, limites)
        resultado = ResultadoArchivo(nombre, lenguaje, len(codigo.rstrip("\n").split("\n")))
        hallazgos = self._aplicar_reglas(arbol, resultado.avisos)
        if arbol.raiz.has_error and usa_macros(arbol):
            resultado.avisos.append("Hay macros del preprocesador que el análisis no interpreta: "
                                    "los errores de sintaxis los decide el compilador.")
        if self._verificador and es_fragmento(arbol):
            resultado.avisos.append("Es un fragmento sin clase ni función: no se envió al compilador.")
        elif self._verificador:
            externos, avisos = self._verificador(lenguaje, nombre, codigo)
            externos = [Hallazgo(h.regla, h.linea, h.mensaje, arbol.fragmento(h.linea), h.confianza, h.origen)
                        for h in externos]
            hallazgos = self._sin_repetir_sintaxis(hallazgos, externos)
            resultado.avisos += avisos
        resultado.hallazgos = self._ordenar(hallazgos)
        resultado.ia = analizar_ia(arbol, self._modelo(codigo) if self._modelo else None)
        return resultado

    @staticmethod
    def _sin_repetir_sintaxis(propios: list[Hallazgo], externos: list[Hallazgo]) -> list[Hallazgo]:
        """Un mismo error de sintaxis visto por las reglas y por la herramienta se muestra una vez."""
        de_sintaxis = re.compile(r"(?i)syntax|expected|unexpected|se esperaba")
        resultado, usados = [], set()
        for h in propios:
            iguales = [e for e in externos if h.regla == "ERR-SINTAXIS" and e.linea == h.linea
                       and de_sintaxis.search(e.mensaje)]
            if iguales:
                usados.update(map(id, iguales))
                h = replace(h, mensaje=f"{h.mensaje} {iguales[0].origen}: {iguales[0].mensaje}")
            resultado.append(h)
        return resultado + [e for e in externos if id(e) not in usados]

    @staticmethod
    def _aplicar_reglas(arbol: Arbol, avisos: list[str]) -> list[Hallazgo]:
        hallazgos: list[Hallazgo] = []
        for regla in REGLAS:
            try:
                hallazgos += list(regla(arbol))
            except Exception as fallo:  # una regla defectuosa no debe tumbar la auditoria
                avisos.append(f"La regla '{regla.__name__}' falló y se omitió: {type(fallo).__name__}: {fallo}")
        return hallazgos

    @staticmethod
    def _ordenar(hallazgos: list[Hallazgo]) -> list[Hallazgo]:
        unicos: dict[tuple, Hallazgo] = {}
        for h in hallazgos:
            # Un riesgo por linea: si el patron y el analisis de flujo coinciden, queda el que explica el recorrido.
            clave = (h.regla, h.linea, "" if h.regla.startswith("SEG-") else h.mensaje)
            if clave not in unicos or h.mensaje.startswith("Un dato externo"):
                unicos[clave] = h
        return sorted(unicos.values(),
                      key=lambda h: (ORDEN[catalogo.ficha(h.regla)["severidad"]], h.linea, h.regla))
