"""Indicios estilísticos de IA. No detecta autoría, intención ni probabilidad estadística."""
from __future__ import annotations
import ast
import re
import io
import keyword
import math
import tokenize
from collections import Counter
from typing import Any
from estilo_ia import enhance_ai_result

EXPLICIT = re.compile(r'(?i)(?:generated|created|written|assisted|co-authored[- ]by)\s+(?:with|using|by|:)\s*'
    r'(?:chatgpt|openai|github\s*copilot|copilot|claude|gemini|gpt[- ]?\d|ai\b)|'
    r'(?:c[oó]digo\s+)?(?:generado|creado|escrito)\s+(?:por|con)\s+(?:ia\b|inteligencia artificial|chatgpt|copilot|claude|gemini)|'
    r'as an ai language model|como modelo de lenguaje de ia')


def structural_profile(code: str, language: str) -> dict[str, Any]:
    """Métricas descriptivas, no clasificador de procedencia (sin datos calibrados)."""
    text = code.splitlines()
    active = [line for line in text if line.strip()]
    result: dict[str, Any] = {
        'metodo': 'Extracción local de características sintácticas y estilométricas',
        'lineas': len(text), 'lineas_no_vacias': len(active), 'funciones': 0,
        'clases': 0, 'complejidad_aproximada': 0, 'profundidad_ast': None,
        'funciones_documentadas': 0, 'funciones_anotadas': 0,
        'identificadores_unicos': 0, 'longitud_media_identificadores': 0,
        'entropia_tokens': None, 'cobertura_documentacion': None,
        'dispersion_longitud_funciones': None, 'nodos_ast_frecuentes': [], 'funciones_detalle': [], 'contrastes': [],
        'variacion_estilo': 'No evaluable: faltan funciones comparables',
        'observaciones': [],
        'limitacion': 'Estas métricas describen estructura; no permiten conocer quién escribió el código.'
    }
    if language != 'python':
        result['observaciones'].append('Para este lenguaje no se calcula todavía un perfil AST profundo; evitar comparaciones entre lenguajes.')
        return result
    try:
        tree = ast.parse(code)
    except SyntaxError:
        result['observaciones'].append('La sintaxis impide construir un AST completo; la procedencia sigue sin determinarse.')
        return result
    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    branch_types = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.Try)
    counts = [sum(isinstance(n,branch_types) for n in ast.walk(f)) for f in funcs]
    def depth(node, current=0):
        return max([current] + [depth(c,current+1) for c in ast.iter_child_nodes(node)])
    result['funciones'] = len(funcs)
    result['clases'] = len(classes)
    result['complejidad_aproximada'] = 1 + sum(isinstance(n,branch_types) for n in ast.walk(tree))
    result['profundidad_ast'] = depth(tree)
    result['funciones_documentadas'] = sum(bool(ast.get_docstring(f)) for f in funcs)
    result['funciones_anotadas'] = sum(bool(f.returns) for f in funcs)
    # Descriptores estadísticos, no reglas de autoría.
    try:
        tokens = [t for t in tokenize.generate_tokens(io.StringIO(code).readline)
                  if t.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
                                    tokenize.DEDENT, tokenize.ENDMARKER, tokenize.COMMENT)]
        frequencies = Counter(t.string for t in tokens)
        total = len(tokens)
        if total:
            result['entropia_tokens'] = round(-sum((n / total) * math.log2(n / total)
                                                    for n in frequencies.values()), 2)
        identifiers = [t.string for t in tokens if t.type == tokenize.NAME and not keyword.iskeyword(t.string)]
        if identifiers:
            result['identificadores_unicos'] = len(set(identifiers))
            result['longitud_media_identificadores'] = round(sum(map(len, identifiers)) / len(identifiers), 1)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        result['observaciones'].append('No pudo calcularse el perfil léxico completo.')
    if funcs:
        result['cobertura_documentacion'] = round(result['funciones_documentadas'] / len(funcs) * 100, 1)
        sizes = [max(1, (getattr(f, 'end_lineno', f.lineno) - f.lineno + 1)) for f in funcs]
        avg = sum(sizes) / len(sizes)
        result['dispersion_longitud_funciones'] = round(
            (sum((length - avg) ** 2 for length in sizes) / len(sizes)) ** .5 / avg, 2)
    result['nodos_ast_frecuentes'] = [
        {'tipo': kind, 'cantidad': count}
        for kind, count in Counter(type(n).__name__ for n in ast.walk(tree)).most_common(6)
    ]
    # Muestras localizadas: pueden sugerir revisiones, pero no identifican autoría.
    for f in funcs[:35]:
        block = list(ast.walk(f))
        length = getattr(f, 'end_lineno', f.lineno) - f.lineno + 1
        docstring = ast.get_docstring(f)
        result['funciones_detalle'].append({
            'nombre': f.name, 'linea': f.lineno, 'lineas': length,
            'ramas': sum(isinstance(n, branch_types) for n in block),
            'parametros': len(f.args.posonlyargs)+len(f.args.args)+len(f.args.kwonlyargs),
            'documentada': bool(docstring), 'anotada': f.returns is not None,
            'recomendacion': ('Revisar si conviene dividir responsabilidades y agregar pruebas de rutas alternativas.'
                              if length >= 40 or sum(isinstance(n, branch_types) for n in block)>=8 else
                              'Mantener contratos claros y pruebas sobre entradas límite; no modificar solo por estilo.')
        })
    if len(funcs) >= 4:
        freq=Counter(bool(ast.get_docstring(f)) for f in funcs)
        if freq[True] and freq[False]:
            result['contrastes'].append('Conviven funciones documentadas y no documentadas. Contrastar con guías del equipo e historial.')
        if max(sizes)-min(sizes) >= 55:
            result['contrastes'].append('Existen diferencias importantes de longitud entre funciones; revisar si obedecen a responsabilidades distintas.')
    if len(funcs) >= 6:
        with_doc = [f for f in funcs if ast.get_docstring(f)]
        without_doc = [f for f in funcs if not ast.get_docstring(f)]
        has_annotations = [f for f in funcs if f.returns is not None]
        if len(with_doc) >= 2 and len(without_doc) >= 2:
            result['observaciones'].append('Coexisten funciones documentadas y no documentadas; verificar si responde a módulos, autores o necesidades diferentes.')
        if 2 <= len(has_annotations) <= len(funcs)-2:
            result['observaciones'].append('Uso desigual de anotaciones de retorno; puede responder a evolución del proyecto o convenciones distintas.')
        if counts and max(counts) >= 6 and max(counts) >= 3 * max(1,sorted(counts)[len(counts)//2]):
            result['observaciones'].append('Una función tiene una estructura de control mucho más compleja que la mediana; comprobar su responsabilidad y pruebas.')
        result['variacion_estilo'] = 'Se detectaron diferencias descriptivas' if result['observaciones'] else 'Sin contrastes de estilo destacados bajo los umbrales definidos'
    return result


def analyze_ai(code: str, language: str) -> dict[str, Any]:
    lines = code.splitlines()
    signals: list[dict[str, Any]] = []
    def put(rule: str, reason: str, points: int, loc: list[int], nature: str = 'heuristica') -> None:
        if loc:
            signals.append({'senal': rule, 'motivo': reason, 'peso': points, 'lineas': sorted(set(loc))[:12], 'naturaleza': nature})
    explicit_lines = [i for i, ln in enumerate(lines, 1) if EXPLICIT.search(ln) and re.match(r'^\s*(?:#|//|/\*|\*|[\"\']{3})', ln)]
    put('Declaración explícita', 'El propio texto menciona generación o asistencia mediante IA; no autentica el origen.', 0, explicit_lines, 'declaracion')
    residues = [i for i, ln in enumerate(lines, 1) if re.search(r"(?i)(?:here(?:'s| is) the code|certainly[,!]|as an ai|todo:\s*implement|a continuaci[oó]n presento el c[oó]digo)", ln)]
    put('Frase residual de asistente', 'Texto típico de una respuesta redactada por un asistente; también puede copiarse a mano.', 2, residues)
    steps = [i for i, ln in enumerate(lines, 1) if re.search(r'(?i)(?:#|//|/\*)\s*(?:step\s*\d|paso\s*\d|return the result|initialize (?:the )?variable|initiali[sz]e|retornar el resultado)', ln)]
    put('Comentarios tutoriales', 'Comentarios tipo paso a paso o que describen operaciones elementales.', 1, steps)
    gen_names = [i for i, ln in enumerate(lines, 1) if re.search(r'\b(?:process_data|helper_function|result_data|final_result)\b', ln)]
    put('Nombres genéricos', 'Identificadores neutros sin dominio específico; comunes tanto en personas como en IA.', 1, gen_names)
    if language == 'python':
        try:
            tree = ast.parse(code)
            funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            tutorial = []
            annotated = []
            for f in funcs:
                doc = ast.get_docstring(f) or ''
                if len(f.body) <= 3 and re.search(r'(?im)^\s*(?:Args|Returns|Parameters|Yields)\s*:', doc):
                    tutorial.append(f.lineno)
                args = f.args.posonlyargs + f.args.args + f.args.kwonlyargs
                if doc and f.returns is not None and all(p.annotation is not None for p in args if p.arg not in ('self', 'cls')):
                    annotated.append(f.lineno)
            put('Docstring extensa para función trivial', 'Documentación tipo Google en una función de pocas instrucciones.', 1, tutorial)
            if len(funcs) >= 3 and len(annotated) == len(funcs):
                put('Anotaciones y documentación uniformes', 'Todas las funciones siguen el mismo patrón completo; señal de uniformidad, no de autoría.', 1, annotated)
        except SyntaxError:
            pass
    # Patrones mecánicos repetidos entre partes del archivo. Exigimos tres
    # ocurrencias y texto informativo para evitar activar por separadores vacíos.
    normalized_comments: dict[str, list[int]] = {}
    for i, line in enumerate(lines,1):
        match=re.match(r'^\s*(?:#(?!include)|//)\s*(.+?)\s*$', line)
        if not match: continue
        phrase=re.sub(r'\s+', ' ', match.group(1)).strip().lower()
        phrase=re.sub(r'\b(?:step|paso)\s*\d+\b', 'paso', phrase)
        if len(phrase) >= 18 and not re.search(r'(?i)(?:license|copyright|spdx|generated|generado|autor|author)', phrase):
            normalized_comments.setdefault(phrase, []).append(i)
    repeated_comments=[i for places in normalized_comments.values() if len(places)>=3 for i in places]
    put('Comentario repetido en múltiples funciones',
        'Se repite un comentario suficientemente largo en tres o más ubicaciones. Puede venir de una plantilla, generación automática o escritura humana.',
        1, repeated_comments)
    if language == 'python':
        try:
            tree=ast.parse(code)
            docs:dict[str,list[int]]={}
            for f in ast.walk(tree):
                if not isinstance(f,(ast.FunctionDef,ast.AsyncFunctionDef)): continue
                doc=ast.get_docstring(f) or ''
                norm=re.sub(r'\s+', ' ',doc).strip().lower()
                # Plantilla de documentación repetida, no prueba de IA.
                if len(norm)>=45: docs.setdefault(norm,[]).append(f.lineno)
            repeated_docs=[i for places in docs.values() if len(places)>=3 for i in places]
            put('Documentación repetida entre funciones',
                'Tres o más funciones comparten un docstring extenso casi idéntico. Puede reflejar copia, plantillas o un asistente; revisar si describe de verdad cada contrato.',
                1, repeated_docs)
        except SyntaxError: pass
    comment_indices = [i for i, l in enumerate(lines, 1) if re.match(r'^\s*(?:#(?!include)|//|/\*|\*)\s*\w', l)]
    if len(lines) >= 15 and len(comment_indices) / max(1, len([s for s in lines if s.strip()])) > .47:
        put('Alta densidad de comentarios', 'Proporción de comentarios superior al 47 % de las líneas no vacías.', 1, comment_indices[:5])
    comments_en = [i for i, l in enumerate(lines, 1) if re.search(r'(?i)(?:#|//)\s*(?:initialize|calculate|returns? the|this function|step \d)', l)]
    spanish = bool(re.search(r'(?i)\b(?:calcular|obtener|procesar|datos|resultado|lista|suma|valor)\b', code))
    if spanish and comments_en:
        put('Idiomas mezclados', 'Comentarios ingleses y nombres/contexto en español.', 1, comments_en)
    # No se utiliza la ausencia de faltas de ortografía como prueba: es imposible calibrarla.
    score = sum(x['peso'] for x in signals)
    independent = sum(1 for x in signals if x['naturaleza'] == 'heuristica')
    if explicit_lines:
        status, title = 'declaracion_de_asistencia_ia', 'Declaración explícita de posible uso de IA'
    elif independent >= 3 and score >= 4:
        status, title = 'indicios_fuertes_no_probatorios', 'Varios indicios estilísticos (no probatorios)'
    elif signals:
        status, title = 'indicios_debiles_no_concluyente', 'Indicios débiles; origen no concluyente'
    else:
        status, title = 'no_concluyente', 'Origen no concluyente'
    evidence = [{'linea': l, 'naturaleza': x['senal'], 'texto': x['motivo']}
                for x in signals for l in x['lineas'][:3]]
    return enhance_ai_result({'estado': status, 'titulo': title,
            'detalle': ('Las señales son indicios de estilo y NO permiten atribuir la autoría de un archivo. '
                        'Una persona puede redactar del mismo modo y una IA puede omitir estas señales.'),
            'evidencias': evidence[:25], 'senales': signals, 'puntaje_heuristico': score,
            'metodo_evaluacion': 'Heurísticas textuales y AST descriptivo; no existe clasificador de autoría entrenado ni calibrado.',
            'certeza': 'No verificable a partir del código fuente; no existe porcentaje fiable',
            'para_verificar': ('Contrastar historial Git y cambios incrementales; entrevistar al autor sobre las decisiones '
                              'del código; solicitar declaración voluntaria de uso de asistentes y registros de prompts.'),
            'confianza': 'No calibrada. El puntaje NO es una probabilidad de uso de IA.',
            'perfil_estructural': structural_profile(code, language)}, code, language)
