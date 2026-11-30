"""Revisión interprocedimental *limitada* y flujo local de Python.

No ejecuta el programa. Todas las advertencias dependientes de rutas se etiquetan
como potenciales; se exige evidencia para no señalar usos legítimos por defecto.
"""
from __future__ import annotations
import ast
from collections import defaultdict
from nucleo import issue


def shape(n: ast.AST) -> str:
    """Representación estable de una referencia (incluidos self.obj y subíndices)."""
    if isinstance(n, ast.Name): return n.id
    if isinstance(n, ast.Attribute): return shape(n.value) + '.' + n.attr
    return ''


def all_nodes(stmts):
    for stmt in stmts:
        yield from ast.walk(stmt)


def guaranteed_exit(stmts):
    """Sólo salidas evidentes: no suponer que un return condicional siempre sale."""
    if not stmts:
        return False
    last = stmts[-1]
    if isinstance(last, (ast.Return, ast.Raise)):
        return True
    if isinstance(last, ast.If) and last.orelse:
        return guaranteed_exit(last.body) and guaranteed_exit(last.orelse)
    return False


def _is_zero_or_none_guard(test: ast.AST, target: str, nil: bool) -> bool:
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        return shape(test.operand) == target
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        left, right = test.left, test.comparators[0]
        if shape(left) != target and shape(right) != target:
            return False
        lit = right if shape(left) == target else left
        if isinstance(lit, ast.Constant) and lit.value == (None if nil else 0):
            return isinstance(test.ops[0], (ast.Eq, ast.Is))
    return False


def guards_for_null(stmts, name: str, before: int) -> bool:
    for n in all_nodes(stmts):
        if isinstance(n, ast.If) and n.lineno < before:
            if _is_zero_or_none_guard(n.test, name, True) and guaranteed_exit(n.body):
                return True
            # if x is not None: ... else: raise
            if (isinstance(n.test, ast.Compare) and len(n.test.ops) == 1
                and isinstance(n.test.ops[0], (ast.IsNot, ast.NotEq))
                and shape(n.test.left) == name and isinstance(n.test.comparators[0], ast.Constant)
                and n.test.comparators[0].value is None and guaranteed_exit(n.orelse)):
                return True
    return False


def guards_zero(stmts, denominator: ast.AST, at: int) -> bool:
    target = shape(denominator)
    collection = (shape(denominator.args[0]) if isinstance(denominator, ast.Call)
                  and denominator.args else '')
    for n in all_nodes(stmts):
        if isinstance(n, ast.If) and n.lineno < at and guaranteed_exit(n.body):
            if target and _is_zero_or_none_guard(n.test, target, False):
                return True
            if collection and _is_zero_or_none_guard(n.test, collection, False):
                return True
    return False


