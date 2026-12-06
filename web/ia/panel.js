// Modalidades 2 (prompts para cualquier chat) y 3 (revision hibrida con API).
import { el, copiar, descargar, avisar, confirmar, poner } from '../dom.js';
import { tablaDiferencias } from '../diferencias.js';
import { TIPOS_PROMPT, promptHibrido, promptIndependiente } from './prompts.js';
import { baseDelMotor, conciliar, extraerJson, normalizar } from './contrato.js';
import { ocultarSecretos } from './secretos.js';
import { PROVEEDORES, consultar, listarModelos } from './proveedores.js';

const opciones = (pares) => pares.map(([valor, texto]) => el('option', { value: valor, texto }));
const rotulo = (texto, control, clase = '') => el('label', { clase }, texto, control);
const estadoIA = () => {
  const nodo = el('p', { clase: 'estado-ia', role: 'status' });
  nodo.decir = (mensaje, mal = false) => { nodo.textContent = mensaje; nodo.classList.toggle('mal', mal); };
  return nodo;
};

// --- Presentacion de la respuesta de un modelo ---------------------------------

function items(titulo, lista) {
  return [el('h3', { texto: `${titulo} (${lista.length})` }),
    lista.length ? lista.map((x) => el('article', { clase: 'senal' },
      el('header', {}, el('b', { texto: `${x.linea ? `Línea ${x.linea}: ` : ''}${x.titulo || x.evidencia}` }),
        x.gravedad && el('span', { clase: 'puntos', texto: `gravedad ${x.gravedad}` })),
      x.titulo && x.evidencia && el('p', { clase: 'valor', texto: x.evidencia }),
      el('p', { clase: x.verificada ? 'verificado' : 'sin-verificar', texto: x.verificada ? 'El texto citado existe en esa línea.' : 'La cita no coincide con el código: compruébalo antes de creerlo.' }),
      x.explicacion && el('p', { texto: x.explicacion }),
      x.sugerencia && el('p', {}, el('span', { texto: 'Propuesta: ' }), x.sugerencia),
      x.regla && el('p', {}, el('span', { texto: 'Referencia declarada: ' }), x.regla)))
      : el('p', { clase: 'vacio-categoria', texto: 'El modelo no informó nada en esta categoría. No garantiza que no exista.' })];
}

function matriz(c) {
  if (!c) return el('p', { clase: 'nota', texto: 'Para comparar con el motor local, analiza este mismo código en el motor autónomo.' });
  const dato = (n, texto) => el('div', { clase: 'metrica' }, el('b', { texto: n }), el('span', { texto }));
  return [el('h3', { texto: 'Concordancia entre el motor y el modelo' }),
    el('div', { clase: 'matriz' }, dato(c.confirmado, 'confirmados'), dato(c.cuestionado, 'cuestionados'), dato(c.incierto, 'inciertos'),
      dato(c.sinRespuesta, 'sin respuesta'), dato(c.noEnviados, 'no enviados'), dato(c.nuevos.length, 'novedades con cita válida')),
    c.detalle.length > 0 && el('div', { clase: 'tabla' }, el('table', {},
      el('thead', {}, el('tr', {}, ['Hallazgo del motor', 'Dictamen', 'Explicación del modelo'].map((t) => el('th', { texto: t })))),
      el('tbody', {}, c.detalle.map((d) => el('tr', {}, el('td', { texto: `línea ${d.linea}: ${d.titulo}` }), el('td', { texto: d.dictamen }), el('td', { texto: d.explicacion })))))),
    c.nuevos.length > 0 && items('Novedades del modelo, pendientes de revisión', c.nuevos.map((n) => ({ ...n, verificada: true }))),
    el('p', { clase: 'nota', texto: 'Que dos herramientas coincidan no demuestra que tengan razón.' })];
}

