"""CodeAudit Pro v5. Análisis ESTÁTICO local; jamás ejecuta código recibido.

Uso: python analizador.py archivo|carpeta|zip [--formato json|md|html] [--salida ruta]
"""
from __future__ import annotations
import argparse
import html
import io
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any
from ia import analyze_ai
from nucleo import detect_language, issue, masked_source, quality
from reglas_llaves import analyze_braces
from reglas_python import analyze_python
from flujo_python import analyze_flow_python
from semantica_python import analyze_semantic_python
from profundidad_python import analyze_deep_python
from auditoria_avanzada import analyze_advanced_python
from riesgos_multilenguaje import analyze_cross_language
from revision import enrich, universal, security_python, custom_rules, adapt_context, consolidate_findings

MAX_CHARS = 200_000
MAX_FILES = 40
MAX_UNCOMPRESSED = 2_000_000
MAX_ZIP_SIZE = 4_000_000
VALID_LANGUAGES = {'python', 'java', 'javascript', 'cpp', 'csharp', 'general'}
EXT = {'.py', '.pyw', '.java', '.js', '.jsx', '.mjs', '.ts', '.cpp', '.cc', '.cxx', '.hpp', '.h', '.cs', '.go', '.rs', '.php', '.rb', '.kt', '.swift', '.sql', '.sh'}

