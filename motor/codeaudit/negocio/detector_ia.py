"""Indicios de codigo generado con IA. Es evidencia, no una prueba de autoria.

Capas: 1) rastros directos, 2) estilometria con un clasificador estadistico para Java.
Admite ademas un modelo externo inyectado. El juicio de un modelo de lenguaje es aparte (prompts o API).
"""
from __future__ import annotations

import re
import statistics

from ..infraestructura.sintaxis import Arbol, hijos, linea, texto
from ..modelos import ResultadoIA, Senal
from .modelo_estilo import predecir
from .reglas.base import FUNCIONES, declaraciones
from .reglas.practicas import comentario_obvio

MINIMO_LINEAS = 20
UMBRAL_ALTO = 5.0
UMBRAL_MEDIO = 2.5

RASTROS = (
    ("firma", "Firma de herramienta de IA",
     r"(?i)(generated (with|by|using) (\[?claude|chatgpt|github copilot|copilot|gemini|cursor|gpt-\d)|"
     r"co-authored-by:\s*(claude|copilot|chatgpt|cursor)|generado (con|por) (chatgpt|claude|copilot|gemini|una ia))"),
    ("chat", "Restos de una conversación con un asistente",
     r"(?i)(as an ai( language model)?\b|here('s| is) (the |an |your )?(updated|complete|corrected|full|revised) "
     r"(code|version)|aqu[ií] (tienes|está) (el|tu) código|\bI hope this helps\b|espero que (esto )?te (sirva|ayude)|"
     r"oaicite|contentReference\[|turn\d+search\d+)"),
    ("markdown", "Bloque Markdown dentro del código", r"^\s*```"),
    ("elision", "Comentario que omite código (típico de respuestas de chat)",
     r"(?i)(//|#|/\*)\s*\.\.\.\s*(rest|resto|existing|el resto|other|remaining|código)|"
     r"(//|#)\s*(rest of (the |your )?code|resto del código|your (code|logic) here|tu (código|lógica) aquí|"
     r"add your .{0,30} here|existing code)"),
)
VERBOS = ("initialize create check calculate return loop iterate define set get add remove update "
          "validate print display handle convert process ensure load save read write call import "
          "inicializa inicializar crea crear verifica verificar calcula calcular retorna retornar "
          "recorre recorrer define definir obtiene obtener agrega agregar valida validar muestra "
          "mostrar imprime imprimir devuelve maneja convierte procesa carga guarda lee importamos "
          "creamos definimos verificamos calculamos obtenemos").split()
PASOS = re.compile(r"(?i)^\s*((step|paso)\s*\d+|\d+[.)]\s+[A-ZÁÉÍÓÚ])")
BANDERA = re.compile(r"([=\-*#~])\1{4,}|(?i:example usage|usage example|ejemplo de uso|main execution|"
                     r"helper functions?|funciones auxiliares)")
EMOJI = re.compile("[\U0001F300-\U0001FAFF✅❌⚠✨⭐]")
INFORMAL = re.compile(r"(?i)\b(xd+|jaja\w*|jeje|wtf|lol|mmm+|no se por ?qu[eé]|no s[eé] porque|"
                      r"no tocar|chamba|aea|ptm|idk|dunno|kludge|ugly|feo|parche)\b")
DEPURACION = re.compile(r"(?i)(print\w*|console\.log|cout\s*<<|WriteLine)\s*\(?\s*[\"'](aqu[ií]|aca|"
                        r"entro|entra|here|test\d*|prueba\d*|asd\w*|hola|ok\d*|[.\-*=>]{2,}|\d{1,3})[\"']")


def _es_documentacion(contenido: str) -> bool:
    """Javadoc, XML-doc y cabeceras de licencia: no son comentarios sobre cada paso."""
    return contenido.startswith(("/**", "///", "/*!", "//!")) \
        or re.search(r"(?i)copyright|licen[sc]", contenido) is not None


def _texto_comentarios(arbol: Arbol) -> list[tuple[int, str]]:
    salida = []
    for nodo in arbol.comentarios():
        if _es_documentacion(texto(nodo)):
            continue
        for desplazamiento, parte in enumerate(texto(nodo).split("\n")):
            limpio = re.sub(r"^\s*(//+|#+!?|/\*+|\*+/?)|\*+/\s*$", "", parte).strip()
            if limpio:
                salida.append((linea(nodo) + desplazamiento, limpio))
    return salida


def evidencia_directa(arbol: Arbol) -> list[Senal]:
    encontrados = []
    for clave, nombre, patron in RASTROS:
        lineas = tuple(i for i, ln in enumerate(arbol.lineas, 1) if re.search(patron, ln))
        if lineas:
            muestra = arbol.fragmento(lineas[0])[:90]
            encontrados.append(Senal(clave, nombre, muestra, 0.0, lineas[:5]))
    return encontrados


