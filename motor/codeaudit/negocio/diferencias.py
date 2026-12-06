"""Filas para mostrar dos versiones lado a lado."""
from __future__ import annotations

from difflib import SequenceMatcher


def filas(antes: str, despues: str, contexto: int = 3) -> list[list]:
    """Cada fila es [tipo, numero_antes, texto_antes, numero_despues, texto_despues] o ["salto"]."""
    a, b = antes.split("\n"), despues.split("\n")
    salida: list[list] = []
    for grupo in SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(contexto):
        if salida:
            salida.append(["salto"])
        for tipo, i1, i2, j1, j2 in grupo:
            for paso in range(max(i2 - i1, j2 - j1)):
                i = i1 + paso if i1 + paso < i2 else None
                j = j1 + paso if j1 + paso < j2 else None
                salida.append(["igual" if tipo == "equal" else "cambio",
                               None if i is None else i + 1, "" if i is None else a[i],
                               None if j is None else j + 1, "" if j is None else b[j]])
    return salida