RULES = [
    ('AI-01', 'IA', 'sin severidad', 'Declaraciones e indicios heurísticos', "Revisión estática"),
    ('SYN-01', 'Error', 'crítica', 'Sintaxis Python (AST)', "Revisión estática"),
    ('SYN-02', 'Error', 'crítica', 'Asignación incompleta (patrón)', "Revisión estática"),
    ('NUM-01', 'Error', 'crítica', 'División literal por cero', "Revisión estática"),
    ('NAM-01', 'Error potencial', 'alta', 'Nombre no resuelto estáticamente', "Revisión estática"),
    ('NUL-01', 'Error potencial', 'alta', 'Referencia nula', "Revisión estática"),
    ('EMP-01', 'Error potencial', 'alta', 'if vacío / solo comentarios', "Revisión estática"),
    ('NUL-02', 'Error potencial', 'alta', 'else final ausente tras null', "Revisión estática"),
    ('NUL-03', 'Error potencial', 'alta', 'default desreferencia null', "Revisión estática"),
    ('DES-02', 'Error potencial', 'alta', 'String.replace sin capturar resultado', "Revisión estática"),
    ('UNR-01', 'Error potencial', 'alta', 'Código inalcanzable', "Revisión estática"),
    ('IDX-01', 'Error potencial', 'alta', 'Off-by-one en range(len()+1)', "Revisión estática"),
    ('AST-01', 'Error potencial', 'alta', 'Assert con tupla', "Revisión estática"),
    ('COND-01', 'Error potencial', 'alta', 'elif duplicado', "Revisión estática"),
    ('LOOP-01', 'Error potencial', 'media', 'Bucle while True sin salida visible', "Revisión estática"),
    ('DEF-01', 'Error potencial', 'alta', 'Argumento mutable por defecto', "Revisión estática"),
    ('DEF-02', 'Error potencial', 'alta', 'Redefinición de función', "Revisión estática"),
    ('DEF-03','Error potencial','alta','Redefinición de método en clase','Flujo local AST'),
    ('IDX-02','Error potencial','alta','Acceso range(len(self.lista)+1)','Flujo local AST'),
    ('FLW-01','Error potencial','alta','Variable posiblemente no inicializada tras try','Flujo local AST'),
    ('SQL-02','Mala práctica','alta','SQL dinámico almacenado antes de execute','Flujo local AST'),
    ('NUL-04','Error potencial','alta','Uso de resultado opcional de dict.get','Flujo local AST'),
    ('ZER-02','Error potencial','alta','Divisor variable o longitud sin comprobar','Flujo local AST'),
    ('SEC-06','Mala práctica','alta','Hash inapropiado para contraseñas','Flujo local AST'),
    ('SEC-07','Mala práctica','alta','Posible clave impresa en consola','Flujo local AST'),
    ('EXC-01', 'Mala práctica', 'alta', 'Catch/except sin manejo', "Revisión estática"),
    ('EXC-02', 'Mala práctica', 'media', 'Captura genérica', "Revisión estática"),
    ('LOG-01', 'Mala práctica', 'baja', 'Salida directa sin logging', "Revisión estática"),
    ('LOG-02', 'Mala práctica', 'baja', 'Concatenación anticipada en logging', "Revisión estática"),
    ('LOG-03', 'Mala práctica', 'baja', 'Excepción capturada sin registrar detalle', "Revisión estática"),
    ('COM-01', 'Mala práctica', 'baja', 'Código comentado', "Revisión estática"),
    ('COM-02', 'Mala práctica', 'baja', 'Comentarios redundantes', "Revisión estática"),
    ('UNU-01', 'Mala práctica', 'baja', 'Variables locales sin uso', "Revisión estática"),
    ('IMP-01', 'Mala práctica', 'media', 'Import *', "Revisión estática"),
    ('IMP-02', 'Mala práctica', 'baja', 'Import sin uso Python', "Revisión estática"),
    ('IMP-03', 'Mala práctica', 'media', 'Import sun.* Java', "Revisión estática"),
    ('CPL-01', 'Mala práctica', 'media', 'Numerosas dependencias', "Revisión estática"),
    ('FMT-01', 'Mala práctica', 'baja', 'Ausencia de llaves de control', "Revisión estática"),
    ('FMT-02', 'Mala práctica', 'baja', 'Comparación == None', "Revisión estática"),
    ('SEG-01', 'Mala práctica', 'alta', 'Secreto literal', "Revisión estática"),
    ('SEG-02', 'Mala práctica', 'alta', 'eval/exec', "Revisión estática"),
    ('SEG-03', 'Mala práctica', 'media', 'Atributo público mutable', "Revisión estática"),
    ('SEG-04', 'Mala práctica', 'media', 'Copia defensiva en constructor', "Revisión estática"),
    ('SQL-01', 'Mala práctica', 'alta', 'SQL interpolado', "Revisión estática"),
    ('REC-01', 'Mala práctica', 'media', 'Archivo sin with', "Revisión estática"),
    ('REC-02', 'Mala práctica', 'media', 'Recurso SQL sin cierre visible', "Revisión estática"),
    ('NET-01', 'Mala práctica', 'media', 'HTTP sin timeout', "Revisión estática"),
    ('NET-02', 'Mala práctica', 'media', 'HTTP en bucle', "Revisión estática"),
    ('JS-01', 'Mala práctica', 'baja', 'Uso de var', "Revisión estática"),
    ('JS-02', 'Mala práctica', 'media', 'Comparación no estricta', "Revisión estática"),
    ('CPP-01', 'Mala práctica', 'baja', 'NULL frente a nullptr', "Revisión estática"),
    ('EFF-01', 'Mala práctica', 'media', 'Bucle anidado en Python', "Revisión estática"),
    ('EFF-02', 'Mala práctica', 'media', 'Concatenación de cadenas en bucle', "Revisión estática"),
    ('EFF-03', 'Mala práctica', 'media', 'Llamada potencialmente costosa en bucle', "Revisión estática"),
    ('SAT-01', 'Mala práctica', 'baja', 'Saturación sin límites visibles', "Revisión estática"),
    ('DES-01', 'Mala práctica', 'media', 'Función grande', "Revisión estática"),
    ('DES-03', 'Mala práctica', 'baja', 'Demasiados parámetros', "Revisión estática"),
    ('DES-04', 'Mala práctica', 'baja', 'Comparación booleana / if redundante', "Revisión estática"),
    ('DES-05', 'Mala práctica', 'baja', 'Alta reasignación', "Revisión estática"),
    ('DES-06', 'Mala práctica', 'baja', 'Retorno booleano redundante', "Revisión estática"),
    ('GEN-01', 'Mala práctica', 'media', 'Implementación pendiente en revisión general', "Revisión estática"),
    ('PYS-01', 'Mala práctica', 'media', 'Uso potencialmente inseguro de shell', "Revisión estática"),
    ('PYS-02', 'Mala práctica', 'media', 'Deserialización potencialmente insegura', "Revisión estática"),
    ('PYS-03', 'Mala práctica', 'media', 'YAML sin cargador seguro explícito', "Revisión estática"),
    ('PYS-04', 'Mala práctica', 'media', 'Verificación TLS deshabilitada', "Revisión estática"),
    ('RET-01', 'Error potencial', 'media', 'Resultado de transformación inmutable descartado', "Revisión estática"),
    ('CUS-01', 'Mala práctica', 'media', 'Límite de longitud de función definido por el revisor', "Revisión estática"),
    ('CUS-02', 'Mala práctica', 'media', 'Longitud de línea en revisión estricta', "Revisión estática"),
    ('CUS-03', 'Mala práctica', 'media', 'Restricción de print declarada por el revisor', "Revisión estática"),
    ('SQL-03','Mala práctica','alta','SQL dinámico propagado por variables','Semántica AST local'),
    ('MAP-01','Error potencial','media','Acceso a diccionario con clave no validada','Semántica AST local'),
    ('ZER-06','Error potencial','alta','Sumatorio como divisor potencialmente cero','Semántica AST local'),
    ('CALL-01','Error potencial','alta','Retorno de método mutador en sitio','Semántica AST local'),
    ('ITER-01','Error potencial','alta','Modificación de diccionario durante iteración','Semántica AST local'),
    ('ITER-03','Error potencial','media','Eliminación sobre contenedor recorrido de tipo desconocido','Semántica AST local'),
    ('ITER-02','Error potencial','media','Modificación de colección durante iteración','Semántica AST local'),
    ('ZER-03','Error potencial','alta','División por variable procedente de len()','Semántica AST local'),
    ('ZER-04','Error potencial','alta','Divisor local explícitamente cero','Semántica AST local'),
    ('ZER-05','Error potencial','alta','División de un valor por sí mismo sin guarda','Semántica AST local'),
    ('IDX-03','Error potencial','media','Acceso [-1] sin comprobar colección','Semántica AST local'),
    ('ID-01','Mala práctica','media','Identificadores derivados de longitud de colección','Semántica AST local'),
    ('STATE-01','Error potencial','media','Mutación de estado antes de validar','Semántica AST local'),
    ('FS-01','Mala práctica','baja','mkdir sin crear directorios padre','Semántica AST local'),
    ('PATH-01','Mala práctica','media','Ruta derivada de entrada externa','Semántica AST local'),
    ('SEC-08','Mala práctica','media','Posible credencial literal','Semántica AST local'),
    ('SEC-09','Mala práctica','alta','Posible credencial impresa en consola','Semántica AST local'),
    ('CALL-02','Error potencial','alta','Retorno de sort/reverse en atributo de clase','Semántica de clases'),
    ('MAP-02','Error potencial','media','Acceso a campo no producido por los constructores observados','Análisis entre métodos'),
    ('STATE-02','Error potencial','media','Estado de un registro alterado antes de validar','Control local de flujo'),
    ('RET-02','Error potencial','media','Éxito sin coincidencia en búsqueda','Control local de flujo'),
    ('DEF-04','Error potencial','media','Argumento por defecto calculado al definir la función','AST de Python'),
    ('ASY-01','Mala práctica','media','Llamada bloqueante en función async','AST de Python'),
    ('FS-02','Mala práctica','alta','tempfile.mktemp() con condición de carrera','CWE-377'),
    ('FS-03','Mala práctica','alta','Permisos de escritura para otros usuarios','CWE-732'),
    ('AUTH-01','Mala práctica','crítica','JWT sin verificación de firma','CWE-347'),
    ('SEC-10','Mala práctica','alta','random utilizado en identificador de seguridad','CWE-330'),
    ('CMP-01','Error potencial','media','Comparación de identidad con literal','AST Python'),
    ('JS-03','Mala práctica','media','Asignación dinámica a HTML potencialmente insegura','OWASP XSS'),
    ('JS-04','Mala práctica','alta','Math.random() en token aparente','CWE-330'),
    ('CPP-02','Mala práctica','crítica','gets() sin longitud de búfer','CWE-120'),
    ('CPP-03','Error potencial','alta','strcpy() sin capacidad de destino','CWE-120'),
    ('CS-01','Mala práctica','alta','Random() en posible token','CWE-330'),
    ('AUTH-02','Mala práctica','alta','Hash rápido usado en posible contraseña','OWASP Password Storage · CWE-916'),
    ('AUTH-03','Error potencial','media','Verificador retorna digest sin comparar','Contrato funcional de autenticación'),
]