def possible_sql_concat(expr: ast.AST) -> bool:
    """Busca mezcla de SQL literal y valores dinámicos en una misma expresión."""
    literals = [n.value for n in ast.walk(expr) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    sql = any(any(word in s.lower() for word in ('select ', 'insert ', 'update ', 'delete ', 'where ', 'from ')) for s in literals)
    dynamic = any(isinstance(n, (ast.Name, ast.Call, ast.JoinedStr, ast.Subscript)) for n in ast.walk(expr))
    constructs = any(isinstance(n, (ast.JoinedStr, ast.BinOp)) for n in ast.walk(expr))
    return sql and dynamic and constructs


def analyze_flow_python(code: str, lines: list[str], issues: list[dict]) -> None:
    try:
        tree = ast.parse(code)
    except (ValueError, SyntaxError):
        return

    # Definiciones que compiten dentro de la misma clase (el analizador anterior
    # sólo cubría funciones al nivel de módulo).
    for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
        methods = defaultdict(list)
        for st in cls.body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                methods[st.name].append(st)
        for name, defs in methods.items():
            for second in defs[1:]:
                issue(issues, lines, 'DEF-03', 'Error potencial', 'alta', second.lineno,
                      'Método redefinido en una clase',
                      f'En {cls.name}, el método {name} aparece más de una vez. La última definición sustituye a la anterior.',
                      'Unificar la implementación o renombrar métodos si tienen responsabilidades diferentes.')

    for func in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
        # Las asignaciones del propio método; no asumir rastreo de subfunciones.
        assignments: dict[str, list[tuple[int, ast.AST]]] = defaultdict(list)
        for st in func.body:
            for node in ast.walk(st):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            assignments[target.id].append((node.lineno, node.value))
        # Uso de una variable que sólo puede quedar asignada si el try acaba bien.
        for ix, st in enumerate(func.body):
            if not isinstance(st, (ast.Try, ast.TryStar)) or not st.handlers:
                continue
            try_assigned = set()
            for node in all_nodes(st.body):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                    try_assigned.add(node.id)
            handler_assigned = set()
            all_handlers_escape = True
            for handler in st.handlers:
                for node in all_nodes(handler.body):
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                        handler_assigned.add(node.id)
                if not guaranteed_exit(handler.body):
                    all_handlers_escape = False
            if all_handlers_escape:
                continue
            prior = {n.id for n in all_nodes(func.body[:ix]) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            params = {a.arg for a in func.args.posonlyargs + func.args.args + func.args.kwonlyargs}
            candidate = try_assigned - handler_assigned - prior - params
            for n in all_nodes(func.body[ix+1:]):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in candidate:
                    issue(issues, lines, 'FLW-01', 'Error potencial', 'alta', n.lineno,
                          'Variable no garantizada después de try/except',
                          f"'{n.id}' sólo se asigna dentro de try. Si falla la operación y el except continúa, el valor puede no existir.",
                          'Reintentar, salir/relanzar desde except, o inicializar y validar antes de usar.')
                    candidate.remove(n.id)

        # Indexación +1: entender tanto lista[i] como self.lista[i].
        for node in ast.walk(func):
            if not isinstance(node, (ast.For, ast.AsyncFor)) or not isinstance(node.target, ast.Name):
                continue
            iterator = node.iter
            if not (isinstance(iterator, ast.Call) and isinstance(iterator.func, ast.Name)
                    and iterator.func.id == 'range' and iterator.args):
                continue
            end = iterator.args[-1]
            if not (isinstance(end, ast.BinOp) and isinstance(end.op, ast.Add)
                    and isinstance(end.right, ast.Constant) and end.right.value == 1
                    and isinstance(end.left, ast.Call) and isinstance(end.left.func, ast.Name)
                    and end.left.func.id == 'len' and len(end.left.args) == 1):
                continue
            sequence = shape(end.left.args[0]); iterator_name = node.target.id
            if sequence and any(isinstance(sub, ast.Subscript)
                   and shape(sub.value) == sequence and isinstance(sub.slice, ast.Name)
                   and sub.slice.id == iterator_name for sub in all_nodes(node.body)):
                issue(issues, lines, 'IDX-02', 'Error potencial', 'alta', node.lineno,
                      'Índice fuera de rango por límite inclusivo',
                      f'range(len({sequence}) + 1) incluye el índice len({sequence}); acceder a {sequence}[{iterator_name}] puede provocar IndexError.',
                      'Recorrer directamente los elementos o usar range(len(colección)) sin +1.')

        # Propagación local de consultas SQL guardadas y ejecutadas posteriormente.
        for node in ast.walk(func):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ('execute', 'executemany') and node.args):
                continue
            arg = node.args[0]
            earlier = [item for item in assignments.get(arg.id, []) if item[0] < node.lineno] if isinstance(arg, ast.Name) else []
            expr = max(earlier, key=lambda x: x[0])[1] if earlier else None
            if expr is not None and possible_sql_concat(expr):
                issue(issues, lines, 'SQL-02', 'Mala práctica', 'alta', node.lineno,
                      'Consulta SQL dinámica construida previamente',
                      f"La variable '{arg.id}' contiene una consulta combinada con valores dinámicos antes de llamar a execute(). Puede permitir inyección SQL.",
                      'Separar el texto SQL de sus valores; usar placeholders y parámetros del controlador.')

        # Desreferenciaciones después de dict.get sin default no nulo.
        possibly_none: dict[str, int] = {}
        for n in ast.walk(func):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                if isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Attribute) and n.value.func.attr == 'get' and len(n.value.args) <= 1:
                    possibly_none[n.targets[0].id] = n.lineno
        for n in ast.walk(func):
            base = None
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name): base = n.value.id
            if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name): base = n.value.id
            if base in possibly_none and possibly_none[base] < n.lineno and not guards_for_null(func.body, base, n.lineno):
                issue(issues, lines, 'NUL-04', 'Error potencial', 'alta', n.lineno,
                      'Posible uso de None devuelto por get()',
                      f"'{base}' proviene de get() sin valor alternativo; si la clave no existe, el acceso puede fallar.",
                      'Validar si es None o proporcionar un valor alternativo apropiado antes de usarlo.')

        # Divisores que pueden llegar a cero; no confundir operadores
        # sobrecargados (pathlib.Path / nombre) con aritmética.
        path_names={'Path','PurePath','PurePosixPath','PureWindowsPath','pathlib.Path'}
        for imported in tree.body:
            if isinstance(imported,ast.ImportFrom) and imported.module=='pathlib':
                for alias in imported.names:
                    if alias.name in path_names and alias.asname:
                        path_names.add(alias.asname)
        def is_path_operand(expr, line):
            if isinstance(expr, ast.Call) and shape(expr.func) in path_names:
                return True
            if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Div):
                return is_path_operand(expr.left, line)
            if isinstance(expr, ast.Name):
                earlier = [item for item in assignments.get(expr.id, []) if item[0] < line]
                if earlier:
                    prev = max(earlier, key=lambda v:v[0])[1]
                    return isinstance(prev, ast.Call) and shape(prev.func) in path_names
            return False

        for n in ast.walk(func):
            if not isinstance(n, ast.BinOp) or not isinstance(n.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                continue
            if isinstance(n.op, ast.Div) and is_path_operand(n.left, n.lineno):
                continue
            divisor = n.right
            if isinstance(divisor, ast.Constant):
                continue  # NUM-01 cubre división literal por cero.
            if isinstance(divisor, ast.Name):
                params = {a.arg for a in func.args.posonlyargs + func.args.args + func.args.kwonlyargs}
                if divisor.id not in params or guards_zero(func.body, divisor, n.lineno):
                    continue
                description = f"'{divisor.id}' es un parámetro sin garantía visible de ser distinto de cero."
            elif (isinstance(divisor, ast.Call) and isinstance(divisor.func, ast.Name)
                  and divisor.func.id == 'len' and divisor.args):
                if guards_zero(func.body, divisor, n.lineno): continue
                description = 'len() puede devolver cero para una colección vacía.'
            else:
                continue
            issue(issues, lines, 'ZER-02', 'Error potencial', 'alta', n.lineno,
                  'Divisor posiblemente igual a cero', description + ' La evaluación puede lanzar ZeroDivisionError.',
                  'Definir el comportamiento esperado cuando el divisor sea cero y validar antes de dividir.')

        # Criptografía para contraseñas: sólo alertar cuando hay contexto semántico.
        for n in ast.walk(func):
            if not isinstance(n, ast.Call): continue
            if (isinstance(n.func, ast.Attribute) and n.func.attr in ('md5','sha1')
                and shape(n.func.value) in ('hashlib',) and
                ('password' in ast.unparse(n).lower() or 'password' in func.name.lower())):
                issue(issues, lines, 'SEC-06', 'Mala práctica', 'alta', n.lineno,
                      'Hash rápido no adecuado para contraseñas',
                      'MD5/SHA-1 son rápidos y no ofrecen un mecanismo apropiado de hashing de contraseñas.',
                      'Utilizar Argon2id, scrypt o bcrypt con configuración actualizada y sal adecuada.')
            if isinstance(n.func, ast.Name) and n.func.id == 'print' and any(
                isinstance(v, ast.Name) and any(k in v.id.lower() for k in ('password','api_key','secret','token'))
                for arg in n.args for v in ast.walk(arg)):
                issue(issues, lines, 'SEC-07', 'Mala práctica', 'alta', n.lineno,
                      'Posible exposición de secreto en salida',
                      'Se detectó un nombre de posible credencial incluido en print().',
                      'Eliminar la impresión y tratar las credenciales como datos sensibles.', redact=True)
