// Catalogo de reglas (se lee del motor) y pagina de metodo con las mediciones.
import { el } from './dom.js';
import { categoriaDe, descripcionFicha } from './resultados.js';

const NOMBRES_TIPO = { error: 'Error', seguridad: 'Seguridad', practica: 'Mala práctica' };

export function paginaCatalogo(destino, motor) {
  if (destino.dataset.cargado) return;
  destino.dataset.cargado = '1';
  const lista = el('div', { clase: 'rejilla-reglas' }, el('p', { clase: 'vacio-categoria', texto: 'Cargando el catálogo desde el motor…' }));
  const buscar = el('input', { type: 'search', placeholder: 'Buscar por nombre, categoría o referencia', 'aria-label': 'Buscar reglas' });
  const tipo = el('select', { 'aria-label': 'Tipo' }, el('option', { value: '', texto: 'Todos los tipos' }),
    Object.entries(NOMBRES_TIPO).map(([v, t]) => el('option', { value: v, texto: t })));
  const gravedad = el('select', { 'aria-label': 'Severidad' }, el('option', { value: '', texto: 'Toda severidad' }),
    ['alta', 'media', 'baja'].map((v) => el('option', { value: v, texto: `Severidad ${v}` })));
  const cuenta = el('span', { clase: 'estado-ia', role: 'status' });
  destino.append(el('h1', { texto: 'Catálogo de reglas' }),
    el('p', { texto: 'Todo lo que el motor sabe reconocer, con el motivo, la corrección, los casos en que no es un defecto y un ejemplo que las pruebas automáticas comprueban.' }),
    el('div', { clase: 'catalogo-controles' }, buscar, tipo, gravedad, cuenta), lista);

  motor.pedir('catalogo').then((reglas) => {
    const entradas = Object.entries(reglas).map(([clave, f]) => {
      const caja = el('details', { clase: `hallazgo c-${categoriaDe(f.tipo)}` });
      caja.append(el('summary', {}, el('span', { clase: `gravedad ${f.severidad}`, texto: f.severidad }), el('h4', { texto: f.titulo }),
        el('span', { clase: 'ir-linea', texto: clave }), el('p', { texto: `${NOMBRES_TIPO[f.tipo]}, categoría ${f.categoria}` })));
      caja.addEventListener('toggle', () => {
        if (!caja.open || caja.querySelector('.detalle')) return;
        const figura = (titulo, codigo, clase) => el('figure', { clase }, el('figcaption', { texto: titulo }), el('pre', {}, el('code', { texto: codigo })));
        caja.append(el('div', { clase: 'detalle' }, descripcionFicha(f), f.ejemplo && el('div', { clase: 'ejemplos' },
          figura(`Con el problema (${f.ejemplo.lenguaje})`, f.ejemplo.mal, 'c-error'), figura('Sin el problema', f.ejemplo.bien, 'c-optimo'))));
      });
      return { caja, f, texto: `${clave} ${f.titulo} ${f.categoria} ${f.referencia} ${f.porque}`.toLowerCase() };
    });
    const filtrar = () => {
      const q = buscar.value.trim().toLowerCase();
      let visibles = 0;
      for (const e of entradas) {
        e.caja.hidden = !((!q || e.texto.includes(q)) && (!tipo.value || e.f.tipo === tipo.value) && (!gravedad.value || e.f.severidad === gravedad.value));
        if (!e.caja.hidden) visibles++;
      }
      cuenta.textContent = `${visibles} de ${entradas.length} reglas`;
    };
    for (const control of [buscar, tipo, gravedad]) control.addEventListener('input', filtrar);
    lista.replaceChildren(...entradas.map((e) => e.caja));
    filtrar();
  }).catch((fallo) => {
    delete destino.dataset.cargado;
    destino.replaceChildren(el('p', { clase: 'aviso-error', texto: `No se pudo cargar el catálogo: ${fallo.message}` }));
  });
}

function tabla(encabezados, filas) {
  return el('div', { clase: 'tabla' }, el('table', {},
    el('thead', {}, el('tr', {}, encabezados.map((t) => el('th', { texto: t })))),
    el('tbody', {}, filas.map((f) => el('tr', {}, f.map((c) => el('td', { texto: c })))))));
}

