"""Reglas conservadoras Java, JavaScript, C++ y C# con máscara y bloques de llaves."""
from __future__ import annotations
import re
from nucleo import brace_blocks, issue, line_number, masked_source


def analyze_braces(code: str, lines: list[str], lang: str, issues: list[dict]) -> None:
    clean, comments = masked_source(code)
    blocks = brace_blocks(clean)
    ref = 'Revisión de calidad de código'

    for kind, at, text in comments:
        for idx, ln in enumerate(text.splitlines()):
            if re.search(r'^\s*(?://|/\*+|\*|#)\s*(?:(?:var|let|const|int|double|String|return|throw)\s+\w+|\w+\s*=\s*[^=]|(?:System\.out|console\.|\w+\.)\w*\s*\(|if\s*\()', ln):
                issue(issues, lines, 'COM-01', 'Mala práctica', 'baja', at + idx,
                      'Código comentado', 'Una instrucción parece deshabilitada dentro de un comentario.',
                      'Retirar código muerto; conservarlo en el control de versiones.', ref + ', p. 11')

    # Usar exclusivamente clean evita coincidencias dentro de strings, comentarios y URL.
    for b in blocks:
        header = b['header']
        if re.search(r'\bif\s*\([^;{}]*\)\s*$', header) and not b['body'].strip():
            issue(issues, lines, 'EMP-01', 'Error potencial', 'alta', b['line'],
                  'if con cuerpo vacío', 'La validación se ejecuta sin acción, incluso si contiene solo comentarios.',
                  'Lanzar el error, devolver de forma segura o añadir una acción explícita.', ref + ', caso 2, p. 18')
        if re.search(r'\bcatch\s*\([^)]*\)\s*$', header) and not b['body'].strip():
            issue(issues, lines, 'EXC-01', 'Mala práctica', 'alta', b['line'],
                  'Bloque catch vacío', 'La excepción se ignora, perdiendo información del fallo.',
                  'Registrar y manejar la excepción específica; relanzarla si corresponde.', ref + ', pp. 8, 17 y 22')
        if re.search(r'\bcatch\s*\([^)]*\)\s*$', header) and b['body'].strip():
            parameter = re.search(r'\bcatch\s*\(\s*(?:const\s+)?[\w:<>\s&*]+\s+(\w+)\s*\)\s*$', header)
            if parameter and not re.search(rf'\b{re.escape(parameter.group(1))}\b', b['body']):
                issue(issues, lines, 'LOG-03', 'Mala práctica', 'baja', b['line'],
                      'Excepción capturada sin aprovechar detalle',
                      'El cuerpo maneja el fallo sin referirse al objeto de excepción.',
                      'Registrar detalle y contexto, o relanzar la excepción cuando corresponda.', ref + ', p. 7')
        if re.search(r'\bdefault\s*:\s*$', header):
            section = clean[b['open'] + 1:b['close']]
            refs = [(m.group(1), m.start()) for m in re.finditer(r'\b([A-Za-z_]\w*)\s*\.\s*\w+\s*\(', section)]
            for name, relative in refs:
                if not re.search(rf'\b(?:\w+\s+)?{re.escape(name)}\s*=\s*null\s*;', clean[:b['open']]):
                    continue
                pre = section[:relative]
                if re.search(rf'\b{re.escape(name)}\s*=\s*(?!null\b)', pre):
                    continue
                issue(issues, lines, 'NUL-03', 'Error potencial', 'alta', line_number(clean, b['open'] + relative),
                      'Referencia nula en default del switch',
                      f"La rama default invoca un método de '{name}', inicialmente null, sin asignación previa en esa rama.",
                      'Crear la excepción sin desreferenciar un objeto nulo; usar la variable original.', ref + ', caso 4, p. 20')

    # Llaves ausentes: sentencia en línea o primera instrucción en la siguiente línea.
    if lang in {'java', 'javascript', 'cpp', 'csharp'}:
        for n, raw in enumerate(clean.splitlines(), 1):
            s = raw.strip()
            if re.match(r'^(?:else\s+)?(?:if|for|while)\s*\(', s):
                # Se simplifica: el último paréntesis de la condición se asume antes de la sentencia.
                m = re.match(r'^(?:else\s+)?(?:if|for|while)\s*\(.*\)\s*(.*)$', s)
                if not m:
                    continue
                tail = m.group(1).strip()
                if tail.startswith(';') or tail.startswith('{'):
                    continue
                if tail and tail != 'else' and not tail.startswith('//'):
                    issue(issues, lines, 'FMT-01', 'Mala práctica', 'baja', n,
                          'Estructura de control sin llaves', 'El cuerpo aparece sin llaves.',
                          'Delimitar el cuerpo mediante { }.', ref + ', pp. 10 y 22')
                elif not tail:
                    follow = next((x.strip() for x in clean.splitlines()[n:] if x.strip()), '')
                    if follow and not follow.startswith('{'):
                        issue(issues, lines, 'FMT-01', 'Mala práctica', 'baja', n,
                              'Estructura de control sin llaves', 'La instrucción siguiente no se delimita con llaves.',
                              'Usar { } aunque exista una sola instrucción.', ref + ', pp. 10 y 22')

    for n, ln in enumerate(clean.splitlines(), 1):
        if not ln.strip():
            continue
        orig = lines[n - 1] if n <= len(lines) else ''
        if lang == 'javascript':
            if re.search(r'\bvar\s+[$A-Za-z_]', ln):
                issue(issues, lines, 'JS-01', 'Mala práctica', 'baja', n, 'Uso de var',
                      'var tiene alcance funcional y hoisting.', 'Usar const/let según corresponda.', ref + ', p. 4')
            if re.search(r'(?<![=!])(?:==|!=)(?!=)', ln) and 'null' not in ln:
                issue(issues, lines, 'JS-02', 'Mala práctica', 'media', n, 'Comparación no estricta',
                      'La comparación puede forzar conversión de tipos.', 'Preferir === / !== salvo intención explícita.', ref + ', p. 4')
            if re.search(r'\beval\s*\(', ln):
                issue(issues, lines, 'SEG-02', 'Mala práctica', 'alta', n, 'Uso de eval',
                      'Se evalúa texto como código.', 'Sustituir eval por parser seguro o lógica definida.', ref + ', p. 9')
        if lang == 'cpp' and re.search(r'\bNULL\b', ln):
            issue(issues, lines, 'CPP-01', 'Mala práctica', 'baja', n, 'NULL en C++',
                  'NULL pierde claridad de tipo frente a nullptr.', 'Utilizar nullptr y comprobar punteros.', ref + ', pp. 13 y 22')
        if lang == 'java' and re.search(r'\bimport\s+sun\.\*\s*;', ln):
            issue(issues, lines, 'IMP-03', 'Mala práctica', 'media', n, 'Importación sun.*',
                  'Se incorpora un paquete interno o no portable.', 'Evitar APIs internas; importar clases públicas necesarias.', ref + ', p. 13')
        if lang == 'java' and re.search(r'\b(?:Connection|Statement|ResultSet)\s+\w+\s*=', ln):
            block = '\n'.join(clean.splitlines()[max(0, n - 3):min(len(lines), n + 18)])
            if not re.search(r'\btry\s*\(', block) and '.close(' not in block:
                issue(issues, lines, 'REC-02', 'Mala práctica', 'media', n, 'Recurso SQL posiblemente sin cierre',
                      'No se observa try-with-resources ni un cierre en el fragmento cercano.',
                      'Preferir try-with-resources y verificar la gestión del recurso en el método completo.', ref + ', p. 12')
        if lang in {'java', 'csharp'} and re.search(r'\bpublic\s+(?!class|interface|enum|static\s+class|void|\w+\s*\()\w+(?:<[^;]+>)?\s+\w+\s*(?:=|;)', ln):
            issue(issues, lines, 'SEG-03', 'Mala práctica', 'media', n, 'Campo público mutable',
                  'Exponer el estado interno debilita el encapsulamiento.',
                  'Considerar campo private y una interfaz controlada.', ref + ', p. 9')
        if lang == 'cpp' and re.search(r'^\s*(?:int|double|std::string|\w+\s*\*)\s+\w+\s*;', ln):
            # No se presume que sea público en C++ sin determinar class/struct y visibilidad.
            pass
        if lang == 'java' and re.search(r'\b\w+\.replace\s*\(', ln) and not re.search(r'(?<![=!])=(?!=)[^;]*\.replace\s*\(', ln) and not re.search(r'\breturn\s+\w+\.replace\s*\(', ln):
            issue(issues, lines, 'DES-02', 'Error potencial', 'alta', n, 'replace() de String descartado',
                  'String es inmutable; replace devuelve otro valor sin modificar el receptor.',
                  'Asignar/retornar el resultado de replace.', ref + ', caso 5, p. 21')
        if lang == 'java' and re.search(r'\bSystem\.out\.print', ln) or lang == 'javascript' and re.search(r'\bconsole\.log\s*\(', ln) or lang == 'csharp' and re.search(r'\bConsole\.WriteLine\s*\(', ln):
            issue(issues, lines, 'LOG-01', 'Mala práctica', 'baja', n, 'Salida de diagnóstico directa',
                  'Las trazas en servicios pueden carecer de niveles y contexto.',
                  'Usar logging estructurado en servicios; la consola puede ser adecuada en demos.', ref + ', p. 7')
        if re.search(r'\b(?:logger|log)\.(?:info|error|debug|warn|warning)\s*\(', ln) and re.search(r'\+\s*\w+', orig):
            issue(issues, lines, 'LOG-02', 'Mala práctica', 'baja', n, 'Concatenación en logging',
                  'El mensaje se concatena incluso cuando no es necesario mostrarlo.',
                  'Preferir parametrización diferida del logger.', ref + ', p. 7')
        if lang in {'java', 'csharp'} and re.search(r'\b(?:int|double|String|var)\s+\w+\s*=\s*;', orig):
            issue(issues, lines, 'SYN-02', 'Error', 'crítica', n, 'Asignación incompleta',
                  'Una declaración con = ; no tiene expresión a la derecha.',
                  'Proporcionar un valor o quitar el signo igual.', 'Detección sintáctica parcial; no sustituto de compilador')
        if re.search(r'\b(?:while|for)\s*\([^)]*\)', ln) and re.search(r'\b(?:fetch|send|executeQuery)\s*\(', ln):
            issue(issues, lines, 'EFF-03', 'Mala práctica', 'media', n, 'Llamada potencialmente costosa dentro de bucle',
                  'Puede generar múltiples operaciones de red o BD.', 'Evaluar lotes y medir latencia.', 'Arquitectura de servicios, p. 14')

    if lang in {'java', 'csharp', 'cpp'}:
        # Inicialización nula seguida de asignaciones solamente condicionales y uso posterior.
        for m in re.finditer(r'\b(?:String|Object|Node|SerializationHandler|\w+Handler|\w+Service)\s+(\w+)\s*=\s*null\s*;', clean):
            name = m.group(1)
            rest = clean[m.end():]
            use = re.search(rf'\b{re.escape(name)}\s*\.\s*\w+\s*\(', rest)
            if not use:
                continue
            between = rest[:use.start()]
            # No advertir si una asignación incondicional evidente se encuentra antes del uso.
            assignments = list(re.finditer(rf'\b{re.escape(name)}\s*=\s*(?!null\b|=)', between))
            guards = len(re.findall(r'\b(?:if|else\s+if)\s*\(', between))
            if assignments and guards >= 2 and not re.search(r'\belse\s*(?!if\b)[^{\s]', between) and not re.search(r'\belse\s*\{', between):
                issue(issues, lines, 'NUL-02', 'Error potencial', 'alta', line_number(clean, m.end() + use.start()),
                      'Asignación condicional sin salida por defecto',
                      f"'{name}' comienza en null; una cadena if/else if podría no asignarle valor antes de utilizarlo.",
                      'Agregar else final que asigne un valor válido o lance una excepción clara.', ref + ', caso 3, p. 19')
            if not assignments and not re.search(rf'\b{re.escape(name)}\s*=\s*\w+', between):
                issue(issues, lines, 'NUL-01', 'Error potencial', 'alta', line_number(clean, m.end() + use.start()),
                      f'Referencia posiblemente nula: {name}',
                      'Se observó uso de una variable inicializada con null sin reasignación visible.',
                      'Inicializar antes de usar y validar la ruta de control.', ref + ', casos 1-4, pp. 17-20')

    # Si se ignora la condición null sin actuar y se accede a la referencia luego,
    # el riesgo es independiente del hecho de tener un if vacío.
    for b in blocks:
        if b['body'].strip() or not re.search(r'\bif\s*\(', b['header']):
            continue
        m = re.search(r'\bif\s*\(\s*(?:null\s*==\s*([A-Za-z_]\w*)|([A-Za-z_]\w*)\s*==\s*null)\s*\)\s*$', b['header'])
        if not m:
            continue
        name = m.group(1) or m.group(2)
        after = clean[b['close'] + 1:]
        use = re.search(rf'\b{re.escape(name)}\s*\.\s*\w+\s*\(', after)
        if use and not re.search(rf'\b{re.escape(name)}\s*=\s*(?!null\b)', after[:use.start()]):
            issue(issues, lines, 'NUL-01', 'Error potencial', 'alta', line_number(clean, b['close'] + 1 + use.start()),
                  'Uso tras comprobar null sin detener la ejecución',
                  f"Se detecta '{name} == null' pero el bloque está vacío y luego se utiliza '{name}'.",
                  'Lanzar excepción, retornar o inicializar antes del uso.', ref + ', caso 2, p. 18')
    # En try/catch vacíos, la asignación realizada en try podría no ocurrir si falla.
    for m in re.finditer(r'\b(?:String|Object|Node|SerializationHandler|\w+Handler|\w+Service)\s+(\w+)\s*=\s*null\s*;', clean):
        name = m.group(1)
        rest = clean[m.end():]
        deref = re.search(rf'\b{re.escape(name)}\s*\.\s*\w+\s*\(', rest)
        if not deref:
            continue
        before = rest[:deref.start()]
        if 'try' in before and re.search(r'\bcatch\s*\(', before) and re.search(rf'\b{re.escape(name)}\s*=', before):
            issue(issues, lines, 'NUL-01', 'Error potencial', 'alta', line_number(clean, m.end() + deref.start()),
                  'Uso tras try con catch que puede dejar null',
                  'Una excepción puede impedir la inicialización; el catch no garantiza valor válido.',
                  'Propagar el error o comprobar el valor antes de utilizarlo.', ref + ', caso 1, p. 17')

    # Credenciales con cadenas literales: cotejar el LHS limpio para no leer comentarios.
    for n, code_line in enumerate(clean.splitlines(), 1):
        if re.search(r'(?i)\b(password|passwd|api_?key|secret|token)\b\s*[:=]', code_line):
            if re.search(r'(?i)\b(password|passwd|api_?key|secret|token)\b\s*[:=]\s*[\"\']', lines[n-1]):
                issue(issues, lines, 'SEG-01', 'Mala práctica', 'alta', n, 'Posible credencial literal',
                      'El archivo aparenta incluir un secreto o token como literal.',
                      'Usar un almacén de secretos y rotar credenciales expuestas.', ref + ', p. 9', redact=True)

    # Riesgo al copiar colecciones mutables directamente desde argumentos de constructor.
    if lang in {'java', 'csharp'}:
        for m in re.finditer(r'\b(?:public|protected|internal)\s+\w+\s*\(([^)]{1,280})\)\s*\{', clean):
            params = re.findall(r'\b(?:List(?:<[^>]+>)?|Map(?:<[^>]+>)?|Set(?:<[^>]+>)?|\w+\[\])\s+(\w+)', m.group(1))
            body = clean[m.end():m.end()+480]
            for param in params:
                copy = re.search(rf'\bthis\.\w+\s*=\s*{re.escape(param)}\s*;', body)
                if copy:
                    issue(issues, lines, 'SEG-04', 'Mala práctica', 'media', line_number(clean, m.end() + copy.start()),
                          'Referencia mutable recibida sin copia defensiva',
                          f"El constructor asigna '{param}' directamente, pudiendo compartir estado mutable.",
                          'Usar copia defensiva cuando el contrato requiera independencia.', ref + ', p. 9')

    # Rama if redundante con returns booleanos; sin asumir valor de la condición.
    for m in re.finditer(r'\bif\s*\([^)]*\)\s*(?:\{\s*)?return\s+(?:true|false)\s*;\s*\}?\s*else\s*(?:\{\s*)?return\s+(?:false|true)\s*;', clean):
        issue(issues, lines, 'DES-04', 'Mala práctica', 'baja', line_number(clean, m.start()),
              'if/else booleano redundante', 'La condición puede retornarse de forma directa.',
              'Simplificar return condicion o return !condicion.', ref + ', p. 12')

    for m in re.finditer(r'\b\w+\s*=\s*\w+\s*[+\-]\s*\w+\s*;', clean):
        # Se evita marcar aritmética regular como problema; únicamente se ofrece diagnóstico si hay contexto de saturación.
        context = clean[max(0, m.start() - 180):m.start()].lower()
        if 'satur' in context or 'clamp' in context:
            around = clean[m.start():m.start() + 350]
            if not re.search(r'(?:Math\.Clamp|std::clamp|Math\.min|Math\.max)', around):
                issue(issues, lines, 'SAT-01', 'Mala práctica', 'baja', line_number(clean, m.start()),
                      'Comprobar límites en operación de saturación',
                      'La aritmética saturada requiere acotar la salida; no basta con sumar normalmente.',
                      'Validar [-100,100] y usar Math.Clamp o min/max según lenguaje y contexto.', 'Fundamentos de programación avanzada, pp. 14 y 16')
