// Arranque de la pagina: estado, navegacion, entrada de archivos y analisis.
import { $, el, avisar, confirmar, poner, sinMovimiento } from './dom.js';
import { crearEditor } from './editor.js';
import { compilarLocal, crearMotor, estadoLocal } from './motor.js';
import { categoriaDe, pintarInforme } from './resultados.js';
import { tablaDiferencias } from './diferencias.js';
import { paginaCatalogo, paginaMetodo } from './paginas.js';
import { panelApi, panelPrompts } from './ia/panel.js';
import { iniciarFondo } from './fondo.js';

const MAX_ARCHIVOS = 40;
const estado = {
  archivos: [{ ruta: 'codigo', codigo: '' }],
  activo: 0,
  respuesta: null,
  omitidosZip: [],
  decisiones: new Map(),
  excluidos: new Map(),
  historial: [],
  local: null,
  motorListo: false,
  ocupado: false,
  pestana: 'ia',
};

const inicio = performance.now();
const motor = crearMotor({
  alRegistrar: registrar,
  alListo: ({ reglas }) => {
    estado.motorListo = true;
    $('led').classList.add('listo');
    $('estadoTexto').textContent = `Motor listo: ${reglas} reglas`;
    $('analizar').disabled = false;
    $('analizar').textContent = 'Analizar código';
  },
  alFallar: (mensaje) => {
    registrar(mensaje, 'mal');
    $('led').classList.add('fallo');
    $('estadoTexto').textContent = 'El motor no pudo iniciar';
    $('analizar').textContent = 'Motor no disponible';
    mostrarError(`No se pudo cargar el motor: ${mensaje} Revisa tu conexión (la primera carga descarga Pyodide y tree-sitter) y recarga la página.`);
  },
});

function registrar(mensaje, clase = '') {
  const segundos = ((performance.now() - inicio) / 1000).toFixed(1);
  $('registro').append(el('li', { clase }, el('time', { texto: `${segundos}s` }), el('span', { texto: mensaje })));
  $('registro').scrollTop = $('registro').scrollHeight;
}

const editor = crearEditor({
  alCambiar: (codigo) => {
    const archivo = estado.archivos[estado.activo];
    archivo.codigo = codigo;
    programarDeteccion();
    marcarDesactualizado();
  },
  alPulsarMarca: (linea) => {
    if (vistaActual() !== 'motor') location.hash = 'motor';
    const informe = informeActivo();
    const hallazgo = informe?.hallazgos.find((h) => h.linea === linea);
    if (!hallazgo) return;
    const tipo = estado.respuesta.fichas[hallazgo.regla].tipo;
    ctx.abrirPestana?.(tipo === 'practica' ? 'practicas' : 'errores');
    const tarjeta = $(`hallazgo-${hallazgo.id}`);
    if (!tarjeta) return;
    tarjeta.hidden = false;
    tarjeta.open = true;
    tarjeta.classList.add('enfocado');
    setTimeout(() => tarjeta.classList.remove('enfocado'), 1800);
    tarjeta.scrollIntoView({ block: 'center' });
  },
});

// --- Archivos ----------------------------------------------------------------

const activo = () => estado.archivos[estado.activo];
const lenguajeElegido = () => $('lenguaje').value;

let esperaDeteccion;
function programarDeteccion() {
  clearTimeout(esperaDeteccion);
  esperaDeteccion = setTimeout(async () => {
    if (!estado.motorListo) return;
    const archivo = activo();
    const { lenguaje } = await motor.pedir('detectar', { ruta: archivo.ruta, codigo: archivo.codigo.slice(0, 20000) });
    if (archivo === activo()) editor.lenguaje(lenguajeElegido() || lenguaje);
  }, 350);
}

function pintarPestanasArchivo() {
  const barra = $('pestanasArchivo');
  barra.hidden = estado.archivos.length < 2 && estado.archivos[0].ruta === 'codigo';
  barra.replaceChildren(...estado.archivos.map((a, i) => el('button', {
    type: 'button', role: 'tab', 'aria-selected': String(i === estado.activo), title: a.ruta, texto: a.ruta, alClick: () => seleccionar(i),
  })));
}

function indiceDelInforme(ruta) {
  return estado.respuesta ? estado.respuesta.archivos.findIndex((a) => a.ruta === ruta) : -1;
}
function informeActivo() {
  const i = indiceDelInforme(activo().ruta);
  return i < 0 ? null : estado.respuesta.archivos[i];
}

