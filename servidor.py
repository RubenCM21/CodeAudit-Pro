"""Modo local: sirve la pagina en 127.0.0.1 y añade los compiladores y linters del equipo.

Uso:  python servidor.py  [--puerto 8137] [--sin-abrir]

No ejecuta el codigo analizado. Solo atiende a este equipo.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import webbrowser
from dataclasses import asdict
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "motor"))

from codeaudit.infraestructura import herramientas  # noqa: E402
from codeaudit.negocio.lenguaje import detectar  # noqa: E402

MAX_CUERPO = 2_500_000
MAX_ARCHIVOS = 40
CARPETAS_PUBLICAS = ("assets", "web", "motor", "datos")


def disponibles() -> list[str]:
    return [programa for programa, _ in herramientas.VERIFICADORES.values() if shutil.which(programa)]


def compilar(archivos: list[dict]) -> dict:
    externos = {}
    for archivo in archivos[:MAX_ARCHIVOS]:
        ruta = str(archivo.get("ruta") or "codigo")[:240]
        codigo = str(archivo.get("codigo") or "")
        lenguaje = archivo.get("lenguaje") or detectar(ruta, codigo)
        if not codigo.strip():
            continue
        hallazgos, avisos = herramientas.verificar(lenguaje, ruta, codigo)
        externos[ruta] = {"hallazgos": [asdict(h) for h in hallazgos], "avisos": avisos}
    return externos


class Manejador(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript",
                      ".json": "application/json", ".wasm": "application/wasm", ".woff2": "font/woff2",
                      ".svg": "image/svg+xml", ".py": "text/plain; charset=utf-8", ".css": "text/css"}

    def _anfitrion_valido(self) -> bool:
        """Evita que otra pagina llegue al servidor apuntando un dominio a 127.0.0.1."""
        puerto = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{puerto}", f"localhost:{puerto}")

    def _json(self, datos: dict, estado: int = HTTPStatus.OK) -> None:
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _publica(self) -> bool:
        partes = [p for p in unquote(urlsplit(self.path).path).split("/") if p]
        if any(p.startswith(".") or "\\" in p for p in partes):
            return False
        return not partes or partes == ["index.html"] or partes[0] in CARPETAS_PUBLICAS

    def do_GET(self):
        if not self._anfitrion_valido():
            return self.send_error(HTTPStatus.FORBIDDEN)
        if urlsplit(self.path).path == "/api/estado":
            return self._json({"servicio": "codeaudit", "herramientas": disponibles()})
        if not self._publica():
            return self.send_error(HTTPStatus.NOT_FOUND)
        return super().do_GET()

    def do_HEAD(self):
        if not self._anfitrion_valido() or not self._publica():
            return self.send_error(HTTPStatus.NOT_FOUND)
        return super().do_HEAD()

    def do_POST(self):
        origen = self.headers.get("Origin")
        puerto = self.server.server_address[1]
        if not self._anfitrion_valido() or (origen and origen not in
                                            (f"http://127.0.0.1:{puerto}", f"http://localhost:{puerto}")):
            return self.send_error(HTTPStatus.FORBIDDEN)
        # Exigir JSON obliga al navegador a pedir permiso (CORS) antes de un envio desde otra pagina.
        if self.path != "/api/compilar" or not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self.send_error(HTTPStatus.NOT_FOUND)
        try:
            largo = int(self.headers.get("Content-Length") or 0)
            if not 0 < largo <= MAX_CUERPO:
                return self._json({"error": "La petición está vacía o es demasiado grande."}, HTTPStatus.BAD_REQUEST)
            archivos = json.loads(self.rfile.read(largo))["archivos"]
            return self._json({"externos": compilar(archivos)})
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._json({"error": "Petición no válida."}, HTTPStatus.BAD_REQUEST)

    def list_directory(self, path):
        self.send_error(HTTPStatus.NOT_FOUND)
        return None

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def log_message(self, formato, *argumentos):
        pass


def crear(puerto: int) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", puerto), partial(Manejador, directory=str(RAIZ)))


def main() -> None:
    opciones = argparse.ArgumentParser(description="CodeAudit Pro en modo local")
    opciones.add_argument("--puerto", type=int, default=8137)
    opciones.add_argument("--sin-abrir", action="store_true", help="no abrir el navegador")
    argumentos = opciones.parse_args()
    try:
        servidor = crear(argumentos.puerto)
    except OSError:
        sys.exit(f"El puerto {argumentos.puerto} está ocupado. Prueba con --puerto 8200.")
    direccion = f"http://127.0.0.1:{argumentos.puerto}/"
    print(f"CodeAudit Pro en {direccion}  (Ctrl+C para detener)")
    print("Compiladores y linters disponibles:", ", ".join(disponibles()) or "ninguno (solo reglas propias)")
    if not argumentos.sin_abrir:
        webbrowser.open(direccion)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
