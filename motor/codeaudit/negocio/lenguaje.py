"""Reconoce el lenguaje de un codigo pegado sin nombre de archivo."""
from __future__ import annotations

import re
from pathlib import PurePath

from ..infraestructura.sintaxis import EXTENSIONES

NOMBRES = {"python": "Python", "java": "Java", "javascript": "JavaScript", "typescript": "TypeScript",
           "tsx": "TypeScript (TSX)", "cpp": "C/C++", "csharp": "C#", "general": "Otro lenguaje"}
OTRAS_EXTENSIONES = {".go", ".rs", ".php", ".rb", ".kt", ".swift", ".sql", ".sh", ".scala", ".dart", ".r",
                     ".m", ".pl", ".lua", ".vb"}

PISTAS = {
    "python": [(4, r"^\s*(async\s+)?def\s+\w+\s*\(.*\)\s*(->[^:]+)?:\s*(#.*)?$"), (3, r"^\s*(elif|except|with)\b.*:\s*$"),
               (2, r"^\s*def\s+\w+\s*\(.*:"),
               (2, r"^\s*from\s+[\w.]+\s+import\s"), (2, r"^\s*import\s+[\w.]+(\s+as\s+\w+)?\s*$"),
               (3, r"^\s*(if|for|while|class|else|try)\b[^{;]*:\s*(#.*)?$"), (2, r"\bself\.\w"), (4, r"__name__"),
               (2, r"^\s*print\s*\(.*\)\s*$")],
    "java": [(5, r"^\s*import\s+java[x]?\."), (4, r"System\.(out|err|in)\b"), (4, r"\bString\s*\[\]\s*\w+"),
             (3, r"@Override"), (3, r"^\s*package\s+[\w.]+;"), (2, r"\b(public|private|protected)\s+(static\s+)?(final\s+)?(class|interface|void|int|String|boolean)\b"),
             (2, r"\bnew\s+\w+<>"), (2, r"\b(ArrayList|HashMap)<")],
    "csharp": [(5, r"^\s*using\s+System"), (4, r"\bConsole\.(Write|Read)"), (3, r"^\s*namespace\s+[\w.]+"),
               (4, r"\{\s*get;\s*(private\s+)?(set;|init;)?\s*\}"), (3, r"\basync\s+Task\b"), (3, r"\bstring\[\]\s+args"),
               (2, r"\b(List|Dictionary)<.*>\s+\w+\s*=\s*new\b.*\(\)")],
    "cpp": [(6, r"^\s*#\s*include\s*[<\"]"), (4, r"\bstd::"), (4, r"\bcout\s*<<|\bcin\s*>>"), (2, r"\bprintf\s*\("),
            (3, r"\bnullptr\b"), (3, r"\btemplate\s*<"), (3, r"\bint\s+main\s*\("),
            (2, r"^(?:static\s+)?(?:int|void|char|float|double|long|bool|unsigned)\s+\*?\w+\s*\([^;{()]*\)\s*\{?"), (2, r"^\s*(public|private|protected):\s*$"), (2, r"\bdelete(\[\])?\s+\w")],
    "javascript": [(2, r"^\s*(const|let)\s+[\w{\[]"), (3, r"\bfunction\s*\*?\s*\w*\s*\("), (3, r"\bconsole\.\w+\s*\("),
                   (3, r"\brequire\s*\(\s*['\"]"), (3, r"\b(document|window)\.\w"), (3, r"===|!=="), (1, r"=>"),
                   (3, r"^\s*(export|import)\s+.*(from\s+['\"]|default|\{)"), (2, r"^\s*var\s+\w"),
                   (2, r"\bthis\.\w+.*[;}]"), (2, r"^\s*(async\s+)?(?!if|for|while|switch|catch)\w+\s*\([\w\s,=.]*\)\s*\{")],
}
TIPOS_TS = r"[\w)\]?]\s*:\s*(string|number|boolean|void|any|unknown|never)\b|^\s*(export\s+)?(interface|type)\s+\w+"


def detectar(nombre: str, codigo: str) -> str:
    extension = PurePath(nombre or "").suffix.lower()
    if extension in EXTENSIONES:
        return EXTENSIONES[extension]
    if extension in OTRAS_EXTENSIONES:
        return "general"
    muestra = codigo[:20000]
    puntos = {lenguaje: sum(peso * min(len(re.findall(patron, muestra, re.MULTILINE)), 3)
                            for peso, patron in pistas) for lenguaje, pistas in PISTAS.items()}
    mejor = max(puntos, key=puntos.get)
    if puntos[mejor] < 2:
        return "general"
    if mejor == "javascript" and re.search(TIPOS_TS, muestra, re.MULTILINE):
        return "typescript"
    return mejor
