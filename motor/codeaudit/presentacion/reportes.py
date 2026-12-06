"""Presenta el resultado en Markdown, HTML o JSON."""
from __future__ import annotations

import html
import json
from collections import Counter
from dataclasses import asdict

from ..datos import catalogo
from ..modelos import Hallazgo, ResultadoArchivo, ResultadoIA

LIMITE_IA = ("Ningún método puede demostrar quién escribió un código. Use este resultado para "
             "decidir qué preguntar, no para sancionar.")
TIPOS = (("error", "2. Errores"), ("seguridad", "2.b Errores de seguridad"), ("practica", "3. Malas prácticas"))


def a_json(resultados: list[ResultadoArchivo]) -> str:
    return json.dumps([asdict(r) for r in resultados], ensure_ascii=False, indent=2)


def resumen(resultado: ResultadoArchivo) -> Counter:
    return Counter(catalogo.ficha(h.regla)["tipo"] for h in resultado.hallazgos)


def _agrupados(resultado: ResultadoArchivo, tipo: str) -> list[tuple[str, list[Hallazgo]]]:
    grupos: dict[str, list[Hallazgo]] = {}
    for hallazgo in resultado.hallazgos:
        if catalogo.ficha(hallazgo.regla)["tipo"] == tipo:
            grupos.setdefault(hallazgo.regla, []).append(hallazgo)
    return list(grupos.items())


def _ia_markdown(ia: ResultadoIA) -> list[str]:
    salida = ["## 1. ¿Fue generado con IA?", "", f"**{ia.nivel}** (puntaje de indicios: {ia.puntaje}; "
              "no es una probabilidad)", ""]
    if ia.nota:
        salida += [f"> {ia.nota}", ""]
    for senal in ia.evidencia_directa:
        salida.append(f"- **{senal.nombre}** en líneas {', '.join(map(str, senal.lineas))}: `{senal.valor}`")
    if ia.senales:
        salida += ["", "| Señal | Medición | Puntos | Líneas |", "|---|---|---|---|"]
        salida += [f"| {s.nombre} | {s.valor} | {s.puntos:+} | {', '.join(map(str, s.lineas))} |" for s in ia.senales]
    if ia.modelo:
        salida += ["", f"Modelo neuronal: `{json.dumps(ia.modelo, ensure_ascii=False)}`"]
    salida += ["", "**Preguntas para verificar la autoría:**"] + [f"- {p}" for p in ia.preguntas]
    return salida + ["", f"_{LIMITE_IA}_", ""]


def _hallazgos_markdown(resultado: ResultadoArchivo, tipo: str, titulo: str) -> list[str]:
    grupos = _agrupados(resultado, tipo)
    if not grupos:
        return [f"## {titulo}", "", "Sin hallazgos de las reglas automáticas.", ""]
    salida = [f"## {titulo}", ""]
    for clave, lista in grupos:
        ficha = catalogo.ficha(clave)
        salida.append(f"### [{ficha['severidad'].upper()}] {ficha['titulo']} (`{clave}`)")
        salida.append(f"*{ficha['categoria']} · {ficha['referencia']}*")
        for h in lista:
            marca = " _(posible; confirmar)_" if h.confianza != "alta" else ""
            origen = f" [{h.origen}]" if h.origen != "reglas" else ""
            salida.append(f"- Línea {h.linea}: {h.mensaje}{marca}{origen}")
            if h.evidencia:
                salida.append(f"  `{h.evidencia.replace('`', chr(39))}`")
        salida += [f"- **Por qué:** {ficha['porque']}", f"- **Corrección:** {ficha['correccion']}", ""]
    return salida


def a_markdown(resultados: list[ResultadoArchivo]) -> str:
    salida = ["# Informe de auditoría de código", ""]
    for r in resultados:
        cuenta = resumen(r)
        salida += [f"# {r.ruta} ({r.lenguaje}, {r.lineas} líneas)", "",
                   f"Errores: {cuenta['error']} · Seguridad: {cuenta['seguridad']} · "
                   f"Malas prácticas: {cuenta['practica']} · IA: {r.ia.nivel}", ""]
        salida += _ia_markdown(r.ia)
        for tipo, titulo in TIPOS:
            salida += _hallazgos_markdown(r, tipo, titulo)
        salida += [f"> Aviso: {a}" for a in r.avisos] + [""]
    return "\n".join(salida)


