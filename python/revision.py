"""Revisión contextual adicional y propuestas de cambios con consentimiento.
El código revisado es siempre texto: se estudia pero nunca se ejecuta.
"""
from __future__ import annotations
import ast
import re
from collections import Counter
from nucleo import issue, quality

RECOMMENDATIONS = {
 'SYN-01': ('Corregir primero la sintaxis; volver a analizar después.', 'Alta', 'Revisar tokens y el contexto del parser.'),
 'NUM-01': ('Evitar dividir entre cero. Definir el comportamiento esperado para divisor cero.', 'Alta', 'Validar antes del cálculo o devolver un error controlado.'),
 'NAM-01': ('Identificar dónde se crea el símbolo y comprobar su alcance.', 'Media', 'Importar/definir el nombre o corregir un error tipográfico.'),
 'EXC-01': ('No ocultar el fallo: manejarlo, registrarlo o propagarlo.', 'Alta', 'Capturar solo errores recuperables y conservar el detalle.'),
 'SQL-01': ('Separar los datos de la consulta con parámetros.', 'Alta', 'Usar parámetros del driver, nunca concatenar valores no confiables.'),
 'SEG-01': ('Retirar las credenciales del archivo y rotar cualquier secreto expuesto.', 'Alta', 'Usar variables de entorno o gestor de secretos.'),
 'FMT-02': ('Usar comprobación de identidad para None.', 'Alta', 'Revisar la expresión original y aplicar is None / is not None.'),
 'JS-01': ('Revisar el alcance de la variable antes de sustituir var.', 'Media', 'Usar let o const según si existe reasignación.'),
 'JS-02': ('Evaluar si la coerción de tipos es necesaria.', 'Media', 'Preferir ===/!== cuando los tipos deberían coincidir.'),
 'CPP-01': ('Usar el literal de puntero nulo de C++ moderno.', 'Alta', 'Sustituir NULL por nullptr en código C++ compatible.'),
 'AST-01': ('Escribir assert condición, mensaje.', 'Alta', 'Eliminar la tupla accidental.'),
 'DEF-01': ('Evitar valores mutables reutilizados entre llamadas.', 'Alta', 'Inicializar dentro de la función en vez del parámetro.'),
 'REC-02': ('Garantizar cierre aun ante fallos.', 'Media', 'Usar try-with-resources o equivalente.'),
 'DEF-03': ('Comprobar qué definición debe conservarse.', 'Alta', 'Fusionar o renombrar los métodos según su contrato.'),
 'IDX-02': ('Corregir el límite del recorrido.', 'Alta', 'Iterar directamente con for elemento in coleccion o enumerate.'),
 'SQL-02': ('Parametrizar la consulta antes de execute().', 'Alta', 'Separar SQL de valores con placeholders apropiados al driver.'),
 'FLW-01': ('Evitar continuar con un dato no inicializado tras una excepción.', 'Alta', 'Relanzar el error, salir del método o definir una ruta de recuperación.'),
 'NUL-04': ('Verificar ausencia de clave antes de acceder al resultado.', 'Media', 'Usar validación explícita o valor por defecto conforme al contrato.'),
 'ZER-02': ('Definir una política para divisores cero.', 'Alta', 'Validar el parámetro o la colección vacía antes del cálculo.'),
 'SEC-06': ('Usar un esquema de hashing de contraseñas adaptativo.', 'Alta', 'Preferir Argon2id, scrypt o bcrypt y actualizar el proceso de verificación.'),
 'SEC-07': ('Evitar que los secretos aparezcan en logs o salida estándar.', 'Alta', 'Usar identificadores no sensibles en los mensajes.'),
 'CALL-01': ('No utilizar como valor el retorno de una operación que modifica en sitio.', 'Alta', 'Si necesitas una copia ordenada, emplea sorted(secuencia) en lugar de .sort().'),
 'ITER-01': ('Evitar eliminar claves mientras se itera el mismo diccionario.', 'Alta', 'Crear la lista de claves a eliminar y eliminarlas después del recorrido.'),
 'ITER-02': ('No modificar una lista mientras se la recorre directamente.', 'Media', 'Construir una lista filtrada con una comprensión o recorrer una copia.'),
 'ITER-03': ('No eliminar elementos del contenedor que se está recorriendo sin estudiar su tipo.', 'Media', 'Recorrer una copia de claves/elementos o diferir las eliminaciones.'),
 'ZER-03': ('Tratar explícitamente las colecciones vacías antes de dividir por su tamaño.', 'Alta', 'Devolver un resultado definido para la colección vacía o lanzar una excepción específica.'),
 'ZER-05': ('Validar que el divisor pueda ser cero antes de simplificar la expresión.', 'Alta', 'Si la intención es obtener 1, devolverlo sólo para los casos en que el denominador no sea cero.'),
 'ZER-06': ('Comprobar el acumulado antes de utilizarlo como divisor.', 'Alta', 'Devolver None, lanzar una excepción o usar un valor por defecto según el contrato.'),
 'MAP-01': ('Comprobar si la clave pertenece al diccionario antes de acceder.', 'Media', 'Capturar KeyError en el límite de la operación o utilizar .get() con manejo explícito de None.'),
 'ID-01': ('No construir identificadores únicamente a partir del número de registros.', 'Media', 'Usar UUID si no se necesita orden, o una secuencia persistente si debe ser incremental.'),
 'STATE-01': ('Realizar la validación antes de modificar el estado.', 'Media', 'Si la actualización debe ser previa, implementar una compensación segura cuando la operación se rechace.'),
 'PATH-01': ('Restringir las rutas que el usuario puede solicitar.', 'Media', 'Resolver contra una carpeta base y verificar con is_relative_to() que permanezca dentro de ella.'),
 'SEC-08': ('Retirar del código las claves reales y rotar las expuestas.', 'Alta', 'Usar variables de entorno con control de acceso o un servicio de secretos; conservar marcadores ficticios sólo en demostraciones.'),
 'SEC-09': ('Evitar imprimir una variable identificada como credencial.', 'Alta', 'Registrar un identificador de operación, nunca el valor del secreto.'),
 'FS-01': ('Definir si el programa debe crear también directorios superiores.', 'Baja', 'Si el contrato exige que el padre ya exista, validar esa precondición en vez de usar parents=True.'),
 'CALL-02': ('No utilizar como resultado el retorno de list.sort() o list.reverse(); devuelven None.', 'Alta', 'Usar sorted(coleccion, key=...) para crear otra lista; si debes modificar la original, llamar sort() y luego devolver esa colección.'),
 'MAP-02': ('Revisar el contrato de los registros y sus campos reales antes del acceso.', 'Media', 'Crear el campo en todos los productores, o leer con registro.get("campo") y manejar su ausencia según el caso.'),
 'STATE-02': ('Validar las entradas antes de cualquier mutación que deba revertirse ante un rechazo.', 'Media', 'Usar una operación transaccional o restaurar el estado anterior si falla la validación; definir primero la semántica.'),
 'RET-02': ('Devolver éxito solo cuando se realiza realmente la operación.', 'Media', 'Retornar True dentro de la rama que encuentra coincidencia y False tras terminar la búsqueda, si ese es el contrato del método.'),
 'SQL-03': ('Separar los parámetros de las sentencias SQL.', 'Alta', 'Usar parámetros del driver y permitir únicamente identificadores de tabla/columna verificados.'),
}


