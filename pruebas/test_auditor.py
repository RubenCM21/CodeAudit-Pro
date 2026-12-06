"""Regresiones, servicio, detector de IA, herramientas, presentacion y fachada web.

Ejecutar desde la carpeta del proyecto: python -m unittest discover -s pruebas
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "motor"))

from codeaudit.infraestructura.herramientas import nombre_de_copia, verificar  # noqa: E402
from codeaudit.negocio.lenguaje import detectar  # noqa: E402
from codeaudit.negocio.servicio_auditoria import ServicioAuditoria  # noqa: E402
from codeaudit.presentacion import api  # noqa: E402
from codeaudit.presentacion.reportes import a_html, a_markdown  # noqa: E402

SERVICIO = ServicioAuditoria()
EXTENSION = {"java": "java", "python": "py", "javascript": "js", "cpp": "cpp", "csharp": "cs"}


def reglas_halladas(lenguaje: str, codigo: str) -> set[str]:
    resultado = SERVICIO.auditar(f"muestra.{EXTENSION[lenguaje]}", codigo)
    fallidas = [a for a in resultado.avisos if "falló" in a]
    if fallidas:
        raise AssertionError(fallidas)
    return {h.regla for h in resultado.hallazgos}


# Falsas alarmas halladas al medir codigo humano real: no deben volver.
REGRESIONES = {
    "ERR-NULO-RAMAS": ("java", "class A { void f() { Object c = null; if ((c = crear()) == null) { avisar(); } "
                               "else { c.usar(); } } }"),
    "ERR-NULO-DIRECTO": ("python", "def f(flujo):\n    modulo = None\n    import modulo\n    return modulo.usar(flujo)\n"),
    "ERR-FALLTHROUGH": ("java", "class A { void f(int n, boolean b) { switch (n) { case 1: if (b) { return; } "
                                "else { throw new IllegalStateException(); } case 2: break; } } }"),
    "ERR-HASH-EQUALS": ("java", "class A { public int hashCode(File f) { return 1; } }"),
    "ERR-DESBORDE": ("java", "class A { static final long DIA = 24 * HORA; static final int HORA = 3600; }"),
    "ERR-PUNTOYCOMA": ("java", "class A { void f() { while (leer() != null)\n ;\n } }"),
    "ERR-AUTOASIGNA": ("python", "if viejo:\n    str = str\n"),
    "ERR-FLOAT-IGUAL": ("java", "class A { boolean f(double v) { return v == 0.0; } }"),
    "SEG-DESERIAL": ("java", "class A { String f() { return (String) readObject(String.class); } }"),
    "ERR-SINTAXIS": ("cpp", "#define MACRO(x) x\nMACRO_DE_ESPACIO(nombre)\nint f() { return 0; }\n"),
}


class RegresionTest(unittest.TestCase):
    def test_falsas_alarmas_corregidas(self):
        for regla, (lenguaje, codigo) in REGRESIONES.items():
            with self.subTest(regla=regla):
                self.assertNotIn(regla, reglas_halladas(lenguaje, codigo))


class ServicioTest(unittest.TestCase):
    def test_archivo_vacio_informa_el_error_exacto(self):
        with self.assertRaisesRegex(ValueError, "vacío"):
            SERVICIO.auditar("a.java", "   \n")

    def test_lenguaje_desconocido(self):
        with self.assertRaisesRegex(ValueError, "lenguaje"):
            SERVICIO.auditar("a.zzz", "hola")

    def test_usa_las_dependencias_inyectadas(self):
        llamadas = []

        def verificador_falso(lenguaje, nombre, codigo):
            llamadas.append(lenguaje)
            return [], ["aviso falso"]

        resultado = ServicioAuditoria(verificador=verificador_falso).auditar("a.py", "x = 1\n")
        self.assertEqual(llamadas, ["python"])
        self.assertIn("aviso falso", resultado.avisos)


class ServicioTest(unittest.TestCase):
    def test_archivo_vacio_informa_el_error_exacto(self):
        with self.assertRaisesRegex(ValueError, "vacío"):
            SERVICIO.auditar("a.java", "   \n")

    def test_lenguaje_desconocido(self):
        with self.assertRaisesRegex(ValueError, "lenguaje"):
            SERVICIO.auditar("a.zzz", "hola")

    def test_reconoce_el_lenguaje_sin_nombre_de_archivo(self):
        muestras = {"python": "def f(a):\n    return a\n", "java": "public class A { }\n",
                    "javascript": "const a = () => console.log(1);\n", "cpp": "#include <iostream>\nint main() {}\n",
                    "csharp": "using System;\nnamespace X { }\n",
                    "typescript": "function f(a: number): string { return `${a}`; }\n"}
        for esperado, codigo in muestras.items():
            with self.subTest(esperado):
                self.assertEqual(detectar("pegado", codigo), esperado)

    def test_usa_las_dependencias_inyectadas(self):
        llamadas = []

        def verificador_falso(lenguaje, nombre, codigo):
            llamadas.append(lenguaje)
            return [], ["aviso falso"]

        resultado = ServicioAuditoria(verificador=verificador_falso).auditar("a.py", "x = 1\n")
        self.assertEqual(llamadas, ["python"])
        self.assertIn("aviso falso", resultado.avisos)


class DetectorIATest(unittest.TestCase):
    def test_muestra_corta_no_concluye(self):
        self.assertEqual(SERVICIO.auditar("a.py", "x = 1\n").ia.nivel, "No concluyente")

    def test_rastro_de_chat_es_evidencia_directa(self):
        codigo = "# Here is the updated code\ndef f():\n    # ... rest of the code\n    pass\n"
        self.assertEqual(SERVICIO.auditar("a.py", codigo).ia.nivel, "Evidencia directa de uso de IA")

    def test_el_modelo_en_desacuerdo_deja_sin_conclusion(self):
        codigo = "".join(f"v{i} = {i}\n" for i in range(30))
        modelo = lambda _: {"probabilidades": {"humano": 0.1, "generado_por_ia": 0.9, "refinado_por_ia": 0.0}}
        resultado = ServicioAuditoria(verificador=None, modelo=modelo).auditar("a.py", codigo)
        self.assertEqual(resultado.ia.nivel, "No concluyente")


class DetectorIATest(unittest.TestCase):
    def test_muestra_corta_no_concluye(self):
        self.assertEqual(SERVICIO.auditar("a.py", "x = 1\n").ia.nivel, "No concluyente")

    def test_rastro_de_chat_es_evidencia_directa(self):
        codigo = "# Here is the updated code\ndef f():\n    # ... rest of the code\n    pass\n"
        self.assertEqual(SERVICIO.auditar("a.py", codigo).ia.nivel, "Evidencia directa de uso de IA")

    def test_el_modelo_en_desacuerdo_deja_sin_conclusion(self):
        codigo = "".join(f"v{i} = {i}\n" for i in range(30))
        modelo = lambda _: {"probabilidades": {"humano": 0.1, "generado_por_ia": 0.9, "refinado_por_ia": 0.0}}
        resultado = ServicioAuditoria(verificador=None, modelo=modelo).auditar("a.py", codigo)
        self.assertEqual(resultado.ia.nivel, "No concluyente")


class HerramientasTest(unittest.TestCase):
    def test_el_nombre_de_la_copia_sirve_al_compilador(self):
        self.assertEqual(nombre_de_copia("java", "pegado", "public class Venta {}"), "Venta.java")
        self.assertEqual(nombre_de_copia("python", "pegado", "x = 1"), "fuente.py")
        self.assertEqual(nombre_de_copia("cpp", "../x/-o.cpp", "int a;"), "o.cpp")

    def test_no_compila_rutas_ajenas(self):
        _, avisos = verificar("cpp", "a.cpp", '#include "/etc/hostname"\n')
        self.assertTrue(any("no se compila" in a or "No se encontró" in a for a in avisos))


class PresentacionTest(unittest.TestCase):
    def test_el_html_escapa_el_codigo_del_usuario(self):
        resultado = SERVICIO.auditar("<img>.js", "function f(a) { return eval('<script>' + a); }\n")
        pagina = a_html([resultado])
        self.assertNotIn("<script>", pagina)
        self.assertNotIn("<img>", pagina)

    def test_markdown_tiene_las_tres_secciones(self):
        informe = a_markdown([SERVICIO.auditar("a.py", "x = 1\n")])
        for titulo in ("1. ¿Fue generado con IA?", "2. Errores", "3. Malas prácticas"):
            self.assertIn(titulo, informe)


class FachadaWebTest(unittest.TestCase):
    def test_entrega_todo_serializable(self):
        salida = api.analizar({"archivos": [{"ruta": "a.py", "codigo": "def f(a=[]):\r\n    return a\r\n"}]})
        json.dumps(salida)
        archivo = salida["archivos"][0]
        self.assertEqual(archivo["hallazgos"][0]["regla"], "ERR-ARG-MUTABLE")
        self.assertIn("ejemplo", salida["fichas"]["ERR-ARG-MUTABLE"])
        self.assertIn("if a is None", archivo["optimizacion"]["codigo"])
        self.assertGreater(archivo["optimizacion"]["puntaje_despues"]["general"], archivo["puntaje"]["general"])

    def test_omite_lo_que_no_puede_analizar_y_dice_por_que(self):
        salida = api.analizar({"archivos": [{"ruta": "a.rs", "codigo": "fn main() {}"},
                                            {"ruta": "b.py", "codigo": "   "}]})
        self.assertEqual([o["ruta"] for o in salida["omitidos"]], ["a.rs", "b.py"])

    def test_el_enfoque_cambia_la_exigencia(self):
        codigo = "def f(a, b, c, d, e):\n    x = 1\n    return a + b + c + d + e + x\n"
        total = lambda enfoque: len(api.analizar({"archivos": [{"ruta": "a.py", "codigo": codigo}],
                                                  "contexto": {"enfoque": enfoque}})["archivos"][0]["hallazgos"])
        self.assertLessEqual(total("pragmatico"), total("equilibrado"))
        self.assertLess(total("equilibrado"), total("estricto"))

    def test_integra_lo_que_informa_el_compilador_local(self):
        externos = {"A.java": {"hallazgos": [{"regla": "COMP-ERROR", "linea": 1, "mensaje": "falta ;",
                                              "origen": "javac"}], "avisos": ["javac 21"]}}
        archivo = api.analizar({"archivos": [{"ruta": "A.java", "codigo": "class A { }\n"}],
                                "externos": externos})["archivos"][0]
        self.assertEqual(archivo["hallazgos"][0]["origen"], "javac")
        self.assertIn("javac 21", archivo["avisos"])

    def test_compara_dos_versiones(self):
        salida = api.comparar({"ruta": "a.py", "antes": "def f(a):\n    return a == None\n",
                               "despues": "def f(a):\n    return a is None\n"})
        self.assertEqual(salida["resueltos"], ["MP-COMPARA-NONE"])
        self.assertEqual(salida["introducidos"], [])
        self.assertFalse(salida["rompe_sintaxis"])


if __name__ == "__main__":
    unittest.main()
