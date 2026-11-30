"""Comprobaciones AST de alta especificidad. Complementa las reglas existentes.

No ejecuta ni importa el programa inspeccionado. Los riesgos dependen del contexto.
Fuentes conceptuales: OWASP Secure Code Review, MITRE CWE, Python docs.
"""
from __future__ import annotations
import ast
from nucleo import issue


def _call_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        left = _call_name(node.value)
        return (left + '.' if left else '') + node.attr
    return ''


def _const(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant) and isinstance(node.operand.value, (float, int)):
        return -node.operand.value
    return None


def _keyword(call, name):
    return next((arg.value for arg in call.keywords if arg.arg == name), None)


def _nested_calls(expr):
    return (node for node in ast.walk(expr) if isinstance(node, ast.Call))


def analyze_advanced_python(code: str, lines: list[str], findings: list[dict]) -> None:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return

    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = list(node.args.defaults) + [a for a in node.args.kw_defaults if a is not None]
            for expr in args:
                if isinstance(expr, ast.Call) and _call_name(expr.func) in {'datetime.now', 'datetime.utcnow', 'date.today', 'time.time', 'uuid.uuid4'}:
                    issue(findings, lines, 'DEF-04', 'Error potencial', 'media', expr.lineno,
                          'Valor dinámico calculado una sola vez como argumento por defecto',
                          'El argumento por defecto se evalúa al definir la función y puede conservar una fecha u otro valor inicial entre llamadas.',
                          'Utilizar None como valor por defecto y calcular el dato dentro de la función.','AST · valores por defecto')
            # Revisiones contextuales: nombre funcional y operación deben coincidir.
            fname=node.name.lower()
            if any(t in fname for t in ('password','contrasena','contraseña','clave_secreta')):
                inner_calls=[n for n in ast.walk(node) if isinstance(n,ast.Call)]
                for call in inner_calls:
                    h=_call_name(call.func)
                    vulnerable=h in {'hashlib.md5','hashlib.sha1'} or (h=='hashlib.new' and call.args and _const(call.args[0]) in {'md5','sha1'})
                    if vulnerable:
                        issue(findings, lines, 'AUTH-02', 'Mala práctica', 'alta', call.lineno,
                              'Algoritmo rápido para posible contraseña',
                              'MD5 y SHA-1 no son funciones de derivación de contraseñas resistentes a ataques offline; el nombre de la función sugiere uso en credenciales.',
                              'Utilizar Argon2id, scrypt, bcrypt o PBKDF2 con sal y parámetros apropiados; revisar el contrato de almacenamiento.',
                              'OWASP Password Storage · CWE-916 · inferencia contextual')
                if any(t in fname for t in ('verificar','verify','check','validate')):
                    has_comparison=any(isinstance(n,(ast.Compare,ast.If,ast.Assert)) for n in ast.walk(node))
                    returns_digest=any(isinstance(n,ast.Return) and isinstance(n.value,ast.Call)
                                       and (('digest' in _call_name(n.value.func)) or ('hexdigest' in _call_name(n.value.func)))
                                       for n in ast.walk(node))
                    if returns_digest and not has_comparison:
                        issue(findings, lines, 'AUTH-03', 'Error potencial', 'media', node.lineno,
                              'Verificador de contraseña devuelve un resumen, no una comprobación',
                              'La función se presenta como verificador, pero únicamente devuelve el digest calculado. Podría faltar comparar con el valor almacenado de forma segura.',
                              'Derivar el hash según el esquema de almacenamiento y comparar de forma segura; documentar si la función solo calcula un resumen.',
                              'Contratos funcionales · AST contextual')
            if isinstance(node, ast.AsyncFunctionDef):
                for inner in ast.walk(node):
                    if not isinstance(inner, ast.Call):
                        continue
                    # Consider only calls belonging directly to this async function.
                    p = parents.get(inner)
                    while p is not None and p is not node and not isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                        p = parents.get(p)
                    if p is not node:
                        continue
                    if _call_name(inner.func) in {'time.sleep', 'requests.get', 'requests.post', 'requests.put', 'requests.delete', 'requests.request'}:
                        issue(findings, lines, 'ASY-01', 'Mala práctica', 'media', inner.lineno,
                              'Llamada bloqueante dentro de función asíncrona',
                              'Una espera o solicitud HTTP síncrona puede bloquear el bucle de eventos y afectar tareas concurrentes.',
                              'Usar await asyncio.sleep() o cliente HTTP asíncrono según la operación.','Python asyncio · revisión contextual')

        if isinstance(node, ast.Call):
            name = _call_name(node.func)
            if name == 'tempfile.mktemp':
                issue(findings, lines, 'FS-02', 'Mala práctica', 'alta', node.lineno,
                      'Archivo temporal con nombre vulnerable a carreras',
                      'tempfile.mktemp() crea solamente un nombre: otro proceso puede ocuparlo antes de su uso.',
                      'Usar tempfile.NamedTemporaryFile() o mkstemp(), cerrando los recursos.','Python tempfile · CWE-377')
            if name == 'os.chmod' and len(node.args) >= 2:
                val = _const(node.args[1]);
                if isinstance(val, int) and val & 0o002:
                    issue(findings, lines, 'FS-03', 'Mala práctica', 'alta', node.lineno,
                          'Permisos de escritura para otros usuarios',
                          'La máscara de permisos concede escritura a otros usuarios; puede ser peligrosa para archivos o directorios sensibles.',
                          'Aplicar privilegio mínimo y permisos ajustados al contexto (p. ej., 0o600 para un secreto).','CWE-732 · permisos de archivo')
            if name in {'jwt.decode', 'jose.jwt.decode'}:
                options = _keyword(node, 'options')
                if isinstance(options, ast.Dict):
                    for k,v in zip(options.keys,options.values):
                        if _const(k) == 'verify_signature' and _const(v) is False:
                            issue(findings, lines, 'AUTH-01', 'Mala práctica', 'crítica', node.lineno,
                                  'Verificación de firma JWT desactivada',
                                  'La opción verify_signature=False permite aceptar el contenido de tokens sin verificar su firma.',
                                  'Verificar firma, algoritmo, emisor, audiencia y expiración según el modelo de autenticación.','OWASP · autenticación / CWE-347')
            if name in {'random.randint','random.randrange','random.choice','random.choices','random.getrandbits','random.random'}:
                container = parents.get(node)
                while container is not None and not isinstance(container,(ast.Assign,ast.AnnAssign,ast.NamedExpr,ast.FunctionDef,ast.AsyncFunctionDef)):
                    container = parents.get(container)
                targets = []
                if isinstance(container, ast.Assign):targets=container.targets
                elif isinstance(container,(ast.AnnAssign, ast.NamedExpr)):targets=[container.target]
                target_names=' '.join(x.id.lower() for t in targets for x in ast.walk(t) if isinstance(x,ast.Name))
                if any(word in target_names for word in ('token','session','otp','password','secret','reset_code','auth_code','nonce')):
                    issue(findings, lines, 'SEC-10', 'Mala práctica', 'alta', node.lineno,
                          'Aleatoriedad predecible para posible credencial',
                          'El módulo random no está diseñado para producir secretos impredecibles; el nombre del destino sugiere uso sensible.',
                          'Utilizar secrets.token_urlsafe(), secrets.randbelow() o secrets.choice() y verificar el propósito del valor.','Python secrets · CWE-330')

        if isinstance(node, ast.Compare) and any(isinstance(op,(ast.Is,ast.IsNot)) for op in node.ops):
            for comp in node.comparators:
                if isinstance(comp,ast.Constant) and comp.value is not None and isinstance(comp.value,(int,float,str,bytes)) and not isinstance(comp.value,bool):
                    issue(findings, lines, 'CMP-01', 'Error potencial', 'media', node.lineno,
                          'Comparación de identidad con valor literal',
                          'is compara identidad de objetos, no equivalencia de sus valores.',
                          'Utilizar == o != para números y cadenas; reservar is para None y singletons.','Python · semántica de identidad')
                    break
