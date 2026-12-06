// Informe de un archivo: resumen y pestañas en el orden IA, errores, malas practicas.
import { el, svg, poner } from './dom.js';
import { panelOptimizado } from './optimizado.js';
import { panelArbol, panelMetricas } from './arbol.js';
import { barraExportar } from './exportar.js';

export const categoriaDe = (tipo) => ({ error: 'error', seguridad: 'seguridad', practica: 'practica' }[tipo]);
export const claveDecision = (ruta, h) => `${ruta}|${h.regla}|${h.linea}|${h.evidencia}`;
const NIVELES_IA = ['No concluyente', 'Indicios bajos', 'Indicios medios', 'Indicios altos'];
const colorNota = (n) => (n >= 75 ? 'optimo' : n >= 50 ? 'seguridad' : 'error');

export function indicador(nota, letra, titulo) {
  const radio = 56;
  const largo = 2 * Math.PI * radio;
  const dibujo = svg('svg', { viewBox: '0 0 132 132', 'aria-hidden': 'true' });
  dibujo.append(svg('circle', { class: 'pista', cx: 66, cy: 66, r: radio }));
  const arco = svg('circle', { class: 'arco', cx: 66, cy: 66, r: radio, 'stroke-dasharray': largo, 'stroke-dashoffset': largo });
  dibujo.append(arco);
  requestAnimationFrame(() => requestAnimationFrame(() => arco.setAttribute('stroke-dashoffset', largo * (1 - nota / 100))));
  return el('div', { clase: `indicador c-${colorNota(nota)}`, role: 'img', 'aria-label': `${titulo}: ${nota} de 100, letra ${letra}` },
    dibujo, el('div', {}, el('b', { texto: letra }), el('span', { texto: `${nota} / 100` })));
}

function dimensiones(puntaje) {
  const caja = el('div', { clase: 'dimensiones', title: puntaje.formula });
  for (const [clave, nombre] of [['fiabilidad', 'Fiabilidad'], ['seguridad', 'Seguridad'], ['mantenibilidad', 'Mantenibilidad']]) {
    const barra = el('i', { style: 'width:0' });
    requestAnimationFrame(() => requestAnimationFrame(() => { barra.style.width = `${puntaje[clave]}%`; }));
    caja.append(el('div', { clase: `dimension c-${colorNota(puntaje[clave])}` },
      el('span', { texto: nombre }), el('span', { clase: 'riel' }, barra), el('b', { texto: puntaje[clave] })));
  }
  caja.append(el('small', { texto: 'Índice orientativo según la severidad de los hallazgos; no garantiza ausencia de fallos.' }));
  return caja;
}

function fragmento(h) {
  return el('div', { clase: 'fragmento' }, h.contexto.map(([n, texto]) =>
    el('div', { clase: n === h.linea ? 'objetivo' : '' }, el('i', { texto: n }), el('span', { texto }))));
}

function ejemplo(ficha) {
  if (!ficha.ejemplo) return null;
  const figura = (titulo, codigo, clase) => el('figure', { clase }, el('figcaption', { texto: titulo }), el('pre', {}, el('code', { texto: codigo })));
  return el('details', {}, el('summary', { texto: `Ver un ejemplo en ${ficha.ejemplo.lenguaje}` }),
    el('div', { clase: 'ejemplos' }, figura('Con el problema', ficha.ejemplo.mal, 'c-error'), figura('Sin el problema', ficha.ejemplo.bien, 'c-optimo')));
}

export function descripcionFicha(ficha) {
  const dato = (titulo, texto) => [el('dt', { texto: titulo }), el('dd', { texto })];
  return el('dl', {},
    dato('Por qué es un problema', ficha.porque), dato('Cómo corregirlo', ficha.correccion),
    dato('Cómo se reconoce', ficha.reconocer), dato('Cuándo no lo es', ficha.excepciones),
    dato('Referencia', `${ficha.categoria}. ${ficha.referencia}`));
}

function decision(informe, h, tarjeta, ctx) {
  const clave = claveDecision(informe.ruta, h);
  const guardada = ctx.decisiones.get(clave);
  const motivo = el('input', { type: 'text', placeholder: 'Motivo para descartar (mínimo 8 caracteres)', value: guardada?.motivo || '', maxlength: 300 });
  const estado = el('span', { clase: 'estado', role: 'status' });
  const pintar = (valor) => {
    estado.textContent = valor === 'aceptado' ? 'Aceptado' : valor === 'descartado' ? 'Descartado' : 'Pendiente de decidir';
    tarjeta.classList.toggle('descartado', valor === 'descartado');
  };
  const elegir = (valor) => {
    const texto = motivo.value.trim();
    if (valor === 'descartado' && texto.length < 8) {
      estado.textContent = 'Escribe el criterio por el que lo descartas (8 caracteres como mínimo).';
      motivo.focus();
      return;
    }
    ctx.decisiones.set(clave, { estado: valor, motivo: texto, regla: h.regla, linea: h.linea, archivo: informe.ruta });
    pintar(valor);
  };
  pintar(guardada?.estado);
  const boton = (texto, valor) => el('button', { type: 'button', clase: 'boton boton-chico boton-suave', texto, alClick: () => elegir(valor) });
  return el('div', { clase: 'decision' }, boton('Aceptar', 'aceptado'), boton('Dejar pendiente', 'pendiente'), boton('Descartar', 'descartado'), motivo, estado);
}