/** Vuelve a analizar con el motor local lo que propone el modelo. */
function verificacionLocal(puente, original, revision) {
  const destino = el('div', {}, el('p', { texto: 'Analizando la propuesta con el motor local…' }));
  puente.motor.pedir('comparar', { ruta: original.ruta, lenguaje: original.lenguaje || undefined, antes: original.codigo, despues: revision.borrador })
    .then((v) => {
      poner(destino,
        el('div', { clase: 'antes-despues' },
          el('div', {}, el('b', { texto: v.antes.puntaje.general }), el('small', { texto: 'índice del original' })),
          el('span', { clase: 'flecha' }),
          el('div', {}, el('b', { texto: v.despues.puntaje.general }), el('small', { texto: 'índice de la propuesta' })),
          el('p', { texto: `El motor ve resueltos ${v.resueltos.length} hallazgos e introducidos ${v.introducidos.length}.` })),
        v.rompe_sintaxis && el('p', { clase: 'aviso-error', texto: 'La propuesta tiene un error de sintaxis que el original no tenía. No la apliques.' }),
        v.introducidos.length > 0 && el('p', { clase: 'nota', texto: `Hallazgos nuevos en la propuesta: ${[...new Set(v.introducidos)].join(', ')}.` }),
        tablaDiferencias(v.filas));
    })
    .catch((fallo) => destino.replaceChildren(el('p', { clase: 'nota', texto: `No se pudo verificar con el motor local: ${fallo.message}` })));
  return destino;
}

function mostrarRevision(destino, puente, original, revision, concordancia, procedencia) {
  const propuesta = revision.borrador ? [
    el('p', { texto: `Borrador: ${revision.origen}. Revísalo y pruébalo; nada se aplica sin tu permiso.` }),
    verificacionLocal(puente, original, revision),
    el('div', { clase: 'botones' },
      el('button', { type: 'button', clase: 'boton boton-principal', texto: 'Aplicar al editor', alClick: async () => {
        const si = await confirmar('Aplicar la propuesta del modelo', el('p', { texto: 'Reemplazará el contenido del editor. Podrás deshacerlo con "Deshacer cambio".' }));
        if (si) puente.aplicar(revision.borrador);
      } }),
      el('button', { type: 'button', clase: 'boton', texto: 'Copiar', alClick: () => copiar(revision.borrador, 'Borrador copiado.') }),
      el('button', { type: 'button', clase: 'boton', texto: 'Descargar', alClick: () => descargar(`propuesta_${original.ruta.split('/').pop()}`, revision.borrador) }))]
    : el('p', { clase: 'vacio-categoria', texto: 'El modelo no entregó un archivo completo ni parches que coincidan con tu código.' });

  destino.replaceChildren(el('div', { clase: 'resultado-ia' },
    el('p', { clase: 'nota', texto: procedencia }),
    el('h3', { texto: '1. Autoría con IA' }),
    el('div', { clase: 'veredicto' }, el('h3', { texto: revision.ia.conclusion }), el('p', { texto: revision.ia.advertencia })),
    revision.ia.senales.map((s) => el('article', { clase: 'senal' },
      el('header', {}, el('b', { texto: s.linea ? `Línea ${s.linea}` : 'Señal' }), el('span', { clase: 'valor', texto: s.evidencia })),
      el('p', { texto: s.explicacion }), s.sugerencia && el('p', {}, el('span', { texto: 'Mejora: ' }), s.sugerencia))),
    revision.ia.preguntas.length > 0 && el('ul', {}, revision.ia.preguntas.map((p) => el('li', { texto: p }))),
    items('2. Errores y riesgos', revision.errores),
    items('3. Malas prácticas', revision.practicas),
    el('h3', { texto: 'Código corregido y optimizado' }), propuesta,
    revision.rechazados.length > 0 && el('p', { clase: 'nota', texto: `${revision.rechazados.length} parches descartados porque no coinciden con tu código.` }),
    revision.pruebas.length > 0 && [el('h3', { texto: 'Pruebas que conviene hacer' }), el('ul', {}, revision.pruebas.map((p) => el('li', { texto: p })))],
    revision.conclusion && [el('h3', { texto: 'Conclusión del modelo' }), el('p', { texto: revision.conclusion })],
    matriz(concordancia)));
}

// --- Modalidad 2: prompts ------------------------------------------------------

