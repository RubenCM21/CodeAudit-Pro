// Editor: textarea transparente sobre el codigo coloreado, con numeros, marcas y barrido de analisis.
import { $, el, sinMovimiento } from './dom.js';
import { colorear } from './resaltado.js';

const PRIORIDAD = { error: 0, seguridad: 1, practica: 2, ia: 3 };

export function crearEditor({ alCambiar, alPulsarMarca }) {
  const caja = $('editor');
  const area = $('codigo');
  const fondo = $('coloreado');
  const numeros = $('numeros');
  let lenguaje = '';
  let marcas = new Map(); // linea -> categoria mas grave
  let pendiente = 0;
  let revelado = 0;

  function pintar() {
    pendiente = 0;
    const codigo = area.value;
    const lineas = colorear(codigo, lenguaje);
    const grande = lineas.length > 4000;
    caja.classList.toggle('sin-color', grande);
    const bloque = document.createDocumentFragment();
    const columna = document.createDocumentFragment();
    lineas.forEach((partes, i) => {
      const categoria = marcas.get(i + 1);
      const fila = el('span', { clase: categoria ? `linea marcada c-${categoria}` : 'linea' });
      if (!grande) for (const [clase, texto] of partes) fila.append(clase ? el('span', { clase, texto }) : texto);
      bloque.append(fila);
      columna.append(el('div', { clase: 'num' },
        categoria && el('button', {
          type: 'button', clase: `c-${categoria}`, tabindex: '-1',
          title: `Ver el hallazgo de la línea ${i + 1}`, 'aria-label': `Hallazgo en la línea ${i + 1}`,
          alClick: () => alPulsarMarca(i + 1),
        }), String(i + 1)));
    });
    fondo.replaceChildren(bloque);
    numeros.replaceChildren(columna, el('div', { clase: 'num' }));
    const total = codigo ? lineas.length - (codigo.endsWith('\n') ? 1 : 0) : 0;
    $('contador').textContent = `${total} ${total === 1 ? 'línea' : 'líneas'}`;
    sincronizar();
  }

  const programar = () => { if (!pendiente) pendiente = requestAnimationFrame(pintar); };

  function sincronizar() {
    numeros.scrollTop = area.scrollTop;
    fondo.parentElement.scrollTop = area.scrollTop;
    fondo.parentElement.scrollLeft = area.scrollLeft;
  }

  function posicion() {
    const antes = area.value.slice(0, area.selectionStart).split('\n');
    $('cursor').textContent = `Línea ${antes.length}, columna ${antes.at(-1).length + 1}`;
  }

  area.addEventListener('input', () => { marcas = new Map(); revelado++; programar(); alCambiar(area.value); });
  area.addEventListener('scroll', sincronizar);
  for (const evento of ['keyup', 'click']) area.addEventListener(evento, posicion);
  area.addEventListener('keydown', (e) => {
    if (e.key === 'Tab' && !e.shiftKey && !e.altKey && !e.ctrlKey) {
      e.preventDefault();
      area.setRangeText('    ', area.selectionStart, area.selectionEnd, 'end');
      area.dispatchEvent(new Event('input'));
    }
    if (e.key === 'Escape') area.blur(); // permite salir del editor con el teclado
  });

  return {
    get valor() { return area.value; },
    poner(codigo, nuevoLenguaje) {
      lenguaje = nuevoLenguaje || '';
      marcas = new Map();
      revelado++;
      area.value = codigo;
      area.scrollTop = 0;
      area.scrollLeft = 0;
      pintar();
    },
    lenguaje(nuevo) { lenguaje = nuevo || ''; programar(); },
    escanear(activo) { caja.classList.toggle('escaneando', activo && !sinMovimiento()); },
    /** hallazgos: [{linea, categoria}]. Con animacion, las lineas se encienden de arriba abajo. */
    marcar(hallazgos, animar = false) {
      const finales = new Map();
      for (const { linea, categoria } of hallazgos) {
        const actual = finales.get(linea);
        if (!actual || PRIORIDAD[categoria] < PRIORIDAD[actual]) finales.set(linea, categoria);
      }
      const turno = ++revelado;
      if (!animar || sinMovimiento() || finales.size === 0) {
        marcas = finales;
        pintar();
        return;
      }
      marcas = new Map();
      pintar();
      const orden = [...finales].sort((a, b) => a[0] - b[0]);
      const espera = Math.min(80, 900 / orden.length);
      orden.forEach(([linea, categoria], i) => setTimeout(() => {
        if (turno !== revelado) return;
        marcas.set(linea, categoria);
        const fila = fondo.children[linea - 1];
        if (fila) fila.className = `linea marcada c-${categoria}`;
        if (i === orden.length - 1) pintar();
      }, i * espera));
    },
    irA(linea) {
      const alto = 20;
      area.scrollTop = Math.max(0, (linea - 4) * alto);
      sincronizar();
      const fila = fondo.children[linea - 1];
      if (!fila) return;
      fila.classList.add('enfocada');
      setTimeout(() => fila.classList.remove('enfocada'), 1600);
      if (matchMedia('(max-width: 1080px)').matches) caja.scrollIntoView({ block: 'center' });
    },
  };
}