def rules_catalog() -> list[dict]:
    return [{'id': a, 'tipo': b, 'severidad': c, 'descripcion': d, 'criterio': 'Código fuente estático'} for a, b, c, d, e in RULES]


def _additional_comments(code: str, lines: list[str], language: str, issues: list[dict]) -> None:
    if language == 'python':
        for i, line in enumerate(lines, 1):
            m = re.match(r'^\s*#\s*(.*?)\s*$', line)
            if not m:
                continue
            content = m.group(1)
            if re.match(r'(?:(?:def|return|raise|if|for|while|import)\s+\w+|(?:print|open|eval)\s*\(|[A-Za-z_]\w*\s*=\s*\S)', content):
                issue(issues, lines, 'COM-01', 'Mala práctica', 'baja', i, 'Código Python comentado',
                      'Una instrucción parece deshabilitada con #.',
                      'Eliminar si no se usa; la historia permanece en Git.', 'Criterios de calidad, p. 11')
    if language == 'python':
        clean_comments = [i for i, l in enumerate(lines, 1) if re.search(r'(?i)#\s*(?:return the result|initialize the variable|step\s+\d+)', l)]
    else:
        _, comments = masked_source(code)
        clean_comments = [at for kind, at, t in comments if re.search(r'(?i)(?:return the result|initialize the variable|step\s+\d+)', t)]
    for i in clean_comments:
        issue(issues, lines, 'COM-02', 'Mala práctica', 'baja', i, 'Comentario trivial o repetitivo',
              'El comentario aparenta repetir una instrucción evidente.',
              'Explicar el porqué, no la mecánica evidente del código.', 'Criterios de calidad, p. 11')


