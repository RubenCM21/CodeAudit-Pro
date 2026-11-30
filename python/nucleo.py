"""Primitivas compartidas, sin dependencias externas ni ejecución del código analizado."""
from __future__ import annotations
import bisect
import re
from typing import Any

FUENTE = 'Revisión de calidad de código, '
SEVERIDAD = {'crítica': 20, 'alta': 12, 'media': 6, 'baja': 2}


def evidencia(lines: list[str], line: int, redact: bool = False) -> str:
    if redact:
        return '[valor potencialmente sensible omitido]'
    if 1 <= line <= len(lines):
        raw = lines[line - 1].strip()[:160]
        if re.search(r'(?i)(?:password|passwd|api[_-]?key|secret|token)\s*[:=]', raw):
            return '[línea con posibles datos sensibles omitida]'
        return raw
    return ''


def issue(issues: list[dict], lines: list[str], rule: str, category: str, severity: str,
          line: int, title: str, explanation: str, recommendation: str,
          source: str = FUENTE, redact: bool = False) -> None:
    if any(x['regla'] == rule and x['linea'] == line for x in issues):
        return
    issues.append({'regla': rule, 'tipo': category, 'severidad': severity,
                   'linea': max(1, line), 'titulo': title, 'explicacion': explanation,
                   'recomendacion': recommendation, 'evidencia': evidencia(lines, line, redact),
                   'criterio_de_revision': 'Análisis estático contextual'})