def _patch(line: str, rule: str, language: str) -> tuple[str, str] | None:
    """Únicamente transformaciones localizadas. Ninguna es aplicada por el motor."""
    if rule == 'CALL-02' and language == 'python' and '#' not in line:
        # Parche optativo sólo para UNA sentencia de asignación en una línea;
        # modifica la semántica de ordenamiento en sitio, por eso necesita aprobación.
        try:
            stmt=ast.parse(line.strip()).body[0]
            if (isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and
                isinstance(stmt.value,ast.Call) and isinstance(stmt.value.func,ast.Attribute) and
                stmt.value.func.attr=='sort' and not stmt.value.args and
                all(k.arg in {'key','reverse'} for k in stmt.value.keywords)):
                lhs=ast.unparse(stmt.targets[0]); source=ast.unparse(stmt.value.func.value)
                options=', '.join(f'{k.arg}={ast.unparse(k.value)}' for k in stmt.value.keywords)
                new=' '*(len(line)-len(line.lstrip())) + f'{lhs} = sorted({source}' + (', '+options if options else '') + ')'
                return new, 'IMPORTANTE: sorted() produce una COPIA; sort() cambiaba la lista original. Comprobar los demás usos antes de aprobar.'
        except (ValueError,SyntaxError): pass
    if rule == 'FMT-02' and language == 'python':
        new, changed = re.subn(r'(?<![=!<>])==\s*None\b', 'is None', line)
        if not changed:
            new, changed = re.subn(r'!=\s*None\b', 'is not None', line)
        if changed and '"' not in line and "'" not in line and '#' not in line:
            return new, 'Transformación localizada: verificar condiciones antes de confirmar.'
    if rule == 'CPP-01' and language == 'cpp' and re.search(r'\bNULL\b', line):
        new = re.sub(r'\bNULL\b', 'nullptr', line)
        if new != line and '"' not in line and "'" not in line:
            return new, 'Requiere C++11 o superior; confirmar la semántica.'
    if rule == 'JS-01' and language == 'javascript':
        new, changed = re.subn(r'\bvar(?=\s+[A-Za-z_$])', 'let', line, count=1)
        if changed and '"' not in line and "'" not in line:
            return new, 'CAMBIO CON RIESGO: let tiene ámbito diferente de var. Revisar todo el bloque.'
    if rule == 'IDX-02' and language == 'python':
        # Cambio propuesto de una sola línea; el usuario debe validar el rango.
        new, changed = re.subn(r'range\(\s*len\((self\.[A-Za-z_][\w.]*|[A-Za-z_]\w*)\)\s*\+\s*1\s*\)',
                               r'range(len(\1))', line, count=1)
        if changed and new != line:
            return new, 'Revisar si el último índice estaba siendo utilizado intencionalmente. No se aplica sin confirmación.'
    if rule == 'AST-01' and language == 'python':
        # Comprobar la tupla desde un nodo AST real, y solo cuando el assert ocupa la línea.
        try:
            t = ast.parse(line.strip())
            if len(t.body) == 1 and isinstance(t.body[0], ast.Assert):
                x = t.body[0]
                if isinstance(x.test, ast.Tuple) and len(x.test.elts) == 2:
                    elts = [ast.get_source_segment(line.strip(), n) for n in x.test.elts]
                    if all(elts):
                        return ' ' * (len(line) - len(line.lstrip())) + 'assert ' + elts[0] + ', ' + elts[1], 'Verificar qué condición se pretende comprobar.'
        except (SyntaxError, ValueError):
            pass
    return None