def analyze_code(code: str, language: str = 'auto', context: dict | None = None) -> dict[str, Any]:
    if not isinstance(code, str) or not code.strip():
        raise ValueError('Ingresa código fuente no vacío.')
    if len(code) > MAX_CHARS:
        raise ValueError(f'El código supera {MAX_CHARS:,} caracteres.')
    if '\x00' in code:
        raise ValueError('La entrada contiene bytes nulos (NUL); no se analizará.')
    code = code.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n')
    language = (language or '').lower().strip()
    if language == 'auto':
        language = detect_language(text=code)
    if language not in VALID_LANGUAGES:
        raise ValueError('Lenguaje no admitido. Selecciona uno de los lenguajes disponibles o revisión general.')
    lines = code.splitlines()
    # Primera evaluación: procedencia e indicios (sin porcentaje de autoría).
    try:
        ai = analyze_ai(code, language)
    except Exception as exc:
        ai = {'estado': 'no_concluyente', 'titulo': 'Análisis de IA no disponible',
              'detalle': f'No pudo calcularse el perfil ({type(exc).__name__}).',
              'evidencias': [], 'senales': [], 'puntaje_heuristico': 0,
              'para_verificar': 'Consultar al autor e historial Git.', 'certeza': 'No verificable'}
    # Segunda y tercera evaluaciones: defectos y prácticas, clasificadas en el informe.
    issues = []
    # Aislamiento entre subsistemas: una regla con fallo no aborta toda la inspección.
    tasks = [lambda: _additional_comments(code, lines, language, issues)]
    tasks.append(lambda: analyze_python(code, lines, issues) if language == 'python' else analyze_braces(code, lines, language, issues) if language != 'general' else universal(code, lines, issues))
    if language in {'javascript', 'cpp', 'csharp'}:
        tasks.append(lambda: analyze_cross_language(code, lines, language, issues))
    for idx, task in enumerate(tasks, 1):
        try:
            task()
        except Exception as exc:
            issue(issues, lines, 'SYS-01', 'Aviso de cobertura', 'media', 1,
                  'Un módulo de revisión no pudo completarse',
                  f'Se omitió un subsistema de análisis ({idx}, {type(exc).__name__}).',
                  'Revisar la entrada y notificar al responsable del laboratorio.', 'Limitación técnica del prototipo')
    if language == 'python':
        for module in (security_python, analyze_flow_python, analyze_semantic_python, analyze_deep_python, analyze_advanced_python):
            try: module(code, lines, issues)
            except Exception as exc:
                issue(issues, lines, 'SYS-01', 'Aviso de cobertura', 'media', 1,
                      'Una revisión adicional no pudo completarse',
                      f'Falló el módulo {module.__name__} ({type(exc).__name__}).',
                      'Revisar el archivo y volver a intentar.')
    try: custom_rules(code, lines, language, issues, context)
    except Exception: pass
    issues.sort(key=lambda x: (x['linea'], x['regla']))
    issues = consolidate_findings(code, language, issues)
    adapt_context(issues, context)
    diagnostico = enrich(code, language, issues, context)
    totals = Counter(x['tipo'] for x in issues)
    levels = Counter(x['severidad'] for x in issues)
    return {'laboratorio': 'CodeAudit Pro | revisión estática', 'lenguaje': language,
            'lineas': len(lines), 'metodo': 'Análisis estático local, no ejecuta el código recibido',
            'verificacion_sintactica': 'AST Python + análisis semántico local y parcial entre métodos (sin ejecución)' if language == 'python' else 'NO realizada con compilador: verificación parcial por patrones',
            'ia': ai, 'calidad': quality([x for x in issues if x.get('penaliza_indice')], len(lines)), 'diagnostico': diagnostico,
            'resumen': {'errores': totals['Error'] + totals['Error potencial'],
                       'errores_confirmados': totals['Error'], 'riesgos_de_error': totals['Error potencial'],
                       'malas_practicas': totals['Mala práctica'], 'avisos': totals['Aviso de cobertura'],
                       'total_hallazgos': len(issues), 'por_severidad': dict(levels)},
            'hallazgos': issues,
            'limitaciones': ['Los indicadores de IA son señales estilísticas no probatorias; nunca una atribución de autoría.',
                            'No se ejecuta, compila ni importa el código examinado.',
                            'Python permite AST, inferencia parcial y flujo local; otros lenguajes emplean reglas conservadoras por patrones y bloques.',
                            'No se garantiza ausencia de errores, fugas ni falsos positivos.',
                            'El puntaje es una métrica didáctica no estandarizada.']}


