// Coloreado de sintaxis ligero: separa comentarios, cadenas, numeros y palabras reservadas.
const PALABRAS = {
  java: 'abstract assert boolean break byte case catch char class const continue default do double else enum extends final finally float for if implements import instanceof int interface long native new package private protected public record return short static super switch synchronized this throw throws transient try var void volatile while yield true false null',
  python: 'and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield True False None match case self',
  javascript: 'async await break case catch class const continue debugger default delete do else export extends finally for from function if import in instanceof let new of return static super switch this throw try typeof var void while with yield true false null undefined',
  cpp: 'alignas auto bool break case catch char class const constexpr continue decltype default delete do double else enum explicit export extern false float for friend goto if inline int long mutable namespace new noexcept nullptr NULL operator private protected public register return short signed sizeof static struct switch template this throw true try typedef typename union unsigned using virtual void volatile while include define',
  csharp: 'abstract as async await base bool break byte case catch char checked class const continue decimal default delegate do double else enum event explicit extern false finally fixed float for foreach goto if implicit in int interface internal is lock long namespace new null object operator out override params private protected public readonly record ref return sbyte sealed short sizeof static string struct switch this throw true try typeof uint ulong unchecked unsafe ushort using var virtual void volatile while',
};
PALABRAS.typescript = `${PALABRAS.javascript} any boolean declare enum interface keyof namespace never number private protected public readonly string type unknown implements`;
PALABRAS.tsx = PALABRAS.typescript;
const CONJUNTOS = Object.fromEntries(Object.entries(PALABRAS).map(([k, v]) => [k, new Set(v.split(' '))]));

function patron(lenguaje) {
  const comentario = lenguaje === 'python' ? '#[^\\n]*' : '//[^\\n]*|/\\*[\\s\\S]*?(?:\\*/|$)';
  const cadena = lenguaje === 'python'
    ? '[rRbBfFuU]{0,2}(?:"""[\\s\\S]*?(?:"""|$)|\'\'\'[\\s\\S]*?(?:\'\'\'|$)|"(?:\\\\.|[^"\\\\\\n])*"?|\'(?:\\\\.|[^\'\\\\\\n])*\'?)'
    : '"(?:\\\\.|[^"\\\\\\n])*"?|\'(?:\\\\.|[^\'\\\\\\n])*\'?|`(?:\\\\.|[^`\\\\])*`?';
  return new RegExp(`(${comentario})|(${cadena})|(\\b\\d[\\w.]*\\b)|([A-Za-z_$][\\w$]*)(?=(\\s*\\()?)`, 'g');
}

/** Devuelve, por cada linea, una lista de [clase, texto]. */
export function colorear(codigo, lenguaje) {
  const lineas = [[]];
  const empujar = (clase, texto) => {
    texto.split('\n').forEach((parte, i) => {
      if (i) lineas.push([]);
      if (parte) lineas[lineas.length - 1].push([clase, parte]);
    });
  };
  const palabras = CONJUNTOS[lenguaje];
  if (!palabras || codigo.length > 120_000) {
    empujar('', codigo);
    return lineas;
  }
  let previo = 0;
  for (const m of codigo.matchAll(patron(lenguaje))) {
    if (m.index > previo) empujar('', codigo.slice(previo, m.index));
    const [todo, comentario, cadena, numero, nombre, llamada] = m;
    let clase = '';
    if (comentario) clase = 't-com';
    else if (cadena) clase = 't-cad';
    else if (numero) clase = 't-num';
    else if (palabras.has(nombre)) clase = 't-pal';
    else if (llamada !== undefined) clase = 't-fun';
    else if (/^[A-Z][a-z]/.test(nombre)) clase = 't-tip';
    empujar(clase, todo);
    previo = m.index + todo.length;
  }
  empujar('', codigo.slice(previo));
  return lineas;
}
