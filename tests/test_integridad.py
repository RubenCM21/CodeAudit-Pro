"""Pruebas mínimas sin dependencias externas de CodeAudit Pro."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'python'))

class TestRepositorio(unittest.TestCase):
    def test_index_and_resources(self):
        html = (ROOT/'index.html').read_text(encoding='utf-8')
        for name in ['style.css','v8-polish.css','v9.css','v10.css','app.js','ai-interface.mjs']:
            self.assertTrue((ROOT/name).is_file(), name)
            self.assertIn(name, html)

    def test_worker_modules_exist(self):
        worker = (ROOT/'motor-worker.js').read_text(encoding='utf-8')
        names = re.findall(r"'([^']+\.py)'", worker)
        self.assertGreaterEqual(len(names), 10)
        for name in names:
            self.assertTrue((ROOT/'python'/name).is_file(), name)

    def test_data_files_exist(self):
        self.assertTrue((ROOT/'data'/'ejemplos.json').is_file())
        self.assertTrue((ROOT/'data'/'reglas.json').is_file())

    def test_python_analysis(self):
        import analizador
        report = analizador.analyze_code('def promedio(valores):\n    return sum(valores)/len(valores)\n', 'python')
        self.assertEqual(report['lenguaje'], 'python')
        self.assertIn('ia', report)
        self.assertIn('hallazgos', report)
        self.assertIn('resumen', report)
        self.assertGreaterEqual(len(report['hallazgos']), 1)

if __name__ == '__main__':
    unittest.main()

class TestIndicadoresAmpliados(unittest.TestCase):
    def test_repeated_comments_are_evidence_not_authorship(self):
        from ia import analyze_ai
        src = '\n\n'.join(f'def f{i}(x):\n    # Paso 1: calcular suma\n    return x+{i}' for i in range(1,4))
        r=analyze_ai(src,'python')
        self.assertIn('Comentario repetido en múltiples funciones',[x['senal'] for x in r['senales']])
        self.assertTrue(r['recomendaciones_generales'])
        self.assertTrue(r['perfil_estructural']['funciones_detalle'])

    def test_clean_code_not_called_ai(self):
        from ia import analyze_ai
        r=analyze_ai('def suma(x,y):\n    return x+y\n','python')
        self.assertEqual(r['estado'],'no_concluyente')
        self.assertFalse(r['borrador_calidad']['disponible'])

    def test_explicit_provenance_is_preserved(self):
        from ia import analyze_ai
        src='# Generated with ChatGPT\n\ndef f(x):\n    # Paso 1: calcular suma\n    return x+1\n'
        r=analyze_ai(src,'python')
        self.assertIn('# Generated with ChatGPT',r['borrador_calidad']['codigo'])

    def test_repeated_docstring_is_indicated(self):
        from ia import analyze_ai
        src='\n\n'.join(f'def f{i}(x):\n    """Calculate value.\n\n    Args:\n      x: input value\n    Returns:\n      Value after calculation\n    """\n    return x+{i}' for i in range(1,4))
        r=analyze_ai(src,'python')
        self.assertIn('Documentación repetida entre funciones',[x['senal'] for x in r['senales']])
