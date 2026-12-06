"""Entidades que se intercambian entre las capas."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Hallazgo:
    regla: str
    linea: int
    mensaje: str
    evidencia: str = ""
    confianza: str = "alta"
    origen: str = "reglas"


@dataclass(frozen=True)
class Senal:
    clave: str
    nombre: str
    valor: str
    puntos: float
    lineas: tuple[int, ...] = ()


@dataclass
class ResultadoIA:
    nivel: str
    puntaje: float
    senales: list[Senal] = field(default_factory=list)
    evidencia_directa: list[Senal] = field(default_factory=list)
    modelo: dict | None = None
    preguntas: list[str] = field(default_factory=list)
    nota: str = ""


@dataclass
class ResultadoArchivo:
    ruta: str
    lenguaje: str
    lineas: int
    hallazgos: list[Hallazgo] = field(default_factory=list)
    ia: ResultadoIA | None = None
    avisos: list[str] = field(default_factory=list)