def _proporcion_comentarios(arbol: Arbol, comentarios) -> list[Senal]:
    utiles = sum(1 for ln in arbol.lineas if ln.strip())
    proporcion = len({n for n, _ in comentarios}) / max(utiles, 1)
    valor = f"{proporcion:.0%} de las líneas"
    if proporcion > 0.25:
        return [Senal("densidad", "Muchos comentarios", valor, 2.0)]
    if proporcion > 0.15:
        return [Senal("densidad", "Comentarios abundantes", valor, 1.0)]
    if proporcion < 0.03 and not arbol.comentarios():
        return [Senal("densidad", "Casi sin comentarios", valor, -1.0)]
    return []


def _estilo_comentarios(arbol: Arbol, comentarios) -> list[Senal]:
    senales = []
    narrativos = [n for n, c in comentarios if c.split()[0].lower().rstrip("s:") in VERBOS
                  or c.split()[0].lower() in VERBOS]
    if len(narrativos) >= 4 and len(narrativos) / max(len(comentarios), 1) >= 0.4:
        senales.append(Senal("narrativos", "Comentarios que narran cada acción",
                             f"{len(narrativos)} de {len(comentarios)} empiezan con un verbo", 2.0,
                             tuple(narrativos[:5])))
    pasos = [n for n, c in comentarios if PASOS.match(c)]
    if len(pasos) >= 2:
        senales.append(Senal("pasos", "Comentarios numerados paso a paso", f"{len(pasos)}", 2.0, tuple(pasos[:5])))
    obvios = [linea(n) for n in arbol.comentarios()
              if comentario_obvio(arbol, n, re.sub(r"^(//+|#+)", "", texto(n)).strip())]
    if len(obvios) >= 3:
        senales.append(Senal("obvios", "Comentarios que repiten el código", f"{len(obvios)}", 1.0, tuple(obvios[:5])))
    primera = next((i for i, ln in enumerate(arbol.lineas, 1)
                    if ln.strip() and not re.match(r"\s*(#|//|/\*|\*)", ln)), 1)
    banderas = [n for n, c in comentarios if BANDERA.search(c) and n > primera]  # sin la cabecera
    if banderas:
        senales.append(Senal("secciones", "Separadores o 'ejemplo de uso' de tutorial",
                             f"{len(banderas)}", min(2.0, float(len(banderas))), tuple(banderas[:5])))
    return senales


def _tiene_documentacion(arbol: Arbol, funcion) -> bool:
    if arbol.lenguaje == "python":
        cuerpo = funcion.child_by_field_name("body")
        primero = next(iter(hijos(cuerpo)), None)
        return primero is not None and texto(primero).lstrip("rRbB").startswith(('"""', "'''"))
    inicio = funcion.start_point[0]
    previas = "\n".join(arbol.lineas[max(0, inicio - 3):inicio])
    return "*/" in previas or "///" in previas


def _documentacion_uniforme(arbol: Arbol) -> list[Senal]:
    funciones = [f for f in arbol.nodos(*FUNCIONES) if f.type not in ("arrow_function", "function_expression")]
    if len(funciones) < 3:
        return []
    documentadas = sum(_tiene_documentacion(arbol, f) for f in funciones)
    if documentadas / len(funciones) < 0.8:
        return []
    return [Senal("docs", "Casi todas las funciones documentadas igual",
                  f"{documentadas} de {len(funciones)}", 1.0)]


def _nombres_y_formato(arbol: Arbol) -> list[Senal]:
    senales = []
    nombres = [n for n, _, _, _ in declaraciones(arbol.raiz) if len(n) > 1]
    if len(nombres) >= 8:
        media = statistics.mean(len(n) for n in nombres)
        if media >= 11:
            senales.append(Senal("nombres_largos", "Nombres largos y muy descriptivos", f"media {media:.1f} letras", 1.0))
        elif media <= 4.5:
            senales.append(Senal("nombres_cortos", "Nombres cortos o abreviados", f"media {media:.1f} letras", -1.0))
    # El formato muy limpio no puntua: cualquier formateador lo produce.
    sucias = sum(1 for ln in arbol.lineas if ln != ln.rstrip())
    mezcla = any(ln.startswith("\t") for ln in arbol.lineas) and any(ln.startswith("    ") for ln in arbol.lineas)
    if mezcla or sucias > 0.1 * len(arbol.lineas):
        senales.append(Senal("desorden", "Formato irregular (espacios sobrantes o tabs mezclados)",
                             f"{sucias} líneas con espacios al final", -0.5))
    return senales