def enrich(code: str, language: str, findings: list[dict], context: dict | None = None) -> dict:
    """Añade evidencia, nivel de verificación, contexto, alternativas y parches opt-in."""
    context = context or {}
    project_type = str(context.get('tipo', 'general'))[:60]
    standard = str(context.get('rigor', 'equilibrado'))[:32]
    notes = str(context.get('criterios', ''))[:900]
    lines = code.splitlines()
    # Evitar alertas irrelevantes al propósito declarado, conservando el registro original.
    for i, f in enumerate(findings):
        typ, rule = f.get('tipo', ''), f.get('regla', '')
        verified_structure={'DEF-01','AST-01','UNR-01','CALL-01','CALL-02','DEF-03','IDX-02'}
        certainty = ('Confirmado por parser' if rule == 'SYN-01' else
                     'Estructura comprobada; impacto según contexto' if rule in verified_structure else
                     'Confirmado por patrón específico' if typ == 'Error' else
                     'Riesgo condicional: no se ejecutó el código' if typ == 'Error potencial' else
                     'Criterio contextual, puede ser aceptable')
        if rule == 'NUM-01':
            certainty = 'Condicional: falla si se evalúa la expresión'
        f['certeza_hallazgo'] = certainty
        f['id'] = f"{rule}:{f['linea']}:{i}"
        f['prioridad'] = ('P1 · atender' if f['severidad'] in ('crítica', 'alta') else
                          'P2 · revisar' if f['severidad'] == 'media' else 'P3 · mejora')
        alt = RECOMMENDATIONS.get(rule, ('', '', ''))[2]
        f['alternativa'] = alt if alt and alt.strip().casefold() != f['recomendacion'].strip().casefold() else None
        f['impacto'] = ('Posible falla funcional o de seguridad' if typ in ('Error','Error potencial') else
                        'Riesgo de mantenibilidad, rendimiento o seguridad según contexto')
        f['criterio'] = ('En una herramienta de línea de comandos la salida a consola puede ser correcta.'
                        if rule == 'LOG-01' and project_type in ('script', 'educativo') else
                        'En un prototipo, algunas simplificaciones son intencionales; revisar antes de refactorizar.'
                        if project_type == 'prototipo' and typ == 'Mala práctica' else
                        'Validar contrato, dependencias y requisitos del proyecto antes de aceptar una recomendación.')
        f['estado_revision'] = 'Pendiente de decisión humana'
        f['parche'] = None
        n = f.get('linea', 0)
        if 1 <= n <= len(lines):
            patch = _patch(lines[n-1], rule, language)
            if patch and patch[0] != lines[n-1]:
                f['parche'] = {'linea': n, 'antes': lines[n-1], 'despues': patch[0],
                              'advertencia': patch[1], 'requiere_confirmacion': True}
    amounts = Counter(f['severidad'] for f in findings if f['tipo'] != 'Aviso de cobertura')
    strong = amounts['crítica'] + amounts['alta']
    # No emplear una cifra de "confiabilidad verdadera"; solo índice de riesgo observado.
    risk = 'Alto' if strong >= 2 else 'Moderado' if strong or amounts['media'] >= 3 else 'Bajo en reglas evaluadas'
    coverage = ('AST de Python, inferencia limitada de tipos, flujo local y reglas estáticas' if language == 'python'
                else 'Reglas heurísticas de texto y bloques; sin compilación ni análisis de tipos'
                if language != 'general' else 'Inspección transversal básica; lenguaje no identificado')
    return {'riesgo_estimado': risk, 'cobertura': coverage,
            'observaciones': len(findings), 'parches_disponibles': sum(bool(f.get('parche')) for f in findings),
            'criterio_aplicado': {'tipo': project_type, 'rigor': standard,
                                'nota': notes, 'advertencia': 'La decisión final sobre cada hallazgo corresponde al programador.'},
            'advertencia': ('Puntaje y riesgo son indicadores de los patrones detectados, NO una medición de '
                            'confiabilidad en producción. No se comprueba la corrección total de un programa.')}


