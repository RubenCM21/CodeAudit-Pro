"""Lee un proyecto en ZIP sin escribir nada en disco y descartando entradas peligrosas."""
from __future__ import annotations

import io
import zipfile
from pathlib import PurePosixPath

from ..infraestructura.sintaxis import EXTENSIONES
from .fuentes import IGNORADAS

SIN_ANALIZADOR = {".go", ".rs", ".php", ".rb", ".kt", ".swift", ".sql", ".sh", ".scala", ".dart", ".lua", ".vb"}
MAX_ZIP, MAX_ENTRADAS, MAX_ARCHIVO, MAX_TOTAL, MAX_CODIGOS = 4_000_000, 600, 400_000, 2_000_000, 40


def desempaquetar(contenido: bytes) -> dict:
    """Devuelve {archivos: [{ruta, codigo}], omitidos: [{ruta, motivo}]}."""
    if len(contenido) > MAX_ZIP:
        raise ValueError("El ZIP supera 4 MB.")
    try:
        paquete = zipfile.ZipFile(io.BytesIO(contenido))
    except zipfile.BadZipFile as fallo:
        raise ValueError("El archivo no es un ZIP válido.") from fallo
    entradas = paquete.infolist()
    if len(entradas) > MAX_ENTRADAS:
        raise ValueError(f"El ZIP tiene más de {MAX_ENTRADAS} entradas.")
    archivos, omitidos, total = [], [], 0
    for entrada in sorted(entradas, key=lambda e: e.filename):
        ruta = PurePosixPath(entrada.filename.replace("\\", "/"))
        if entrada.is_dir() or IGNORADAS & set(ruta.parts) or "__MACOSX" in ruta.parts:
            continue
        if ruta.is_absolute() or ".." in ruta.parts:
            omitidos.append({"ruta": str(ruta), "motivo": "ruta no permitida"})
        elif ruta.suffix.lower() not in EXTENSIONES:
            if ruta.suffix.lower() in SIN_ANALIZADOR:
                omitidos.append({"ruta": str(ruta), "motivo": "lenguaje sin analizador local"})
        elif entrada.flag_bits & 0x1:
            omitidos.append({"ruta": str(ruta), "motivo": "está cifrado"})
        elif entrada.file_size > MAX_ARCHIVO:
            omitidos.append({"ruta": str(ruta), "motivo": "supera 400 KB"})
        elif len(archivos) >= MAX_CODIGOS or total + entrada.file_size > MAX_TOTAL:
            omitidos.append({"ruta": str(ruta), "motivo": "se alcanzó el límite del proyecto"})
        else:
            datos = paquete.open(entrada).read(MAX_ARCHIVO + 1)
            if len(datos) > MAX_ARCHIVO or b"\x00" in datos:
                omitidos.append({"ruta": str(ruta), "motivo": "no es texto o supera el tamaño"})
                continue
            total += len(datos)
            archivos.append({"ruta": str(ruta), "codigo": datos.decode("utf-8-sig", "replace").replace("\r\n", "\n")})
    if not archivos:
        raise ValueError("El ZIP no contiene código de los lenguajes admitidos.")
    return {"archivos": archivos, "omitidos": omitidos}