def _valid_name(name: str) -> bool:
    p = PurePosixPath(name.replace('\\', '/'))
    return bool(name) and not p.is_absolute() and '..' not in p.parts and not re.match(r'^[A-Za-z]:', name)


def analyze_files(files: list[tuple[str, str]], context: dict | None = None) -> dict:
    if not files or len(files) > MAX_FILES:
        raise ValueError(f'Se admiten entre 1 y {MAX_FILES} archivos.')
    total = sum(len(content.encode('utf-8')) for _, content in files)
    if total > MAX_UNCOMPRESSED:
        raise ValueError('El proyecto excede 2 MB de código fuente.')
    reports = []
    for name, content in files:
        if not _valid_name(name):
            raise ValueError('Se detectó una ruta insegura (absoluta, .. o unidad).')
        if Path(name).suffix.lower() not in EXT:
            continue
        r = analyze_code(content, detect_language(name, content), context)
        r['archivo'] = name
        reports.append(r)
    if not reports:
        raise ValueError('No hay archivos con extensiones admitidas.')
    reports.sort(key=lambda r: (r['calidad']['puntaje'], -r['resumen']['total_hallazgos']))
    return {'laboratorio': 'CodeAudit Pro | proyecto',
            'archivos_analizados': len(reports),
            'resumen_global': {'errores_confirmados': sum(r['resumen']['errores_confirmados'] for r in reports),
                              'riesgos_de_error': sum(r['resumen']['riesgos_de_error'] for r in reports),
                              'malas_practicas': sum(r['resumen']['malas_practicas'] for r in reports),
                              'puntaje_promedio': round(sum(r['calidad']['puntaje'] for r in reports)/len(reports), 1)},
            'archivos': reports,
            'limitacion': 'La agregación no demuestra la autoría por IA y no ejecuta código.'}


