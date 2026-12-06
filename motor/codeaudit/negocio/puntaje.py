"""Indice de calidad explicable (orientativo, no es una medida de fiabilidad).

Para cada dimension se suma una penalizacion por regla: peso segun severidad, y cada repeticion
adicional de la misma regla cuenta un 35 % (como maximo tres). Se normaliza por el tamaño.
"""
from __future__ import annotations

from collections import Counter

PESOS = {"alta": 10.0, "media": 4.0, "baja": 1.0}
DIMENSIONES = (("fiabilidad", "error", 0.45), ("seguridad", "seguridad", 0.35),
               ("mantenibilidad", "practica", 0.20))


def calificar(fichas: list[tuple[str, str, str]], lineas: int, hay_error_sintaxis: bool) -> dict:
    """fichas = [(regla, tipo, severidad)]."""
    escala = max(0.7, 0.65 + max(1, lineas) / 180)
    notas, total = {}, 0.0
    for nombre, tipo, peso in DIMENSIONES:
        repeticiones = Counter((regla, sev) for regla, t, sev in fichas if t == tipo)
        carga = sum(PESOS[sev] * (1 + 0.35 * min(veces - 1, 3)) for (_, sev), veces in repeticiones.items())
        nota = round(100 / (1 + carga / (30 * escala)))
        if nombre == "fiabilidad" and hay_error_sintaxis:
            nota = min(nota, 35)
        notas[nombre] = nota
        total += peso * nota
    graves = sum(1 for _, tipo, severidad in fichas if tipo != "practica" and severidad == "alta")
    tope = 49 if graves >= 3 else 69 if graves else 100  # con un defecto grave no puede ser A ni B
    general = round(min(total, min(notas.values()) + 35, tope))
    letra = "A" if general >= 90 else "B" if general >= 75 else "C" if general >= 60 else "D" if general >= 40 else "E"
    return {"general": general, "letra": letra, **notas,
            "formula": "General = 45 % fiabilidad + 35 % seguridad + 20 % mantenibilidad. No supera en más de 35 "
                       "puntos a la dimensión más baja; con un defecto grave el tope es 69 y con tres, 49."}
