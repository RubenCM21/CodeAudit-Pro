/* Capa de infraestructura: árbol sintáctico con web-tree-sitter.
   El árbol se serializa en un arreglo plano que el motor Python reconstruye.
   El mismo archivo se usa en el Web Worker y en las pruebas con Node. */

export const GRAMATICAS = {
  java: 'tree-sitter-java@0.23.5/tree-sitter-java.wasm',
  cpp: 'tree-sitter-cpp@0.23.4/tree-sitter-cpp.wasm',
  csharp: 'tree-sitter-c-sharp@0.24.0/tree-sitter-c_sharp.wasm',
  javascript: 'tree-sitter-javascript@0.25.0/tree-sitter-javascript.wasm',
  python: 'tree-sitter-python@0.25.0/tree-sitter-python.wasm',
  typescript: 'tree-sitter-typescript@0.23.2/tree-sitter-typescript.wasm',
  tsx: 'tree-sitter-typescript@0.23.2/tree-sitter-tsx.wasm',
};

/** Recorre el árbol en preorden: 8 enteros por nodo. */
export function serializar(arbol) {
  const cursor = arbol.walk();
  const tipos = [], campos = [], nodos = [], pila = [];
  const indiceTipo = new Map(), indiceCampo = new Map();
  const indice = (mapa, lista, valor) => {
    let i = mapa.get(valor);
    if (i === undefined) { i = lista.push(valor) - 1; mapa.set(valor, i); }
    return i;
  };
  for (;;) {
    const base = nodos.length;
    const campo = cursor.currentFieldName;
    nodos.push(
      indice(indiceTipo, tipos, cursor.nodeType),
      campo ? indice(indiceCampo, campos, campo) : -1,
      (cursor.nodeIsNamed ? 1 : 0) | (cursor.nodeIsMissing ? 2 : 0),
      cursor.startIndex, cursor.endIndex,
      cursor.startPosition.row, cursor.endPosition.row, 0,
    );
    if (pila.length) nodos[pila[pila.length - 1] + 7] += 1;
    if (cursor.gotoFirstChild()) { pila.push(base); continue; }
    for (;;) {
      if (!pila.length) { cursor.delete(); return { tipos, campos, nodos }; }
      if (cursor.gotoNextSibling()) break;
      cursor.gotoParent();
      pila.pop();
    }
  }
}
