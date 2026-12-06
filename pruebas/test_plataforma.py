"""Fachada web, deteccion de lenguaje, lectura de ZIP, servidor local y manifiesto."""
import io
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "herramientas"))

import generar_manifiesto  # noqa: E402
import servidor  # noqa: E402
from codeaudit.datos.paquete import desempaquetar  # noqa: E402
from codeaudit.infraestructura.herramientas import INCLUDE_PELIGROSO  # noqa: E402
from codeaudit.negocio.lenguaje import detectar  # noqa: E402
from codeaudit.presentacion import api, puente  # noqa: E402


class TestApi(unittest.TestCase):
    def test_todos_los_ejemplos_se_analizan(self):
        ejemplos = json.loads((RAIZ / "datos" / "ejemplos.json").read_text(encoding="utf-8"))["ejemplos"]
        respuesta = api.analizar({"archivos": ejemplos})
        self.assertEqual(len(ejemplos), len(respuesta["archivos"]))
        self.assertEqual([], respuesta["omitidos"])
        json.dumps(respuesta)  # todo debe poder viajar al navegador

    def test_optimizar_respeta_los_cambios_excluidos(self):
        codigo = "def f(a, b=[]):\n    return a is 'x'\n"
        completo = api.optimizar({"ruta": "a.py", "codigo": codigo})
        self.assertGreater(completo["aplicados"], 0)
        todos = [c["id"] for c in completo["cambios"]]
        self.assertEqual(codigo, api.optimizar({"ruta": "a.py", "codigo": codigo, "excluidos": todos})["codigo"])

    def test_comparar_avisa_si_la_propuesta_rompe_la_sintaxis(self):
        respuesta = api.comparar({"ruta": "a.py", "antes": "x = 1\n", "despues": "x = (\n"})
        self.assertTrue(respuesta["rompe_sintaxis"])

    def test_puente_devuelve_el_error_como_dato(self):
        respuesta = json.loads(puente.ejecutar("analizar", json.dumps({"archivos": []})))
        self.assertFalse(respuesta["ok"])


class TestLenguaje(unittest.TestCase):
    def test_reconoce_codigo_pegado(self):
        casos = {"python": "for i in range(3):\n    print(i)\n", "java": "public static int f(int[] a) { return a.length; }",
                 "cpp": "#include <vector>\nint main() { return 0; }\n", "csharp": "using System;\nclass A {}\n",
                 "javascript": "const a = require('a');\nconsole.log(a);\n", "typescript": "const a: number = 1;\n",
                 "general": "hola mundo"}
        for esperado, codigo in casos.items():
            with self.subTest(esperado):
                self.assertEqual(esperado, detectar("codigo", codigo))


class TestZip(unittest.TestCase):
    def test_descarta_entradas_peligrosas_o_no_admitidas(self):
        memoria = io.BytesIO()
        with zipfile.ZipFile(memoria, "w") as z:
            z.writestr("src/a.py", "x = 1\n")
            z.writestr("../fuera.py", "x = 1\n")
            z.writestr("/abs.py", "x = 1\n")
            z.writestr("b.py", b"\x00\x01")
            z.writestr("c.go", "package main\n")
        resultado = desempaquetar(memoria.getvalue())
        self.assertEqual(["src/a.py"], [a["ruta"] for a in resultado["archivos"]])
        self.assertEqual(4, len(resultado["omitidos"]))

    def test_rechaza_lo_que_no_es_un_zip(self):
        with self.assertRaises(ValueError):
            desempaquetar(b"no soy un zip")


class TestModoLocal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = servidor.crear(0)
        cls.base = f"http://127.0.0.1:{cls.servidor.server_address[1]}"
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def estado(self, ruta, cabeceras=None, datos=None):
        try:
            with self.abrir(urllib.request.Request(self.base + ruta, data=datos, headers=cabeceras or {})) as r:
                return r.status
        except urllib.error.HTTPError as fallo:
            return fallo.code

    def test_solo_publica_la_pagina(self):
        self.assertEqual(200, self.estado("/"))
        self.assertEqual(200, self.estado("/api/estado"))
        for ruta in ("/servidor.py", "/.git/config", "/README.md", "/web/%2e%2e/servidor.py"):
            with self.subTest(ruta):
                self.assertEqual(404, self.estado(ruta))

    def test_rechaza_otros_origenes(self):
        self.assertEqual(403, self.estado("/api/estado", {"Host": "otro.sitio"}))
        cabeceras = {"Content-Type": "application/json", "Origin": "https://otro.sitio"}
        self.assertEqual(403, self.estado("/api/compilar", cabeceras, b'{"archivos": []}'))

    def test_no_compila_includes_fuera_de_la_carpeta(self):
        for codigo in ('#include "/etc/passwd"\n', '#include "../x"\n', "#define X 1\n#include X\n"):
            with self.subTest(codigo):
                self.assertTrue(INCLUDE_PELIGROSO.search(codigo))
        self.assertFalse(INCLUDE_PELIGROSO.search('#include <vector>\n#include "a/b.h"\n'))


class TestManifiesto(unittest.TestCase):
    def test_el_navegador_recibe_el_motor_al_dia(self):
        guardado = json.loads((RAIZ / "motor" / "manifiesto.json").read_text(encoding="utf-8"))
        self.assertEqual(generar_manifiesto.contenido(), guardado,
                         "ejecuta: python herramientas/generar_manifiesto.py")


if __name__ == "__main__":
    unittest.main()