def universal(code: str, lines: list[str], findings: list[dict]) -> None:
    """Revisión genérica prudente en lenguajes sin soporte específico."""
    for n, line in enumerate(lines, 1):
        if re.search(r'\b(TODO|FIXME)\s*:\s*(?:implement|pending|pendiente)\b', line, re.I):
            issue(findings, lines, 'GEN-01', 'Mala práctica', 'baja', n,
                  'Implementación pendiente', 'Se detectó una tarea posiblemente sin completar.',
                  'Revisar si el código está listo para integrarse.', 'Patrón transversal')
        if re.search(r'\b(?:password|api_key|secret|token)\s*[:=]\s*["\'][^"\']{6,}["\']', line, re.I):
            issue(findings, lines, 'SEG-01', 'Mala práctica', 'alta', n,
                  'Posible secreto literal', 'Se observó un valor que podría ser una credencial.',
                  'Verificar el secreto; usar un servicio seguro de credenciales.', 'Patrón transversal', redact=True)


def security_python(code: str, lines: list[str], findings: list[dict]) -> None:
    """Segunda pasada Python: llamadas peligrosas identificadas vía AST.
    Advertencias conservadoras: no implican explotación ni ejecución.
    """
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return
    def name(node):
        if isinstance(node, ast.Name): return node.id
        if isinstance(node, ast.Attribute): return name(node.value)+'.'+node.attr
        return ''
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent): child._parent = parent
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fname = name(node.func)
        keys = {k.arg:k.value for k in node.keywords if k.arg}
        if fname in {'subprocess.run','subprocess.call','subprocess.Popen','os.system'}:
            if fname == 'os.system' or ('shell' in keys and isinstance(keys['shell'],ast.Constant) and keys['shell'].value is True):
                issue(findings, lines, 'PYS-01','Mala práctica','alta',node.lineno,
                      'Ejecución de comandos mediante shell',
                      'Un comando mal construido puede habilitar inyección de shell o ejecuciones imprevistas.',
                      'Evitar shell=True y pasar argumentos como lista cuando sea viable.', 'Análisis de llamadas AST')
        if fname in {'pickle.loads','pickle.load','dill.loads'}:
            issue(findings,lines,'PYS-02','Mala práctica','alta',node.lineno,
                  'Deserialización potencialmente insegura',
                  'Estos formatos pueden ejecutar operaciones al deserializar datos no confiables.',
                  'Usar formatos de datos seguros o validar completamente la fuente.', 'Análisis de llamadas AST')
        if fname in {'yaml.load'} and 'Loader' not in keys:
            issue(findings,lines,'PYS-03','Mala práctica','alta',node.lineno,
                  'Carga YAML sin cargador explícito',
                  'El comportamiento y seguridad dependen de la versión/configuración de la biblioteca.',
                  'Usar yaml.safe_load para entradas no confiables.', 'Análisis de llamadas AST')
        if fname.startswith('requests.') and fname.rsplit('.',1)[-1] in {'get','post','put','patch','delete','request'}:
            if 'verify' in keys and isinstance(keys['verify'],ast.Constant) and keys['verify'].value is False:
                issue(findings,lines,'PYS-04','Mala práctica','alta',node.lineno,
                      'Validación TLS desactivada',
                      'verify=False evita verificar el certificado del servidor.',
                      'Mantener la verificación TLS y configurar certificados válidos.', 'Análisis de llamadas AST')
        if fname in {'eval','exec','compile'}:
            issue(findings,lines,'SEG-02','Mala práctica','alta',node.lineno,
                  'Evaluación dinámica de código',
                  'Puede ejecutar contenido arbitrario si recibe datos no confiables.',
                  'Usar estructuras de datos o parser específico, nunca evaluar texto externo.', 'Análisis de llamadas AST')
        if isinstance(node.func,ast.Attribute) and node.func.attr in {'replace','strip','lower','upper','sorted'}:
            par = getattr(node,'_parent',None)
            if isinstance(par,ast.Expr) and node.func.attr in {'replace','strip','lower','upper'}:
                issue(findings,lines,'RET-01','Error potencial','media',node.lineno,
                      'Resultado de transformación descartado',
                      'La operación retorna un valor nuevo; ignorarlo puede dejar el original sin modificar.',
                      'Guardar el retorno o verificar si el método tiene efectos secundarios.', 'Análisis AST')
    # Asociar padres sin modificar la semántica del árbol.