function seleccionar(i) {
  estado.activo = i;
  editor.poner(activo().codigo, lenguajeElegido() || informeActivo()?.lenguaje || '');
  pintarPestanasArchivo();
  programarDeteccion();
  mostrarInforme();
  marcarEditor(false);
}

function cargar(archivos) {
  estado.archivos = archivos.length ? archivos : [{ ruta: 'codigo', codigo: '' }];
  estado.respuesta = null;
  estado.excluidos.clear();
  estado.decisiones.clear();
  estado.historial = [];
  $('deshacer').disabled = true;
  $('error').hidden = true;
  seleccionar(0);
}

const aBase64 = (buffer) => {
  const bytes = new Uint8Array(buffer);
  let binario = '';
  for (let i = 0; i < bytes.length; i += 0x8000) binario += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binario);
};

async function abrirArchivos(lista) {
  const archivos = [...lista];
  if (!archivos.length) return;
  try {
    estado.omitidosZip = [];
    if (archivos.length === 1 && archivos[0].name.toLowerCase().endsWith('.zip')) {
      if (!estado.motorListo) throw new Error('Espera a que el motor termine de cargar para abrir un ZIP.');
      if (archivos[0].size > 4_000_000) throw new Error('El ZIP supera 4 MB.');
      const proyecto = await motor.pedir('desempaquetar', { zip: aBase64(await archivos[0].arrayBuffer()) });
      estado.omitidosZip = proyecto.omitidos;
      cargar(proyecto.archivos);
      avisar(`${proyecto.archivos.length} archivos abiertos del ZIP.`);
      return;
    }
    if (archivos.length > MAX_ARCHIVOS) throw new Error(`Abre como máximo ${MAX_ARCHIVOS} archivos.`);
    if (archivos.reduce((s, a) => s + a.size, 0) > 2_000_000) throw new Error('Los archivos suman más de 2 MB.');
    const leidos = await Promise.all(archivos.map(async (a) => ({ ruta: a.name, codigo: (await a.text()).replace(/\r\n?/g, '\n') })));
    if (leidos.some((a) => a.codigo.includes('\u0000'))) throw new Error('Uno de los archivos no es de texto.');
    cargar(leidos);
  } catch (fallo) {
    mostrarError(fallo.message);
  }
}

// --- Analisis ----------------------------------------------------------------

function mostrarError(mensaje) {
  $('error').textContent = mensaje;
  $('error').hidden = false;
}

const contexto = () => ({ enfoque: $('enfoque').value, tipo: $('tipoProyecto').value, criterios: $('criterios').value.trim() });

function solicitudActual() {
  const elegido = lenguajeElegido();
  return {
    archivos: estado.archivos.map((a, i) => ({ ruta: a.ruta, codigo: a.codigo, lenguaje: i === estado.activo && elegido ? elegido : undefined })),
    contexto: contexto(),
  };
}

async function analizar() {
  if (!estado.motorListo || estado.ocupado) return null;
  $('error').hidden = true;
  if (estado.archivos.every((a) => !a.codigo.trim())) {
    mostrarError('Pega código, abre un archivo o elige un ejemplo antes de analizar.');
    return null;
  }
  estado.ocupado = true;
  const boton = $('analizar');
  boton.disabled = true;
  boton.textContent = 'Analizando…';
  editor.escanear(true);
  const comienzo = performance.now();
  try {
    const solicitud = solicitudActual();
    if (estado.local) solicitud.externos = await compilarLocal(solicitud.archivos).catch(() => ({}));
    const respuesta = await motor.pedir('analizar', solicitud);
    respuesta.omitidos.push(...estado.omitidosZip);
    // Un barrido completo como minimo, para que se vea que lineas se revisaron.
    if (!sinMovimiento()) await new Promise((r) => setTimeout(r, Math.max(0, 700 - (performance.now() - comienzo))));
    if (!respuesta.archivos.length) {
      throw new Error(respuesta.omitidos.map((o) => (o.ruta === 'codigo' ? o.motivo.replace(/^./, (c) => c.toUpperCase()) : `${o.ruta}: ${o.motivo}`)).join('; '));
    }
    estado.respuesta = respuesta;
    estado.excluidos.clear();
    estado.analizado = JSON.stringify(solicitud.archivos.map((a) => a.codigo));
    document.body.classList.add('compacta');
    if (indiceDelInforme(activo().ruta) < 0) seleccionar(estado.archivos.findIndex((a) => a.ruta === respuesta.archivos[0].ruta));
    editor.lenguaje(informeActivo().lenguaje);
    mostrarInforme();
    marcarEditor(true);
    registrar(`análisis: ${respuesta.resumen.lineas} líneas en ${((performance.now() - comienzo) / 1000).toFixed(2)} s`, 'ok');
    return respuesta;
  } catch (fallo) {
    mostrarError(fallo.message);
    return null;
  } finally {
    editor.escanear(false);
    estado.ocupado = false;
    boton.disabled = false;
    boton.textContent = estado.respuesta ? 'Volver a analizar' : 'Analizar código';
  }
}

