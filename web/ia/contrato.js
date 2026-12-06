// Lo que responde un modelo es una propuesta: aqui se normaliza y se contrasta con el codigo.
import { CONTRATO } from './prompts.js';

const corto = (valor, n) => String(valor ?? '').slice(0, n);
const lista = (valor, n) => (Array.isArray(valor) ? valor.slice(0, n) : []);
const lineaValida = (n) => (Number.isSafeInteger(Number(n)) && Number(n) > 0 ? Number(n) : null);

export function extraerJson(texto) {
  const crudo = String(texto || '').trim();
  const sinCerca = crudo.replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '');
  const a = crudo.indexOf('{');
  const b = crudo.lastIndexOf('}');
  for (const candidato of [crudo, sinCerca, a >= 0 && b > a ? crudo.slice(a, b + 1) : '']) {
    try {
      const objeto = JSON.parse(candidato);
      if (objeto && typeof objeto === 'object' && !Array.isArray(objeto)) {
        if (objeto.contrato && objeto.contrato !== CONTRATO) throw new Error('version');
        return objeto;
      }
    } catch (fallo) {
      if (fallo.message === 'version') throw new Error('La respuesta usa otra versión del contrato.');
    }
  }
  throw new Error('La respuesta no es un objeto JSON válido (puede haber quedado cortada). Pega solo el JSON.');
}

/** Identificadores estables de lo que encontro el motor local, para que el modelo opine sobre cada uno. */
export function baseDelMotor(informe, fichas, limite = 32) {
  const todos = [];
  const usados = new Map();
  const lineas = informe.codigo.split('\n');
  const anotar = (categoria, regla, linea, titulo) => {
    const raiz = `${categoria}:${regla}@L${linea}`;
    const veces = (usados.get(raiz) || 0) + 1;
    usados.set(raiz, veces);
    todos.push({ id: veces > 1 ? `${raiz}-${veces}` : raiz, categoria, linea, titulo, evidencia: corto((lineas[linea - 1] || '').trim(), 105) });
  };
  for (const s of [...informe.ia.evidencia_directa, ...informe.ia.senales]) {
    if (s.puntos < 0) continue;
    for (const n of s.lineas.slice(0, 2)) anotar('ia', s.clave, n, s.nombre);
  }
  for (const h of informe.hallazgos) {
    anotar(fichas[h.regla].tipo === 'practica' ? 'practicas' : 'errores', h.regla, h.linea, fichas[h.regla].titulo);
  }
  const porCategoria = (c, n) => todos.filter((x) => x.categoria === c).slice(0, n);
  const incluidos = [...porCategoria('ia', 6), ...porCategoria('errores', limite - 18), ...porCategoria('practicas', 12)];
  return { total: todos.length, incluidos };
}

function coincide(codigoLineas, item) {
  const n = lineaValida(item.linea);
  const texto = String(item.evidencia || '').trim();
  return Boolean(n && n <= codigoLineas.length && texto && codigoLineas[n - 1].includes(texto));
}