def custom_rules(code: str, lines: list[str], language: str, findings: list[dict], context: dict | None) -> None:
    """Criterios explícitos del usuario, sólo cuando la instrucción es interpretable."""
    context = context or {}
    notes = str(context.get('criterios','')).lower()[:900]
    rigor = context.get('rigor','equilibrado')
    max_lines = None
    m = re.search(r'(?:funciones|m[eé]todos).{0,35}?(?:m[aá]ximo|superar|m[aá]s de|hasta)\s*(\d{1,3})\s*l[ií]neas', notes)
    if m: max_lines = max(5, min(int(m.group(1)), 200))
    elif rigor == 'estricto': max_lines = 35
    if language == 'python' and max_lines:
        try:
            tree = ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    length = node.end_lineno-node.lineno+1
                    if length > max_lines:
                        issue(findings,lines,'CUS-01','Mala práctica','media',node.lineno,
                              'Función sobrepasa el límite elegido',
                              f'La función tiene {length} líneas y el umbral de esta revisión es {max_lines}.',
                              'Evaluar responsabilidades y separar sólo si mejora la cohesión.', 'Criterio configurado')
        except SyntaxError: pass
    if rigor == 'estricto':
        for n,line in enumerate(lines,1):
            if len(line) > 120:
                issue(findings,lines,'CUS-02','Mala práctica','baja',n,
                      'Línea larga para revisión estricta',
                      f'La línea contiene {len(line)} caracteres; puede dificultar su lectura.',
                      'Dividir en expresiones legibles si resulta natural.', 'Criterio configurado')
    # Optar por sugerencias exactas y conservadoras (no se interpreta cualquier instrucción libre).
    if re.search(r'(?:no usar|prohibir|evitar)\s+print\b', notes) and language == 'python':
        try:
            tree=ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='print':
                    issue(findings,lines,'CUS-03','Mala práctica','media',node.lineno,
                          'print restringido por criterio del proyecto',
                          'La política declarada por el programador restringe print.',
                          'Sustituir por el mecanismo de logging previsto.', 'Criterio configurado')
        except SyntaxError: pass