function marcarEditor(animar) {
  const informe = informeActivo();
  if (!informe || informe.codigo !== activo().codigo) return;
  editor.marcar(informe.hallazgos.map((h) => ({ linea: h.linea, categoria: categoriaDe(estado.respuesta.fichas[h.regla].tipo) })), animar);
}

function marcarDesactualizado() {
  const informe = informeActivo();
  const aviso = $('desactualizado');
  if (!informe || informe.codigo === activo().codigo) {
    aviso?.remove();
    return;
  }
  if (!aviso) $('informe').prepend(el('p', { clase: 'nota', id: 'desactualizado', texto: 'El código cambió: vuelve a analizar para actualizar el diagnóstico.' }));
}

const ctx = {
  motor,
  decisiones: estado.decisiones,
  excluidos(ruta) {
    if (!estado.excluidos.has(ruta)) estado.excluidos.set(ruta, new Set());
    return estado.excluidos.get(ruta);
  },
  recordarPestana(id) { estado.pestana = id; },
  irA(linea) { editor.irA(linea); },
  async reoptimizar(informe, excluidos) {
    try {
      informe.optimizacion = await motor.pedir('optimizar', { ruta: informe.ruta, codigo: informe.codigo, lenguaje: informe.lenguaje, contexto: contexto(), excluidos: [...excluidos] });
    } catch (fallo) {
      avisar(fallo.message);
    }
  },
  async aplicar(informe, codigo, filas) {
    const i = estado.archivos.findIndex((a) => a.ruta === informe.ruta);
    if (i < 0) return;
    if (estado.archivos[i].codigo !== informe.codigo) {
      avisar('El código cambió desde el análisis. Vuelve a analizar antes de aplicar.');
      return;
    }
    const aceptado = await confirmar('Aplicar las correcciones al editor',
      el('div', {}, el('p', { texto: 'En rojo lo que se quita y en verde lo que se agrega. Podrás deshacerlo.' }), tablaDiferencias(filas)));
    if (!aceptado) return;
    reemplazar(i, codigo);
    avisar('Correcciones aplicadas. Vuelve a analizar para ver el resultado.');
  },
  async compilar(informe, codigo, destino) {
    destino.replaceChildren(el('p', { texto: 'Compilando en tu equipo…' }));
    try {
      const externos = await compilarLocal([{ ruta: informe.ruta, codigo, lenguaje: informe.lenguaje }]);
      const { hallazgos = [], avisos = [] } = externos[informe.ruta] || {};
      poner(destino, el('p', { clase: 'nota', texto: hallazgos.length ? hallazgos.map((h) => `${h.origen}, línea ${h.linea}: ${h.mensaje}`).join(' | ') : 'La herramienta del lenguaje no informó problemas.' }),
        avisos.map((a) => el('p', { clase: 'nota', texto: a })));
    } catch (fallo) {
      destino.replaceChildren(el('p', { clase: 'nota', texto: fallo.message }));
    }
  },
};

function reemplazar(i, codigo) {
  estado.historial.push({ ruta: estado.archivos[i].ruta, codigo: estado.archivos[i].codigo });
  $('deshacer').disabled = false;
  estado.archivos[i].codigo = codigo;
  if (i !== estado.activo) seleccionar(i);
  else editor.poner(codigo, informeActivo()?.lenguaje || lenguajeElegido());
  marcarDesactualizado();
}

function mostrarInforme() {
  const indice = indiceDelInforme(activo().ruta);
  $('vacio').hidden = indice >= 0;
  $('informe').hidden = indice < 0;
  if (indice < 0) {
    $('informe').replaceChildren();
    return;
  }
  Object.assign(ctx, { respuesta: estado.respuesta, indice, pestana: estado.pestana, local: estado.local });
  pintarInforme($('informe'), ctx);
  marcarDesactualizado();
}

