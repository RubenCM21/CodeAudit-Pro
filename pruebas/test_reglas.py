"""Cada regla: detecta su caso con defecto y respeta su caso correcto."""
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "motor"))

from codeaudit.datos import catalogo  # noqa: E402
from codeaudit.datos.ejemplos_reglas import CASOS  # noqa: E402
from codeaudit.negocio.servicio_auditoria import ServicioAuditoria  # noqa: E402

EXTENSION = {"java": "java", "python": "py", "javascript": "js", "typescript": "ts", "cpp": "cpp",
             "csharp": "cs", "tsx": "tsx"}


def reglas_de(lenguaje, codigo):
    resultado = ServicioAuditoria(verificador=None).auditar(f"muestra.{EXTENSION[lenguaje]}", codigo)
    assert not [a for a in resultado.avisos if "falló" in a], resultado.avisos
    return {h.regla for h in resultado.hallazgos}


class TestReglas(unittest.TestCase):
    def test_detecta_el_defecto(self):
        for clave, (lenguaje, mal, _) in CASOS.items():
            with self.subTest(clave):
                self.assertIn(clave, reglas_de(lenguaje, mal))

    def test_respeta_el_caso_correcto(self):
        for clave, (lenguaje, _, bien) in CASOS.items():
            with self.subTest(clave):
                self.assertNotIn(clave, reglas_de(lenguaje, bien))

    def test_toda_regla_propia_tiene_caso_y_ficha_completa(self):
        externas = {"COMP-ERROR", "COMP-AVISO", "LINT-AVISO"}
        self.assertEqual(set(catalogo.reglas()) - externas, set(CASOS))
        campos = {"severidad", "categoria", "titulo", "porque", "correccion", "reconocer", "excepciones",
                  "referencia", "tipo"}
        for clave, ficha in catalogo.reglas().items():
            with self.subTest(clave):
                self.assertEqual(campos, set(ficha))
                self.assertTrue(all(ficha.values()))


class TestFlujoDeDatos(unittest.TestCase):
    """El análisis de flujo sigue un dato externo hasta la operación peligrosa."""

    SERVLET = """public class A extends HttpServlet {
  public void doGet(HttpServletRequest request, HttpServletResponse response) throws Exception {
    String dato = request.getParameter("d");
    %s
  }
}
"""

    def test_sigue_el_dato_a_traves_de_variables(self):
        casos = {
            "SEG-CMD": 'Runtime r = Runtime.getRuntime(); String c = "ping " + dato; r.exec(c);',
            "SEG-XSS": 'String html = "<p>" + dato; response.getWriter().println(html);',
            "SEG-RUTA": 'String ruta = "/datos/" + dato; new java.io.FileInputStream(ruta);',
        }
        for regla, cuerpo in casos.items():
            with self.subTest(regla):
                self.assertIn(regla, reglas_de("java", self.SERVLET % cuerpo))

    def test_el_saneador_corta_el_flujo(self):
        for cuerpo in ('response.getWriter().println(Encode.forHtml(dato));',
                       'int n = Integer.parseInt(dato); response.getWriter().println(n);',
                       'dato = "fijo"; response.getWriter().println(dato);'):
            with self.subTest(cuerpo):
                self.assertNotIn("SEG-XSS", reglas_de("java", self.SERVLET % cuerpo))

    def test_funciona_en_otros_lenguajes(self):
        casos = [
            ("javascript", "app.get('/a', (req, res) => { const f = './d/' + req.query.f; fs.readFile(f, cb); });",
             "SEG-RUTA"),
            ("python", "def a():\n    h = request.args['h']\n    c = 'ping ' + h\n    os.system(c)\n", "SEG-CMD"),
            ("cpp", "int main() { std::string h; std::cin >> h; std::string c = \"ping \" + h; system(c.c_str()); }",
             "SEG-CMD"),
            ("csharp", "class C { void G([FromQuery] string a) { var r = \"d/\" + a; File.ReadAllText(r); } }",
             "SEG-RUTA"),
        ]
        for lenguaje, codigo, regla in casos:
            with self.subTest(lenguaje):
                self.assertIn(regla, reglas_de(lenguaje, codigo))


if __name__ == "__main__":
    unittest.main()