def analyze_zip(blob: bytes, include_sources: bool = False, context: dict | None = None) -> dict:
    if not isinstance(blob, bytes) or len(blob) > MAX_ZIP_SIZE:
        raise ValueError('El ZIP excede el límite de 4 MB.')
    files = []
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        infos = [x for x in archive.infolist() if not x.is_dir()]
        if len(infos) > MAX_FILES:
            raise ValueError(f'ZIP con más de {MAX_FILES} entradas.')
        total = 0
        for info in infos:
            if not _valid_name(info.filename):
                raise ValueError('ZIP rechazado: contiene rutas inseguras.')
            if info.external_attr >> 16 & 0o170000 == 0o120000:
                raise ValueError('ZIP rechazado: enlaces simbólicos.')
            total += info.file_size
            if total > MAX_UNCOMPRESSED or info.file_size > MAX_CHARS * 4:
                raise ValueError('ZIP rechazado: tamaño descomprimido excesivo.')
            if Path(info.filename).suffix.lower() in EXT:
                data = archive.read(info)
                files.append((info.filename, data.decode('utf-8-sig')))
    result = analyze_files(files, context)
    if include_sources:
        by_name = dict(files)
        for r in result['archivos']:
            r['codigo_vista'] = by_name.get(r['archivo'], '')
    return result


def markdown_report(report: dict) -> str:
    if 'archivos' in report:
        heading = '# Reporte CodeAudit Pro - proyecto\n\n'
        return heading + '\n\n'.join(f"## {r['archivo']}\n\n" + markdown_report(r).replace('# Reporte CodeAudit Pro', '', 1) for r in report['archivos'])
    head = (f"# Reporte CodeAudit Pro\n\n**Lenguaje:** {report['lenguaje']}\n\n"
            f"**Calidad orientativa:** {report['calidad']['puntaje']}/100\n\n"
            f"**IA:** {report['ia']['titulo']} (indicio, no prueba)\n\n")
    for x in report['hallazgos']:
        head += (f"### {x['regla']} - {x['titulo']}\n\n- {x['tipo']} · {x['severidad']} · línea {x['linea']}\n"
                 f"- Evidencia: `{x['evidencia'].replace('`',chr(39))}`\n"
                 f"- Explicación: {x['explicacion']}\n- Sugerencia: {x['recomendacion']}\n"
                 '\n')
    return head + '\n**Limitación:** ' + '; '.join(report['limitaciones'])


def html_report(report: dict) -> str:
    text = markdown_report(report)
    return ("<!doctype html><html lang='es'><meta charset='utf-8'><title>Reporte CodeAudit Pro</title>"
            "<style>body{font:16px/1.55 system-ui;max-width:880px;margin:45px auto;padding:16px}"
            "pre{white-space:pre-wrap;background:#eef3f8;border-radius:12px;padding:25px}"
            "@media print{body{max-width:none;margin:0}}</style><h1>CodeAudit Pro - Reporte autónomo</h1>"
            "<pre>" + html.escape(text) + "</pre></html>")


def main() -> int:
    p = argparse.ArgumentParser(description='CodeAudit Pro / análisis local seguro')
    p.add_argument('entrada', type=Path, help='Archivo, directorio o ZIP')
    p.add_argument('--lenguaje', choices=sorted(VALID_LANGUAGES | {'auto'}))
    p.add_argument('--formato', choices=('json', 'md', 'html'), default='json')
    p.add_argument('--salida', type=Path)
    args = p.parse_args()
    try:
        if args.entrada.is_dir():
            root = args.entrada
            paths = [q for q in sorted(root.rglob('*')) if q.is_file() and not q.is_symlink() and q.suffix.lower() in EXT]
            if len(paths) > MAX_FILES:
                raise ValueError('La carpeta tiene demasiados archivos de código.')
            report = analyze_files([(p.relative_to(root).as_posix(), p.read_text(encoding='utf-8-sig')) for p in paths])
        elif args.entrada.suffix.lower() == '.zip':
            report = analyze_zip(args.entrada.read_bytes())
        else:
            code = args.entrada.read_text(encoding='utf-8-sig')
            report = analyze_code(code, args.lenguaje or detect_language(args.entrada.name, code))
        payload = json.dumps(report, indent=2, ensure_ascii=False) if args.formato == 'json' else markdown_report(report) if args.formato == 'md' else html_report(report)
        if args.salida:
            args.salida.write_text(payload, encoding='utf-8')
            print('Reporte guardado en:', args.salida)
        else:
            print(payload)
        reports = report['archivos'] if 'archivos' in report else [report]
        return 1 if any(r['resumen']['errores_confirmados'] for r in reports) else 0
    except (ValueError, OSError, UnicodeError, zipfile.BadZipFile) as e:
        print('Error de entrada:', str(e), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
