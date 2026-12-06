// Codigo optimizado: la persona elige que cambios entran, ve la diferencia y decide si aplicarla.
import { el, copiar, descargar } from './dom.js';
import { tablaDiferencias } from './diferencias.js';

const nombreCorto = (ruta) => ruta.split('/').pop();
const contar = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

function resumen(opt) {
  const dato = (n, texto) => el('div', {}, el('b', { texto: n }), el('small', { texto }));
  return el('div', { clase: 'antes-despues' },
    dato(opt.puntaje_antes.general, `antes (${contar(opt.antes, 'hallazgo', 'hallazgos')})`),
    el('span', { clase: 'flecha', 'aria-hidden': 'true' }),
    dato(opt.puntaje_despues.general, `después (${contar(opt.despues, 'hallazgo', 'hallazgos')})`),
    el('p', { texto: `${contar(opt.aplicados, 'corrección aplicada', 'correcciones aplicadas')}. Cada una se comprobó volviendo a analizar el código; aun así, compílalo y pruébalo.` }));
}

function listaCambios(informe, ctx, repintar) {
  const lista = el('ul', { clase: 'cambios' });
  for (const c of informe.optimizacion.cambios) {
    const disponible = c.aplicado || c.excluido;
    const casilla = el('input', { type: 'checkbox', id: `cambio-${lista.children.length}`, checked: c.aplicado, disabled: !disponible });
    casilla.addEventListener('change', async () => {
      const excluidos = ctx.excluidos(informe.ruta);
      if (casilla.checked) excluidos.delete(c.id);
      else excluidos.add(c.id);
      casilla.disabled = true;
      await ctx.reoptimizar(informe, excluidos);
      repintar();
    });
    lista.append(el('li', { clase: disponible ? '' : 'no' },
      casilla,
      el('label', { for: casilla.id }, `Línea ${c.linea}: ${c.descripcion}`, el('code', { texto: c.original }),
        c.motivo && el('code', { texto: `No se aplica: ${c.motivo}.` })),
      el('span', { clase: `nivel ${c.nivel}`, texto: c.nivel === 'segura' ? 'segura' : 'revisar',
        title: c.nivel === 'segura' ? 'No cambia el comportamiento en el uso normal.' : 'Corrige el defecto y por eso cambia el comportamiento.' })));
  }
  return lista;
}

export function panelOptimizado(ctx) {
  const informe = ctx.respuesta.archivos[ctx.indice];
  const caja = el('div');
  const repintar = () => {
    const opt = informe.optimizacion;
    if (!opt.cambios.length) {
      caja.replaceChildren(el('p', { clase: 'vacio-categoria', texto: 'No hay correcciones automáticas verificables para estos hallazgos. Revisa las recomendaciones de cada uno o usa la modalidad híbrida con IA.' }));
      return;
    }
    const compilacion = el('div', { role: 'status' });
    caja.replaceChildren(
      resumen(opt),
      listaCambios(informe, ctx, repintar),
      tablaDiferencias(opt.filas),
      el('div', { clase: 'botones' },
        el('button', { type: 'button', clase: 'boton boton-principal', texto: 'Aplicar al editor', disabled: !opt.aplicados, alClick: () => ctx.aplicar(informe, opt.codigo, opt.filas) }),
        el('button', { type: 'button', clase: 'boton', texto: 'Copiar código', alClick: () => copiar(opt.codigo, 'Código optimizado copiado.') }),
        el('button', { type: 'button', clase: 'boton', texto: 'Descargar archivo', alClick: () => descargar(`optimizado_${nombreCorto(informe.ruta)}`, opt.codigo) }),
        el('button', { type: 'button', clase: 'boton boton-suave', texto: 'Descargar diff', alClick: () => descargar(`${nombreCorto(informe.ruta)}.diff`, opt.diff) }),
        ctx.local && el('button', { type: 'button', clase: 'boton boton-suave', texto: 'Compilar la versión optimizada', alClick: () => ctx.compilar(informe, opt.codigo, compilacion) })),
      compilacion,
      el('details', {}, el('summary', { texto: 'Ver el archivo optimizado completo' }),
        el('textarea', { clase: 'salida-prompt', readonly: true, rows: 16, 'aria-label': 'Código optimizado completo', texto: opt.codigo })));
  };
  repintar();
  return caja;
}