// --- Navegacion --------------------------------------------------------------

const VISTAS = ['motor', 'prompts', 'api', 'catalogo', 'metodo'];
const vistaActual = () => (VISTAS.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'motor');

// Lo que las modalidades con IA necesitan del resto de la pagina.
const puenteIA = {
  motor,
  archivo: () => ({ ...activo(), lenguaje: lenguajeElegido() || informeActivo()?.lenguaje || '' }),
  contexto,
  informe: () => {
    const informe = informeActivo();
    return informe && informe.codigo === activo().codigo ? { informe, fichas: estado.respuesta.fichas } : null;
  },
  analizar,
  aplicar: (codigo) => { reemplazar(estado.activo, codigo); avisar('Código del modelo aplicado al editor. Vuelve a analizarlo.'); },
  motorListo: () => estado.motorListo,
};

function navegar() {
  const vista = vistaActual();
  for (const enlace of document.querySelectorAll('.navegacion a')) {
    if (enlace.dataset.vista === vista) enlace.setAttribute('aria-current', 'page');
    else enlace.removeAttribute('aria-current');
  }
  const banco = ['motor', 'prompts', 'api'].includes(vista);
  $('banco').hidden = !banco;
  $('portada').hidden = vista !== 'motor';
  $('paginaCatalogo').hidden = vista !== 'catalogo';
  $('paginaMetodo').hidden = vista !== 'metodo';
  for (const panel of document.querySelectorAll('.vista')) panel.hidden = panel.dataset.panel !== vista;
  if (vista === 'prompts') panelPrompts(document.querySelector('[data-panel="prompts"]'), puenteIA);
  if (vista === 'api') panelApi(document.querySelector('[data-panel="api"]'), puenteIA);
  if (vista === 'catalogo') paginaCatalogo($('paginaCatalogo'), motor);
  if (vista === 'metodo') paginaMetodo($('paginaMetodo'));
  window.scrollTo({ top: 0, behavior: 'instant' });
}

// --- Eventos -----------------------------------------------------------------

$('analizar').addEventListener('click', analizar);
document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !$('banco').hidden) {
    e.preventDefault();
    analizar().then((r) => { if (r && vistaActual() !== 'motor') location.hash = 'motor'; });
  }
});
$('subir').addEventListener('change', (e) => { abrirArchivos(e.target.files); e.target.value = ''; });
for (const evento of ['dragover', 'drop']) {
  $('editor').addEventListener(evento, (e) => {
    if (!e.dataTransfer?.types.includes('Files')) return;
    e.preventDefault();
    if (evento === 'drop') abrirArchivos(e.dataTransfer.files);
  });
}
$('lenguaje').addEventListener('change', () => { editor.lenguaje(lenguajeElegido()); programarDeteccion(); });
$('limpiar').addEventListener('click', () => {
  $('ejemplos').value = '';
  $('lenguaje').value = '';
  estado.omitidosZip = [];
  document.body.classList.remove('compacta');
  cargar([]);
});
$('deshacer').addEventListener('click', () => {
  const previo = estado.historial.pop();
  if (!previo) return;
  const i = estado.archivos.findIndex((a) => a.ruta === previo.ruta);
  estado.archivos[i].codigo = previo.codigo;
  seleccionar(i);
  $('deshacer').disabled = estado.historial.length === 0;
  avisar('Cambio deshecho.');
});

let ejemplos = [];
fetch('datos/ejemplos.json').then((r) => r.json()).then((datos) => {
  ejemplos = datos.ejemplos;
  $('ejemplos').append(...ejemplos.map((e, i) => el('option', { value: i, texto: e.nombre })));
}).catch(() => { $('ejemplos').disabled = true; });
$('ejemplos').addEventListener('change', (e) => {
  const elegido = ejemplos[e.target.value];
  if (!elegido) return;
  estado.omitidosZip = [];
  $('lenguaje').value = '';
  cargar([{ ruta: elegido.ruta, codigo: elegido.codigo }]);
});

estadoLocal().then((local) => {
  if (!local) return;
  estado.local = local;
  $('modoLocal').textContent = `Modo local: ${local.herramientas.join(', ') || 'sin compiladores'}`;
  registrar(`servidor local: ${local.herramientas.join(', ') || 'sin compiladores'}`, 'ok');
});

window.addEventListener('hashchange', navegar);
editor.poner('', '');
navegar();
iniciarFondo($('fondoPortada'));