def _huellas_en_texto(arbol: Arbol, comentarios) -> list[Senal]:
    senales = []
    emojis = tuple(i for i, ln in enumerate(arbol.lineas, 1) if EMOJI.search(ln))
    if emojis:
        senales.append(Senal("emojis", "Emojis en el código", f"{len(emojis)} líneas", 1.5, emojis[:5]))
    genericos = tuple(i for i, ln in enumerate(arbol.lineas, 1)
                      if re.search(r"(?i)[\"'`](an error occurred|error occurred|ocurrió un error|se produjo un error|"
                                   r"something went wrong|successfully|exitosamente)", ln))
    if genericos:
        senales.append(Senal("mensajes", "Mensajes de plantilla", f"{len(genericos)}",
                             min(1.5, 0.5 * len(genericos)), genericos[:5]))
    informales = tuple(n for n, c in comentarios if INFORMAL.search(c))
    if informales:
        senales.append(Senal("informal", "Lenguaje informal o personal (rasgo humano)",
                             f"{len(informales)}", -2.0, informales[:5]))
    return senales


def _rastros_de_trabajo(arbol: Arbol, comentarios) -> list[Senal]:
    senales = []
    pendientes = tuple(n for n, c in comentarios if re.search(r"\b(TODO|FIXME|HACK|XXX)\b", c))
    if pendientes:
        senales.append(Senal("pendientes", "Pendientes TODO/FIXME (rasgo humano)", f"{len(pendientes)}", -1.5, pendientes[:5]))
    muerto = tuple(n for n, c in comentarios if re.search(r"[;{}]\s*$", c))
    if len(muerto) >= 2:
        senales.append(Senal("muerto", "Código comentado (rasgo de edición humana)", f"{len(muerto)}", -1.5, muerto[:5]))
    prints = tuple(i for i, ln in enumerate(arbol.lineas, 1) if DEPURACION.search(ln))
    if prints:
        senales.append(Senal("depuracion", "Impresiones de depuración olvidadas (rasgo humano)",
                             f"{len(prints)}", -1.5, prints[:5]))
    return senales


def _clasificador(arbol: Arbol) -> list[Senal]:
    puntaje = predecir(arbol)
    if puntaje is None:
        return []
    puntos = 2.5 if puntaje >= 0.8 else -1.5 if puntaje <= 0.2 else 0.0
    return [Senal("clasificador", "Clasificador estadístico de estilo (solo Java)",
                  f"{puntaje:.2f} (0 = humano, 1 = ChatGPT)", puntos)]


def estilometria(arbol: Arbol) -> list[Senal]:
    comentarios = _texto_comentarios(arbol)
    return [*_proporcion_comentarios(arbol, comentarios), *_estilo_comentarios(arbol, comentarios),
            *_documentacion_uniforme(arbol), *_nombres_y_formato(arbol),
            *_huellas_en_texto(arbol, comentarios), *_rastros_de_trabajo(arbol, comentarios),
            *_clasificador(arbol)]


def preguntas_de_autoria(arbol: Arbol) -> list[str]:
    """Preguntas para la sustentacion: quien escribio el codigo puede responderlas."""
    funciones = sorted(arbol.nodos("method_declaration", "function_definition", "function_declaration"),
                       key=lambda f: f.start_byte - f.end_byte)[:2]
    preguntas = []
    for funcion in funciones:
        nombre = funcion.child_by_field_name("name") or funcion.child_by_field_name("declarator")
        titulo = texto(nombre).split("(")[0]
        preguntas.append(f"Explique línea por línea '{titulo}' (línea {linea(funcion)}) y qué pasa "
                         "con una entrada vacía o nula.")
        preguntas.append(f"Modifique en vivo '{titulo}' para cumplir un requisito nuevo y pequeño.")
    preguntas.append("¿Por qué eligió esa estructura y qué alternativa descartó?")
    preguntas.append("Muestre el historial de cambios (commits) de cómo se construyó.")
    return preguntas


def _nivel(puntaje: float) -> str:
    if puntaje >= UMBRAL_ALTO:
        return "Indicios altos"
    return "Indicios medios" if puntaje >= UMBRAL_MEDIO else "Indicios bajos"


def _combinar(nivel: str, modelo: dict | None) -> tuple[str, str]:
    if not modelo or "error" in modelo:
        return nivel, ""
    humano = modelo["probabilidades"].get("humano", 0.0)
    modelo_dice_ia = humano < 0.5
    if modelo_dice_ia and nivel == "Indicios bajos" or not modelo_dice_ia and nivel == "Indicios altos":
        return "No concluyente", "La estilometría y el modelo neuronal no coinciden."
    if modelo_dice_ia:
        return "Indicios altos", "La estilometría y el modelo neuronal apuntan a IA."
    return nivel, ""


