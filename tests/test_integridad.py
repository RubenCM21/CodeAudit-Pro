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
