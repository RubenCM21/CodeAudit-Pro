"""Análisis estático SEMÁNTICO limitado de Python sin ejecutar el programa.

Reglas generales guiadas por AST y hechos locales: tipos Path, colecciones,
llamadas con retorno None, flujo simple de valores y riesgos de seguridad.
Cada regla explica si es un defecto inequívoco o una condición posible.
Evita reconocer nombres de proyectos, archivos de demostración o frases específicas.
"""
from __future__ import annotations
import ast
import re
from collections import defaultdict
from nucleo import issue

# Familias de métodos de bibliotecas estándar que modifican en el sitio
# y devuelven None (la clase definida por el usuario puede sobreescribirlos).
NONE_METHODS = {'sort','reverse','append','extend','insert','clear','update','add','discard','remove','difference_update','intersection_update'}
SEQ_MUTATORS = {'append','extend','insert','remove','pop','clear','sort','reverse'}
DICT_MUTATORS = {'pop','popitem','clear','update','setdefault'}
CRED = re.compile(r'(?:password|passwd|pwd|secret|token|api_?key|access_?key|credential|clave|contrasena|contraseña|secreto)', re.I)


def ref(node: ast.AST) -> str:
    if isinstance(node, ast.Name): return node.id
    if isinstance(node, ast.Attribute):
        root = ref(node.value)
        return f'{root}.{node.attr}' if root else ''
    return ''


def same(a: ast.AST, b: ast.AST) -> bool:
    return ast.dump(a, include_attributes=False) == ast.dump(b, include_attributes=False)


def attr_name(call: ast.AST) -> str:
    if isinstance(call, ast.Call): return ref(call.func)
    return ''


def token(node: ast.AST) -> str:
    try: return ast.unparse(node)[:110]
    except Exception: return ''


def is_lit(node: ast.AST, value) -> bool:
    return isinstance(node, ast.Constant) and node.value == value


def local_nodes(stmts):
    """Recorre statements sin atribuir a un método los nodos de funciones internas."""
    stack=list(reversed(stmts))
    while stack:
        n=stack.pop()
        yield n
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(n))))