def analizar_ia(arbol: Arbol, modelo: dict | None = None) -> ResultadoIA:
    directa = evidencia_directa(arbol)
    senales = estilometria(arbol)
    puntaje = round(sum(s.puntos for s in senales), 1)
    nota = ""
    if directa:
        nivel = "Evidencia directa de uso de IA"
        nota = "Hay rastros textuales; confirme que no se copiaron a propósito (ejemplos, pruebas)."
    elif sum(1 for ln in arbol.lineas if ln.strip()) < MINIMO_LINEAS:
        nivel = "No concluyente"
        nota = f"Muestra muy corta (menos de {MINIMO_LINEAS} líneas útiles)."
    else:
        nivel, nota = _combinar(_nivel(puntaje), modelo)
    return ResultadoIA(nivel, puntaje, senales, directa, modelo, preguntas_de_autoria(arbol), nota)


# Por que cada señal orienta, que otra explicacion tiene y como mejorar el codigo.
EXPLICACIONES = {
    "firma": ("El propio archivo declara que una herramienta de IA participó.",
              "El texto pudo copiarse en una prueba o ejemplo.", "Conserve la atribución si es real."),
    "chat": ("Quedaron frases propias de una conversación con un asistente.",
             "Puede ser un ejemplo que trata sobre asistentes.", "Sustituya la frase por documentación útil."),
    "markdown": ("Las marcas ``` aparecen al copiar la respuesta de un chat.",
                 "El archivo puede generar Markdown a propósito.", "Elimine las marcas que sobran."),
    "elision": ("Los asistentes resumen partes con '... resto del código'.",
                "Un autor puede dejar un esqueleto para completar.", "Complete el código omitido."),
    "densidad": ("La cantidad de comentarios se aparta de lo habitual.",
                 "Depende mucho del curso, del equipo y del tipo de archivo.",
                 "Comente decisiones y motivos, no cada instrucción."),
    "narrativos": ("Comentarios que empiezan con un verbo y cuentan cada paso son frecuentes en respuestas de chat.",
                   "Material didáctico y principiantes comentan igual.", "Deje solo los que expliquen el porqué."),
    "pasos": ("La numeración 'Paso 1, Paso 2' es típica de explicaciones generadas.",
              "Algunos autores planifican así su algoritmo.", "Extraiga cada paso a una función con buen nombre."),
    "obvios": ("El comentario repite lo que la línea ya dice.", "Es una costumbre común al aprender.",
               "Elimine el comentario redundante."),
    "secciones": ("Separadores decorativos y 'ejemplo de uso' abundan en código de chat.",
                  "También son costumbre de ciertos equipos.", "Divida el archivo en módulos."),
    "docs": ("La documentación idéntica en casi todas las funciones muestra una uniformidad poco usual.",
             "Los proyectos con estándar o revisión también la tienen.", "Mantenga la que aporte contratos reales."),
    "nombres_largos": ("Los modelos suelen elegir nombres largos y muy descriptivos.",
                       "Es además una buena práctica.", "No requiere cambios."),
    "nombres_cortos": ("Las abreviaturas son más propias de código escrito a mano.",
                       "Un asistente puede imitar el estilo si se le pide.", "Use nombres que revelen la intención."),
    "desorden": ("El formato irregular suele venir de edición manual.", "Un formateador lo ocultaría.",
                 "Aplique un formateador automático."),
    "emojis": ("Los emojis en mensajes o comentarios aparecen a menudo en respuestas de chat.",
               "Muchas personas los usan.", "Evítelos en mensajes de registro."),
    "mensajes": ("Mensajes genéricos como 'An error occurred' son de plantilla.",
                 "También de tutoriales y de personas.", "Indique qué falló y con qué dato."),
    "informal": ("Jerga y desahogos son muy raros en texto generado.", "Se pueden añadir a propósito.",
                 "Reemplace por notas profesionales."),
    "pendientes": ("Los TODO/FIXME reflejan trabajo en curso.", "Un asistente también puede dejar TODO.",
                   "Convierta cada pendiente en una tarea."),
    "muerto": ("El código comentado queda al probar alternativas a mano.", "Puede venir de una plantilla.",
               "Bórrelo: el historial de versiones lo conserva."),
    "depuracion": ("Impresiones como 'aqui' o 'test1' delatan depuración manual.", "Se pueden añadir después.",
                   "Quítelas o use un registrador."),
    "clasificador": ("Un modelo estadístico entrenado con código Java humano y de ChatGPT compara el estilo.",
                     "Fuera de ese tipo de código se equivoca más (ver evaluación).", "No requiere cambios."),
}