export function normalizar(objeto, codigo, profundo = true) {
  const maximo = profundo ? 16 : 8;
  const lineas = codigo.split('\n');
  const ia = objeto.procedencia_ia || {};
  const item = (x) => ({
    linea: lineaValida(x?.linea), titulo: corto(x?.titulo || 'Hallazgo sin título', 180), evidencia: corto(x?.evidencia, 700),
    explicacion: corto(x?.impacto || x?.justificacion || x?.explicacion, 1200), sugerencia: corto(x?.correccion || x?.sugerencia, 1200),
    confianza: corto(x?.confianza, 40), gravedad: corto(x?.gravedad, 40), regla: corto(x?.regla, 80),
  });
  const conVerificacion = (x) => ({ ...x, verificada: coincide(lineas, x) });

  const parches = [];
  const rechazados = [];
  for (const p of lista(objeto.parches, 35)) {
    const n = lineaValida(p?.linea);
    const antes = String(p?.antes ?? '');
    const despues = String(p?.despues ?? '');
    if (!n || lineas[n - 1] !== antes) rechazados.push({ linea: n, motivo: 'no coincide con la línea original' });
    else if (antes.includes('\n') || parches.some((q) => q.linea === n)) rechazados.push({ linea: n, motivo: 'parche duplicado o de varias líneas' });
    else parches.push({ linea: n, antes, despues, justificacion: corto(p.justificacion, 400) });
  }
  const completo = String(objeto.codigo_corregido || '');
  const recortado = /(?:\n|^)\s*(?:\.\.\.|(?:#|\/\/)\s*(?:resto|c[oó]digo omitido|\.\.\.))/i.test(completo)
    || (codigo.length > 400 && completo.length < codigo.length * 0.4);
  let borrador = '';
  let origen = '';
  if (completo.trim() && objeto.alcance_correccion === 'completo' && !recortado) {
    borrador = completo.replace(/\r\n?/g, '\n');
    origen = 'archivo completo propuesto por el modelo';
  } else if (parches.length) {
    const copia = [...lineas];
    for (const p of parches) copia[p.linea - 1] = p.despues;
    borrador = copia.join('\n');
    origen = `${parches.length} parches cuya línea original coincide`;
  }

  return {
    ia: {
      conclusion: corto(ia.conclusion || 'No concluyente', 160),
      advertencia: corto(ia.advertencia || 'El estilo no demuestra autoría.', 350),
      senales: lista(ia.senales, 10).map((s) => conVerificacion({ linea: lineaValida(s?.linea), evidencia: corto(s?.evidencia, 500), explicacion: corto(s?.interpretacion, 800), sugerencia: corto(s?.mejora, 900) })),
      preguntas: lista(ia.preguntas, 5).map((p) => corto(p, 300)),
    },
    errores: lista(objeto.errores, maximo).map(item).map(conVerificacion),
    practicas: lista(objeto.malas_practicas, maximo).map(item).map(conVerificacion),
    borrador, origen, rechazados,
    pruebas: lista(objeto.pruebas_sugeridas, 12).map((p) => corto(p, 350)),
    conclusion: corto(objeto.conclusion, 3000),
  };
}

/** Matriz de concordancia entre el motor y el modelo. Coincidir no demuestra que sea verdad. */
export function conciliar(objeto, base, codigo) {
  const porId = new Map(base.incluidos.map((x) => [x.id, x]));
  const dictamenes = new Map();
  const cuenta = { confirmado: 0, cuestionado: 0, incierto: 0 };
  for (const v of lista(objeto.verificacion_base, 120)) {
    const id = corto(v?.id, 180);
    if (!porId.has(id) || dictamenes.has(id)) continue;
    const dictamen = Object.hasOwn(cuenta, v.dictamen) ? v.dictamen : 'incierto';
    cuenta[dictamen]++;
    dictamenes.set(id, { ...porId.get(id), dictamen, explicacion: corto(v.explicacion, 350) });
  }
  const lineas = codigo.split('\n');
  const categorias = new Set(['ia', 'errores', 'practicas']);
  const nuevos = [];
  for (const v of lista(objeto.nuevos_hallazgos, 35)) {
    const categoria = String(v?.categoria || '').toLowerCase();
    if (!categorias.has(categoria) || !coincide(lineas, v || {})) continue;
    const linea = Number(v.linea);
    if (base.incluidos.some((x) => x.categoria === categoria && x.linea === linea) || nuevos.some((x) => x.categoria === categoria && x.linea === linea)) continue;
    nuevos.push({ categoria, linea, evidencia: corto(v.evidencia, 180), titulo: corto(v.titulo, 150), explicacion: corto(v.explicacion, 500) });
  }
  return {
    enviados: base.incluidos.length, noEnviados: base.total - base.incluidos.length, ...cuenta,
    sinRespuesta: base.incluidos.length - dictamenes.size, detalle: [...dictamenes.values()], nuevos,
  };
}