function tarjeta(informe, fichas, h, ctx) {
  const ficha = fichas[h.regla];
  const categoria = categoriaDe(ficha.tipo);
  const caja = el('details', { clase: `hallazgo c-${categoria}`, id: `hallazgo-${h.id}`, datos: { linea: h.linea, tipo: ficha.tipo, severidad: ficha.severidad } });
  const cambio = informe.optimizacion.cambios.find((c) => c.regla === h.regla && c.linea === h.linea && c.pasada === 1);
  const origen = h.origen !== 'reglas' ? ` Informado por ${h.origen}.` : '';
  caja.append(el('summary', {},
    el('span', { clase: `gravedad ${ficha.severidad}`, texto: ficha.severidad }),
    el('h4', { texto: ficha.titulo }),
    el('button', { type: 'button', clase: 'ir-linea', texto: `línea ${h.linea}`, title: 'Mostrar en el editor',
      alClick: (e) => { e.preventDefault(); ctx.irA(h.linea); } }),
    el('p', { texto: `${h.mensaje}${h.confianza !== 'alta' ? ' Posible: confírmalo.' : ''}${origen}` })));
  caja.addEventListener('toggle', () => {
    if (!caja.open || caja.querySelector('.detalle')) return;
    caja.append(el('div', { clase: 'detalle' },
      fragmento(h), descripcionFicha(ficha), ejemplo(ficha),
      cambio && el('button', { type: 'button', clase: 'boton boton-chico', texto: 'Ver la corrección propuesta', alClick: () => ctx.abrirPestana('optimizado') }),
      decision(informe, h, caja, ctx)));
  });
  return caja;
}

function panelHallazgos(informe, fichas, tipos, ctx, vacio) {
  const lista = informe.hallazgos.filter((h) => tipos.includes(fichas[h.regla].tipo));
  if (!lista.length) return el('p', { clase: 'vacio-categoria', texto: vacio });
  const tarjetas = lista.map((h) => tarjeta(informe, fichas, h, ctx));
  const opciones = [['todos', 'Todos'], ['alta', 'Severidad alta'], ['media', 'Media'], ['baja', 'Baja']];
  if (tipos.length > 1) opciones.push(['error', 'Solo errores'], ['seguridad', 'Solo seguridad']);
  const filtros = el('div', { clase: 'filtros', role: 'group', 'aria-label': 'Filtrar hallazgos' });
  for (const [valor, texto] of opciones) {
    const cuantos = lista.filter((h) => valor === 'todos' || fichas[h.regla].severidad === valor || fichas[h.regla].tipo === valor).length;
    if (!cuantos) continue;
    filtros.append(el('button', {
      type: 'button', clase: 'filtro', 'aria-pressed': valor === 'todos' ? 'true' : 'false', texto: `${texto} (${cuantos})`,
      alClick: (e) => {
        for (const b of filtros.querySelectorAll('.filtro')) b.setAttribute('aria-pressed', String(b === e.currentTarget));
        for (const t of tarjetas) t.hidden = !(valor === 'todos' || t.dataset.severidad === valor || t.dataset.tipo === valor);
      },
    }));
  }
  filtros.append(el('span', { clase: 'espacio' }), el('button', {
    type: 'button', clase: 'boton boton-chico boton-suave', texto: 'Abrir o cerrar todos',
    alClick: () => { const abrir = tarjetas.some((t) => !t.open); for (const t of tarjetas) t.open = abrir; },
  }));
  if (tarjetas.length) tarjetas[0].open = true;
  return el('div', {}, filtros, tarjetas);
}

function senal(s, ctx, directa) {
  const dato = (titulo, texto) => texto && el('p', {}, el('span', { texto: `${titulo}: ` }), texto);
  return el('article', { clase: 'senal' },
    el('header', {}, el('b', { texto: s.nombre }), el('span', { clase: 'valor', texto: s.valor }),
      el('span', { clase: 'puntos', texto: directa ? 'evidencia directa' : `${s.puntos > 0 ? '+' : ''}${s.puntos} puntos` })),
    s.lineas.length > 0 && el('p', {}, el('span', { texto: 'Dónde: ' }), s.lineas.slice(0, 8).map((n) =>
      el('button', { type: 'button', clase: 'ir-linea', texto: `línea ${n}`, alClick: () => ctx.irA(n) }))),
    dato('Por qué orienta', s.porque), dato('Otra explicación posible', s.alternativa), dato('Para mejorar el código', s.mejora));
}

