// Construccion de nodos sin innerHTML: el codigo analizado es dato no confiable.
export const $ = (id) => document.getElementById(id);

export function el(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) {
    if (valor === null || valor === undefined || valor === false) continue;
    if (clave === 'clase') nodo.className = valor;
    else if (clave === 'texto') nodo.textContent = valor;
    else if (clave.startsWith('al') && typeof valor === 'function') nodo.addEventListener(clave.slice(2).toLowerCase(), valor);
    else if (clave === 'datos') Object.assign(nodo.dataset, valor);
    else nodo.setAttribute(clave, valor === true ? '' : valor);
  }
  agregar(nodo, hijos);
  return nodo;
}

export function agregar(nodo, hijos) {
  for (const hijo of hijos.flat(Infinity)) {
    if (hijo === null || hijo === undefined || hijo === false) continue;
    nodo.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
  }
  return nodo;
}

/** Reemplaza el contenido; como replaceChildren, pero admite listas y condiciones falsas. */
export function poner(nodo, ...hijos) {
  nodo.replaceChildren();
  return agregar(nodo, hijos);
}

export function svg(etiqueta, atributos = {}) {
  const nodo = document.createElementNS('http://www.w3.org/2000/svg', etiqueta);
  for (const [clave, valor] of Object.entries(atributos)) nodo.setAttribute(clave, valor);
  return nodo;
}

let temporizador;
export function avisar(mensaje) {
  const caja = $('tostada');
  caja.textContent = mensaje;
  caja.hidden = false;
  clearTimeout(temporizador);
  temporizador = setTimeout(() => { caja.hidden = true; }, 3800);
}

export async function copiar(texto, mensaje = 'Copiado al portapapeles.') {
  try {
    await navigator.clipboard.writeText(texto);
    avisar(mensaje);
  } catch {
    avisar('El navegador no permitió copiar. Selecciona el texto y cópialo.');
  }
}

export function descargar(nombre, contenido, tipo = 'text/plain') {
  const url = URL.createObjectURL(new Blob([contenido], { type: `${tipo};charset=utf-8` }));
  const enlace = el('a', { href: url, download: nombre });
  document.body.append(enlace);
  enlace.click();
  enlace.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Pide confirmacion en un dialogo. Devuelve true si la persona acepta. */
export function confirmar(titulo, cuerpo, aceptar = 'Aplicar') {
  const dialogo = $('dialogo');
  $('dialogoTitulo').textContent = titulo;
  $('dialogoCuerpo').replaceChildren(cuerpo);
  $('dialogoAceptar').textContent = aceptar;
  dialogo.showModal();
  return new Promise((resolver) => {
    const cerrar = (valor) => () => {
      $('dialogoAceptar').onclick = null;
      $('dialogoCancelar').onclick = null;
      dialogo.onclose = null;
      if (dialogo.open) dialogo.close();
      resolver(valor);
    };
    $('dialogoAceptar').onclick = cerrar(true);
    $('dialogoCancelar').onclick = cerrar(false);
    dialogo.onclose = cerrar(false);
  });
}

export const sinMovimiento = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