def masked_source(text: str) -> tuple[str, list[tuple[str, int, str]]]:
    """Máscara lineal (O(n)) de comentarios y literales C/Java/JS/C++/C#.
    Conserva offsets y saltos de línea. Los comentarios siguen accesibles para IA.
    """
    out = list(text)
    comments: list[tuple[str, int, str]] = []
    i = 0
    n = len(text)
    line = 1
    while i < n:
        if text[i] == '\n':
            line += 1
            i += 1
            continue
        start = i
        if text.startswith('//', i):
            start_line = line
            while i < n and text[i] != '\n':
                out[i] = ' '
                i += 1
            comments.append(('linea', start_line, text[start:i]))
            continue
        if text.startswith('/*', i):
            start_line = line
            i += 2
            while i < n and not text.startswith('*/', i):
                if text[i] == '\n':
                    line += 1
                i += 1
            i = min(n, i + 2)
            comments.append(('bloque', start_line, text[start:i]))
            for k in range(start, i):
                if out[k] != '\n':
                    out[k] = ' '
            continue
        # raw/verbatim C# y cadenas ordinarias; los comentarios de estos literales se ignoran.
        if text[i] in ('"', "'", '`') or (text.startswith('@"', i)):
            verbatim = text.startswith('@"', i)
            quote = '"' if verbatim else text[i]
            if verbatim:
                i += 2
            else:
                i += 1
            while i < n:
                if text[i] == '\n':
                    line += 1
                if not verbatim and text[i] == '\\':
                    i += 2
                    continue
                if text[i] == quote:
                    if verbatim and i + 1 < n and text[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            i = min(i, n)
            for k in range(start, i):
                if out[k] != '\n':
                    out[k] = ' '
            continue
        i += 1
    return ''.join(out), comments


def line_number(text: str, offset: int) -> int:
    return text.count('\n', 0, offset) + 1


def brace_blocks(cleaned: str) -> list[dict[str, Any]]:
    """Bloques balanceados de llaves. No es parser; no presupone gramática completa."""
    stack: list[int] = []
    blocks = []
    newlines = [-1] + [m.start() for m in re.finditer('\n', cleaned)]
    for i, ch in enumerate(cleaned):
        if ch == '{':
            stack.append(i)
        elif ch == '}' and stack:
            start = stack.pop()
            before = cleaned[max(0, start - 190):start].strip()
            line = bisect.bisect_left(newlines, start)
            blocks.append({'open': start, 'close': i, 'line': line,
                           'header': before, 'body': cleaned[start + 1:i]})
    return sorted(blocks, key=lambda x: x['open'])


def detect_language(name: str = '', text: str = '') -> str:
    from pathlib import Path
    ext = Path(name).suffix.lower()
    extensions = {'.py': 'python', '.pyw': 'python', '.java': 'java', '.js': 'javascript',
                  '.jsx': 'javascript', '.mjs': 'javascript', '.ts': 'javascript',
                  '.cpp': 'cpp', '.cc': 'cpp', '.cxx': 'cpp', '.hpp': 'cpp', '.h': 'cpp',
                  '.cs': 'csharp', '.go': 'general', '.rs': 'general', '.php': 'general', '.rb': 'general', '.kt': 'general', '.swift': 'general', '.sql': 'general', '.sh': 'general'}
    if ext in extensions:
        return extensions[ext]
    if re.search(r'\busing\s+System\s*;', text) or re.search(r'\bnamespace\s+\w+\s*\{', text) and 'Console.' in text:
        return 'csharp'
    if '#include' in text or 'std::' in text:
        return 'cpp'
    if re.search(r'\bpublic\s+(?:static\s+)?class\s+\w+', text) or 'System.out.' in text:
        return 'java'
    if re.search(r'^\s*(?:def |import |from \w+ import |class \w+:|print\s*\(|for \w+ in |elif \w+|if __name__)', text, re.M):
        return 'python'
    if re.search(r'\b(const|let|function)\s+\w+', text) or 'console.log' in text:
        return 'javascript'
    return 'general'


def quality(issues: list[dict], lines: int = 100) -> dict[str, Any]:
    """Índices explicables, normalizados por tamaño y sin penalizaciones infinitas.

    No son una medida de confiabilidad del programa; la clasificación se basa
    exclusivamente en hallazgos visibles en el código examinado.
    """
    security = {'SEG-01', 'SEG-02', 'SEG-03', 'SEG-04', 'SEC-06', 'SEC-07',
                'SQL-01', 'SQL-02', 'PYS-01', 'PYS-02', 'PYS-03', 'PYS-04',
                'JS-02', 'PATH-01', 'SEC-08', 'SEC-09'}
    weights = {'crítica': 14.0, 'alta': 7.5, 'media': 3.2, 'baja': 0.9}
    domains: dict[str, list[dict]] = {'funcionamiento': [], 'seguridad': [], 'mantenibilidad': []}
    for f in issues:
        rule = f.get('regla', '')
        category = ('seguridad' if rule in security or rule.startswith('SEC-')
                    else 'funcionamiento' if f.get('tipo') in ('Error', 'Error potencial')
                    else 'mantenibilidad')
        domains[category].append(f)

    scale = max(0.7, 0.65 + max(1, lines) / 180.0)
    scores = {}
    for kind, entries in domains.items():
        # Varias instancias de una misma regla aportan información, pero su
        # peso marginal disminuye y no deben eclipsar fallos diferentes.
        by_rule: dict[str, list[float]] = {}
        for f in entries:
            by_rule.setdefault(f['regla'], []).append(weights.get(f['severidad'], 1))
        burden = 0.0
        for group in by_rule.values():
            group.sort(reverse=True)
            burden += group[0] + sum(val * .35 for val in group[1:4])
        scores[kind] = round(100 / (1 + burden / (30 * scale)))
    final = round(.45 * scores['funcionamiento'] + .35 * scores['seguridad'] + .20 * scores['mantenibilidad'])
    return {'puntaje': final,
            'nivel': 'verde' if final >= 80 else 'amarillo' if final >= 55 else 'rojo',
            'dimensiones': scores,
            'criterio': 'Índice orientativo normalizado por tamaño, severidad y repetición decreciente de reglas. '
                        'No equivale a fiabilidad estadística ni garantiza código libre de fallos.'}
