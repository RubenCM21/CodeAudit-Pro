// Oculta credenciales antes de que el codigo salga del navegador y las repone en la respuesta.
const PATRONES = [
  /-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----/g,
  /\b(?:sk|pk|rk)[-_](?:live|test|proj|ant)?[-_]?[A-Za-z0-9_-]{16,}/g,
  /\bgh[pousr]_[A-Za-z0-9]{20,}/g,
  /\bgithub_pat_[A-Za-z0-9_]{20,}/g,
  /\bAKIA[0-9A-Z]{16}\b/g,
  /\bAIza[0-9A-Za-z_-]{30,}/g,
  /\bgsk_[A-Za-z0-9]{20,}/g,
  /\bxox[baprs]-[A-Za-z0-9-]{10,}/g,
  /\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}/g,
];
// Asignaciones tipo password = "..." o "apiKey": "..."; solo se oculta el valor.
const ASIGNACION = /((?:pass(?:word|wd)?|clave|contrase\w+|secret\w*|secreto|token|api[_-]?key|access[_-]?key|credencial)\w*["']?\s*(?::\s*[A-Za-z<>[\]]+\s*)?[:=]\s*)(["'`])((?:\\.|(?!\2)[^\\\n]){4,}?)\2/gi;
const CONEXION = /((?:mongodb(?:\+srv)?|postgres(?:ql)?|mysql|redis|amqp|https?):\/\/[^\s:/@"']+:)([^\s@"']+)(@)/g;

export function ocultarSecretos(codigo) {
  const originales = [];
  const marca = (valor) => {
    originales.push(valor);
    return `OCULTO_${originales.length}`;
  };
  let texto = codigo;
  for (const patron of PATRONES) texto = texto.replace(patron, (todo) => marca(todo));
  texto = texto.replace(ASIGNACION, (todo, antes, comilla, valor) => (/^OCULTO_\d+$/.test(valor) ? todo : `${antes}${comilla}${marca(valor)}${comilla}`));
  texto = texto.replace(CONEXION, (todo, antes, clave, despues) => `${antes}${marca(clave)}${despues}`);
  const reponer = (valor) => {
    if (typeof valor === 'string') return valor.replace(/OCULTO_(\d+)/g, (todo, n) => originales[n - 1] ?? todo);
    if (Array.isArray(valor)) return valor.map(reponer);
    if (valor && typeof valor === 'object') return Object.fromEntries(Object.entries(valor).map(([k, v]) => [k, reponer(v)]));
    return valor;
  };
  return { texto, cantidad: originales.length, reponer };
}
