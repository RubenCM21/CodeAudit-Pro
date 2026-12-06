import json
import logging
import subprocess
from pathlib import Path

import requests

LOG = logging.getLogger(__name__)
CONSULTA = "SELECT id, nombre FROM productos WHERE nombre = %s"
ESPERA_SEGUNDOS = 10


def agregar(producto, lista=None):
    nueva = list(lista or [])
    nueva.append(producto)
    return nueva


def buscar(cursor, nombre):
    cursor.execute(CONSULTA, (nombre,))
    return cursor.fetchall()


def respaldar(archivo: Path, destino: Path):
    subprocess.run(["cp", str(archivo), str(destino)], check=True)
    with archivo.open(encoding="utf-8") as datos:
        return json.load(datos)


def sincronizar(sesion: requests.Session, url: str):
    try:
        respuesta = sesion.get(url, timeout=ESPERA_SEGUNDOS)
        respuesta.raise_for_status()
    except requests.RequestException:
        LOG.exception("No se pudo sincronizar %s", url)
        raise
    return respuesta.json()