export function paginaMetodo(destino) {
  if (destino.firstChild) return;
  const paso = (titulo, texto) => el('li', {}, el('b', { texto: titulo }), el('span', { texto }));
  const capa = (nombre, texto) => el('div', {}, el('b', { texto: nombre }), el('span', { texto }));
  const referencia = (texto, url) => el('li', {}, texto, ' ', el('a', { href: url, target: '_blank', rel: 'noopener noreferrer', texto: url }));
  destino.append(
    el('h1', { texto: 'Cómo funciona' }),
    el('p', { texto: 'CodeAudit Pro combina análisis estático sobre el árbol sintáctico, medición de estilo y, solo si tú lo pides, un modelo de lenguaje. Cada conclusión viene con la línea y el motivo.' }),
    el('ol', { clase: 'flujo' },
      paso('Leer', 'Reconoce el lenguaje y construye el árbol sintáctico con tree-sitter. El programa no se ejecuta.'),
      paso('Revisar', 'Aplica reglas de errores, seguridad y malas prácticas sobre el árbol y sigue los datos que entran de fuera; en modo local suma el compilador.'),
      paso('Atribuir', 'Busca rastros directos de asistentes, mide el estilo y usa un clasificador en Java.'),
      paso('Corregir', 'Propone ediciones pequeñas, las aplica en una copia y vuelve a analizar cada una.'),
      paso('Decidir', 'Tú aceptas, descartas con motivo o aplicas. Nada cambia sin tu permiso.')),
    el('h2', { texto: 'Arquitectura en capas' }),
    el('div', { clase: 'capas' },
      capa('Presentación', 'Página web y consola. Muestran resultados; no deciden nada sobre el código.'),
      capa('Negocio', 'Reglas, detector de autoría, métricas, puntaje y optimizador con verificación.'),
      capa('Datos', 'Catálogo de reglas, ejemplos, lectura de archivos y proyectos ZIP.'),
      capa('Infraestructura', 'Analizador sintáctico y, en modo local, compiladores y linters.')),
    el('p', { texto: 'El motor está escrito una sola vez, en Python. En el navegador corre con Pyodide y recibe el árbol de web-tree-sitter; en la consola usa la librería nativa. El código que analizas no se envía a ningún servidor, salvo que elijas la modalidad híbrida.' }),

    el('h2', { texto: 'Qué tan bien reconoce código de IA' }),
    el('p', { texto: 'Ningún método puede demostrar quién escribió un código. Medimos este detector con el conjunto de prueba público de GPTSniffer (archivos Java escritos por personas y por ChatGPT, sin duplicados):' }),
    tabla(['Veredicto', '138 archivos de ChatGPT', '147 archivos de personas'], [
      ['Indicios altos', '8', '0'], ['Indicios medios', '23', '9'], ['Indicios bajos', '77', '113'], ['No concluyente', '30', '25']]),
    el('p', { clase: 'nota', texto: 'Lectura honesta: cuando marca "indicios altos" rara vez se equivoca en esta muestra, pero la mayoría del código de ChatGPT pasa como indicios bajos. Por eso "bajos" no significa "escrito por una persona", y por eso el informe propone preguntas para el autor. El clasificador estadístico solo cubre Java.' }),

    el('h2', { texto: 'Qué tan ruidosas son las reglas' }),
    el('p', { texto: 'Se ejecutó el motor sobre proyectos publicados, escritos por personas, y se contaron los hallazgos de errores y seguridad. Sirve para vigilar las falsas alarmas:' }),
    tabla(['Muestra', 'Archivos', 'Líneas', 'Hallazgos de error o seguridad'], [
      ['Muestra A: usada para afinar las reglas', '71', '36 024', '7'], ['Muestra B: otros proyectos, sobre todo para comprobar', '119', '54 411', '37']]),
    el('p', { texto: 'Que haya pocos avisos no significa que no queden defectos: las reglas no entienden la lógica del negocio y no prueban el programa. Para eso están las pruebas y la revisión humana.' }),

    el('h2', { texto: 'Pruebas con bancos independientes' }),
    el('p', { texto: 'OWASP Benchmark 1.2 reúne 2740 programas Java, unos vulnerables y otros seguros de apariencia parecida:' }),
    tabla(['Categoría', 'Vulnerables detectados', 'Seguros marcados (falsa alarma)'], [
      ['Cifrado débil', '130 de 130', '0 de 116'], ['Hash débil', '89 de 129', '0 de 107'],
      ['Inyección de comandos', '126 de 126', '97 de 125'], ['XSS', '246 de 246', '134 de 209'],
      ['Rutas de archivo', '133 de 133', '108 de 135'], ['Inyección SQL', '272 de 272', '228 de 232'],
      ['Aleatorio predecible', '25 de 218', '0 de 275']]),
    el('p', { clase: 'nota', texto: 'El seguimiento de datos trabaja dentro de cada función y no evalúa condiciones: por eso encuentra los casos vulnerables pero también avisa sobre muchos seguros. No hay reglas para LDAP, XPath, cookies ni límite de confianza. En QuixBugs (errores de lógica en algoritmos) detectó 0 de 80: un algoritmo equivocado solo se descubre con pruebas, revisión humana o la modalidad con IA.' }),

    el('h2', { texto: 'Cómo se verifica el código optimizado' }),
    el('p', { texto: 'Cada corrección es una edición localizada sobre el árbol. Se aplica en una copia y solo se ofrece si desaparece el hallazgo, no aparece un error de sintaxis y no surge otro error o riesgo. Las marcadas como "revisar" cambian el comportamiento porque corrigen un defecto: confírmalas y prueba.' }),

    el('h2', { texto: 'Cómo se calcula el índice de calidad' }),
    el('p', { texto: 'Cada regla resta según su severidad (las repeticiones pesan menos) y se ajusta por tamaño. El general pondera 45 % fiabilidad, 35 % seguridad y 20 % mantenibilidad; con un defecto grave no supera 69. Es una guía para priorizar, no una certificación.' }),

    el('h2', { texto: 'Referencias' }),
    el('ul', {},
      referencia('MITRE. CWE Top 25 (2025).', 'https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html'),
      referencia('Tambon et al. (2024). Bugs in Large Language Models Generated Code.', 'https://arxiv.org/abs/2403.08937'),
      referencia('Spracklen et al. (2025). We Have a Package for You! Paquetes inventados por modelos.', 'https://arxiv.org/abs/2406.10279'),
      referencia('Orel et al. (2025). Droid: A Resource Suite for AI-Generated Code Detection.', 'https://aclanthology.org/2025.emnlp-main.1593/'),
      referencia('Suh et al. (2025). An Empirical Study on Automatically Detecting AI-Generated Source Code.', 'https://arxiv.org/abs/2411.04299'),
      referencia('Nguyen et al. (2024). GPTSniffer.', 'https://github.com/MDEGroup/GPTSniffer'),
      referencia('OWASP Foundation. OWASP Benchmark 1.2.', 'https://github.com/OWASP-Benchmark/BenchmarkJava'),
      referencia('Lin et al. (2017). QuixBugs.', 'https://github.com/jkoppel/QuixBugs')));
}