function panelIA(informe, ctx) {
  const ia = informe.ia;
  const directa = ia.evidencia_directa.length > 0;
  return el('div', {},
    el('div', { clase: 'veredicto' },
      el('h3', { texto: ia.nivel }),
      !directa && el('div', { clase: 'escala', 'aria-hidden': 'true' }, NIVELES_IA.map((n) => el('span', { clase: n === ia.nivel ? 'activo' : '', texto: n }))),
      el('p', { texto: directa ? 'El propio archivo contiene rastros que declaran o delatan el uso de una herramienta.' : `Puntaje de indicios: ${ia.puntaje}. No es una probabilidad ni un porcentaje de autoría.` })),
    ia.nota && el('p', { clase: 'nota', texto: ia.nota }),
    directa && [el('h3', { texto: 'Evidencia directa' }), ia.evidencia_directa.map((s) => senal(s, ctx, true))],
    el('h3', { texto: 'Señales medidas' }),
    ia.senales.length ? ia.senales.map((s) => senal(s, ctx, false)) : el('p', { clase: 'vacio-categoria', texto: 'Ninguna señal de estilo destacó. Eso no demuestra que el código sea de una persona.' }),
    ia.preguntas.length > 0 && [el('h3', { texto: 'Preguntas para comprobar la autoría' }), el('ul', {}, ia.preguntas.map((p) => el('li', { texto: p })))],
    el('p', { clase: 'nota', texto: ia.limite }));
}

export function pintarInforme(destino, ctx) {
  const { respuesta, indice } = ctx;
  const informe = respuesta.archivos[indice];
  const { fichas } = respuesta;
  const conteo = informe.conteo;
  const contenido = el('div', { role: 'tabpanel', id: 'contenidoPestana' });
  const PESTANAS = [
    ['ia', '1. Autoría con IA', 'ia', informe.ia.evidencia_directa.length || null, () => panelIA(informe, ctx)],
    ['errores', '2. Errores', 'error', conteo.errores + conteo.seguridad,
      () => panelHallazgos(informe, fichas, ['error', 'seguridad'], ctx, 'Las reglas no encontraron errores ni riesgos de seguridad. Compila y prueba igualmente.')],
    ['practicas', '3. Malas prácticas', 'practica', conteo.practicas,
      () => panelHallazgos(informe, fichas, ['practica'], ctx, 'Las reglas no encontraron malas prácticas con la exigencia elegida.')],
    ['optimizado', 'Código optimizado', 'optimo', informe.optimizacion.aplicados, () => panelOptimizado(ctx)],
    ['metricas', 'Métricas', 'neutro', null, () => panelMetricas(informe, ctx)],
    ['arbol', 'Árbol', 'neutro', null, () => panelArbol(ctx)],
  ];
  const barra = el('div', { clase: 'pestanas', role: 'tablist' });
  const abrir = (id) => {
    const elegida = PESTANAS.find((p) => p[0] === id) || PESTANAS[0];
    ctx.pestana = elegida[0];
    ctx.recordarPestana(elegida[0]);
    for (const b of barra.children) b.setAttribute('aria-selected', String(b.dataset.id === elegida[0]));
    contenido.replaceChildren(elegida[4]());
  };
  ctx.abrirPestana = abrir;
  for (const [id, texto, color, cuenta] of PESTANAS) {
    barra.append(el('button', { type: 'button', role: 'tab', clase: `c-${color}`, datos: { id }, alClick: () => abrir(id) },
      texto, cuenta !== null && el('span', { clase: 'cuenta', texto: cuenta })));
  }
  const ficha = (color, valor, texto, destino_, clase = '') => el('button', { type: 'button', clase: `conteo c-${color}`, alClick: () => abrir(destino_) },
    el('b', { clase, texto: valor }), el('span', { texto }));

  poner(destino,
    el('div', { clase: 'cabecera-informe' },
      el('h2', { texto: informe.ruta }),
      el('span', { clase: 'meta', texto: `${informe.lenguaje_nombre}, ${informe.lineas} líneas` }),
      respuesta.resumen.archivos > 1 && el('span', { clase: 'meta', texto: `Proyecto de ${respuesta.resumen.archivos} archivos: índice general ${respuesta.resumen.general}` })),
    el('div', { clase: 'resumen' }, indicador(informe.puntaje.general, informe.puntaje.letra, 'Calidad'), dimensiones(informe.puntaje)),
    el('div', { clase: 'conteos' },
      ficha('ia', informe.ia.nivel, 'Autoría con IA', 'ia', 'texto'),
      ficha('error', conteo.errores, 'Errores', 'errores'),
      ficha('seguridad', conteo.seguridad, 'Riesgos de seguridad', 'errores'),
      ficha('practica', conteo.practicas, 'Malas prácticas', 'practicas')),
    informe.ocultos > 0 && el('p', { clase: 'nota', texto: `${informe.ocultos} hallazgos menores ocultos por el contexto elegido.` }),
    informe.avisos.map((a) => el('p', { clase: 'nota', texto: a })),
    respuesta.omitidos.length > 0 && el('p', { clase: 'nota', texto: `No analizados: ${respuesta.omitidos.map((o) => `${o.ruta} (${o.motivo})`).join('; ')}` }),
    barra, contenido, barraExportar(ctx));
  abrir(ctx.pestana || 'ia');
}
