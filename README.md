# CodeAudit Pro

Auditoría de código basada en evidencias. Para cualquier programa que pegues o abras responde, en este orden:

1. **¿Hay indicios de que fue generado con IA?** Rastros directos, medidas de estilo y un clasificador estadístico (solo Java), con la explicación alternativa de cada señal. No es una prueba de autoría.
2. **¿Qué errores y riesgos de seguridad tiene?** Reglas sobre el árbol sintáctico y, en modo local, el compilador o linter del lenguaje.
3. **¿Qué malas prácticas arrastra?** Con el motivo, la corrección, cuándo no es un defecto y un ejemplo.

Además propone una **versión optimizada**: cada corrección se vuelve a analizar antes de ofrecerse y tú decides cuáles aplicar.

Lenguajes del motor local: Java, Python, JavaScript, TypeScript/TSX, C, C++ y C#. 112 reglas (44 de errores, 17 de seguridad y 51 de malas prácticas). La seguridad incluye **seguimiento de datos**: dentro de cada función sigue lo que entra de fuera hasta comandos, consultas, páginas HTML, rutas de archivo y direcciones de red.

## Tres modalidades

| Modalidad | Qué hace | Sale el código de tu equipo |
|---|---|---|
| Motor autónomo | Análisis completo en el navegador (Pyodide y web-tree-sitter) | No |
| Prompts preparados | Genera el prompt para cualquier chat y contrasta la respuesta JSON | Solo si tú lo pegas en un chat |
| Híbrida con IA | Gemini, Groq, OpenRouter, Anthropic, un endpoint compatible u Ollama | Sí, con tu autorización (salvo Ollama) |

Antes de generar un prompt o llamar a una API se reemplazan las credenciales detectadas por marcadores.

## Cómo usarlo

**En la web.** Publica la carpeta tal cual en GitHub Pages o cualquier alojamiento estático: no hay paso de compilación. La primera carga descarga Pyodide y las gramáticas desde jsDelivr.

**En tu equipo, con compiladores.**

```bash
./run-local.sh          # Linux o macOS
run-local.bat           # Windows
```

Abre `http://127.0.0.1:8137`. Si tienes `javac`, `g++`/`gcc`, `ruff` o `node` en el PATH, sus avisos se suman al informe. El código nunca se ejecuta.

**Desde la consola.**

```bash
pip install -r requirements.txt
python auditar.py ruta/al/proyecto -f html -o informe.html
python auditar.py Programa.java --optimizado salida/
```

## Publicar en GitHub Pages

1. Sube el contenido de esta carpeta a la raíz del repositorio (incluidos `.nojekyll` y las carpetas `assets`, `web`, `motor` y `datos`).
2. En GitHub: *Settings → Pages → Deploy from a branch*, rama `main`, carpeta `/ (root)`.
3. Abre `https://USUARIO.github.io/REPOSITORIO/`.

## Pruebas

```bash
pip install -r requirements.txt
python -m unittest discover -s pruebas    # motor, reglas, correcciones, servidor y ZIP
node --test pruebas/test_ia.mjs           # ocultamiento de secretos y contrato con la IA
```

## Arquitectura

```
index.html, assets/, web/        Presentación web (módulos ES sin dependencias)
motor/codeaudit/
  presentacion/                  Fachada para la web, consola y reportes
  negocio/                       Reglas, detector de autoría, métricas, puntaje, optimizador
  datos/                         Catálogo de reglas, ejemplos, lectura de ZIP
  infraestructura/               Árbol sintáctico y herramientas externas
servidor.py                      Modo local (solo 127.0.0.1)
pruebas/                         Pruebas automáticas y casos sembrados
```

El motor es el mismo en la web y en la consola. En el navegador, web-tree-sitter construye el árbol y Pyodide ejecuta las reglas en Python.

## Añadir una regla