export function panelPrompts(destino, puente) {
  if (destino.firstChild) return;
  const tipo = el('select', {}, opciones(Object.entries(TIPOS_PROMPT)));
  const salida = el('textarea', { clase: 'salida-prompt', readonly: true, rows: 12, 'aria-label': 'Prompt generado', placeholder: 'El prompt aparecerá aquí.' });
  const estado = estadoIA();
  const respuesta = el('textarea', { clase: 'salida-prompt', rows: 7, 'aria-label': 'Respuesta JSON del chat', placeholder: 'Pega aquí el JSON que devolvió el chat.' });
  const resultado = el('div');

  const generar = () => {
    try {
      const a = puente.archivo();
      const { texto, cantidad } = ocultarSecretos(a.codigo);
      salida.value = promptIndependiente(tipo.value, texto, a.lenguaje, puente.contexto());
      estado.decir(`${salida.value.length.toLocaleString('es-PE')} caracteres.${cantidad ? ` Se ocultaron ${cantidad} posibles secretos.` : ''} Revísalo antes de pegarlo en un servicio externo.`);
      return true;
    } catch (fallo) {
      salida.value = '';
      estado.decir(fallo.message, true);
      return false;
    }
  };

  const evaluar = () => {
    try {
      const a = puente.archivo();
      if (!a.codigo.trim()) throw new Error('Deja en el editor el mismo código que enviaste al chat.');
      const oculto = ocultarSecretos(a.codigo);
      const objeto = oculto.reponer(extraerJson(respuesta.value));
      const revision = normalizar(objeto, a.codigo);
      const local = puente.informe();
      const concordancia = local ? conciliar(objeto, baseDelMotor(local.informe, local.fichas), a.codigo) : null;
      mostrarRevision(resultado, puente, a, revision, concordancia, 'Respuesta pegada desde un chat externo: el modelo usado no se puede comprobar.');
      estado.decir('Respuesta cargada.');
    } catch (fallo) {
      estado.decir(fallo.message, true);
    }
  };

  destino.append(
    el('h2', { texto: 'Prompts preparados' }),
    el('p', { texto: 'Para usar el chat de IA que prefieras, sin clave de API. El prompt pide una auditoría autónoma, con líneas citadas, y no incluye lo que encontró el motor: así sirve como segunda opinión.' }),
    rotulo('Qué revisar', tipo),
    el('div', { clase: 'botones' },
      el('button', { type: 'button', clase: 'boton boton-principal', texto: 'Generar prompt', alClick: generar }),
      el('button', { type: 'button', clase: 'boton', texto: 'Copiar', alClick: () => (salida.value || generar()) && salida.value && copiar(salida.value, 'Prompt copiado.') }),
      el('button', { type: 'button', clase: 'boton', texto: 'Descargar', alClick: () => (salida.value || generar()) && salida.value && descargar('prompt-codeaudit.txt', salida.value) })),
    salida, estado,
    el('h3', { texto: 'Contrasta la respuesta' }),
    el('p', { texto: 'Pega el JSON. Se comprueba cada cita contra tu código y, si ya usaste el motor autónomo, se comparan ambos.' }),
    respuesta,
    el('div', { clase: 'botones' }, el('button', { type: 'button', clase: 'boton boton-principal', texto: 'Contrastar respuesta', alClick: evaluar })),
    resultado);
}

// --- Modalidad 3: hibrida con API ----------------------------------------------

