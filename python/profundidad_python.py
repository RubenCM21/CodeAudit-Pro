"""Análisis interprocedimental acotado y conservador de Python (no ejecuta código).

Hechos que la estructura del archivo permite demostrar o inferir:
- tipos de atributos definidos en __init__ y alias locales;
- retorno None de mutadores de listas estándar;
- esquema observable de diccionarios insertados en una lista de la clase;
- mutaciones anteriores a rutas que rechazan una operación;
- retornos de éxito sin coincidencia demostrable en una búsqueda.

Las inferencias incompletas se comunican como riesgos y jamás como errores seguros.
"""
from __future__ import annotations
import ast
from collections import defaultdict
from nucleo import issue


def ref(node):
    if isinstance(node, ast.Name): return node.id
    if isinstance(node, ast.Attribute):
        r = ref(node.value)
        return f'{r}.{node.attr}' if r else ''
    return ''


def nodes_own(stmts):
    """AST de un cuerpo sin entrar en definiciones de ámbitos internos."""
    todo=list(stmts)
    while todo:
        cur=todo.pop(0)
        yield cur
        if isinstance(cur,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef,ast.Lambda)):
            continue
        todo[0:0]=list(ast.iter_child_nodes(cur))


def dictionary_keys(expr):
    if isinstance(expr, ast.Dict):
        if not all(isinstance(k,ast.Constant) and isinstance(k.value,str) for k in expr.keys):
            return None
        return frozenset(k.value for k in expr.keys)
    return None


def has_false_exit(stmts):
    return any(isinstance(s,ast.Return) and isinstance(s.value,ast.Constant)
               and s.value.value is False for s in stmts)


def test_uses(node, name):
    return any(isinstance(n,ast.Name) and n.id==name for n in ast.walk(node))


