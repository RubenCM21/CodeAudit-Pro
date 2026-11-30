# CodeAudit Pro

**Aplicación web independiente para auditar código fuente. Versión revisada de v10.**

CodeAudit Pro es una herramienta de revisión estática que identifica, en este orden:

1. **Indicios de asistencia de IA**, con evidencias y límites de interpretación.
2. **Errores y riesgos**, señalando reglas, líneas y posibles condiciones de fallo.
3. **Malas prácticas**, con recomendaciones de mantenibilidad y seguridad.

El módulo de indicios de IA incorpora revisión de comentarios repetidos, documentación duplicada, métricas estructurales y recomendaciones por función. Sus resultados siguen siendo señales descriptivas, no pruebas de autoría.

También propone correcciones y borradores de código; **ningún cambio se aplica sin revisión humana**. Las señales de IA no prueban la autoría ni permiten calcular un porcentaje fiable del código escrito con IA.

## Tres modalidades

| Modalidad | Qué realiza | Requisitos |
|---|---|---|
| **01. Motor autónomo** | Ejecuta reglas y análisis estático en el navegador. Python se procesa con AST y comprobaciones contextuales. | Navegador moderno; conexión inicial para Pyodide. No requiere clave API. |
| **02. Prompts preparados** | Genera un prompt adaptado al código para copiarlo en ChatGPT, Gemini u otro chat. Permite importar una respuesta JSON. | Acceso al chat externo elegido. |
| **03. Auditoría híbrida con API** | Combina las evidencias locales con una revisión de IA, compara resultados y solicita correcciones. | Clave personal de un proveedor habilitado, u Ollama local. |

**Cobertura:** Python cuenta con el análisis más profundo; JavaScript/TypeScript, Java, C++ y C# tienen reglas y análisis parciales basados en patrones o bloques. No se ejecutan programas proporcionados por los usuarios.

## Estructura del repositorio

```text
codeaudit-pro/
├── index.html                  # Entrada principal de la aplicación
├── app.js                      # Editor, análisis y presentación del diagnóstico
├── ai-interface.mjs            # Interfaz de prompts y API
├── ai-client.mjs               # Proveedores de IA y contrato de respuesta
├── consistency.mjs             # Comparación de hallazgos entre modalidades
├── motor-worker.js             # Web Worker y carga de Pyodide
├── style.css                   # Diseño base
├── v8-polish.css               # Ajustes visuales existentes
├── v9.css                      # Estilos de auditoría extendida
├── v10.css                     # Estilos de mejoras de v10
├── python/                     # Motor estático y módulos Python
├── data/                       # Ejemplos y catálogo de reglas
├── tests/                      # Pruebas de integridad del repositorio
├── requirements.txt            # Dependencias y explicación de instalación
├── README.md                   # Esta guía
├── run-local.bat              # Arranque rápido en Windows
├── run-local.sh               # Arranque rápido en macOS/Linux
├── .gitignore
└── .nojekyll                   # Compatibilidad con GitHub Pages
```

El sitio abre directamente la herramienta desde `index.html` y contiene únicamente los archivos necesarios para la solución, sus pruebas y documentación de instalación.

## Opción A: ejecutar la aplicación directamente desde GitHub Pages

Una vez publicada la rama principal con GitHub Pages, abre:

`https://USUARIO.github.io/REPOSITORIO/`

No se instala Python ni Node.js en el equipo del visitante. En la primera visita se descarga Pyodide para activar el motor estático. El modo con API necesita configuración adicional por parte de cada usuario.

### Publicar el repositorio de la solución

1. Crea un repositorio **público** en GitHub (por ejemplo `codeaudit-pro`).
2. Sube **el contenido de este ZIP directamente a la raíz** del repositorio (no dejes una carpeta adicional encima de `index.html`).
3. Ve a **Settings → Pages → Build and deployment**.
4. En **Source**, elige **Deploy from a branch**; selecciona **main** y **/(root)**.
5. Guarda los cambios y abre el enlace indicado por GitHub Pages.



## Opción B: clonar y ejecutar localmente

### Requisitos

- Git para clonar el proyecto.
- Python 3 **o** cualquier servidor HTTP estático.
- Navegador actualizado (Chrome, Edge o Firefox).
- Acceso a Internet para que se descargue Pyodide durante el arranque inicial.

### Pasos

**1. Clona tu repositorio** (sustituye el usuario y el nombre cuando lo crees):

```bash
git clone https://github.com/USUARIO/REPOSITORIO.git
```

**2. Entra en la carpeta del proyecto:**

```bash
cd REPOSITORIO
```

**3. Inicia un servidor web estático** (o ejecuta `run-local.bat` en Windows o `./run-local.sh` en macOS/Linux):

```bash
python -m http.server 8000
```