ESTILO = """body{font:15px/1.5 system-ui,sans-serif;max-width:940px;margin:24px auto;padding:0 16px;color:#1d2330}
h1{font-size:22px}h2{font-size:18px;border-bottom:2px solid #dde1ea;padding-bottom:4px;margin-top:28px}
code,pre{font-family:ui-monospace,Consolas,monospace;background:#f2f4f8;border-radius:4px;padding:1px 5px}
.tarjetas{display:flex;gap:12px;flex-wrap:wrap}.tarjeta{border:1px solid #dde1ea;border-radius:8px;padding:10px 16px}
.tarjeta b{display:block;font-size:20px}details{border:1px solid #dde1ea;border-radius:8px;padding:8px 12px;margin:8px 0}
summary{cursor:pointer}.alta{color:#b3261e}.media{color:#9a6700}.baja{color:#4a5568}
table{border-collapse:collapse;width:100%}td,th{border:1px solid #dde1ea;padding:4px 8px;text-align:left}
.nota{background:#fff7e0;border-radius:8px;padding:8px 12px}"""


def _e(valor: object) -> str:
    return html.escape(str(valor), quote=True)


def _ia_html(ia: ResultadoIA) -> str:
    filas = "".join(f"<tr><td>{_e(s.nombre)}</td><td>{_e(s.valor)}</td><td>{s.puntos:+}</td>"
                    f"<td>{_e(', '.join(map(str, s.lineas)))}</td></tr>" for s in ia.evidencia_directa + ia.senales)
    modelo = f"<p>Modelo neuronal: <code>{_e(json.dumps(ia.modelo, ensure_ascii=False))}</code></p>" if ia.modelo else ""
    nota = f"<p class='nota'>{_e(ia.nota)}</p>" if ia.nota else ""
    preguntas = "".join(f"<li>{_e(p)}</li>" for p in ia.preguntas)
    return (f"<h2>1. ¿Fue generado con IA?</h2><p><b>{_e(ia.nivel)}</b> · puntaje de indicios {ia.puntaje} "
            f"(no es una probabilidad)</p>{nota}<table><tr><th>Señal</th><th>Medición</th><th>Puntos</th>"
            f"<th>Líneas</th></tr>{filas}</table>{modelo}<p>Preguntas para verificar la autoría:</p>"
            f"<ul>{preguntas}</ul><p class='nota'>{_e(LIMITE_IA)}</p>")


def _grupo_html(clave: str, lista: list[Hallazgo]) -> str:
    ficha = catalogo.ficha(clave)
    casos = "".join(
        f"<li>Línea {h.linea}: {_e(h.mensaje)}{' <i>(posible; confirmar)</i>' if h.confianza != 'alta' else ''}"
        f"<br><code>{_e(h.evidencia)}</code></li>" for h in lista)
    return (f"<details {'open' if ficha['severidad'] == 'alta' else ''}><summary class='{ficha['severidad']}'>"
            f"<b>{ficha['severidad'].upper()}</b> · {_e(ficha['titulo'])} ({len(lista)})</summary>"
            f"<p><small>{_e(clave)} · {_e(ficha['categoria'])} · {_e(ficha['referencia'])}</small></p><ul>{casos}</ul>"
            f"<p><b>Por qué:</b> {_e(ficha['porque'])}<br><b>Corrección:</b> {_e(ficha['correccion'])}<br>"
            f"<b>No es defecto cuando:</b> {_e(ficha['excepciones'])}</p></details>")


def fragmento_html(resultado: ResultadoArchivo) -> str:
    cuenta = resumen(resultado)
    tarjetas = "".join(f"<div class='tarjeta'>{n}<b>{_e(v)}</b></div>" for n, v in (
        ("Errores", cuenta["error"]), ("Seguridad", cuenta["seguridad"]),
        ("Malas prácticas", cuenta["practica"]), ("Autoría IA", resultado.ia.nivel)))
    cuerpo = ""
    for tipo, titulo in TIPOS:
        grupos = "".join(_grupo_html(c, lista) for c, lista in _agrupados(resultado, tipo))
        cuerpo += f"<h2>{titulo}</h2>{grupos or '<p>Sin hallazgos de las reglas automáticas.</p>'}"
    avisos = "".join(f"<p class='nota'>{_e(a)}</p>" for a in resultado.avisos)
    return (f"<h1>{_e(resultado.ruta)} <small>({_e(resultado.lenguaje)}, {resultado.lineas} líneas)</small></h1>"
            f"<div class='tarjetas'>{tarjetas}</div>{_ia_html(resultado.ia)}{cuerpo}{avisos}")


def a_html(resultados: list[ResultadoArchivo]) -> str:
    cuerpo = "".join(fragmento_html(r) for r in resultados)
    return (f"<!DOCTYPE html><html lang='es'><meta charset='utf-8'><title>Auditoría de código</title>"
            f"<style>{ESTILO}</style><body>{cuerpo}</body></html>")