def analyze_deep_python(code: str, lines: list[str], findings: list[dict]) -> None:
    try:
        tree=ast.parse(code)
    except (SyntaxError,ValueError):
        return
    for cls in [tree]+[x for x in ast.walk(tree) if isinstance(x,ast.ClassDef)]:
        members={}
        list_schemas=defaultdict(list)
        unknown_writes=set()
        methods=[n for n in cls.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
        init=next((x for x in methods if x.name=='__init__'),None)
        if init:
            for n in nodes_own(init.body):
                if not isinstance(n,(ast.Assign,ast.AnnAssign)) or n.value is None: continue
                targets=n.targets if isinstance(n,ast.Assign) else [n.target]
                for t in targets:
                    if not ref(t).startswith('self.'): continue
                    name=ref(t)
                    if isinstance(n.value,(ast.List,ast.ListComp)):
                        members[name]='list'
                        if isinstance(n.value,ast.List):
                            for e in n.value.elts:
                                keys=dictionary_keys(e)
                                if keys is not None: list_schemas[name].append(keys)
                                else: unknown_writes.add(name)
                    elif isinstance(n.value,ast.Dict): members[name]='dict'
                    elif isinstance(n.value,ast.Call) and ref(n.value.func)=='list': members[name]='list'
                    elif isinstance(n.value,ast.Call) and ref(n.value.func)=='dict': members[name]='dict'
        # Read-only fact collection across methods. A new program or different naming
        # convention is processed the same way; the names are not hardcoded.
        for fn in methods:
            local_assign={}
            for n in sorted(nodes_own(fn.body),key=lambda x:getattr(x,'lineno',0)):
                if isinstance(n,(ast.Assign,ast.AnnAssign)) and n.value is not None:
                    targets=n.targets if isinstance(n,ast.Assign) else [n.target]
                    for t in targets:
                        if isinstance(t,ast.Name): local_assign[t.id]=n.value
                if not isinstance(n,ast.Call) or not isinstance(n.func,ast.Attribute): continue
                receiver=ref(n.func.value)
                if receiver not in members or members[receiver]!='list': continue
                if n.func.attr=='append' and len(n.args)==1:
                    expr=n.args[0]
                    if isinstance(expr,ast.Name): expr=local_assign.get(expr.id,expr)
                    keys=dictionary_keys(expr)
                    if keys is None: unknown_writes.add(receiver)
                    else: list_schemas[receiver].append(keys)
                elif n.func.attr in {'extend','insert','__setitem__'}:
                    unknown_writes.add(receiver)

        # Any visible assignment to a field of a record obtained from this list
        # may extend its schema. Without whole-program knowledge, avoid saying
        # that a field is missing when some method writes it.
        extra_keys=defaultdict(set)
        for fn in methods:
            for loop in (n for n in nodes_own(fn.body) if isinstance(n,ast.For)):
                attr=ref(loop.iter)
                if attr not in members or members[attr]!='list' or not isinstance(loop.target,ast.Name): continue
                local=loop.target.id
                for sub in nodes_own(loop.body):
                    if (isinstance(sub,ast.Subscript) and isinstance(sub.value,ast.Name) and sub.value.id==local
                            and isinstance(sub.slice,ast.Constant) and isinstance(sub.slice.value,str)
                            and isinstance(sub.ctx,ast.Store)):
                        extra_keys[attr].add(sub.slice.value)

        for fn in methods:
            body_nodes=list(nodes_own(fn.body))
            ordered=sorted(body_nodes,key=lambda x:(getattr(x,'lineno',0),getattr(x,'col_offset',0)))
            assigned={}
            # Only known built-in lists and direct aliases are treated as lists.
            def list_receiver(expr):
                name=ref(expr)
                if members.get(name)=='list': return True
                if isinstance(expr,(ast.List,ast.ListComp)): return True
                if isinstance(expr,ast.Call) and ref(expr.func)=='list': return True
                if isinstance(expr,ast.Name):
                    val=assigned.get(expr.id)
                    return bool(val is not None and (
                        members.get(ref(val))=='list' or isinstance(val,(ast.List,ast.ListComp)) or
                        isinstance(val,ast.Call) and ref(val.func)=='list'))
                return False

            for n in ordered:
                if isinstance(n,ast.Return) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute):
                    if n.value.func.attr in {'sort','reverse'} and list_receiver(n.value.func.value):
                        issue(findings,lines,'CALL-02','Error potencial','alta',n.lineno,
                              'Una función devuelve el resultado de un mutador de lista',
                              'En las listas estándar .sort() y .reverse() devuelven None, no la lista modificada.',
                              'Devolver sorted(lista) para una copia ordenada, o modificar la lista y luego devolverla conscientemente.')
                if isinstance(n,(ast.Assign,ast.AnnAssign)) and n.value is not None:
                    val=n.value
                    targets=n.targets if isinstance(n,ast.Assign) else [n.target]
                    # Includes self.books.sort() and aliases to members of known list type.
                    if (isinstance(val,ast.Call) and isinstance(val.func,ast.Attribute)
                        and val.func.attr in {'sort','reverse'} and list_receiver(val.func.value)):
                        # Report if used as return or its value is read later. Ordinary
                        # `books.sort()` without assignment is correct and not flagged.
                        for t in targets:
                            if not isinstance(t,ast.Name): continue
                            later_reads=False
                            for later in ordered:
                                if getattr(later,'lineno',0)<=n.lineno: continue
                                if (isinstance(later,(ast.Assign,ast.AnnAssign)) and
                                    any(isinstance(y,ast.Name) and y.id==t.id for y in
                                    (later.targets if isinstance(later,ast.Assign) else [later.target]))):
                                    break
                                if isinstance(later,ast.Name) and isinstance(later.ctx,ast.Load) and later.id==t.id:
                                    later_reads=True; break
                            if later_reads:
                                issue(findings,lines,'CALL-02','Error potencial','alta',n.lineno,
                                      'El resultado de ordenar una lista se utiliza como valor',
                                      f"La lista {ref(val.func.value) or 'local'} se ordena en el sitio; "
                                      f".{val.func.attr}() devuelve None. Después se utiliza '{t.id}'.",
                                      'Si necesitas una nueva lista, usa sorted(lista). Si quieres modificar la original, llama .sort() y luego usa la lista.')
                    for t in targets:
                        if isinstance(t,ast.Name): assigned[t.id]=val

            # Recognize directly indexed keys from iterator variables in a method.
            # Only report when we have concrete producers of the same collection and
            # no visible source with unknown schema. A dynamic project may extend it.
            for loop in (x for x in ordered if isinstance(x,ast.For)):
                list_name=ref(loop.iter)
                keys=list_schemas.get(list_name)
                if members.get(list_name)!='list' or not keys or list_name in unknown_writes: continue
                if not isinstance(loop.target,ast.Name): continue
                var=loop.target.id
                # Detect only keys missing from all *observed* producer schemas.
                for n in nodes_own(loop.body):
                    if not (isinstance(n,ast.Subscript) and isinstance(n.value,ast.Name)
                            and n.value.id==var and isinstance(n.slice,ast.Constant)
                            and isinstance(n.slice.value,str) and isinstance(n.ctx,ast.Load)):
                        continue
                    key=n.slice.value
                    if not any(key in known for known in keys) and key not in extra_keys[list_name]:
                        issue(findings,lines,'MAP-02','Error potencial','media',n.lineno,
                              'Clave no presente en los registros construidos en el archivo',
                              f"La lectura '{var}[{key!r}]' usa una clave ausente en "
                              f"los diccionarios que este archivo agrega a {list_name}. "
                              'Otros productores externos podrían añadirla; confirmar el contrato de datos.',
                              'Añadir el campo al construir cada registro, o manejar explícitamente su ausencia con .get() y validación.')

            # Identify mutation followed by a rejecting condition in the SAME sequential
            # block. No assumption about actual call paths or business semantics.
            for stmts in [fn.body]+[x.body for x in ordered if isinstance(x,(ast.If,ast.For,ast.While,ast.Try))]:
                for i,statement in enumerate(stmts):
                    if not isinstance(statement,(ast.Assign,ast.AugAssign)): continue
                    targets=statement.targets if isinstance(statement,ast.Assign) else [statement.target]
                    if not any(isinstance(t,(ast.Subscript,ast.Attribute)) for t in targets): continue
                    for nxt in stmts[i+1:i+4]:
                        if isinstance(nxt,ast.If) and has_false_exit(nxt.body):
                            issue(findings,lines,'STATE-02','Error potencial','media',statement.lineno,
                                  'Un dato se modifica antes de comprobar una condición de rechazo',
                                  'El código cambia un atributo o elemento de una colección antes de una condición que podría devolver False. '
                                  'Si esa condición falla, el cambio anterior podría permanecer.',
                                  'Confirmar el contrato; validar antes de modificar el estado o revertir de forma segura.')
                            break
                        if isinstance(nxt,(ast.Return,ast.Raise)): break

            # A successful status outside the loop can be incorrect when no matching
            # element is found. Avoid if method has a branch-specific exit on match.
            if fn.body and isinstance(fn.body[-1],ast.Return):
                out=fn.body[-1].value
                if isinstance(out,ast.Constant) and out.value is True:
                    for loop in (x for x in fn.body[:-1] if isinstance(x,ast.For)):
                        for cond in (x for x in loop.body if isinstance(x,ast.If)):
                            compares=any(isinstance(x,ast.Compare) and any(isinstance(op,ast.Eq) for op in x.ops)
                                         for x in ast.walk(cond.test))
                            mutations=any(isinstance(x,(ast.Assign,ast.AugAssign,ast.Delete))
                                          or isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and
                                          x.func.attr in {'remove','pop','append','update'}
                                          for x in nodes_own(cond.body))
                            exits=any(isinstance(x,(ast.Return,ast.Raise)) for x in nodes_own(cond.body))
                            if compares and mutations and not exits:
                                issue(findings,lines,'RET-02','Error potencial','media',fn.body[-1].lineno,
                                      'Éxito devuelto aunque la búsqueda puede no encontrar coincidencias',
                                      'Se devuelve True después de un bucle que solo modifica datos cuando se cumple una comparación. '
                                      'Si no hay coincidencia, la función todavía devuelve éxito.',
                                      'Devolver True desde la rama que realiza la operación y False cuando termina sin encontrarla.')
                                break
                        else: continue
                        break
