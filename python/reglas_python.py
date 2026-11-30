"""Reglas basadas en AST de Python: sintaxis, errores localizables y mantenibilidad."""
from __future__ import annotations
import ast
import builtins
import re
from collections import defaultdict
from nucleo import issue

SRC = 'Revisión de calidad de código'
S09 = 'Fundamentos de programación avanzada'


def _is_const(node, value) -> bool:
    return isinstance(node, ast.Constant) and node.value == value


def _body_exits(body: list[ast.stmt]) -> bool:
    return any(isinstance(x, (ast.Return, ast.Raise, ast.Break)) for x in ast.walk(ast.Module(body=body, type_ignores=[])))


def analyze_python(code: str, lines: list[str], issues: list[dict]) -> None:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as e:
        issue(issues, lines, 'SYN-01', 'Error', 'crítica', getattr(e, 'lineno', 1) or 1,
              'Error de sintaxis Python', str(e).split('(')[0][:180],
              'Corregir el error antes de continuar la revisión.', 'Integración con arquitectura SW, p. 3')
        return

    builtin_names = set(dir(builtins)) | {'__name__', '__file__', '__package__', '__doc__'}
    imported = set()
    wildcard = False
    module_defined = set()
    names_read_all = {x.id for x in ast.walk(tree) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load)}
    imports = []
    fn_counts: dict[str, list[int]] = defaultdict(list)

    # Detectar definiciones de nivel módulo (incluye bucles/with/except sin descender a funciones).
    for st in tree.body:
        if not isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for n in ast.walk(st):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                    module_defined.add(n.id)
                elif isinstance(n, ast.ExceptHandler) and n.name:
                    module_defined.add(n.name)
    for st in tree.body:
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            module_defined.add(st.name)
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_counts[st.name].append(st.lineno)
        elif isinstance(st, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            target = st.targets if isinstance(st, ast.Assign) else [st.target]
            for t in target:
                module_defined.update(x.id for x in ast.walk(t) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store))
        elif isinstance(st, ast.Import):
            for a in st.names:
                name = a.asname or a.name.split('.')[0]
                imports.append((name, st.lineno))
                imported.add(name)
        elif isinstance(st, ast.ImportFrom):
            for a in st.names:
                if a.name == '*':
                    wildcard = True
                    issue(issues, lines, 'IMP-01', 'Mala práctica', 'media', st.lineno, 'Importación global con *',
                          'Oculta el origen de los nombres y dificulta detectar colisiones.',
                          'Importar los símbolos requeridos explícitamente.', SRC + ', p. 6')
                else:
                    name = a.asname or a.name
                    imports.append((name, st.lineno))
                    imported.add(name)
    for name, at in imports:
        if name != 'annotations' and name not in names_read_all:
            issue(issues, lines, 'IMP-02', 'Mala práctica', 'baja', at, 'Importación no utilizada',
                  f"No se encontró una lectura de '{name}'.", 'Eliminar la importación sin uso.', SRC + ', p. 4')
    if len(imports) > 12:
        issue(issues, lines, 'CPL-01', 'Mala práctica', 'media', imports[0][1], 'Muchas dependencias',
              'La cantidad de importaciones invita a revisar acoplamiento y cohesión.',
              'Evaluar las responsabilidades del módulo.', SRC + ', p. 6')
    for name, locs in fn_counts.items():
        if len(locs) > 1:
            issue(issues, lines, 'DEF-02', 'Error potencial', 'alta', locs[1], 'Función redefinida',
                  f"'{name}' aparece definida varias veces a nivel de módulo; la última definición sobrescribe las anteriores.",
                  'Eliminar la duplicación o diferenciar las funciones.', SRC + ', p. 4')

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.in_func = 0
            self.in_loop = 0
            self.with_count = 0
            self.assigned_none: list[set[str]] = []
            self.lexical_stack: list[set[str]] = []

        def visit_FunctionDef(self, node):
            end = getattr(node, 'end_lineno', node.lineno)
            if end - node.lineno > 55:
                issue(issues, lines, 'DES-01', 'Mala práctica', 'media', node.lineno, 'Función muy extensa',
                      f'La función tiene {end-node.lineno+1} líneas y podría contener responsabilidades múltiples.',
                      'Evaluar división por responsabilidades (sin fragmentar artificialmente).', SRC + ', pp. 2 y 12')
            params = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            if len(params) > 6:
                issue(issues, lines, 'DES-03', 'Mala práctica', 'baja', node.lineno, 'Exceso de parámetros',
                      'Una firma extensa puede complicar mantenimiento.', 'Agrupar conceptos relacionados cuando corresponda.', SRC + ', p. 12')
            for d in node.args.defaults + [v for v in node.args.kw_defaults if v is not None]:
                if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                    issue(issues, lines, 'DEF-01', 'Error potencial', 'alta', node.lineno, 'Argumento mutable por defecto',
                          'El valor mutable persiste entre llamadas.', 'Usar None como parámetro inicial y crear el contenedor dentro.', SRC + ', pp. 4-5')

            # Conjunto lexical amplio: reportar solo nombres no vinculados en función y módulo.
            formal = {p.arg for p in params}
            if node.args.vararg: formal.add(node.args.vararg.arg)
            if node.args.kwarg: formal.add(node.args.kwarg.arg)
            local = set(formal)
            nonlocal_or_global = set()
            local_assignments: dict[str, list[int]] = defaultdict(list)
            loads: set[str] = set()
            def contents(stmt):
                # No descender a funciones/clases internas: tienen su propio ámbito.
                walk = [stmt]
                while walk:
                    item = walk.pop()
                    yield item
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)) and item is not stmt:
                        continue
                    walk.extend(ast.iter_child_nodes(item))
            for sub in contents(node):
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and sub is not node:
                    local.add(sub.name)
                if isinstance(sub, ast.ExceptHandler) and sub.name:
                    local.add(sub.name)
                    loads.add(sub.name)  # Excepciones nominales pueden usarse en el handler
                if isinstance(sub, (ast.Import, ast.ImportFrom)):
                    for alias in sub.names:
                        if alias.name != '*': local.add(alias.asname or alias.name.split('.')[0])
                if isinstance(sub, (ast.Global, ast.Nonlocal)):
                    nonlocal_or_global.update(sub.names)
                if isinstance(sub, ast.Name):
                    if isinstance(sub.ctx, (ast.Store, ast.Del)):
                        local.add(sub.id)
                        local_assignments[sub.id].append(sub.lineno)
                    elif isinstance(sub.ctx, ast.Load):
                        loads.add(sub.id)
            # No generar una alarma por variables de una comprensión (se recolectan Store y Load).
            if not wildcard:
                for sub in contents(node):
                    if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                        lexical = set().union(*self.lexical_stack) if self.lexical_stack else set()
                        if sub.id not in local | module_defined | imported | builtin_names | nonlocal_or_global | lexical:
                            issue(issues, lines, 'NAM-01', 'Error potencial', 'alta', sub.lineno,
                                  f"Nombre posiblemente indefinido: {sub.id}",
                                  'No se observó una definición local, importación o símbolo global en este archivo.',
                                  'Definir/importar el símbolo y verificar el alcance; una inyección dinámica puede escapar al análisis.', SRC + ', p. 4')
            for name, locs in local_assignments.items():
                if name not in loads and not name.startswith('_') and name not in formal:
                    # Variables de contexto de patrones complejos pueden ser falsos positivos: aviso suave.
                    issue(issues, lines, 'UNU-01', 'Mala práctica', 'baja', locs[0], 'Variable local posiblemente sin uso',
                          f"Se asigna '{name}' y no se lee en la función.", 'Eliminar si es innecesaria o justificar su existencia.', SRC + ', p. 4')
                if len(locs) >= 5:
                    issue(issues, lines, 'DES-05', 'Mala práctica', 'baja', locs[4], 'Muchas reasignaciones',
                          f"'{name}' se asigna {len(locs)} veces.", 'Revisar la complejidad y estado mutable.', SRC + ', p. 12')
            self.in_func += 1
            self.lexical_stack.append(local)
            self.assigned_none.append(set())
            self._body(node.body)
            self.assigned_none.pop()
            self.lexical_stack.pop()
            self.in_func -= 1
        visit_AsyncFunctionDef = visit_FunctionDef

        def _body(self, body):
            terminal = False
            for sub in body:
                if terminal:
                    issue(issues, lines, 'UNR-01', 'Error potencial', 'alta', sub.lineno, 'Código inalcanzable',
                          'Una instrucción aparece después de return/raise/break/continue en el mismo bloque.',
                          'Eliminar o reordenar instrucciones inalcanzables.', SRC + ', p. 4')
                    terminal = False  # Basta un aviso por bloque.
                self.visit(sub)
                if isinstance(sub, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
                    terminal = True

        def visit_AugAssign(self, node):
            if (self.in_loop and isinstance(node.op, ast.Add) and
                isinstance(node.value, (ast.Constant, ast.JoinedStr)) and
                (not isinstance(node.value, ast.Constant) or isinstance(node.value.value, str))):
                issue(issues, lines, 'EFF-02', 'Mala práctica', 'media', node.lineno,
                      'Concatenación de cadenas en un bucle',
                      'Una cadena crece mediante += dentro del ciclo y podría producir múltiples copias.',
                      'Acumular segmentos en lista y unir al final cuando el rendimiento importe.',
                      S09 + ', p. 15')
            self.generic_visit(node)

        def visit_Assign(self, node):
            if self.assigned_none:
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        if _is_const(node.value, None): self.assigned_none[-1].add(target.id)
                        else: self.assigned_none[-1].discard(target.id)
            for target in node.targets:
                if isinstance(target, ast.Name) and re.search(r'(?i)(password|passwd|api_?key|secret|token)', target.id):
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and len(node.value.value) > 3:
                        issue(issues, lines, 'SEG-01', 'Mala práctica', 'alta', node.lineno, 'Posible secreto literal',
                              'Se encontró un literal asociado a un nombre de credencial.',
                              'Usar gestor de secretos o variables de entorno.', SRC + ', p. 9', redact=True)
            self.generic_visit(node)

        def visit_Attribute(self, node):
            if self.assigned_none and isinstance(node.value, ast.Name) and node.value.id in self.assigned_none[-1]:
                issue(issues, lines, 'NUL-01', 'Error potencial', 'alta', node.lineno, 'Objeto inicializado con None',
                      'Puede provocar AttributeError si se ejecuta esta ruta.', 'Validar None o inicializar el objeto.', SRC + ', caso 1, p. 17')
            self.generic_visit(node)

        def visit_ExceptHandler(self, node):
            if not node.body or all(isinstance(x, ast.Pass) or isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant) for x in node.body):
                issue(issues, lines, 'EXC-01', 'Mala práctica', 'alta', node.lineno, 'Excepción ignorada',
                      'El bloque de excepción carece de manejo efectivo.', 'Registrar, resolver o propagar el error.', SRC + ', pp. 8 y 17')
            if node.type is None or isinstance(node.type, ast.Name) and node.type.id in ('Exception', 'BaseException'):
                issue(issues, lines, 'EXC-02', 'Mala práctica', 'media', node.lineno, 'Captura genérica',
                      'Puede ocultar fallos de naturaleza distinta.', 'Capturar tipos específicos.', SRC + ', p. 8')
            if node.name and not any(isinstance(x, ast.Name) and x.id == node.name and isinstance(x.ctx, ast.Load) for x in ast.walk(ast.Module(body=node.body, type_ignores=[]))):
                issue(issues, lines, 'LOG-03', 'Mala práctica', 'baja', node.lineno, 'Detalle de excepción sin utilizar',
                      'Se capturó una excepción con nombre y no se utiliza su información.',
                      'Registrar traceback o relanzar si el contexto lo requiere.', SRC + ', p. 7')
            self._body(node.body)

        def visit_BinOp(self, node):
            if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and _is_const(node.right, 0):
                issue(issues, lines, 'NUM-01', 'Error', 'crítica', node.lineno, 'División o módulo por cero literal',
                      'Si se evalúa la expresión lanzará ZeroDivisionError.', 'Validar divisor distinto de cero.', S09 + ', pp. 14-16')
            self.generic_visit(node)

        def visit_Assert(self, node):
            if isinstance(node.test, ast.Tuple) and len(node.test.elts) >= 2:
                issue(issues, lines, 'AST-01', 'Error potencial', 'alta', node.lineno, 'assert con tupla siempre verdadera',
                      'Una tupla no vacía es truthy; la condición pretendida no se comprueba.',
                      'Escribir assert condicion, "mensaje" sin paréntesis de tupla.', SRC + ', pruebas y calidad, pp. 14-15')
            self.generic_visit(node)

        def visit_If(self, node):
            if isinstance(node.test, ast.Compare):
                for op, v in zip(node.test.ops, node.test.comparators):
                    if isinstance(op, (ast.Eq, ast.NotEq)) and _is_const(v, None):
                        issue(issues, lines, 'FMT-02', 'Mala práctica', 'baja', node.lineno, 'Comparación con None mediante ==',
                              'Las convenciones Python prefieren identidad para None.', 'Utilizar is None o is not None.', SRC + ', p. 4')
                    elif isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(v, ast.Constant) and isinstance(v.value, bool):
                        issue(issues, lines, 'DES-04', 'Mala práctica', 'baja', node.lineno, 'Comparación booleana redundante',
                              'Comparar una expresión booleana con True/False puede ser innecesario.',
                              'Simplificar la condición.', SRC + ', p. 12')
            prev_test = node.test
            child = node
            while len(child.orelse) == 1 and isinstance(child.orelse[0], ast.If):
                child = child.orelse[0]
                if ast.dump(child.test, include_attributes=False) == ast.dump(prev_test, include_attributes=False):
                    issue(issues, lines, 'COND-01', 'Error potencial', 'alta', child.lineno, 'Condición elif repetida',
                          'La condición coincide con otra rama previa y puede ser inalcanzable.',
                          'Eliminar, corregir o reordenar la rama.', SRC + ', p. 12')
                prev_test = child.test
            if (len(node.body) == 1 and len(node.orelse) == 1 and
                isinstance(node.body[0], ast.Return) and isinstance(node.orelse[0], ast.Return) and
                isinstance(node.body[0].value, ast.Constant) and isinstance(node.orelse[0].value, ast.Constant) and
                set([node.body[0].value.value, node.orelse[0].value.value]) == {True, False}):
                issue(issues, lines, 'DES-06', 'Mala práctica', 'baja', node.lineno, 'if con retorno booleano redundante',
                      'Se retorna True o False según una condición.', 'Retornar la condición o su negación.', SRC + ', p. 12')
            self.visit(node.test)
            self._body(node.body)
            self._body(node.orelse)

        def visit_While(self, node):
            if _is_const(node.test, True) and not _body_exits(node.body):
                issue(issues, lines, 'LOOP-01', 'Error potencial', 'media', node.lineno,
                      'while True sin ruta de salida visible',
                      'No se observa break/return/raise en el cuerpo. Podría ser intencional en un servicio.',
                      'Verificar condición de parada o cancelación.', S09 + ', pp. 7-8')
            self.in_loop += 1
            self.visit(node.test)
            self._body(node.body)
            self._body(node.orelse)
            self.in_loop -= 1

        def visit_For(self, node):
            if isinstance(node.iter, ast.Call) and isinstance(node.iter.func, ast.Name) and node.iter.func.id == 'range' and node.iter.args:
                arg = node.iter.args[-1]
                if (isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Add) and _is_const(arg.right, 1) and
                    isinstance(arg.left, ast.Call) and isinstance(arg.left.func, ast.Name) and arg.left.func.id == 'len' and arg.left.args and
                    isinstance(arg.left.args[0], ast.Name) and isinstance(node.target, ast.Name)):
                    col, ix = arg.left.args[0].id, node.target.id
                    if any(isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == col and isinstance(n.slice, ast.Name) and n.slice.id == ix for sub in node.body for n in ast.walk(sub)):
                        issue(issues, lines, 'IDX-01', 'Error potencial', 'alta', node.lineno, 'Posible off-by-one',
                              f'range(len({col})+1) incluye un índice fuera de {col} si se utiliza {col}[{ix}].',
                              'Usar range(len(coleccion)) o enumerate.', SRC + ', pp. 4-5')
            self.in_loop += 1
            if self.in_loop >= 3:
                issue(issues, lines, 'EFF-01', 'Mala práctica', 'media', node.lineno, 'Tres niveles de bucles',
                      'Un anidamiento profundo requiere revisión de complejidad.',
                      'Medir y refactorizar cuando resulte necesario.', S09 + ', p. 15')
            self.visit(node.iter)
            self._body(node.body)
            self._body(node.orelse)
            self.in_loop -= 1
        visit_AsyncFor = visit_For

        def visit_With(self, node):
            self.with_count += 1
            self.generic_visit(node)
            self.with_count -= 1
        visit_AsyncWith = visit_With

        def visit_Call(self, node):
            func_name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ''
            if func_name in ('eval', 'exec'):
                issue(issues, lines, 'SEG-02', 'Mala práctica', 'alta', node.lineno, 'Ejecución dinámica de texto',
                      'eval/exec puede ejecutar texto no confiable.', 'Usar parsing validado o lógica específica.', SRC + ', p. 9')
            if func_name == 'open' and not self.with_count:
                issue(issues, lines, 'REC-01', 'Mala práctica', 'media', node.lineno, 'Archivo abierto sin with',
                      'Un archivo puede no cerrarse ante excepciones.', 'Preferir with open(...).', SRC + ', p. 12')
            if isinstance(node.func, ast.Attribute):
                if func_name in ('get','post','put','delete','request') and isinstance(node.func.value, ast.Name) and node.func.value.id == 'requests':
                    if not any(k.arg == 'timeout' for k in node.keywords):
                        issue(issues, lines, 'NET-01', 'Mala práctica', 'media', node.lineno, 'Solicitud HTTP sin timeout',
                              'La espera puede ser ilimitada.', 'Definir timeout y recuperación.', 'Arquitectura de servicios, p. 12')
                    if self.in_loop:
                        issue(issues, lines, 'NET-02', 'Mala práctica', 'media', node.lineno, 'HTTP en bucle',
                              'Puede provocar llamadas pequeñas repetidas y latencia.', 'Evaluar lotes, caché y reducción de llamadas.', 'Arquitectura de servicios, p. 14')
                if func_name in ('execute','executemany') and node.args:
                    query = node.args[0]
                    if isinstance(query, (ast.BinOp, ast.JoinedStr)) and (isinstance(query, ast.JoinedStr) or isinstance(query.op, (ast.Add, ast.Mod))):
                        issue(issues, lines, 'SQL-01', 'Mala práctica', 'alta', node.lineno, 'SQL armado mediante concatenación/interpolación',
                              'Formar una sentencia con datos dinámicos abre un riesgo de inyección SQL.',
                              'Usar consultas parametrizadas y validar identificadores.', SRC + ', seguridad, p. 9')
                if func_name in ('debug', 'info', 'warning', 'error', 'critical') and node.args:
                    if isinstance(node.args[0], (ast.JoinedStr, ast.BinOp)):
                        issue(issues, lines, 'LOG-02', 'Mala práctica', 'baja', node.lineno, 'Logging interpolado anticipadamente',
                              'Construir mensajes antes de comprobar el nivel puede gastar recursos.',
                              "Preferir logger.info('Valor: %s', valor).", SRC + ', p. 7')
            if func_name == 'print' and self.in_func:
                issue(issues, lines, 'LOG-01', 'Mala práctica', 'baja', node.lineno, 'print en función de aplicación',
                      'Puede faltar contexto y niveles en código de servicio.',
                      'Evaluar logging; print es válido en scripts sencillos.', SRC + ', p. 7')
            self.generic_visit(node)

        def visit_Module(self, node):
            self._body(node.body)

        def visit_Try(self, node):
            self._body(node.body)
            for handler in node.handlers: self.visit(handler)
            self._body(node.orelse)
            self._body(node.finalbody)

    Visitor().visit(tree)