export function panelApi(destino, puente) {
  if (destino.firstChild) return;
  const proveedor = el('select', {}, opciones(Object.entries(PROVEEDORES).map(([k, v]) => [k, v.nombre])));
  const clave = el('input', { type: 'password', autocomplete: 'off', placeholder: 'Solo se usa en esta pestaña' });
  const modelo = el('input', { type: 'text', list: 'listaModelos', value: PROVEEDORES.gemini.modelo });
  const modelos = el('datalist', { id: 'listaModelos' });
  const endpoint = el('input', { type: 'url', placeholder: 'https://…/v1/chat/completions' });
  const profundidad = el('select', {}, opciones([['equilibrada', 'Equilibrada'], ['extensa', 'Extensa: más hallazgos y archivo completo']]));
  const consentimiento = el('input', { type: 'checkbox' });
  const nota = el('p', { clase: 'estado-ia' });
  const estado = estadoIA();
  const resultado = el('div');
  const campoClave = rotulo('Clave de API', clave);
  const campoEndpoint = rotulo('Endpoint', endpoint, 'ancho');
  let control = null;

  const ajustar = () => {
    const p = PROVEEDORES[proveedor.value];
    modelo.value = p.modelo;
    modelos.replaceChildren();
    campoClave.hidden = !p.clave;
    campoEndpoint.hidden = proveedor.value !== 'compatible';
    nota.textContent = proveedor.value === 'ollama'
      ? 'El modelo corre en tu equipo: el código no sale de él. Ollama debe permitir este origen (variable OLLAMA_ORIGINS).'
      : 'La clave viaja directamente del navegador al proveedor y no se guarda. Usa una clave con límite de gasto.';
  };
  proveedor.addEventListener('change', () => { clave.value = ''; ajustar(); });
  ajustar();

  const buscar = el('button', { type: 'button', clase: 'boton boton-chico boton-suave', texto: 'Ver modelos disponibles', alClick: async () => {
    buscar.disabled = true;
    estado.decir('Consultando los modelos de tu cuenta…');
    try {
      const nombres = await listarModelos(proveedor.value, clave.value);
      modelos.replaceChildren(...nombres.slice(0, 200).map((n) => el('option', { value: n })));
      estado.decir(`${nombres.length} modelos. Borra el campo Modelo para ver la lista.`);
    } catch (fallo) {
      estado.decir(fallo.message, true);
    } finally {
      buscar.disabled = false;
    }
  } });

  const cancelar = el('button', { type: 'button', clase: 'boton', texto: 'Cancelar', hidden: true, alClick: () => control?.abort() });
  const iniciar = el('button', { type: 'button', clase: 'boton boton-principal', texto: 'Revisar con IA', alClick: async () => {
    resultado.replaceChildren();
    const a = puente.archivo();
    if (!a.codigo.trim()) return estado.decir('Primero pega o carga el código en el editor.', true);
    if (!consentimiento.checked) return estado.decir('Marca la casilla para autorizar el envío del código.', true);
    iniciar.disabled = true;
    let reloj;
    try {
      // La revision hibrida parte del analisis local del mismo codigo.
      let local = puente.informe();
      if (!local) {
        if (!puente.motorListo()) throw new Error('Espera a que el motor local esté listo.');
        estado.decir('Analizando primero con el motor local…');
        await puente.analizar();
        local = puente.informe();
      }
      const oculto = ocultarSecretos(a.codigo);
      const base = local ? baseDelMotor(local.informe, local.fichas) : { total: 0, incluidos: [] };
      const protegida = { total: base.total, incluidos: base.incluidos.map((x) => ({ ...x, evidencia: ocultarSecretos(x.evidencia).texto })) };
      const profundo = profundidad.value === 'extensa';
      const prompt = promptHibrido(oculto.texto, a.lenguaje || local?.informe.lenguaje, puente.contexto(), protegida, profundo);
      control = new AbortController();
      reloj = setTimeout(() => control.abort(), profundo ? 120_000 : 75_000);
      cancelar.hidden = false;
      estado.decir(`Consultando al modelo…${oculto.cantidad ? ` Se ocultaron ${oculto.cantidad} posibles secretos antes de enviar.` : ''}`);
      const r = await consultar({ proveedor: proveedor.value, clave: clave.value, modelo: modelo.value, endpoint: endpoint.value, prompt, profundo, signal: control.signal });
      const objeto = oculto.reponer(extraerJson(r.texto));
      const revision = normalizar(objeto, a.codigo, profundo);
      mostrarRevision(resultado, puente, a, revision, local ? conciliar(objeto, base, a.codigo) : null,
        `Proveedor: ${PROVEEDORES[proveedor.value].nombre}. Modelo informado: ${r.modelo}.`);
      estado.decir('Revisión completada.');
      avisar('Revisión con IA completada.');
    } catch (fallo) {
      estado.decir(fallo.message, true);
    } finally {
      clearTimeout(reloj);
      control = null;
      cancelar.hidden = true;
      iniciar.disabled = false;
    }
    return undefined;
  } });

  destino.append(
    el('h2', { texto: 'Auditoría híbrida con IA' }),
    el('p', { texto: 'El motor local aporta evidencia y un modelo de lenguaje la confirma o la cuestiona, busca errores de lógica y propone el archivo optimizado. La propuesta se vuelve a analizar con el motor antes de que decidas.' }),
    el('div', { clase: 'formulario' },
      rotulo('Proveedor', proveedor), rotulo('Modelo', modelo), modelos, campoClave,
      rotulo('Profundidad', profundidad), campoEndpoint),
    buscar, nota,
    el('label', { clase: 'consentimiento' }, consentimiento, 'Autorizo enviar el código del editor a este proveedor. Las credenciales detectadas se reemplazan antes del envío, pero revisa que no haya datos personales.'),
    el('div', { clase: 'botones' }, iniciar, cancelar),
    estado, resultado);
}