1. Escribe la función con `@regla(...)` en `motor/codeaudit/negocio/reglas/`.
2. Añade su ficha en `motor/codeaudit/datos/reglas.json`.
3. Añade un caso con defecto y uno correcto en `motor/codeaudit/datos/ejemplos_reglas.py`.
4. Si agregaste archivos al motor, ejecuta `python herramientas/generar_manifiesto.py`.
5. `python -m unittest discover -s pruebas`

El clasificador de estilo se vuelve a entrenar con `python herramientas/entrenar_estilo.py <GPTSniffer/DATASETS/RQ1/C1/CONF>` (requiere scikit-learn).

La prueba falla si una regla no tiene ficha completa o casos.

## Resultados medidos

**Equivalencia web y consola:** 1193 entradas analizadas con el analizador nativo y con web-tree-sitter, sin diferencias.

**Reconocimiento del lenguaje sin extensión:** 187 de 190 archivos reales.

**Clasificador de estilo (Java):** AUC 0,86 en validación cruzada y 0,80 en 273 archivos de prueba no vistos.

**Detección de IA** (conjunto de prueba público de GPTSniffer, Java, sin duplicados):

| Veredicto | 138 archivos de ChatGPT | 147 archivos de personas |
|---|---|---|
| Indicios altos | 8 | 0 |
| Indicios medios | 23 | 9 |
| Indicios bajos | 77 | 113 |
| No concluyente | 30 | 25 |

"Indicios altos" casi no acusó a personas en esta muestra, pero la mayoría del código de ChatGPT quedó en indicios bajos. Un resultado bajo **no** demuestra autoría humana.

**Ruido de las reglas** sobre proyectos publicados y escritos por personas: 7 hallazgos de error o seguridad en 36 024 líneas (muestra usada para afinar) y 37 en 54 411 líneas (otros proyectos).

**Seguridad frente a OWASP Benchmark 1.2** (2740 casos Java que no se usaron para escribir las reglas iniciales):

| Categoría | Casos vulnerables detectados | Casos seguros marcados (falsa alarma) |
|---|---|---|
| Cifrado débil | 130 de 130 | 0 de 116 |
| Hash débil | 89 de 129 | 0 de 107 |
| Inyección de comandos | 126 de 126 | 97 de 125 |
| XSS | 246 de 246 | 134 de 209 |
| Rutas de archivo | 133 de 133 | 108 de 135 |
| Inyección SQL | 272 de 272 | 228 de 232 |
| Aleatorio predecible | 25 de 218 | 0 de 275 |
| LDAP, XPath, cookie sin protección, límite de confianza | sin regla | sin regla |

La primera medición dio 0 en comandos y XSS; por eso se agregó el seguimiento de datos, mirando solo la mitad de los casos. La otra mitad dio resultados equivalentes. Las falsas alarmas son altas porque el análisis no evalúa condiciones ni sigue llamadas a otras funciones, y el banco construye sus casos seguros justamente así. En SQL se avisa a propósito ante cualquier consulta armada por concatenación.

**Errores de lógica (QuixBugs):** 0 de 40 en Java y 0 de 40 en Python. Las reglas no detectan un algoritmo equivocado; para eso hacen falta pruebas, revisión humana o la modalidad con IA.

## Límites

- El análisis es estático: no entiende las reglas del negocio y no reemplaza las pruebas ni la revisión humana.
- El seguimiento de datos trabaja dentro de cada función: no sigue llamadas ni archivos y no evalúa condiciones, así que puede avisar sobre un dato que ya era seguro.
- No detecta errores de lógica de un algoritmo.
- El índice de calidad sirve para priorizar; no certifica nada.
- Las correcciones marcadas como "revisar" cambian el comportamiento. Compila y prueba antes de usarlas.
- El detector de autoría no sirve para sancionar a nadie.

## Créditos

[tree-sitter](https://tree-sitter.github.io/), [Pyodide](https://pyodide.org/), y las tipografías Chakra Petch, IBM Plex Sans y JetBrains Mono (licencias en `assets/fonts/`). El conjunto GPTSniffer (Nguyen et al., 2024) se usó para entrenar y medir el clasificador.
