"""El codigo optimizado: cada arreglo se aplica, desaparece el hallazgo y no se rompe nada."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "motor"))

from codeaudit.datos.ejemplos_reglas import CASOS  # noqa: E402
from codeaudit.negocio.correcciones import ARREGLOS  # noqa: E402
from codeaudit.presentacion import api  # noqa: E402

EXTENSION = {"java": "java", "python": "py", "javascript": "js", "typescript": "ts", "cpp": "cpp",
             "csharp": "cs", "tsx": "tsx"}
# Reglas cuyo ejemplo general no admite arreglo automatico: aqui va uno que si lo admite.
OTROS = {
    "SEG-BUFFER": ("cpp", "void f(const char* o) {\n    char d[10];\n    strcpy(d, o);\n}\n"),
    "SEG-DESERIAL": ("python", "import yaml\n\ndef f(t):\n    return yaml.load(t)\n"),
    "SEG-XSS": ("javascript", "function f(elemento, nombre) {\n  elemento.innerHTML = nombre;\n}\n"),
    "SEG-ALEATORIO": ("python", "import random\n\ndef f(letras):\n    token = random.choice(letras)\n    return token\n"),
}


def optimizar(lenguaje, codigo, excluidos=()):
    return api.optimizar({"ruta": f"muestra.{EXTENSION[lenguaje]}", "codigo": codigo, "excluidos": list(excluidos)})


class TestCorrecciones(unittest.TestCase):
    def test_cada_arreglo_resuelve_su_hallazgo(self):
        for regla in ARREGLOS:
            lenguaje, codigo = OTROS.get(regla, CASOS[regla][:2])
            with self.subTest(regla):
                aplicados = [c["regla"] for c in optimizar(lenguaje, codigo)["cambios"] if c["aplicado"]]
                self.assertIn(regla, aplicados)

    def test_no_toca_lo_que_cambiaria_el_significado(self):
        casos = {
            "bool? en C#": ("csharp", "class A { void G(bool? b) { if (b == true) { H(); } } }\n", "b == true"),
            "var redeclarada": ("javascript", "function f() {\n  var x = 1;\n  var x = 2;\n  return x;\n}\n", "var x = 2"),
            "HTML literal": ("javascript", "function f(e, t) {\n  e.innerHTML = '<b>' + t;\n}\n", "innerHTML"),
            "puntero sin tamaño": ("cpp", "void f(char* d, char* o) {\n    strcpy(d, o);\n}\n", "strcpy(d, o)"),
        }
        for nombre, (lenguaje, codigo, debe_seguir) in casos.items():
            with self.subTest(nombre):
                self.assertIn(debe_seguir, optimizar(lenguaje, codigo)["codigo"])

    def test_los_errores_se_corrigen_antes_que_el_estilo(self):
        codigo = ("class A {\n    boolean esAdmin(String rol) {\n        if (rol == \"admin\") {\n"
                  "            return true;\n        }\n        return false;\n    }\n}\n")
        self.assertIn('return "admin".equals(rol);', optimizar("java", codigo)["codigo"])

    def test_se_puede_desmarcar_un_cambio(self):
        codigo = "def f(a):\n    return a == None\n"
        identificador = optimizar("python", codigo)["cambios"][0]["id"]
        resultado = optimizar("python", codigo, [identificador])
        self.assertEqual(resultado["codigo"], codigo)
        self.assertTrue(resultado["cambios"][0]["excluido"])


if __name__ == "__main__":
    unittest.main()