def may_exclude_zero_condition(test, target, when_true=True):
    """Sólo reconoce garantías simples. Falso = no inferir seguridad."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op,ast.Not) and ref(test.operand)==target:
        return not when_true
    if isinstance(test,ast.Name) and test.id==target: return when_true
    if isinstance(test,ast.Compare) and len(test.ops)==1:
        l,r=test.left,test.comparators[0]
        if ref(l)!=target and ref(r)!=target: return False
        op=test.ops[0]
        if isinstance(op,(ast.NotEq,ast.IsNot)) and (is_lit(l,0) or is_lit(r,0) or is_lit(l,None) or is_lit(r,None)):
            return when_true
        if isinstance(op,(ast.Eq,ast.Is)) and (is_lit(l,0) or is_lit(r,0) or is_lit(l,None) or is_lit(r,None)):
            return not when_true
        if ref(l)==target and is_lit(r,0):
            if isinstance(op,ast.Gt): return when_true
            if isinstance(op,ast.LtE): return not when_true
        if ref(r)==target and is_lit(l,0):
            if isinstance(op,ast.Lt): return when_true
            if isinstance(op,ast.GtE): return not when_true
    return False


def _exit(block):
    """Última sentencia garantiza salir del método/función bajo condiciones locales."""
    if not block: return False
    last=block[-1]
    if isinstance(last,(ast.Return,ast.Raise)): return True
    if isinstance(last,ast.If) and last.orelse:
        return _exit(last.body) and _exit(last.orelse)
    return False


def simple_guard(stmts,target,at):
    # Guardias a nivel de bloque, anteriores al uso. No atravesar control de flujo
    # arbitrario, para no tratar validaciones en otras ramas como garantías.
    for st in stmts:
        if getattr(st,'lineno',0)>=at: break
        if isinstance(st,ast.If):
            if may_exclude_zero_condition(st.test,target,when_true=False) and _exit(st.body):
                return True
            if may_exclude_zero_condition(st.test,target,when_true=True) and _exit(st.orelse):
                return True
    return False


def _has_path_ctor(node, names, path_bindings):
    if isinstance(node,ast.Call):
        fun=ref(node.func)
        return fun in names or fun.startswith('pathlib.') and fun.split('.')[-1] in ('Path','PurePath','PurePosixPath','PureWindowsPath')
    if isinstance(node,(ast.Name,ast.Attribute)): return ref(node) in path_bindings
    if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div):
        return _has_path_ctor(node.left,names,path_bindings)
    return False


def _iter_ref(loop):
    it=loop.iter
    if isinstance(it,ast.Call) and isinstance(it.func,ast.Attribute) and it.func.attr in ('items','keys','values'):
        return ref(it.func.value), 'dict'
    if isinstance(it,(ast.Name,ast.Attribute)):
        return ref(it), 'plain'
    return '',''


def _any_usage(node, var):
    return any(isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load) and n.id==var for n in ast.walk(node))


def _assigned_from_call(st, method):
    if not isinstance(st,(ast.Assign,ast.AnnAssign)): return None
    expr=st.value
    if not (isinstance(expr,ast.Call) and isinstance(expr.func,ast.Attribute) and expr.func.attr==method): return None
    target=st.targets[0] if isinstance(st,ast.Assign) and len(st.targets)==1 else st.target if isinstance(st,ast.AnnAssign) else None
    return target


def _secret_symbols(tree):
    names=set()
    for node in ast.walk(tree):
        if isinstance(node,(ast.Assign,ast.AnnAssign)):
            val=node.value
            if isinstance(val,ast.Constant) and isinstance(val.value,str) and len(val.value)>=5:
                targets=node.targets if isinstance(node,ast.Assign) else [node.target]
                for tgt in targets:
                    t=ref(tgt)
                    if t and CRED.search(t): names.add(t)
    return names


def analyze_semantic_python(code: str, lines: list[str], findings: list[dict]) -> None:
    try: tree=ast.parse(code)
    except (SyntaxError,ValueError): return

    path_ctor_names={'Path','PurePath','PurePosixPath','PureWindowsPath'}
    for n in tree.body:
        if isinstance(n,ast.ImportFrom) and n.module=='pathlib':
            for alias in n.names:
                if alias.name in path_ctor_names and alias.asname:
                    path_ctor_names.add(alias.asname)
    # Reconocer Path sólo con una llamada de construcción o import explícito;
    # no concluir el tipo a partir de variables que contengan la palabra "ruta".
    path_imported=any(isinstance(n,ast.ImportFrom) and n.module=='pathlib' or
                      isinstance(n,ast.Import) and any(a.name=='pathlib' for a in n.names)
                      for n in tree.body)

    class_members={}
    function_owner={}
    for cls in (x for x in ast.walk(tree) if isinstance(x,ast.ClassDef)):
        known={}
        for method in cls.body:
            if isinstance(method,(ast.FunctionDef,ast.AsyncFunctionDef)) and method.name=='__init__':
                for st in local_nodes(method.body):
                    if isinstance(st,ast.Assign):
                        for target in st.targets:
                            if isinstance(target,ast.Attribute) and isinstance(target.value,ast.Name) and target.value.id=='self':
                                if isinstance(st.value,ast.Dict): known[target.attr]='dict'
                                if isinstance(st.value,ast.List): known[target.attr]='list'
        class_members[cls.name]=known
        for member in cls.body:
            if isinstance(member,(ast.FunctionDef,ast.AsyncFunctionDef)):
                function_owner[id(member)]=cls.name

    secret_names=_secret_symbols(tree)
    for n in ast.walk(tree):
        if isinstance(n,(ast.Assign,ast.AnnAssign)) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str):
            targets=n.targets if isinstance(n,ast.Assign) else [n.target]
            if len(n.value.value)>=5 and any(CRED.search(ref(t)) for t in targets):
                issue(findings,lines,'SEC-08','Mala práctica','media',n.lineno,
                      'Posible credencial literal en el código',
                      'Un identificador relacionado con autenticación contiene una cadena literal. Puede ser una clave real o un valor de prueba.',
                      'Si es una credencial real, retirarla del código, rotarla y cargarla desde un gestor de secretos.',redact=True)
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='print':
            for a in n.args:
                if any(isinstance(ch,(ast.Name,ast.Attribute)) and ref(ch) in secret_names for ch in ast.walk(a)):
                    issue(findings,lines,'SEC-09','Mala práctica','alta',n.lineno,
                          'Posible credencial incorporada a una salida',
                          'Un símbolo con aspecto de secreto definido en el archivo se envía a la consola.',
                          'Evitar registrar secretos; revisar logs, rotar credenciales reales expuestas y usar un almacén seguro.',redact=True)
                    break

    for fun in (x for x in ast.walk(tree) if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))):
        # Sólo el cuerpo directo del método pertenece a este ámbito (los anidados
        # tienen evaluación separada). Las asignaciones se registran por orden.
        nodes=list(local_nodes(fun.body))
        parent_lookup={}
        for parent in ast.walk(fun):
            for child in ast.iter_child_nodes(parent):
                parent_lookup[id(child)]=parent

        def guarded_by_enclosing_if(node, mode, target):
            current=node
            while current is not fun:
                parent=parent_lookup.get(id(current))
                if parent is None: break
                if isinstance(parent,ast.If):
                    in_body=any(current is ch for ch in parent.body)
                    if mode=='nonempty' and in_body and may_exclude_zero_condition(parent.test,target,True):
                        return True
                    if mode=='member' and in_body and isinstance(parent.test,ast.Compare) and len(parent.test.ops)==1:
                        test=parent.test
                        if (isinstance(test.ops[0],ast.In) and isinstance(test.left,ast.Name)
                            and ref(test.comparators[0])==target.split('|',1)[0]
                            and test.left.id==target.split('|',1)[-1]):
                            return True
                current=parent
            return False

        stmts=fun.body
        all_assign=[]
        for n in nodes:
            if isinstance(n,(ast.Assign,ast.AnnAssign)) and n.value is not None:
                targets=n.targets if isinstance(n,ast.Assign) else [n.target]
                for tgt in targets:
                    if isinstance(tgt,ast.Name): all_assign.append((n.lineno,tgt.id,n.value))
        all_assign.sort()
        params={a.arg for a in fun.args.posonlyargs+fun.args.args+fun.args.kwonlyargs}
        # Datos de atributos que se observan inicializados a diccionario/lista.
        member_types=class_members.get(function_owner.get(id(fun),''),{})

        def known_collection_type(expr,at):
            if isinstance(expr,ast.Attribute) and isinstance(expr.value,ast.Name) and expr.value.id=='self':
                return member_types.get(expr.attr)
            if isinstance(expr,ast.Name):
                prev=previous(expr.id,at)
                if isinstance(prev,ast.Dict): return 'dict'
                if isinstance(prev,ast.List): return 'list'
                if isinstance(prev,ast.Call) and isinstance(prev.func,ast.Name):
                    return {'list':'list','dict':'dict','set':'set'}.get(prev.func.id)
            return None

        def known_builtin_container(expr,at):
            if isinstance(expr,(ast.List,ast.Dict,ast.Set)): return True
            if isinstance(expr,ast.Call) and isinstance(expr.func,ast.Name) and expr.func.id in ('list','dict','set'):
                return True
            if isinstance(expr,ast.Name):
                prior=previous(expr.id,at)
                return isinstance(prior,(ast.List,ast.Dict,ast.Set)) or (isinstance(prior,ast.Call) and isinstance(prior.func,ast.Name) and prior.func.id in ('list','dict','set'))
            return False

        def previous(name,at):
            vals=[(loc,v) for loc,target,v in all_assign if target==name and loc<at]
            return max(vals,key=lambda x:x[0])[1] if vals else None

        def has_path_type(node,at,seen=None):
            if not path_imported: return False
            if _has_path_ctor(node,path_ctor_names,set()): return True
            if isinstance(node,ast.Name):
                seen=set() if seen is None else set(seen)
                if node.id in seen: return False
                seen.add(node.id)
                assigned=previous(node.id,at)
                return has_path_type(assigned,at,seen) if assigned is not None else False
            if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div):
                return has_path_type(node.left,at,seen)
            return False

        # RESULTADO RETORNADO POR MÉTODOS DE MUTACIÓN EN SITIO:
        # por ejemplo x = lista.sort(); return x[0]. Marcar sólo si se usa x.
        for st in nodes:
            if not isinstance(st,(ast.Assign,ast.AnnAssign)) or st.value is None: continue
            val=st.value
            if not (isinstance(val,ast.Call) and isinstance(val.func,ast.Attribute)):
                continue
            method=val.func.attr
            if method not in NONE_METHODS: continue
            # Exigir evidencia de un contenedor Python estándar. En una clase
            # propia .sort() podría retornar un objeto y la advertencia sería falsa.
            if not known_builtin_container(val.func.value,st.lineno): continue
            target=st.targets[0] if isinstance(st,ast.Assign) and len(st.targets)==1 else st.target if isinstance(st,ast.AnnAssign) else None
            if not isinstance(target,ast.Name): continue
            used=any(isinstance(v,ast.Name) and isinstance(v.ctx,ast.Load) and v.id==target.id and v.lineno>st.lineno for v in nodes)
            if used:
                issue(findings,lines,'CALL-01','Error potencial','alta',st.lineno,
                      'Se usa el retorno de un método que normalmente devuelve None',
                      f"En las colecciones estándar, .{method}() modifica el objeto en el sitio y devuelve None; el valor se guarda en '{target.id}' y se utiliza después.",
                      f"Si es una colección estándar, ejecutar .{method}() por separado y utilizar el objeto original; confirmar el tipo del receptor.")

        # ITERACIÓN Y MUTACIONES DEL MISMO CONTENEDOR.
        for loop in (n for n in nodes if isinstance(n,(ast.For,ast.AsyncFor))):
            collection,kind=_iter_ref(loop)
            if not collection: continue
            for sub in local_nodes(loop.body):
                if isinstance(sub,ast.Delete):
                    for tgt in sub.targets:
                        if isinstance(tgt,ast.Subscript) and ref(tgt.value)==collection:
                            known_dict=(kind=='dict' or known_collection_type(loop.iter,loop.lineno)=='dict')
                            issue(findings,lines,'ITER-01' if known_dict else 'ITER-03','Error potencial',
                                  'alta' if known_dict else 'media',sub.lineno,
                                  'Se elimina un elemento del diccionario durante la iteración' if known_dict else 'Se elimina un elemento del contenedor recorrido',
                                  (f'Se recorre {collection} y se elimina una clave del mismo objeto; en diccionarios esto puede provocar RuntimeError.'
                                   if known_dict else f'Se recorre {collection} y se elimina un elemento; si es un diccionario puede lanzar RuntimeError y si es una lista puede alterar el recorrido.'),
                                  'Recorrer una copia de las claves, seleccionar primero las que se eliminarán o construir otro contenedor.')
                if isinstance(sub,ast.Call) and isinstance(sub.func,ast.Attribute) and ref(sub.func.value)==collection:
                    m=sub.func.attr
                    if kind=='dict' and m in DICT_MUTATORS:
                        issue(findings,lines,'ITER-01','Error potencial','alta',sub.lineno,
                              'Se modifica un diccionario durante la iteración',
                              f'Se recorre {collection} y se llama a {m}() durante el recorrido; puede invalidar el iterador.',
                              'Recorrer una copia o posponer la mutación hasta terminar la iteración.')
                    if kind=='plain' and m in SEQ_MUTATORS and m not in {'sort','reverse'}:
                        issue(findings,lines,'ITER-02','Error potencial','media',sub.lineno,
                              'Colección modificada durante su iteración',
                              f'{collection}.{m}() se ejecuta dentro de un bucle que recorre el mismo objeto. En listas puede omitir elementos o producir resultados inesperados.',
                              'Recorrer una copia o filtrar mediante comprensión; verificar si la mutación durante la iteración es intencional.')
            # En Python "for k in dict" sin llamada .keys sigue siendo iteración de diccionario;
            # una eliminación vía del produce RuntimeError si se trata de dict.

        # DIVISIÓN: no interpretar Path / nombre como división matemática.
        for n in nodes:
            if not isinstance(n,ast.BinOp) or not isinstance(n.op,(ast.Div,ast.FloorDiv,ast.Mod)): continue
            if isinstance(n.op,ast.Div) and has_path_type(n.left,n.lineno): continue
            if isinstance(n.right,ast.Constant): continue
            if isinstance(n.right,ast.Name):
                expr=previous(n.right.id,n.lineno)
                if isinstance(expr,ast.Call) and ref(expr.func)=='len' and len(expr.args)==1:
                    if not simple_guard(stmts,n.right.id,n.lineno) and not simple_guard(stmts,ref(expr.args[0]),n.lineno):
                        issue(findings,lines,'ZER-03','Error potencial','alta',n.lineno,
                              'Divisor calculado como tamaño de colección que puede estar vacía',
                              f"'{n.right.id}' proviene de len(...), que puede valer 0; la división puede provocar ZeroDivisionError.",
                              'Comprobar el tamaño antes de dividir y definir qué devolver cuando la colección esté vacía.')
                elif isinstance(expr,ast.Constant) and expr.value==0:
                    issue(findings,lines,'ZER-04','Error potencial','alta',n.lineno,
                          'Divisor local asignado explícitamente a cero',
                          f"'{n.right.id}' tiene una asignación previa a cero sin reasignación local visible.",
                          'Corregir el divisor o proteger la operación; revisar posibles cambios por ramas.')
            if same(n.left,n.right) and not simple_guard(stmts,ref(n.right),n.lineno):
                if isinstance(n.right,ast.Name) and n.right.id not in params and previous(n.right.id,n.lineno) is None:
                    continue
                issue(findings,lines,'ZER-05','Error potencial','alta',n.lineno,
                      'Una expresión se divide por sí misma sin garantía de ser distinta de cero',
                      f'{token(n.left)} / {token(n.right)} falla si su valor es cero, aunque parezca que el resultado será 1.',
                      'Comprobar que el valor sea distinto de cero y valorar simplificar la expresión.')

        # CONSULTAS DINÁMICAS CON INTERMEDIARIOS. Las reglas más simples
        # cubren SQL literal + datos en una asignación, esta pasada sigue una
        # cadena local de construcciones sin deducir procedencia externa.
        def parts_of_sql(expr,at,visited=frozenset()):
            if isinstance(expr,ast.Constant) and isinstance(expr.value,str):
                return [expr.value],False
            if isinstance(expr,(ast.JoinedStr,ast.BinOp)):
                if isinstance(expr,ast.JoinedStr):
                    literals=[x.value for x in expr.values if isinstance(x,ast.Constant) and isinstance(x.value,str)]
                    return literals,any(isinstance(x,ast.FormattedValue) for x in expr.values)
                literals_a,dyn_a=parts_of_sql(expr.left,at,visited)
                literals_b,dyn_b=parts_of_sql(expr.right,at,visited)
                return literals_a+literals_b,dyn_a or dyn_b or (isinstance(expr.op,(ast.Add,ast.Mod)) and bool(literals_a+literals_b))
            if isinstance(expr,ast.Name):
                if expr.id in visited: return [],True
                prev=previous(expr.id,at)
                if prev is not None: return parts_of_sql(prev,at,visited|{expr.id})
                return [],True
            if isinstance(expr,ast.Call) and isinstance(expr.func,ast.Attribute) and expr.func.attr in ('format','join'):
                base,dyn=parts_of_sql(expr.func.value,at,visited)
                return base,True if base else dyn
            if isinstance(expr,ast.Call): return [],True
            return [],True

        for n in nodes:
            if not (isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                    and n.func.attr in ('execute','executemany') and n.args): continue
            if any(it['linea']==n.lineno and it['regla'] in {'SQL-01','SQL-02'} for it in findings):
                continue
            literals,dynamic=parts_of_sql(n.args[0],n.lineno)
            if dynamic and any(re.search(r'(?i)\b(select|insert|update|delete|drop|alter)\b',part) for part in literals):
                issue(findings,lines,'SQL-03','Mala práctica','alta',n.lineno,
                      'SQL construido dinámicamente mediante variables intermedias',
                      'La consulta que se pasa a execute incluye texto SQL y contenido dinámico propagado entre asignaciones. Si recibe datos externos, podría producir inyección SQL.',
                      'Usar placeholders del driver y pasar los valores por separado; para nombres de tablas/columnas usar una lista de valores permitidos.')

        # INDEXACIÓN DE DICCIONARIO POR PARÁMETRO EXTERNO SIN GUARDA.
        for n in nodes:
            if not isinstance(n,ast.Subscript) or not isinstance(n.slice,ast.Name) or n.slice.id not in params:
                continue
            obj=ref(n.value)
            if not (obj.startswith('self.') and member_types.get(obj.split('.',1)[1])=='dict'):
                continue
            guaranteed=False
            for st in stmts:
                if getattr(st,'lineno',0)>=n.lineno: break
                if isinstance(st,ast.If) and isinstance(st.test,ast.Compare) and len(st.test.ops)==1:
                    test=st.test
                    if (isinstance(test.ops[0],ast.NotIn) and ref(test.left)==n.slice.id
                        and ref(test.comparators[0])==obj and _exit(st.body)):
                        guaranteed=True
            if not guaranteed and not guarded_by_enclosing_if(n,'member',obj+'|'+n.slice.id):
                issue(findings,lines,'MAP-01','Error potencial','media',n.lineno,
                      'Acceso a diccionario mediante clave de entrada sin validación visible',
                      f"'{obj}' se inicializa como diccionario y se accede mediante el parámetro '{n.slice.id}'. Si la clave no existe, Python lanza KeyError.",
                      'Comprobar que la clave exista, capturar KeyError cuando sea apropiado o utilizar .get() con validación posterior.')

        # ACUMULADOS usados como divisor: sum() y totalizadores que empiezan
        # en cero pueden permanecer en cero cuando no hay registros.
        for n in nodes:
            if not isinstance(n,ast.BinOp) or not isinstance(n.op,(ast.Div,ast.FloorDiv)) or not isinstance(n.right,ast.Name):
                continue
            expr=previous(n.right.id,n.lineno)
            if (isinstance(expr,ast.Call) and ref(expr.func)=='sum' and expr.args
                and not simple_guard(stmts,n.right.id,n.lineno)):
                issue(findings,lines,'ZER-06','Error potencial','alta',n.lineno,
                      'Acumulado procedente de sum() utilizado como divisor',
                      f"'{n.right.id}' se calcula mediante sum(), cuyo resultado puede ser cero; no aparece una salida de protección visible.",
                      'Comprobar el valor del acumulado antes de dividir y definir el caso de cero.')

        # ACCESO [-1] A UNA COLECCIÓN POSIBLEMENTE VACÍA.
        for n in nodes:
            if not (isinstance(n,ast.Subscript) and isinstance(n.slice,ast.UnaryOp) and isinstance(n.slice.op,ast.USub)
                    and is_lit(n.slice.operand,1)): continue
            name=ref(n.value)
            if not name: continue
            if not simple_guard(stmts,name,n.lineno) and not guarded_by_enclosing_if(n,'nonempty',name):
                issue(findings,lines,'IDX-03','Error potencial','media',n.lineno,
                      'Acceso al último elemento sin garantía de colección no vacía',
                      f'{name}[-1] produce IndexError cuando la colección está vacía.',
                      'Validar que exista al menos un elemento o decidir qué devolver si no hay ninguno.')

        # PREFIJOS CON ID DERIVADOS DE LEN(): repeticiones tras eliminación o entre listas.
        for n in nodes:
            if not isinstance(n,ast.Dict): continue
            for k,v in zip(n.keys,n.values):
                if not (isinstance(k,ast.Constant) and k.value in ('id','identifier','identificador','codigo','code')): continue
                if not isinstance(v,ast.BinOp): continue
                if any(isinstance(x,ast.Call) and ref(x.func)=='len' for x in ast.walk(v)):
                    issue(findings,lines,'ID-01','Mala práctica','media',n.lineno,
                          'Identificador construido con longitud de colección',
                          'Si se eliminan registros, se reinicia el proceso o hay concurrencia, este método puede generar identificadores duplicados.',
                          'Usar identificadores persistentes y únicos, UUID o una secuencia transaccional según el sistema.')

        # ESTADO MUTADO ANTES DE UNA VALIDACIÓN QUE RETORNA FALLO.
        for idx,st in enumerate(stmts):
            if not isinstance(st,(ast.AugAssign,ast.Assign)): continue
            targets=[st.target] if isinstance(st,ast.AugAssign) else st.targets
            if not any(ref(t).startswith('self.') for t in targets): continue
            for nxt in stmts[idx+1:idx+3]:
                if isinstance(nxt,ast.If) and any(isinstance(s,ast.Return) and is_lit(s.value,False)
                                                  for s in nxt.body):
                    issue(findings,lines,'STATE-01','Error potencial','media',st.lineno,
                          'Estado persistente modificado antes de validar una operación',
                          'Se actualiza un atributo antes de una condición que puede devolver False. La función podría rechazar la operación después de modificar el estado.',
                          'Realizar validaciones antes de modificar atributos o revertir la actualización en caso de fallo.')
                    break

        # CREACIÓN DE DIRECTORIO SIN PARENTS: alcance limitado y explícito.
        for n in nodes:
            if not (isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                    and n.func.attr=='mkdir'): continue
            kw={k.arg:k.value for k in n.keywords if k.arg}
            if 'exist_ok' in kw and is_lit(kw['exist_ok'],True) and not ('parents' in kw and is_lit(kw['parents'],True)):
                issue(findings,lines,'FS-01','Mala práctica','baja',n.lineno,
                      'Creación de directorio sin asegurar los padres',
                      'mkdir(exist_ok=True) no crea directorios antecesores; si faltan, puede provocar FileNotFoundError.',
                      'Si el diseño permite rutas anidadas, utilizar parents=True; si no, validar la existencia de la carpeta padre.')

        # POSIBLE PATH TRAVERSAL: parámetro llega directamente a una ruta que se usa en open().
        derived_paths={}
        for ln,name,expr in all_assign:
            if isinstance(expr,ast.BinOp) and isinstance(expr.op,ast.Div) and any(isinstance(v,ast.Name) and v.id in params for v in ast.walk(expr.right)) and has_path_type(expr.left,ln):
                derived_paths[name]=(ln,token(expr))
        for n in nodes:
            if not isinstance(n,ast.Call): continue
            if (attr_name(n)=='open' or attr_name(n).endswith('.open')) and n.args:
                src=n.args[0]
                if isinstance(src,ast.Name) and src.id in derived_paths:
                    origin=derived_paths[src.id]
                    issue(findings,lines,'PATH-01','Mala práctica','media',n.lineno,
                          'Ruta construida con datos externos sin restricción visible',
                          f"El parámetro de ruta '{src.id}' se forma en la línea {origin[0]} usando un argumento de la función. Si el usuario controla ese nombre podría salir de la carpeta prevista.",
                          'Normalizar y comprobar que la ruta resuelta siga dentro de un directorio permitido; no aceptar rutas absolutas ni segmentos de retroceso.')
