// Metricas y mapa del arbol sintactico (cada rectangulo es un nodo; los hallazgos se iluminan).
import { el, svg } from './dom.js';
import { categoriaDe } from './resultados.js';

const LIMITES = { lineas: 50, complejidad: 10, anidamiento: 3, parametros: 5 };

export function panelMetricas(informe, ctx) {
  const m = informe.metricas;
  const dato = (valor, texto, ayuda) => el('div', { clase: 'metrica', title: ayuda || '' }, el('b', { texto: valor }), el('span', { texto }));
  const celda = (valor, limite) => el('td', { clase: `num-col${limite && valor > limite ? ' excede' : ''}`, texto: valor });
  return el('div', {},
    el('div', { clase: 'metricas' },
      dato(m.codigo, 'líneas de código'), dato(m.comentarios, 'líneas de comentario'), dato(m.blancas, 'líneas en blanco'),
      dato(m.funciones, 'funciones o métodos'), dato(m.clases, 'clases'),
      dato(m.complejidad_media, 'complejidad media', 'Complejidad ciclomática de McCabe por función'),
      dato(m.complejidad_maxima, 'complejidad máxima'),
      dato(m.mantenibilidad, 'índice de mantenibilidad', 'De 0 a 100, a partir del volumen de Halstead, la complejidad y las líneas'),
      dato(m.volumen_halstead, 'volumen de Halstead')),
    m.detalle_funciones.length
      ? el('div', { clase: 'tabla' }, el('table', {},
        el('thead', {}, el('tr', {}, ['Función', 'Línea', 'Líneas', 'Complejidad', 'Anidamiento', 'Parámetros', 'Mantenib.'].map((t) => el('th', { texto: t })))),
        el('tbody', {}, m.detalle_funciones.map((f) => el('tr', {},
          el('td', {}, el('button', { type: 'button', clase: 'ir-linea', texto: f.nombre, alClick: () => ctx.irA(f.linea) })),
          celda(f.linea), celda(f.lineas, LIMITES.lineas), celda(f.complejidad, LIMITES.complejidad),
          celda(f.anidamiento, LIMITES.anidamiento), celda(f.parametros, LIMITES.parametros), celda(f.mantenibilidad))))))
      : el('p', { clase: 'vacio-categoria', texto: 'No se encontraron funciones para medir por separado.' }),
    el('p', { clase: 'nota', texto: 'En amarillo, los valores que superan el límite orientativo (McCabe sugiere complejidad 10).' }));
}

function dibujar(datos, informe, fichas, anchoVisible, ctx, info) {
  const marcas = new Map();
  for (const h of informe.hallazgos) {
    const categoria = categoriaDe(fichas[h.regla].tipo);
    if (!marcas.has(h.linea) || categoria === 'error') marcas.set(h.linea, { categoria, titulo: fichas[h.regla].titulo });
  }
  // Peso de cada nodo = numero de hojas que contiene.
  const pesar = (n) => { n.peso = n.h.length ? n.h.reduce((s, h) => s + pesar(h), 0) : 1; return n.peso; };
  pesar(datos.raiz);
  // Para cada linea con hallazgo se ilumina el nodo mas externo que empieza en ella.
  const usadas = new Set();
  const iluminados = new Map();
  const cola = [datos.raiz];
  while (cola.length) {
    const n = cola.shift();
    if (n !== datos.raiz && marcas.has(n.a) && !usadas.has(n.a)) {
      usadas.add(n.a);
      iluminados.set(n, marcas.get(n.a));
    }
    cola.push(...n.h);
  }
  const ALTO = 24;
  const ancho = Math.min(Math.max(anchoVisible, datos.raiz.peso * 5), 6000);
  let fondo = 1;
  const grupo = svg('g');
  const nodo = (n, x, w, nivel) => {
    fondo = Math.max(fondo, nivel + 1);
    const marca = iluminados.get(n);
    const rect = svg('rect', { x, y: nivel * ALTO, width: Math.max(w, 1), height: ALTO - 1, rx: 2,
      fill: marca ? `var(--${marca.categoria})` : n.e ? 'var(--error)' : `hsl(${222 + (nivel % 3) * 9} 45% ${19 + Math.min(nivel, 9) * 3}%)` });
    if (marca) { rect.classList.add('problema'); rect.style.setProperty('--c', `var(--${marca.categoria})`); }
    const texto = `${n.t}, ${n.a === n.b ? `línea ${n.a}` : `líneas ${n.a} a ${n.b}`}${marca ? `. ${marca.titulo}` : ''}`;
    rect.addEventListener('mouseenter', () => { info.textContent = texto; });
    rect.addEventListener('click', () => ctx.irA(n.a));
    grupo.append(rect);
    if (w > 46) {
      const rotulo = svg('text', { x: x + 4, y: nivel * ALTO + 15 });
      const caben = Math.floor((w - 8) / 6.2);
      rotulo.textContent = n.t.length > caben ? `${n.t.slice(0, caben - 1)}…` : n.t;
      grupo.append(rotulo);
    }
    let desde = x;
    for (const hijo of n.h) {
      const parte = (w * hijo.peso) / n.peso;
      nodo(hijo, desde, parte, nivel + 1);
      desde += parte;
    }
  };
  nodo(datos.raiz, 0, ancho, 0);
  const lienzo = svg('svg', { width: ancho, height: fondo * ALTO, role: 'img', 'aria-label': 'Mapa del árbol sintáctico' });
  lienzo.append(grupo);
  return lienzo;
}

export function panelArbol(ctx) {
  const informe = ctx.respuesta.archivos[ctx.indice];
  const info = el('div', { clase: 'mapa-info', texto: 'Pasa el puntero por un nodo para ver su tipo; haz clic para ir a la línea.' });
  const mapa = el('div', { clase: 'mapa' }, el('p', { clase: 'vacio-categoria', texto: 'Construyendo el árbol…' }));
  const caja = el('div', {},
    el('p', { texto: 'Así lee el motor tu código: cada franja es un nivel del árbol y cada rectángulo, una construcción del lenguaje. Las reglas buscan patrones en esta estructura, no en el texto.' }),
    el('div', { clase: 'leyenda' }, el('span', { clase: 'c-error', texto: 'Error' }), el('span', { clase: 'c-seguridad', texto: 'Seguridad' }), el('span', { clase: 'c-practica', texto: 'Mala práctica' })),
    mapa, info);
  ctx.motor.pedir('arbol', { codigo: informe.codigo, lenguaje: informe.lenguaje }).then((datos) => {
    mapa.replaceChildren(dibujar(datos, informe, ctx.respuesta.fichas, Math.max(mapa.clientWidth - 2, 320), ctx, info));
    if (datos.recortado) caja.append(el('p', { clase: 'nota', texto: `Es un árbol grande: se dibujan ${datos.total} nodos, hasta 12 niveles de profundidad.` }));
  }).catch((fallo) => mapa.replaceChildren(el('p', { clase: 'vacio-categoria', texto: fallo.message })));
  return caja;
}
