// Diferencias en una sola columna (lo que se quita y debajo lo que se agrega): cabe en paneles estrechos.
import { el } from './dom.js';

const fila = (clase, na, nb, marca, texto) => el('tr', { clase },
  el('td', { clase: 'n', texto: na ?? '' }),
  el('td', { clase: 'n', texto: nb ?? '' }),
  el('td', { clase: 'm', texto: marca }),
  el('td', { clase: 't', texto }));

export function tablaDiferencias(filas) {
  if (!filas.length) return el('p', { clase: 'vacio-categoria', texto: 'Las dos versiones son iguales.' });
  const cuerpo = el('tbody');
  let quitadas = [];
  let puestas = [];
  const volcar = () => {
    cuerpo.append(...quitadas, ...puestas);
    quitadas = [];
    puestas = [];
  };
  for (const [tipo, na, ta, nb, tb] of filas) {
    if (tipo === 'cambio') {
      if (na !== null) quitadas.push(fila('quita', na, null, '−', ta));
      if (nb !== null) puestas.push(fila('pone', null, nb, '+', tb));
      continue;
    }
    volcar();
    cuerpo.append(tipo === 'salto'
      ? el('tr', { clase: 'salto' }, el('td', { colspan: 4, texto: '⋯ líneas sin cambios ⋯' }))
      : fila('', na, nb, '', ta));
  }
  volcar();
  return el('div', { clase: 'diff', tabindex: '0', 'aria-label': 'Diferencias: líneas quitadas y agregadas' },
    el('table', {}, cuerpo));
}
