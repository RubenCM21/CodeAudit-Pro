// Exporta el informe en JSON, Markdown o HTML, con las decisiones tomadas.
import { el, copiar, descargar } from './dom.js';

const TIPOS = [['error', '2. Errores'], ['seguridad', '2b. Riesgos de seguridad'], ['practica', '3. Malas prácticas']];

const decisionesDe = (ctx) => [...ctx.decisiones.values()];

function datosExportables(ctx) {
  const { respuesta } = ctx;
  return {
    herramienta: `CodeAudit Pro ${respuesta.version}`,
    fecha: new Date().toISOString(),
    exigencia: respuesta.enfoque,
    resumen: respuesta.resumen,
    archivos: respuesta.archivos.map(({ codigo, optimizacion, ...resto }) => ({ ...resto, optimizacion: { diff: optimizacion.diff, cambios: optimizacion.cambios } })),
    omitidos: respuesta.omitidos,
    decisiones: decisionesDe(ctx),
    reglas: respuesta.fichas,
  };
}

// Escapa lo que Markdown interpretaria como formato o HTML.
const plano = (texto) => String(texto).replace(/[\\`*_[\]<>|]/g, '\\$&');
const bloque = (codigo, lenguaje = '') => {
  const cerca = '`'.repeat(Math.max(3, ...[...String(codigo).matchAll(/`+/g)].map((m) => m[0].length + 1)));
  return `${cerca}${lenguaje}\n${codigo}\n${cerca}`;
};

export function aMarkdown(ctx) {
  const { respuesta } = ctx;
  const salida = ['# Informe de auditoría de código', '', `CodeAudit Pro ${respuesta.version}, exigencia ${respuesta.enfoque}, ${new Date().toLocaleString('es-PE')}.`, ''];
  for (const a of respuesta.archivos) {
    salida.push(`## ${plano(a.ruta)}`, '', `${a.lenguaje_nombre}, ${a.lineas} líneas. Índice de calidad ${a.puntaje.general}/100 (${a.puntaje.letra}): fiabilidad ${a.puntaje.fiabilidad}, seguridad ${a.puntaje.seguridad}, mantenibilidad ${a.puntaje.mantenibilidad}.`, '');
    salida.push('### 1. Autoría con IA', '', `**${a.ia.nivel}** (puntaje de indicios ${a.ia.puntaje}; no es una probabilidad).`, '');
    for (const s of [...a.ia.evidencia_directa, ...a.ia.senales]) {
      salida.push(`- ${plano(s.nombre)}: ${plano(s.valor)}${s.lineas.length ? ` (líneas ${s.lineas.join(', ')})` : ''}. ${plano(s.porque)} Otra explicación: ${plano(s.alternativa)}`);
    }
    salida.push('', `> ${a.ia.limite}`, '');
    for (const [tipo, titulo] of TIPOS) {
      salida.push(`### ${titulo}`, '');
      const lista = a.hallazgos.filter((h) => respuesta.fichas[h.regla].tipo === tipo);
      if (!lista.length) salida.push('Sin hallazgos de las reglas automáticas.', '');
      for (const h of lista) {
        const f = respuesta.fichas[h.regla];
        const decidido = decisionesDe(ctx).find((d) => d.archivo === a.ruta && d.regla === h.regla && d.linea === h.linea);
        salida.push(`#### Línea ${h.linea}: ${plano(f.titulo)} (severidad ${f.severidad}, ${h.regla})`, '', plano(h.mensaje), '', bloque(h.evidencia), '',
          `- Por qué: ${plano(f.porque)}`, `- Corrección: ${plano(f.correccion)}`, `- No es un defecto cuando: ${plano(f.excepciones)}`, `- Referencia: ${plano(f.referencia)}`);
        if (decidido) salida.push(`- Decisión: ${decidido.estado}${decidido.motivo ? `. Motivo: ${plano(decidido.motivo)}` : ''}`);
        salida.push('');
      }
    }
    if (a.optimizacion.diff) {
      salida.push('### Código optimizado (propuesta, revisar antes de usar)', '', bloque(a.optimizacion.diff, 'diff'), '');
    }
    for (const aviso of a.avisos) salida.push(`> Aviso: ${plano(aviso)}`);
  }
  return salida.join('\n');
}

const escapar = (t) => String(t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

export function aHtml(ctx) {
  const { respuesta } = ctx;
  const cuerpo = respuesta.archivos.map((a) => {
    const secciones = TIPOS.map(([tipo, titulo]) => {
      const lista = a.hallazgos.filter((h) => respuesta.fichas[h.regla].tipo === tipo);
      return `<h3>${titulo}</h3>${lista.map((h) => {
        const f = respuesta.fichas[h.regla];
        return `<section class="${f.severidad}"><h4>Línea ${h.linea}: ${escapar(f.titulo)}</h4><p>${escapar(h.mensaje)}</p><pre>${escapar(h.evidencia)}</pre><p><b>Por qué:</b> ${escapar(f.porque)}<br><b>Corrección:</b> ${escapar(f.correccion)}<br><b>Referencia:</b> ${escapar(f.referencia)}</p></section>`;
      }).join('') || '<p>Sin hallazgos.</p>'}`;
    }).join('');
    const senales = [...a.ia.evidencia_directa, ...a.ia.senales].map((s) => `<li><b>${escapar(s.nombre)}</b>: ${escapar(s.valor)}. ${escapar(s.porque)}</li>`).join('');
    return `<h2>${escapar(a.ruta)}</h2><p>${escapar(a.lenguaje_nombre)}, ${a.lineas} líneas. Calidad ${a.puntaje.general}/100 (${a.puntaje.letra}).</p><h3>1. Autoría con IA</h3><p><b>${escapar(a.ia.nivel)}</b>. ${escapar(a.ia.limite)}</p><ul>${senales}</ul>${secciones}${a.optimizacion.diff ? `<h3>Código optimizado (diferencias)</h3><pre>${escapar(a.optimizacion.diff)}</pre>` : ''}`;
  }).join('');
  return `<!doctype html><html lang="es"><meta charset="utf-8"><title>Informe CodeAudit Pro</title><style>body{font:15px/1.55 system-ui,sans-serif;max-width:900px;margin:30px auto;padding:0 18px;color:#141a2e}h2{border-bottom:2px solid #141a2e}section{border-left:4px solid #8892b0;padding-left:12px;margin:14px 0}section.alta{border-color:#c8324a}section.media{border-color:#b07a10}pre{background:#f1f3f9;padding:8px 10px;white-space:pre-wrap;overflow-wrap:anywhere}</style><body><h1>Informe de auditoría de código</h1><p>CodeAudit Pro ${escapar(respuesta.version)}, ${escapar(new Date().toLocaleString('es-PE'))}</p>${cuerpo}</body></html>`;
}

export function barraExportar(ctx) {
  const boton = (texto, accion) => el('button', { type: 'button', clase: 'boton boton-chico boton-suave', texto, alClick: accion });
  return el('div', { clase: 'exportar' }, el('span', { texto: 'Exportar el informe' }),
    boton('JSON', () => descargar('informe-codeaudit.json', JSON.stringify(datosExportables(ctx), null, 2), 'application/json')),
    boton('Markdown', () => descargar('informe-codeaudit.md', aMarkdown(ctx), 'text/markdown')),
    boton('HTML', () => descargar('informe-codeaudit.html', aHtml(ctx), 'text/html')),
    boton('Copiar', () => copiar(aMarkdown(ctx), 'Informe copiado.')),
    boton('Imprimir', () => window.print()));
}
