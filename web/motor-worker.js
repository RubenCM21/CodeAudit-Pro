// Hilo del motor: Python (Pyodide) ejecuta las reglas y web-tree-sitter construye el arbol.
// El codigo de la persona se analiza como texto; nunca se ejecuta.
import { GRAMATICAS, serializar } from './analizador-sintactico.js';

const NPM = 'https://cdn.jsdelivr.net/npm/';
const ARBOL_VERSION = 'web-tree-sitter@0.25.10';
const PYODIDE = 'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/';

let Parser;
let Language;
let puente;
const analizadores = new Map();

const informar = (mensaje, clase = '') => postMessage({ tipo: 'registro', mensaje, clase });

async function analizador(lenguaje) {
  if (!analizadores.has(lenguaje)) {
    analizadores.set(lenguaje, (async () => {
      informar(`gramática ${lenguaje}: descargando`);
      const respuesta = await fetch(NPM + GRAMATICAS[lenguaje]);
      if (!respuesta.ok) throw new Error(`No se pudo descargar la gramática de ${lenguaje}.`);
      const idioma = await Language.load(new Uint8Array(await respuesta.arrayBuffer()));
      const parser = new Parser();
      parser.setLanguage(idioma);
      informar(`gramática ${lenguaje}: lista`, 'ok');
      return parser;
    })());
    analizadores.get(lenguaje).catch(() => analizadores.delete(lenguaje));
  }
  return analizadores.get(lenguaje);
}

const listos = new Map(); // analizadores ya resueltos, para llamarlos de forma sincrona desde Python

async function preparar(lenguajes) {
  for (const lenguaje of lenguajes) {
    if (GRAMATICAS[lenguaje] && !listos.has(lenguaje)) listos.set(lenguaje, await analizador(lenguaje));
  }
}

function parsear(codigo, lenguaje) {
  const parser = listos.get(lenguaje);
  if (!parser) throw new Error(`Falta la gramática de ${lenguaje}.`);
  const arbol = parser.parse(codigo);
  const datos = JSON.stringify(serializar(arbol));
  arbol.delete();
  return datos;
}

async function iniciar() {
  informar('analizador sintáctico: tree-sitter');
  const modulo = await import(`${NPM}${ARBOL_VERSION}/tree-sitter.js`);
  ({ Parser, Language } = modulo);
  await Parser.init({ locateFile: (nombre) => `${NPM}${ARBOL_VERSION}/${nombre}` });
  informar('analizador sintáctico listo', 'ok');

  informar('intérprete: Pyodide 0.27.7 (Python en WebAssembly)');
  const { loadPyodide } = await import(`${PYODIDE}pyodide.mjs`);
  const python = await loadPyodide({ indexURL: PYODIDE });
  informar('intérprete listo', 'ok');

  const base = new URL('../motor/', import.meta.url);
  const manifiesto = await (await fetch(new URL('manifiesto.json', base), { cache: 'no-cache' })).json();
  const escribir = (ruta, texto) => {
    python.FS.mkdirTree(`/motor/${ruta}`.split('/').slice(0, -1).join('/'));
    python.FS.writeFile(`/motor/${ruta}`, texto);
  };
  for (const [ruta, texto] of Object.entries(manifiesto.paquetes)) escribir(ruta, texto);
  await Promise.all(manifiesto.archivos.map(async (ruta) => {
    const respuesta = await fetch(new URL(ruta, base), { cache: 'no-cache' });
    if (!respuesta.ok) throw new Error(`Falta un archivo del motor: ${ruta}`);
    escribir(ruta, await respuesta.text());
  }));
  python.registerJsModule('analizador_js', { parsear });
  python.runPython(`
import sys
sys.path.insert(0, "/motor")
from codeaudit.presentacion import puente
import analizador_js
puente.configurar(analizador_js.parsear)
`);
  puente = python.globals.get('puente');
  const reglas = puente.total_reglas();
  informar(`motor de auditoría: ${reglas} reglas cargadas`, 'ok');
  informar('listo. Las gramáticas se cargan según el lenguaje', 'ok');
  return { reglas };
}

const arranque = iniciar();
arranque.then(
  (datos) => postMessage({ tipo: 'listo', datos }),
  (fallo) => postMessage({ tipo: 'fallo', mensaje: String(fallo?.message || fallo) }),
);

function llamar(accion, datos) {
  const respuesta = JSON.parse(puente.ejecutar(accion, JSON.stringify(datos)));
  if (!respuesta.ok) throw new Error(respuesta.error);
  return respuesta.datos;
}

// Arbol compacto para el mapa: solo nodos con nombre, por niveles, con un tope.
function arbolCompacto(codigo, lenguaje, limite = 700) {
  const arbol = listos.get(lenguaje).parse(codigo);
  const dato = (n) => ({ t: n.type, a: n.startPosition.row + 1, b: n.endPosition.row + 1, e: n.type === 'ERROR' || n.isMissing, h: [] });
  const raiz = dato(arbol.rootNode);
  const cola = [[arbol.rootNode, raiz, 0]];
  let total = 1;
  let recortado = false;
  while (cola.length) {
    const [nodo, destino, nivel] = cola.shift();
    for (let i = 0; i < nodo.namedChildCount; i++) {
      if (total >= limite || nivel >= 11) { recortado = true; break; }
      const hijo = nodo.namedChild(i);
      const copia = dato(hijo);
      destino.h.push(copia);
      cola.push([hijo, copia, nivel + 1]);
      total++;
    }
  }
  arbol.delete();
  return { raiz, total, recortado };
}

onmessage = async ({ data }) => {
  const { id, accion, datos } = data;
  try {
    await arranque;
    let resultado;
    if (accion === 'arbol') {
      await preparar([datos.lenguaje]);
      resultado = arbolCompacto(datos.codigo, datos.lenguaje);
    } else {
      if (['analizar', 'optimizar', 'comparar'].includes(accion)) await preparar(llamar('lenguajes', datos));
      resultado = llamar(accion, datos);
    }
    postMessage({ tipo: 'respuesta', id, datos: resultado });
  } catch (fallo) {
    postMessage({ tipo: 'respuesta', id, error: String(fallo?.message || fallo).split('\n').slice(-2).join(' ').trim() });
  }
};