def consolidate_findings(code: str, language: str, findings: list[dict]) -> list[dict]:
    """Consolida señales de una misma causa sin perder sus líneas relacionadas.

    Se conserva el primer hallazgo (con explicación/evidencia) y se anotan las
    ubicaciones restantes; no se ocultan tipos distintos ni riesgos de seguridad.
    """
    spans = []
    if language == 'python':
        try:
            tree = ast.parse(code)
            for n in ast.walk(tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    spans.append((n.lineno, n.end_lineno, n.name))
        except (SyntaxError, ValueError):
            pass

    def scope(line):
        candidates = [x for x in spans if x[0] <= line <= x[1]]
        if candidates:
            match = min(candidates, key=lambda x: x[1] - x[0])
            return (match[0], match[1])
        return (0, 0)

    # Dos reglas describen la misma redundancia en ese mismo if.
    redundant_boolean_lines = {f['linea'] for f in findings if f['regla'] == 'DES-06'}
    # El mismo ZeroDivisionError puede tener dos evidencias (longitud de lista
    # y x/x). Se informa una única causa para no inflar la puntuación.
    zero_by_len_lines = {f['linea'] for f in findings if f['regla'] == 'ZER-03'}
    compact = []
    grouped = {}
    lines_with_security = {f['linea'] for f in findings if f['regla'] == 'SEC-09'}
    lines_with_secret = {f['linea'] for f in findings if f['regla'] == 'SEC-08'}
    lines_with_call_old = {f['linea'] for f in findings if f['regla'] == 'CALL-01'}
    for f in findings:
        # Priorizar una alerta específica frente a otra genérica de igual causa.
        if language == 'python' and f['regla'] == 'SEG-01' and f['linea'] in lines_with_secret:
            continue
        if f['regla'] in {'SEC-07','LOG-01'} and f['linea'] in lines_with_security:
            continue
        if f['regla'] == 'CALL-02' and f['linea'] in lines_with_call_old:
            continue
        if f['regla'] == 'DES-04' and f['linea'] in redundant_boolean_lines:
            continue
        if f['regla'] == 'ZER-05' and f['linea'] in zero_by_len_lines:
            continue
        if f['regla'] in {'LOG-01', 'EFF-01'}:
            key = (f['regla'], scope(f['linea']))
            if key in grouped:
                prior = grouped[key]
                prior.setdefault('lineas_relacionadas', []).append(f['linea'])
                prior['repeticiones'] = 1 + len(prior['lineas_relacionadas'])
                continue
            grouped[key] = f
        compact.append(f)
    return compact


def adapt_context(findings: list[dict], context: dict | None) -> None:
    """Distingue hallazgo de aplicabilidad; no oculta evidencias."""
    context=context or {}
    project=context.get('tipo','general')
    rigor=context.get('rigor','equilibrado')
    notes=str(context.get('criterios','')).lower()
    ignored={x.upper() for x in re.findall(r'ignorar\s+([a-z]{2,4}-\d{2})',notes)}
    for f in findings:
        exempt = False
        reason = ''
        if f['regla'] == 'LOG-01' and project in {'script','educativo'}:
            exempt=True; reason='La salida directa es habitual en scripts de consola y ejercicios.'
        if f['regla'] in ignored and f['tipo']=='Mala práctica':
            exempt=True; reason='Regla excluida expresamente por el contexto proporcionado.'
        if f['regla']=='DES-01' and project=='prototipo' and rigor=='pragmatico':
            exempt=True; reason='En un prototipo, esta alerta puede tener menor prioridad.'
        f['aplicabilidad'] = ('Dependiente del contexto' if exempt else 'A evaluar')
        f['justificacion_contexto'] = reason
        f['penaliza_indice'] = not exempt and f['tipo'] != 'Aviso de cobertura'
