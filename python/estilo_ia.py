"""Sugerencias de legibilidad basadas en evidencias.

No demuestra ni oculta procedencia. Solo propone eliminar comentarios de pasos
mecánicos claramente redundantes en Python, conservando la semántica del AST.
No modifica declaraciones de procedencia, copyright, licencias ni docstrings.
"""
from __future__ import annotations
import ast
import io
import re
import tokenize

TUTORIAL = re.compile(
    r"(?i)^\s*#\s*(?:paso|step)\s*\d+\s*[:.)-]?\s*"
    r"(?:inicializar|initialize|calcular|calculate|retornar|return|devolver|guardar|store|"
    r"asignar|assign|incrementar|increment|crear|create|mostrar|print)\b"
)
PROTECTED = re.compile(r"(?i)(?:licen[cs]e|copyright|SPDX|generated|generado|assisted|asistido|"
                       r"co-authored|copilot|chatgpt|gemini|claude|openai|autor|author)")

SUGGESTIONS = {
 'Declaración explícita': ('Conserva la declaración si corresponde a la procedencia real. Complementa con historial o registro verificable.', 'No se recomienda retirar la atribución.'),
 'Frase residual de asistente': ('Revisa y adapta el texto residual: debe expresar información útil para el mantenedor, no frases conversacionales.', 'Sustituye el texto por documentación del contrato si resulta necesaria.'),
 'Comentarios tutoriales': ('Elimina comentarios que repiten instrucciones evidentes; conserva los que expliquen decisiones, límites y motivos.', 'Ejemplo: reemplaza «# Paso 1: calcular total» por una explicación de la regla comercial solo si aporta contexto.'),
 'Nombres genéricos': ('Asigna nombres del dominio funcional que representen la responsabilidad y el tipo de dato.', 'Ejemplo: process_data → calcular_factura, solamente si esa es su responsabilidad real.'),
 'Docstring extensa para función trivial': ('Resume entradas, salidas y precondiciones no obvias; evita describir cada instrucción.', 'Mantén la documentación pública requerida por tu equipo.'),
 'Anotaciones y documentación uniformes': ('Mantén las anotaciones si agregan claridad; la consistencia también es una buena práctica.', 'No elimines anotaciones únicamente por su aparente uniformidad.'),
 'Alta densidad de comentarios': ('Revisa qué comentarios documentan decisiones y cuáles repiten el código. Mantén licencias y atribuciones.', 'La proporción alta no implica origen de IA.'),
 'Idiomas mezclados': ('Adopta la convención de idioma del proyecto, excepto nombres oficiales de APIs o bibliotecas.', 'No traduzcas identificadores públicos sin evaluar compatibilidad.'),
 'Comentario repetido en múltiples funciones': ('Revisa si ese comentario aporta información específica en cada ubicación; reemplázalo por el motivo real de la operación o elimina redundancias.', 'Las plantillas repetidas también son habituales en proyectos escritos por personas.'),
 'Documentación repetida entre funciones': ('Compara el contrato de cada función con su docstring. Documenta entradas, retornos, excepciones y supuestos propios, evitando texto genérico que no corresponda.', 'Conserva el formato de documentación del equipo si es obligatorio.'),
}

def quality_draft(code: str, language: str) -> dict:
    result = {'disponible': False, 'codigo': '', 'cambios': [],
              'mensaje': 'No se proponen cambios automáticos: revisa las recomendaciones de cada señal.'}
    if language != 'python':
        result['mensaje'] = 'Para este lenguaje se entregan recomendaciones manuales; no se realiza una transformación sin analizador sintáctico.'
        return result
    if len(code)>24000:
        result['mensaje'] = 'Archivo extenso: evita producir una versión parcial; aplica recomendaciones por fragmentos y comprueba el proyecto completo.'
        return result
    try:
        original=ast.parse(code)
        comments = tokenize.generate_tokens(io.StringIO(code).readline)
        removable=set()
        for token in comments:
            if token.type != tokenize.COMMENT: continue
            n=token.start[0]
            src=code.splitlines()[n-1]
            # Standalone comments only, no licenses, attributions, provenance or type directives.
            if src[:token.start[1]].strip() or PROTECTED.search(src): continue
            if TUTORIAL.match(src):removable.add(n)
        if not removable:return result
        lines=code.splitlines(keepends=True)
        for n in removable:lines[n-1]='' if not lines[n-1].endswith(('\n','\r')) else '\n'
        candidate=''.join(lines)
        if ast.dump(ast.parse(candidate),include_attributes=False)!=ast.dump(original,include_attributes=False):
            result['mensaje']='La refactorización fue descartada porque podría cambiar la estructura sintáctica.'
            return result
        result.update(disponible=True,codigo=candidate,
                      cambios=[{'linea':n,'motivo':'Comentario de paso mecánico redundante; estructura AST comprobada.'} for n in sorted(removable)],
                      mensaje='Borrador opcional: solo comentarios redundantes de pasos mecánicos; AST sin cambios. Revisa documentación y ejecuta pruebas.')
    except (SyntaxError,tokenize.TokenError,IndentationError):
        result['mensaje']='No se generó borrador: el código no permite una transformación sintáctica segura.'
    return result

def enhance_ai_result(ai:dict,code:str,language:str)->dict:
    for item in ai.get('senales',[]):
        rec,example = SUGGESTIONS.get(item.get('senal'), ('Revisa el contexto antes de modificar el estilo.','No elimines evidencias para forzar un resultado.'))
        item['mejora']=rec
        item['ejemplo_mejora']=example
    ai['recomendaciones_generales']=[
      'Prioriza contratos correctos, seguridad y claridad sobre cambiar un puntaje heurístico.',
      'Conserva declaraciones reales de asistencia, licencias y documentación relevante.',
      'Prueba las rutas críticas tras refactorizar y conserva una copia anterior.',
      'Si el archivo contiene varias funciones, usa el perfil por función para localizar diferencias; verifica el contexto antes de atribuir autoría.'
    ]
    ai['borrador_calidad']=quality_draft(code,language)
    return ai