En Windows, si `python` no funciona, prueba `py -m http.server 8000`. En macOS o Linux puede usarse `python3 -m http.server 8000`.

**4. Abre la solución:** <http://localhost:8000/>

No abras `index.html` mediante `file://`: los módulos JavaScript, Web Worker y las cargas `fetch()` requieren un origen HTTP.

## Cómo usar cada modalidad

### 01. Motor autónomo

1. Pega un código, carga un archivo o selecciona una demostración.
2. Selecciona el lenguaje y, si es relevante, el entorno o contexto.
3. Pulsa **Analizar** y espera a que se inicialice el motor.
4. Examina **Indicios de IA → Errores → Malas prácticas**, incluyendo ubicación y evidencia.
5. Revisa los cambios sugeridos y prueba cualquier borrador corregido antes de usarlo.

### 02. Prompts para un chat de IA

1. Introduce el código en el editor.
2. Ve a **Prompts preparados** y elige revisión completa o individual.
3. Genera y copia el prompt; pégalo en el asistente que prefieras.
4. Si recibes un JSON válido, regresa a CodeAudit y pégalo en **Revisar respuesta del chat**.
5. Contrasta los hallazgos y el código propuesto. La comparación local requiere ejecutar también el modo 01.

### 03. Auditoría híbrida con API

1. Carga el código y ejecuta **Analizar** para crear la base local.
2. Abre **IA mediante API**, selecciona un proveedor y el modelo disponible.
3. Ingresa tu API key personal si el proveedor la exige; o configura Ollama local.
4. Revisa que el código no contenga secretos, marca el consentimiento y pulsa **Analizar con IA**.
5. Verifica proveedor, modelo, evidencias, posibles discrepancias, parches y código corregido antes de adoptar mejoras.

Los proveedores disponibles en la interfaz incluyen **Google Gemini, GroqCloud, OpenRouter, Ollama y endpoints HTTPS compatibles con el formato OpenAI**. La disponibilidad de modelos y las cuotas dependen del proveedor; usa el botón **Consultar modelos disponibles** cuando corresponda.

## Ollama local (opcional)

Si deseas análisis asistido sin utilizar una API pública de pago, puedes ejecutar un modelo compatible mediante Ollama:

1. Instala Ollama desde <https://ollama.com/>.
2. Descarga un modelo, por ejemplo:

   ```bash
   ollama pull qwen2.5-coder:3b
   ```

3. Asegúrate de que Ollama esté activo. Si no lo está, ejecuta:

   ```bash
   ollama serve
   ```

4. Prueba la lista de modelos:

   ```bash
   ollama list
   ```

5. Ejecuta CodeAudit localmente, selecciona **Ollama**, configura el modelo instalado y acepta el envío. La conexión predeterminada del cliente es `http://localhost:11434/api/chat`.

**Importante:** Ollama está en otro origen. Puede ser necesario configurar `OLLAMA_ORIGINS` para autorizar la dirección local de CodeAudit y reiniciar Ollama. La conexión desde una página HTTPS de GitHub Pages hacia `http://localhost:11434` puede verse impedida por las políticas del navegador. Para probar Ollama se recomienda primero la ejecución local por HTTP.

## Configuración y privacidad

- El motor autónomo examina el **texto del programa** y no lo ejecuta.
- Las claves API se introducen en el formulario y **no se incluyen en el repositorio**.
- El modo por prompts comparte información con el chat externo solo cuando tú la pegas allí.
- El modo API comparte el código con el proveedor elegido **después de tu autorización**.
- Si no quieres enviar código a terceros, utiliza únicamente el motor local.
- **No** publiques claves API en GitHub ni en archivos JavaScript, JSON o Markdown.
- GitHub Pages es estático: no puede proteger una clave privada compartida de forma segura en el navegador.
- La validación de parches por coincidencia de línea no sustituye las pruebas funcionales.

## Limitaciones

- El análisis local **no prueba autoría** de IA: los resultados de procedencia son señales heurísticas.
- La precisión del análisis cambia según el lenguaje y el tamaño de los archivos.
- Las API pueden fallar por cuota, permisos de CORS, modelo inexistente o truncamiento de respuesta.
- Un modelo generativo puede inventar errores o generar reparaciones incorrectas.
- No se garantiza que las tres modalidades detecten exactamente lo mismo; se pueden comparar sus hallazgos.

## Comprobación rápida del repositorio

Ejecuta estas pruebas estructurales (solo usan la biblioteca estándar de Python):

```bash
python -m unittest discover -s tests -v
```

Se comprueban los recursos que necesita `index.html`, los módulos cargados por Pyodide y un análisis Python de prueba. Las pruebas de estructura no sustituyen una prueba de navegador ni llamadas reales a API.

---

**CodeAudit Pro · Solución práctica**
