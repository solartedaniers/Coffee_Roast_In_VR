# 🤖☕ Servicio IA (Toasted VR)

Aquí tengo separada toda la parte de IA del proyecto: la retroalimentación de cada sesión de tueste, el asistente de voz que responde preguntas durante el tueste y el RAG sobre los PDFs de `rag-docs/`. Es un servicio en Python con FastAPI que corre en el host, fuera de Docker, igual que Ollama.

🔒 Todo corre en mi equipo: Ollama (`phi4-mini` y `nomic-embed-text`), faster-whisper y Piper. Ningún dato de la sesión ni ningún audio sale a Internet; el cliente HTTP del servicio solo acepta la dirección de Ollama.

🔁 La retroalimentación la redacta `phi4-mini` en Ollama. Si no responde a tiempo, la retroalimentación queda vacía y la sesión se ve igual que siempre.

🇪🇸 Al modelo le paso el resultado en español (Desarrollado, Crudo, Quemado u Horneado, como en el historial), porque con el valor interno en inglés lo copiaba en el texto que lee el jugador. La temperatura final la comparo con la franja ideal del puntaje (205–212 °C) y no con el objetivo del jugador, que es el del modo automático: antes un tueste bueno a 207 °C salía "por encima del objetivo". Si el resultado es Desarrollado y la temperatura final, la duración (10–15 min) y el desarrollo (18–22 %) quedaron en rango, le pido que felicite y sugiera repetir la misma estrategia, porque sin eso proponía alargar o acortar el desarrollo y lo sacaba de la franja.

🔒 El frontend y Unity no lo llaman directamente: siguen usando los mismos endpoints del backend (`GET /api/v1/roasting/sessions/{id}/feedback` y `POST /api/v1/admin/rag/ingest`), y el backend le delega el trabajo a este servicio por HTTP.

## 📋 Requisitos

- 🐍 Python 3.12 o superior.
- 🐘 La base de datos del proyecto levantada (`docker compose up -d postgres` desde la raíz). Uso la misma base que el backend y solo toco las tablas del RAG: `rag_ingested_documents` y `rag_document_chunks` (índice HNSW de 768 dimensiones, distancia coseno). Al arrancar no se borra ni se recrea nada: solo se crean si no existen.
- 🦙 Ollama instalado y corriendo en el host. `nomic-embed-text` es el modelo con el que está indexado el RAG y `phi4-mini` redacta la retroalimentación, las respuestas de voz y, si la activo, la calificación:

```bash
ollama pull nomic-embed-text
ollama pull phi4-mini
```

- 🎧 faster-whisper y Piper para el asistente de voz (ver [Instalar la voz local](#-instalar-la-voz-local)).

## 🚀 Cómo lo levanto

1. Creo `IA/.env` a partir de `IA/.env.example` y pongo la contraseña de la base (la misma `POSTGRES_PASSWORD` del `.env` de la raíz). Ese archivo nunca se sube a git.
2. La primera vez creo el entorno virtual desde la carpeta `IA/`:

```bash
py -3.12 -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev,local-voice]"
```

En Linux o macOS es `python3.12 -m venv .venv` y `.venv/bin/python`.

3. Lo arranco:

```bash
.venv/Scripts/python -m app
```

El servicio queda en `http://127.0.0.1:8082`.

4. En el `.env` de la raíz el backend apunta al servicio con `AI_SERVICE_BASE_URL=http://localhost:8082` (backend corriendo en el host) o `DOCKER_AI_SERVICE_BASE_URL=http://host.docker.internal:8082` (backend en Docker).

## 🔌 Endpoints

Son internos, solo para el backend, y no tienen autenticación propia: la autenticación y el rol ADMIN los valida el backend antes de llamarlos. Por eso el servicio escucha por defecto solo en `127.0.0.1`.

| Método | Ruta | Uso |
|---|---|---|
| `POST` | `/api/v1/feedback` | Recibe los datos de la sesión y responde `{"feedback": "..."}` (`null` si el modelo no respondió) |
| `POST` | `/api/v1/rag/ingest` | Ingesta los PDFs de `rag-docs/` que sean nuevos o hayan cambiado |
| `GET` | `/api/v1/alerts/package` | Paquete de alertas proactivas de un nivel, con `ETag` (ver [Alertas proactivas](#alertas-proactivas)) |
| `POST` | `/api/v1/evaluation` | Califica las decisiones de una sesión con la rúbrica (ver [Calificación del tueste](#calificación-del-tueste)); 404 con `EVALUATION_PROVIDER=none` y 503 si el modelo no responde |
| `POST` | `/api/v1/voice/speech` | Lee en voz alta `{"text": "..."}` (la nota y la retroalimentación que arma el backend al terminar el tueste en Unity) con la misma voz del asistente; 400 si pasa de `VOICE_SPEECH_MAX_CHARS` y 503 si Piper no pudo |

El contrato es exactamente el mismo que tenía la versión anterior en Java, así que el backend no cambió. Un cuerpo inválido responde 400.

📥 La ingesta no corre sola al arrancar. Cuando agrego o cambio un PDF en `rag-docs/`, la lanzo desde el backend con un usuario ADMIN (`POST /api/v1/admin/rag/ingest`). Los PDFs que no cambiaron se saltan por su hash, y cada archivo se guarda en una sola transacción: si algo falla a mitad, sus fragmentos anteriores siguen intactos.

También la puedo correr sin el backend, directo contra la base y la tabla de `IA/.env`:

```bash
.venv/Scripts/python -m app.rag.ingest_cli           # solo los PDFs nuevos o cambiados
.venv/Scripts/python -m app.rag.ingest_cli --force   # todos, por ejemplo después de cambiar RAG_TEXT_SPLITTER
```

Imprime el resultado de cada archivo y termina con código 1 si alguno falló. Después de una ingesta con material nuevo reinicio el servicio para vaciar la caché de retroalimentación.

## 📚 PDFs del RAG

En `rag-docs/` hay 16 PDFs. Diez están en el repositorio: los 7 de antes y 3 artículos con licencia CC BY (Münchow et al. 2020, Yang et al. 2016 y Vakaryk et al. 2023). Los otros 6 tienen el prefijo `local-` y no los subo, porque su licencia no me deja publicarlos aquí; git los ignora con la regla `rag-docs/local-*.pdf` de `.gitignore`:

| Archivo | Documento |
|---|---|
| `local-giacalone-2019-common-roasting-defects.pdf` | Giacalone et al. (2019), defectos comunes del tueste (manuscrito aceptado) |
| `local-puerta-2011-composicion-quimica-taza-cafe.pdf` | Puerta (2011), Avances Técnicos 414 |
| `local-osorio-2021-calidad-del-cafe.pdf` | Osorio (2021), La calidad del café (Cenicafé) |
| `local-ramos-criollo-2017-calidad-fisica-sensorial.pdf` | Ramos y Criollo (2017), calidad física y sensorial en La Unión, Nariño |
| `local-gamboa-2013-taza-cafe-especial-chachagui.pdf` | Gamboa, Mosquera y Paz (2013), taza de café especial en Chachagüí |
| `local-campo-ceballos-2020-fluidized-bed-roaster.pdf` | Campo-Ceballos et al. (2020), tostadora de lecho fluidizado |

Para tenerlos en el servidor los copio a mano a `IA/rag-docs/` con estos mismos nombres, por ejemplo desde mi máquina:

```bash
scp rag-docs/local-*.pdf usuario@servidor:/ruta/al/proyecto/IA/rag-docs/
```

Después corro la ingesta (`python -m app.rag.ingest_cli` en el servidor, o `POST /api/v1/admin/rag/ingest` desde el backend) y reinicio el servicio. Sus títulos y autores ya están en `rag-docs/document_titles.json`, marcados con `"distribution": "local"`, y las citas salen igual que las de los demás.

💡 Si falta alguno, nada se rompe: la ingesta trabaja con los PDFs que encuentre, el catálogo de citas solo exige los que no son locales y los tests revisan el set de preguntas aunque falten. Para medir el RAG sí tienen que estar todos, porque sin ellos no se pueden revisar las páginas esperadas.

## 🗃️ Caché de retroalimentación

El backend pide la retroalimentación cada vez que se abre una sesión. Para no hacer esperar al jugador ni ocupar a Ollama en cada apertura, guardo en memoria las respuestas por 24 horas (máximo 500). La llave incluye los datos de la sesión, el nivel y los modelos configurados, así que cambiar de modelo no reutiliza respuestas viejas. La caché se vacía si una ingesta agrega material nuevo y se pierde al reiniciar el servicio. Con `FEEDBACK_CACHE_TTL_SECONDS=0` queda desactivada.

## ⚙️ Configuración

Todo sale de variables de entorno o de `IA/.env` (ver `IA/.env.example`): dirección y puerto, base de datos, modelo y opciones de Ollama, caché, cantidad de fragmentos por consulta (`RAG_TOP_K`) y tamaño de los fragmentos.

`FEEDBACK_TOTAL_TIMEOUT_MILLIS` (125 s por defecto) es el tiempo total que tiene Ollama para redactar la retroalimentación. Siempre lo dejo menor que `AI_SERVICE_FEEDBACK_READ_TIMEOUT_MILLIS` del backend (130 s), para que el backend no se canse de esperar justo cuando Ollama está respondiendo.

`OLLAMA_MAX_CONCURRENT` (1 por defecto) es cuántas generaciones de phi4-mini dejo correr a la vez: la retroalimentación, la voz y las justificaciones de la rúbrica pasan por el mismo semáforo (`OllamaGate`). Cada llamada espera su turno como máximo lo que le queda de su propio tiempo límite; si no alcanza, sale por el camino de siempre cuando Ollama no responde (la frase de no disponible en la voz, el respaldo en la rúbrica, el mensaje de no disponible en la retroalimentación). Los embeddings del RAG no pasan por el semáforo porque son cortos. `OLLAMA_NUM_THREAD` (0 por defecto, Ollama decide) fija cuántos hilos usa Ollama, para dejarle núcleos libres al navegador en equipos con pocos núcleos; lo mando igual en todas las llamadas y en la precarga.

No agregué un pool de hilos propio: las rutas son funciones síncronas y FastAPI ya las corre en su pool, faster-whisper ya tiene su candado y analizar la pregunta con NLTK tarda menos de 1 ms. Cuántas veces la voz da la frase de no disponible mientras se redacta una retroalimentación, con y sin semáforo, lo mido en el PC del salón; este equipo no tiene RAM para correr phi4-mini, el navegador y la medición al tiempo.

`OLLAMA_MODEL` es el mismo modelo para todo y `OLLAMA_NUM_CTX` es el mismo contexto en todas las llamadas, para que Ollama no recargue el modelo entre una y otra. Con `OLLAMA_KEEP_ALIVE=-1` queda cargado en memoria, y al arrancar el servicio lo precarga junto con faster-whisper. Los valores de `IA/.env.example` son para un equipo de 8 GB de RAM sin GPU; ahí mismo dejo comentados los que conviene usar con 16 GB o más.

Del RAG también configuro los filtros sobre lo recuperado (`RAG_DEDUPLICATE_CHUNKS`, `RAG_MAX_CHUNKS_PER_PAGE`, `RAG_CANDIDATE_POOL`) y la partición del texto al indexar (`RAG_TEXT_SPLITTER`, `RAG_MIN_CHUNK_CHARS`, `RAG_REPEATED_LINE_PAGE_RATIO`). Los títulos legibles de cada PDF, que uso en las citas, están en `rag-docs/document_titles.json`: cuando agrego un PDF le agrego su título ahí (un test revisa que no falte ninguno).

## 📊 Evaluación del RAG

Para saber si los fragmentos que llegan al prompt son relevantes, mido la recuperación con un set de preguntas en `eval/rag_questions.json`:

- 43 preguntas de jugador (`player`), cada una con el PDF y la página donde está la respuesta. La página es la del PDF, no la impresa. Las 25 primeras (P01–P25) son de los 7 PDFs de antes y las 18 nuevas (N01–N18), de los 9 PDFs que agregué en la re-ingesta.
- 7 preguntas de café que no tienen respuesta en los PDFs (`negative`).
- Las 4 búsquedas reales de la retroalimentación (`session`), sin etiquetas, que reporto aparte.

Para ampliarlo con PDFs nuevos solo agrego casos al JSON; si una página esperada no existe en `rag-docs/`, la carga falla y lo avisa. Lo que todavía no valido lo marco con `"draft": true`, en la pregunta completa o en una sola página esperada: se reporta en sus propios grupos y no cambia las cifras de las preguntas validadas, así que se pueden comparar con las mediciones anteriores.

```bash
.venv/Scripts/python -m app.rag.diagnostics                       # fragmentos por archivo, archivos fallidos, PDFs sin texto
.venv/Scripts/python -m app.rag.evaluation --label mi-medicion    # hit@k y MRR@10, en eval/results/mi-medicion.json
.venv/Scripts/python -m app.rag.evaluation.compare                # tabla comparativa de todas las mediciones
.venv/Scripts/python -m app.rag.index_builder_cli --table <tabla>  # reindexa en una tabla aparte (solo en bases *_test o *_e2e)
```

La evaluación y el diagnóstico abren la base en solo lectura. Todas las mediciones las hice sobre una copia desechable de las tablas del RAG, nunca sobre la base real. Una mejora solo se quedaba si subía el MRR@10 sin bajar el hit@4; con 25 preguntas, una pregunta mueve 0,04, así que una diferencia de una sola pregunta la tomo como empate.

| Variante | hit@1 | hit@3 | hit@4 | hit@5 | MRR@10 | Δ MRR | neg. con contexto | repetidos | p50 ms |
|---|---|---|---|---|---|---|---|---|---|
| 01-linea-base | 0.32 | 0.44 | 0.52 | 0.60 | 0.409 | +0.000 | 5/5 | 2 | 891 |
| 02-hibrida-rrf | 0.12 | 0.52 | 0.52 | 0.52 | 0.307 | -0.102 | 5/5 | 2 | 1075 |
| 03-hibrida-rrf-filtro-frecuencia | 0.24 | 0.56 | 0.60 | 0.60 | 0.402 | -0.007 | 5/5 | 2 | 533 |
| 04-umbral-0.70 | 0.32 | 0.40 | 0.44 | 0.52 | 0.386 | -0.023 | 5/5 | 2 | 476 |
| 05-sin-repetidos | 0.32 | 0.44 | 0.52 | 0.60 | 0.409 | +0.000 | 5/5 | 0 | 453 |
| 06-sin-repetidos-1-por-pagina | 0.32 | 0.48 | 0.56 | 0.60 | 0.437 | +0.028 | 5/5 | 0 | 465 |
| 07-prefijo-consulta | 0.28 | 0.52 | 0.56 | 0.56 | 0.397 | -0.013 | 5/5 | 3 | 482 |
| 08-prefijo-con-filtros | 0.28 | 0.56 | 0.56 | 0.56 | 0.422 | +0.013 | 5/5 | 0 | 464 |
| 09-traduccion-con-filtros | 0.28 | 0.44 | 0.52 | 0.68 | 0.421 | +0.012 | 5/5 | 0 | 1996 |
| 10-reingesta-python | 0.20 | 0.44 | 0.48 | 0.52 | 0.335 | -0.074 | 5/5 | 0 | 459 |
| 11-reingesta-python-prefijos | 0.24 | 0.36 | 0.40 | 0.56 | 0.359 | -0.050 | 5/5 | 0 | 468 |
| 12-caracteres-250 | 0.12 | 0.40 | 0.52 | 0.56 | 0.293 | -0.116 | 5/5 | 0 | 550 |
| 13-frases-300 | 0.20 | 0.44 | 0.48 | 0.56 | 0.359 | -0.050 | 5/5 | 0 | 483 |
| 14-frases-500 | 0.40 | 0.52 | 0.52 | 0.56 | 0.482 | +0.073 | 5/5 | 0 | 475 |
| 15-frases-700 | 0.16 | 0.48 | 0.56 | 0.60 | 0.336 | -0.073 | 5/5 | 0 | 404 |
| 16-bge-m3-frases-500 | 0.16 | 0.36 | 0.56 | 0.64 | 0.342 | -0.067 | 5/5 | 0 | 464 |
| 17-frases-500-prefijos | 0.28 | 0.52 | 0.52 | 0.64 | 0.422 | +0.013 | 5/5 | 0 | 424 |
| 18-configuracion-final | 0.32 | 0.48 | 0.56 | 0.60 | 0.437 | +0.028 | 5/5 | 0 | 416 |

La latencia de la línea base (891 ms) incluye cargar el modelo en frío; con el modelo ya cargado la misma búsqueda tarda unos 450 ms, así que los filtros no agregan tiempo.

✅ Lo que se quedó:

- **Quitar fragmentos repetidos y tomar uno por página** (05 y 06, activos por defecto): el prompt deja de recibir textos repetidos y el MRR sube de 0,409 a 0,437. No exige reindexar.
- **Citas validadas** (archivo, página y título): `RagContextRetriever.find_relevant_passages` devuelve cada fragmento con su cita solo si el PDF existe y la página está dentro de él. El prompt de la retroalimentación sigue recibiendo exactamente los mismos textos.
- **Partición por frases de 500 caracteres** (14), activa por defecto desde la re-ingesta con los 16 PDFs (21): limpia el PDF (une palabras cortadas, quita encabezados repetidos, nombres de glifo sueltos, números de línea y la bibliografía) y junta frases completas. Fue la mejor variante medida con los 7 PDFs (MRR 0,482, hit@1 0,40) y lo siguió siendo con los 16.

↩️ Lo que revertí, con sus mediciones guardadas como evidencia:

- **Búsqueda híbrida con RRF** (02 y 03): la búsqueda de texto en español la dominan palabras como "café" o "tueste", que aparecen en más del 19 % de los fragmentos. Quitándolas mejora, pero aun así no supera a la línea base.
- **Umbral de relevancia** (04): con nomic-embed-text la similitud de los fragmentos correctos (mediana 0,71) y la del mejor fragmento de las preguntas sin respuesta (0,71–0,76) se solapan, así que cualquier umbral quita aciertos antes que ruido. Por eso las 5 negativas siempre reciben contexto.
- **Prefijos `search_query:` / `search_document:` de nomic** (07, 08, 11 y 17): no mejoraron en ningún índice.
- **Traducir la consulta con un LLM en la nube** (09 y `09b-traduccion-union-por-posicion.txt`): sube mucho las preguntas cuya respuesta está en los PDFs en inglés (MRR 0,20 → 0,65), pero desplaza a los españoles; ninguna forma de unir los resultados supera a 06 y cada consulta tarda ~1,5 s más.
- **Modelo multilingüe bge-m3** (16): con la misma partición queda por debajo de nomic (0,342 contra 0,482). Revisándolo, varias de sus respuestas son páginas relevantes que no están entre las esperadas: es una limitación de etiquetar por página.

🔎 Un hallazgo importante: el índice actual (1243 fragmentos) lo armó la versión en Java, cuyo lector de PDF dejaba el texto con muchos espacios. Reingestar los mismos PDFs con el lector de Python, sin ningún otro cambio, deja 390 fragmentos y baja el MRR a 0,335 (10). Por eso, cuando reingeste, lo hago con la partición por frases de 500 y no con la de caracteres.

### 🔄 Re-ingesta con los PDFs nuevos

Con los 9 PDFs nuevos (16 en total) repetí la comparación sobre una copia desechable de la base, con el set ampliado a 43 preguntas de jugador y 7 negativas. A 7 de las preguntas de antes (P01, P02, P03, P05, P08, P22 y P25) les agregué páginas de los PDFs nuevos que también las responden.

| Variante | hit@1 | hit@3 | hit@4 | hit@5 | MRR@10 | neg. con contexto | p50 ms |
|---|---|---|---|---|---|---|---|
| 19-control-indice-java-set-nuevo | 0.19 | 0.28 | 0.33 | 0.35 | 0.254 | 7/7 | 378 |
| 20-reingesta-16-caracteres-700 | 0.12 | 0.26 | 0.30 | 0.30 | 0.219 | 7/7 | 381 |
| 21-reingesta-16-frases-500 | 0.26 | 0.40 | 0.42 | 0.42 | 0.344 | 7/7 | 382 |
| 22-indice-java-mas-9-nuevos-frases-500 | 0.23 | 0.40 | 0.44 | 0.44 | 0.329 | 7/7 | 403 |

- **19:** el índice de Java de siempre (7 PDFs), sin los nuevos.
- **20:** los 16 PDFs con la partición por caracteres de 700 (1014 fragmentos).
- **21:** los 16 PDFs con la partición por frases de 500 (1231 fragmentos), limpiando además los nombres de glifo sueltos y los números de línea del manuscrito de Giacalone.
- **22:** lo que haría la ingesta normal sin forzar: deja el índice de Java de los 7 PDFs viejos y agrega solo los 9 nuevos con frases de 500.

Por grupo de PDFs de cada pregunta:

| Variante | PDFs de antes (P01–P25) | PDFs nuevos en español (N12–N18) | PDFs nuevos en inglés (N01–N11) | Total (43) |
|---|---|---|---|---|
| 19 | 0.437 (hit@4 0.56) | 0.000 (hit@4 0.00) | 0.000 (hit@4 0.00) | 0.254 (hit@4 0.33) |
| 20 | 0.280 (hit@4 0.36) | 0.342 (hit@4 0.57) | 0.000 (hit@4 0.00) | 0.219 (hit@4 0.30) |
| 21 | 0.457 (hit@4 0.52) | 0.482 (hit@4 0.71) | 0.000 (hit@4 0.00) | 0.344 (hit@4 0.42) |
| 22 | 0.433 (hit@4 0.56) | 0.473 (hit@4 0.71) | 0.000 (hit@4 0.00) | 0.329 (hit@4 0.44) |

Las cifras son MRR@10. Me quedé con la 21, que es la que uso ahora por defecto (`RAG_TEXT_SPLITTER=sentences`, `RAG_CHUNK_SIZE_CHARS=500`): es la mejor en el total y en los dos grupos que se pueden recuperar. En los PDFs de antes sube de 0,437 a 0,457; en el hit@4 baja de 0,56 a 0,52, que es una sola pregunta y lo tomo como empate. La 22 es más barata de aplicar, pero queda por debajo de la 21 en los tres grupos, así que reingesté todo con `--force`.

### ⚠️ Limitación: los PDFs en inglés

El buscador casi no encuentra los PDFs en inglés cuando la pregunta es en español. En la variante 21 las 11 preguntas que se responden con Münchow, Yang, Vakaryk, Giacalone o Campo-Ceballos sacan 0,000 de MRR, mientras que las 7 de los PDFs nuevos en español sacan 0,482. De los 540 fragmentos que devolvieron las 54 búsquedas, solo 6 son de los PDFs en inglés. Tampoco cuentan las páginas en inglés que les agregué a las preguntas de antes: el grupo P01–P25 da lo mismo con ellas o sin ellas.

No es un problema del índice. Las mismas preguntas hechas en inglés sí llegan a la página correcta de cada uno de esos PDFs. Es el límite de `nomic-embed-text` para relacionar textos de dos idiomas, que ya había medido al traducir la consulta (09).

En la práctica:

- **El asistente de voz y la retroalimentación se apoyan sobre todo en los PDFs en español** (los 7 de antes y los de Cenicafé, Ramos y Criollo y Gamboa). Ahí está casi todo lo que necesita un jugador.
- **La rúbrica cita los PDFs en inglés de forma directa**, en el texto de cada criterio de `config/roast_rubric.json`, sin pasar por el buscador. Por ejemplo, el criterio del gas después del primer crack se apoya en Münchow et al. (2020).
- Los PDFs en inglés quedan indexados igual, así que se aprovechan si el jugador pregunta en inglés.

## 🎙️ Asistente de voz

Durante el tueste el jugador puede preguntar por voz y oír la respuesta en pocos segundos. Unity llama al backend (`POST /api/v1/roasting/assistant/questions`) y el backend llama aquí a `POST /api/v1/voice/questions` con el audio, el usuario, su nivel y el estado del tueste. El contrato completo para Unity está en [docs/unity-voice-contract.md](docs/unity-voice-contract.md).

Cada pregunta pasa por cuatro pasos, todos locales:

1. 🎧 **Voz a texto:** faster-whisper con el modelo `small` en int8 y el vocabulario del tueste como prompt (`FASTER_WHISPER_*`). Las frases que Whisper inventa con el silencio ("Gracias por ver el video"…) se filtran con `config/whisper_silence_phrases.json` y responden 422.
2. 📚 **Fragmentos del RAG:** los más cercanos (`VOICE_RAG_TOP_K`, 2 por defecto) a la pregunta, con su cita validada.
3. 💬 **Respuesta:** `phi4-mini` en Ollama con salida JSON estricta (el esquema va como `format`), máximo 3 frases, adaptada al nivel del jugador y con las 2 últimas respuestas del mismo intento como contexto. Para aconsejar el gas también le paso la guía de la web (`config/roast_guide.json`, recortada en frases completas hasta `VOICE_GUIDE_MAX_CHARS`), que es el mismo texto de `es.json`: el test `roastGuideContract.test.js` del frontend comprueba que coincide y que trae los números de `RoastConstants.js`. El objetivo de temperatura solo aparece en el estado después del primer crack: antes, "faltan 83 °C del objetivo" hacía que pidiera subir el gas en pleno secado. El modelo tiene que decir qué fuentes usó (PDFs, el estado del tueste o la guía); si no usa ninguna o cita una que no se le dio, el asistente se abstiene en vez de inventar. Además, cada cifra de la respuesta (temperatura, porcentaje de gas, tiempo) tiene que aparecer en los fragmentos que citó, en el estado del tueste o en la guía (si los citó) o en la pregunta, con un margen de redondeo de `VOICE_FIGURE_TOLERANCE`. Las frases con cifras sin respaldo se quitan y, si no queda ninguna, se abstiene: es un simulador para enseñar y una cifra inventada enseña algo falso. El prompt le pide al modelo dar solo la dirección ("baja un poco el gas") cuando no tiene una cifra con respaldo. Solo reviso cifras escritas con dígitos, que es como el prompt le pide escribirlas. Si la respuesta JSON pasa de `OLLAMA_VOICE_NUM_PREDICT` tokens queda cortada y se responde la frase fija.
4. 🔊 **Texto a voz:** Piper con `es_MX-claude-high`.

Si el modelo no responde a tiempo, el jugador oye una frase fija ("No puedo responder en este momento…"). Esa frase y la de abstención están en `config/voice_messages.json` y su audio se genera al arrancar y queda guardado en `voice-cache/`, así que se oyen al instante.

Mientras el servicio arranca (frases fijas, precarga de los modelos y audio de las alertas, unos 30 s en mi equipo) la voz no transcribe ni llama al modelo: responde de una vez la frase `warming_up` ("Todavía me estoy preparando…"), con estado `UNAVAILABLE`. Medí que una pregunta en medio del arranque compite por la CPU con la carga de los modelos y con Piper y no alcanza a responder en los 25 s.

Límites (todos en `IA/.env`): una pregunta a la vez y 6 por minuto por jugador, audio de hasta 15 s y 600 000 bytes, y 25 s en total por pregunta (`VOICE_TOTAL_TIMEOUT_MILLIS`, menor que los 30 s que espera el backend en `AI_SERVICE_VOICE_READ_TIMEOUT_MILLIS`).

### 🗄️ Tablas nuevas

Al arrancar se crea, si no existe, `voice_assistant_exchanges` (historial de preguntas y respuestas por usuario e intento, con proveedores y latencia). No tiene endpoint de consulta todavía.

### 🎧 Instalar la voz local

faster-whisper se instala con el extra `local-voice` (`pip install -e ".[dev,local-voice]"`). El modelo `small` convertido a CTranslate2 lo descargo una sola vez de https://huggingface.co/Systran/faster-whisper-small (`config.json`, `model.bin`, `tokenizer.json` y `vocabulary.txt`) en `voice-runtime/faster-whisper-small/`, que git ignora. El servicio lo abre sin conexión (`local_files_only`), así que nunca lo descarga solo.

#### 🐦 Piper

Piper va en `IA/voice-runtime/`, que git ignora. Lo descargo solo de las fuentes oficiales:

- Ejecutable: release `2023.11.14-2` de https://github.com/rhasspy/piper/releases (`piper_windows_amd64.zip` en Windows, `piper_linux_x86_64.tar.gz` en Ubuntu). Lo descomprimo en `voice-runtime/piper/`.
- Voz: `es_MX-claude-high.onnx` y `es_MX-claude-high.onnx.json` de https://huggingface.co/rhasspy/piper-voices (carpeta `es/es_MX/claude/high/`). Los dejo en `voice-runtime/voices/`.

En Windows las rutas por defecto ya apuntan ahí. En Ubuntu el ejecutable no tiene `.exe`, así que en `IA/.env` pongo:

```bash
PIPER_EXECUTABLE=voice-runtime/piper/piper
PIPER_MODEL=voice-runtime/voices/es_MX-claude-high.onnx
```

y le doy permiso de ejecución con `chmod +x voice-runtime/piper/piper`.

### ⏱️ Latencia medida

Con todo local, en mi equipo de 8 GB sin GPU y VS Code cerrado, cada pregunta tarda entre 21,6 y 25,5 s: faster-whisper 2,5–4 s, RAG 0,6–1 s, `phi4-mini` 16–20 s y Piper 1,7 s. La precarga de los modelos al arrancar tarda unos 10 s.

Las tablas de abajo son de octubre, cuando la voz usaba proveedores en la nube (Groq para transcribir y responder, Azure para la voz). Ya los quité del proyecto; las dejo como referencia de la diferencia de latencia.

Medí con el servicio real desde mi equipo con Windows, contra una copia desechable de la base, con preguntas de 2–3 s:

| Pregunta | Resultado | Voz a texto | RAG | Respuesta | Voz | Total servidor | Total cliente |
|---|---|---|---|---|---|---|---|
| ¿Qué pasa con el grano en el primer crack? | ANSWERED | — | — | — | Azure | 6,3 s | 6,9 s |
| ¿Debería bajar el gas ahora? (calor 80 %, +14 °C/min) | ANSWERED | 1,0 s | 0,7 s | 1,2 s | Azure 3,0 s | 5,9 s | 6,7 s |
| ¿Quién ganó el mundial de 2014? | ABSTAINED | 1,3 s | 0,7 s | 0,8 s | caché 0 s | 2,7 s | 3,6 s |
| ¿Y cuánto tiempo falta para eso? | ABSTAINED | 1,1 s | 0,8 s | 1,1 s | caché 0 s | 3,0 s | 3,7 s |
| Audio sin voz | 422 SILENT_AUDIO | — | — | — | — | — | 1,2 s |
| ¿Qué pasa con el grano en el primer crack? (solo Piper) | ANSWERED | 1,3 s | 0,8 s | 1,7 s | Piper 4,5 s | 8,3 s | 9,1 s |

Después lo medí por la ruta completa, como lo hará Unity: backend local con un usuario de prueba de nivel principiante (creado solo en la copia de la base), servicio IA de la rama y el mismo script con `--backend` y su JWT:

| Pregunta | Resultado | Voz a texto | RAG | Respuesta | Voz | Total servidor IA | Total cliente |
|---|---|---|---|---|---|---|---|
| Sin token | 401 | — | — | — | — | — | 0,02 s |
| Audio de 1,28 MB | 413 AUDIO_TOO_LARGE | — | — | — | — | — | 0,9 s |
| ¿Debería bajar el gas ahora? (primera, modelo de embeddings en frío) | ANSWERED | 1,2 s | 2,2 s | 2,2 s | Azure 3,9 s | 9,4 s | 10,4 s |
| ¿Qué pasa con el grano en el primer crack? | ANSWERED | 1,1 s | 0,7 s | 1,9 s | Azure 2,2 s | 5,9 s | 6,7 s |
| ¿Y cuánto tiempo falta para eso? | ABSTAINED | 1,2 s | 0,9 s | 1,6 s | caché 0 s | 3,8 s | 4,6 s |

El backend agrega menos de 0,2 s frente a llamar directo al servicio IA; el resto de la diferencia entre el cliente y el servidor es mandar el audio y recibir el WAV en base64. En la segunda y la tercera el filtro de cifras quitó frases: una temperatura que el modelo no sacó del PDF que citó y un tiempo que calculó por su cuenta.

En esas mediciones el paso más lento era generar la voz, porque esperaba el audio completo antes de responder.

### 🔍 Análisis de la pregunta (modo sombra)

Después de transcribir, el asistente puede analizar la pregunta: temas del tueste (gas, primer crack, temperatura, fase…), cifras con su unidad y si se refiere a la respuesta anterior ("¿y eso es mucho?"). Por ahora corre en **modo sombra**: el resultado solo va al log con su tiempo, y la respuesta no cambia aunque el análisis falle. Con `QUESTION_ANALYZER=none`, que es el valor por defecto, no se analiza nada.

- 🧩 **Dos estrategias intercambiables** por configuración (`QUESTION_ANALYZER=spacy|nltk`):
  - spaCy (`es_core_news_sm`) saca lemas: "bajo" → "bajar".
  - NLTK (Punkt, stopwords y Snowball) saca raíces: "bajarle" → "baj".
  - El vocabulario está en `config/question_vocabulary.json` y se normaliza igual que la pregunta.
- 📦 **Instalación:** solo en el entorno de la IA, con `pip install -e ".[nlp]"`, `python -m spacy download es_core_news_sm` y los datos `punkt_tab` y `stopwords` de NLTK, que dejo en `.venv/nltk_data`. Si faltan, el análisis solo deja de registrarse.
- 🧪 **Medición:** `scripts/question_analysis_report.py` compara los dos contra `eval/voice/analysis_cases.json`. Son 54 preguntas escritas como las diría un estudiante en voz alta ("¿ya le bajo al gas?", "cuanto le falta pal crack", "¿y eso es mucho?"), incluidas 6 que no son del tueste y 5 sobre la fase y el estado. Las etiqueté a mano por lo que quiere decir el estudiante, no por las palabras del vocabulario. El resultado queda en `eval/results/question-analysis.json`.

Primera medición, con la lista y el vocabulario cerrados antes de correrla y sin ajustes después:

| Analizador | Precisión de temas | Recall de temas | Temas exactos | Dentro o fuera del tueste | Seguimiento | Cifras | p50 | p95 |
|---|---|---|---|---|---|---|---|---|
| spaCy | 94,7 % | 62,1 % | 61,1 % | 77,8 % | 88,9 % | 100 % | 4,6 ms | 6,4 ms |
| NLTK | 93,8 % | 77,6 % | 70,4 % | 87,0 % | 90,7 % | 100 % | 0,9 ms | 1,2 ms |

- **Lo que hacen bien los dos:**
  - Ninguna de las 6 preguntas que no son del tueste se tomó como del tueste.
  - Las cifras con y sin unidad salieron bien en todos los casos.
  - Cuando encuentran un tema casi siempre es correcto: la precisión pasa del 93 %.
- **Dónde fallan:**
  - **Temas que no se dicen:** "entonces ¿le bajo o no?" (gas) y "¿y si lo dejo hasta 215?" (temperatura). Ninguno de los dos los puede sacar solo con las palabras.
  - **Verbos que spaCy etiqueta mal:** "saco", "cargo" y "descargo" quedan como sustantivos y no llegan al lema del vocabulario. Por eso spaCy pierde más recall que NLTK, que corta la raíz sin importar la categoría.
  - **Seguimiento:** las trampas a propósito ("¿qué es eso del desarrollo?", "¿ese olor a pan es normal?") se marcaron como seguimiento, porque basta con ver "eso" o "ese" en la frase. No hubo ningún seguimiento real sin detectar.
  - **Fase y estado:** de las 5 preguntas, los dos reconocieron solo "¿en qué fase voy?" y "¿cómo voy?". "¿cuánto llevo?", "¿a cuánto está el grano?" y "¿ya pasé el secado?" no dicen ninguna palabra del vocabulario de su tema.
- **Tiempo:** los dos tardan pocos milisegundos por pregunta, nada frente a los 16–20 s del modelo.

#### Segunda medición: vocabulario v2

Después de la primera medición mejoré el vocabulario solo para los fallos que encontré. Las preguntas y sus etiquetas no cambiaron. La primera medición sigue en `eval/results/question-analysis.json` (vocabulario del commit `56030e3`) y la segunda está en `eval/results/question-analysis-v2.json`.

Qué agregué al vocabulario:

- **Preguntas de estado:** "cuánto llevo" (tiempo), "a cuánto está" (temperatura) y "ya pasé" (fase).
- **Verbos que spaCy etiqueta como sustantivo o adjetivo:** "saco" y "descargo" en descarga, "cargo" en carga.
- **Otros términos:**
  - "apagar" en descarga.
  - "al principio" en carga.
  - "le bajo" y "le subo" en gas, porque en el simulador lo único que el jugador sube o baja es el gas.

| Medida | spaCy v1 | spaCy v2 | NLTK v1 | NLTK v2 |
|---|---|---|---|---|
| Precisión de temas | 94,7 % | 95,9 % | 93,8 % | 94,5 % |
| Recall de temas | 62,1 % | 81,0 % | 77,6 % | 89,7 % |
| Temas exactos | 61,1 % | 77,8 % | 70,4 % | 83,3 % |
| Dentro o fuera del tueste | 77,8 % | 88,9 % | 87,0 % | 94,4 % |
| Seguimiento | 88,9 % | 88,9 % | 90,7 % | 90,7 % |
| Cifras | 100 % | 100 % | 100 % | 100 % |
| Preguntas de fase y estado bien (de 5) | 2 | 4 | 2 | 5 |
| p50 / p95 | 4,6 / 6,4 ms | 2,3 / 3,5 ms | 0,9 / 1,2 ms | 0,3 / 0,4 ms |

La precisión no bajó: los términos nuevos no hicieron que ninguna de las 6 preguntas fuera del tueste pareciera del tueste. Lo que sigue fallando es lo que no se puede sacar de las palabras: "¿y si lo dejo hasta 215?", "¿lo pongo en 40 o en 50 %?" y "¿qué hago si se me pasa de 220?", donde el tema solo se entiende por la cifra o por la conversación. spaCy además se queda sin "¿se me estancó o qué?" y sin el secado en "¿ya pasé el secado?", porque en esas frases lematiza distinto que en el vocabulario. Las diferencias de tiempo entre las dos mediciones son ruido de la máquina: el código del análisis no cambió.

Me quedo con **NLTK** como analizador. En la v2 gana en todas las medidas de temas, reconoce las 5 preguntas de fase y estado que va a responder el siguiente paso, tarda menos de 1 ms y no necesita descargar un modelo, solo los datos de Punkt y las stopwords. Su punto débil son las raíces que chocan ("para" y "parar" quedan las dos en "par"); en esta lista no causó errores en la v2.

### ⚡ Respuestas directas del estado del tueste

Con un analizador elegido (`QUESTION_ANALYZER=nltk`, el que recomiendo) y `STATE_ANSWERS_ENABLED=true`, las preguntas simples sobre el estado del tueste se responden sin el RAG ni `phi4-mini`, solo con los datos de `roastState` que manda Unity: temperatura del grano, fase, si ya pasó el secado, gas, tiempo transcurrido, primer crack y cuánto falta para el objetivo.

- 🎯 **Solo si está seguro:** la pregunta tiene que coincidir con una sola intención de `config/state_questions.json` y su tema tiene que ser el que detecta el analizador. Además no puede traer cifras, pedir consejo ("por qué", "debo", "está bien", "es normal"…) ni depender de la respuesta anterior, y el dato tiene que venir en `roastState`. Si algo de eso falla, la pregunta sigue al RAG y al modelo como siempre. Por ejemplo, "¿cuánto le falta?" antes del primer crack va al modelo, porque no hay un dato de cuánto falta que no sea inventado.
- 📝 **Frases:** salen de `config/state_answers.json`, con espacios para los valores ("El grano está a {temperature} °C."). Antes de responder reviso que cada cifra esté en el estado del tueste, igual que con las respuestas del modelo.
- 🔌 **Contrato:** no cambia. La respuesta sale `ANSWERED`, sin citas y con `providers.answer = "roast-state"`.

Medición (`scripts/state_answers_report.py`, resultado en `eval/results/state-answers.json`). Uso las preguntas de estado de `eval/voice/analysis_cases.json` con tres estados fijos (secado, Maillard y desarrollo), definidos en `eval/voice/state_cases.json`. Las demás preguntas de la lista se corren con el estado de desarrollo y todas deben pasar al modelo:

| Medida | Resultado |
|---|---|
| Preguntas de estado que se esperaba responder | 9 |
| Respondidas bien, con la frase exacta esperada | 9 |
| Pasaron al modelo sin necesidad | 0 |
| Preguntas que debían ir al modelo | 49 |
| Pasaron al modelo | 49 |
| Respuestas equivocadas | 0 |
| Tiempo por pregunta (p50 / p95) | 0,4 / 0,8 ms |

Frente a los 16–20 s que tarda `phi4-mini` en responder una pregunta por voz, estas preguntas se contestan en menos de 1 ms más la voz de Piper. La lista no tiene preguntas del gas actual ni de "¿ya sonó el crack?": esas dos intenciones están probadas en los tests, pero no entran en esta medición.

## Alertas proactivas

Durante el tueste el asistente también habla por su cuenta, como un profesor al lado: carga fuera de rango, subida muy rápida o muy lenta, estancamiento, tueste lento o largo, primer crack, desarrollo y riesgo de quemado. Las reglas no corren aquí: armo un paquete por nivel con las reglas como datos, la frase del nivel y su audio ya sintetizado, y Unity lo descarga al empezar el tueste y lo evalúa localmente cada segundo. Así no hay latencia de red, funciona sin WiFi y cada frase se sintetiza una sola vez. El contrato y la especificación del evaluador para Unity están en [docs/unity-proactive-alerts-contract.md](docs/unity-proactive-alerts-contract.md).

- 📒 **Catálogo:** `config/proactive_alerts.json`. Cada regla dice de dónde sale cada umbral: *Fuente* (PDFs o tesis), *Parámetro de diseño* (reglas del simulador sin respaldo en los PDFs) o *Propuesto* (valores míos, afinados con el simulador). Se valida al arrancar: señales, operadores, niveles y una frase por nivel.
- 🔥 **Reglas de quemado:** aviso a 215 °C, segundo crack inminente a 218 °C y techo superado por encima de 220 °C. El estancamiento de Maillard solo cuenta antes del primer crack y el desarrollo avisa con el DTR en 18 % y 22 %.
- 🎚️ **Niveles:** el backend entrega solo el paquete del nivel del jugador (INTERMEDIATE si no tiene). BEGINNER e INTERMEDIATE reciben las 18 reglas con frases distintas; ADVANCED recibe 13, sin la guía de subida del secado, el aviso de primer crack cercano ni los refuerzos LOW.
- 📢 **Canal de voz:** una sola voz con prioridades CRITICAL > HIGH > NORMAL > LOW, cola de 5 s, LOW nunca espera y mínimo 8 s entre alertas que no son CRITICAL. Mientras el jugador graba una pregunta solo se muestra el subtítulo.
- 🔊 **Audio:** se genera al arrancar, en segundo plano, con la misma voz y el mismo `voice-cache/` del asistente. Las 49 frases de los tres niveles se sintetizan una sola vez. Si una frase no se pudo sintetizar va con audio `null` y se reintenta en el siguiente pedido.
- 🏷️ **ETag:** el backend reenvía `If-None-Match` y responde 304 si Unity ya tiene esa versión. Tiempo para sintetizar lo que falte en un pedido: `ALERTS_PACKAGE_TIMEOUT_MILLIS` (20 s), menor que los 30 s de `AI_SERVICE_ALERTS_READ_TIMEOUT_MILLIS` en el backend.

| Método | Ruta | Uso |
|---|---|---|
| `GET` | `/api/v1/alerts/package?level=BEGINNER` | Paquete del nivel (sin `level`, el nivel por defecto del catálogo), con `ETag` y 304 |

### 🧪 Simulador de alertas

Con `scripts/alert_simulator.py` veo qué alerta suena en cada curva, en qué segundo y cuántas por nivel, sin Unity:

```bash
.venv/Scripts/python scripts/alert_simulator.py --phrases          # curvas de prueba del repositorio
.venv/Scripts/python scripts/alert_simulator.py --csv curva.csv    # curvas propias, una fila por segundo
.venv/Scripts/python scripts/alert_simulator.py --catalog copia.json --summary   # probar umbrales
```

Las curvas de prueba (`eval/alerts/curves.json`) salen del simulador del frontend, sin modificar su física, y son lo que marca la sonda del grano. Con ellas genero los vectores de conformidad (`eval/alerts/conformance.json`, con `python -m app.alerts.conformance`) que Unity usa para comprobar su evaluador en C#; un test falla si el catálogo cambia y no los regenero.

Alertas por tueste en la revisión 4, con las curvas de prueba del repositorio:

| Curva | BEGINNER | INTERMEDIATE | ADVANCED |
|---|---|---|---|
| Buena | 5 | 5 | 2 |
| Quemada | 10 | 10 | 7 |
| Horneada | 10 | 10 | 6 |
| Cruda | 1 | 1 | 0 |
| Con caída | 6 | 6 | 4 |
| Carga baja | 6 | 6 | 3 |
| Sobredesarrollada | 7 | 7 | 4 |

La subida de las alertas empieza de nuevo en la carga, porque ahí el termómetro pasa de marcar el aire a marcar la sonda del grano.

En la revisión 3 el termómetro del simulador pasó a ser una sonda metida en la masa de grano, como en la máquina real: al cargar se enfría poco a poco hasta el punto de retorno, cerca de los 2 min, y ahí termina la carga. Por eso la subida lenta del secado espera 90 s después del retorno y el estancamiento del secado 30 s (la sonda arranca despacio, igual que en los tuestes del experto), y el pico y el techo de quemado cuentan desde el retorno.

En la revisión 4 recalibré el gas con los tuestes del experto y ajusté los umbrales de subida a lo que alcanza la física nueva, como parámetros de diseño. Lo medí con 400 granos al azar: siguiendo la guía, la subida redondeada llega como máximo a 17 °C/min, y con el gas al 100 % llega a 20. Por eso la subida rápida del secado y el riesgo de chamuscado avisan desde 18 °C/min y se rearman al bajar a 16: siguiendo la guía no suenan nunca, y con el gas al 100 % la subida rápida suena en 65 de 400 tuestes y el chamuscado en 28. Los refuerzos de buen ritmo van de 10 a 17 °C/min en el secado y de 5 a 17 después, y en la curva buena vuelven a sonar los dos.

También agregué el aviso de tueste lento: a los 9 min, si la sonda sigue bajo 182 °C y no hay primer crack, pide subir el gas. No reemplaza el de tueste largo de los 13 min. Con la guía al pie de la letra suena en 62 de los 112 tuestes que se pasarían de 12 min, y en 54 de esos 62 subir el gas a tiempo deja el primer crack en 12 min o antes; en los que iban bien suena en 75 de 1 888. En las curvas horneada y con caída el canal lo descarta porque llega 2 s después de otra alerta y entre alertas hay un mínimo de 8 s; en la horneada sigue avisando el de tueste largo.

## Calificación del tueste

Cada sesión tiene una nota final que combina las reglas del simulador con una calificación de las decisiones del jugador: `0.7 × qualityScore + 0.3 × nota de la rúbrica`, con un tope de 50 si el resultado tiene un defecto (crudo, quemado u horneado). Los pesos, el tope y los rangos de la calificación (Excelente 85, Bueno 70, Regular 50) están en `app.roast-evaluation` del backend.

- 📝 **Rúbrica:** `config/roast_rubric.json`, en estado *DRAFT*. Tiene cuatro criterios: gas en el secado, subida hasta el primer crack, gas después del primer crack y reacción a las alertas. Cada uno dice de dónde sale: *Fuente*, *Inferencia* o *Parámetro de diseño*. Con los PDFs nuevos, el criterio del gas después del primer crack pasó de inferencia a fuente: Münchow et al. (2020) dice que el tueste necesita menos energía al final, cuando se vuelve exotérmico. Lo complementa el calor que genera el grano según Bustos-Vanegas et al. (2025). Si el jugador descarga menos de 30 s después del primer crack, el criterio solo se califica si ya había bajado el gas. Las fuentes y los umbrales se cambian en ese archivo sin tocar código.
- 🧮 **Quién calcula qué:** el código mide los hechos sobre la traza (porcentaje en la franja, demoras de corrección, estancamientos, minuto del primer crack, bajada del gas, reacción a cada alerta). **El nivel de 0 a 3 de cada criterio lo deciden reglas**, con la tabla `levelRules` de `config/roast_rubric.json`. **La IA (phi4-mini) no decide ningún nivel:** solo redacta para el jugador la justificación del nivel que ya decidieron las reglas. La nota de la rúbrica la calculo yo: `100 × suma de niveles / (3 × criterios que aplican)`. Los criterios que no aplican quedan fuera del denominador.
- 🧠 **Modelo:** con `EVALUATION_PROVIDER=ollama`, `OLLAMA_MODEL` redacta las justificaciones en una sola llamada, con temperatura 0 y semilla fija (`EVALUATION_OLLAMA_*`). Si no responde a tiempo o su texto no sirve, el jugador ve la justificación de respaldo de la rúbrica para ese nivel; la nota no cambia y la ruta siempre responde. Por defecto está en `none`: la ruta `/api/v1/evaluation` no existe, el backend recibe 404, marca la calificación como no disponible sin reintentar y vale la nota de las reglas.
- 🤖 **Modo automático:** no se califica (`NOT_APPLICABLE`), porque el gas no lo maneja el jugador. Esas sesiones no entran al ranking.
- 📈 **Traza:** el contrato de lo que Unity debe enviar está en [docs/unity-roast-trace-contract.md](docs/unity-roast-trace-contract.md).

### ✅ Validación de la rúbrica

`scripts/evaluation_validation.py` corre la rúbrica (`EVALUATION_PROVIDER=ollama`) sobre los casos de `eval/evaluation/cases.json`. Son 19 trazas con el nivel que le corresponde a cada criterio, que fijé leyendo la rúbrica y no las respuestas del modelo. Mide el acuerdo con el nivel esperado y la repetibilidad corriendo cada caso varias veces:

```bash
.venv/Scripts/python scripts/evaluation_validation.py --runs 5
```

Las validaciones de esta sección son de octubre y las corrí con Groq `openai/gpt-oss-120b`, que ya quité del proyecto. Sus resultados quedan en `eval/results/` como referencia para comparar el modelo local.

Resultado con la rúbrica `draft-2026-10-29` y 5 corridas por caso (`eval/results/evaluation-draft-2026-10-29.json`):

| Medida | Valor |
|---|---|
| Niveles calificados | 255 |
| Acuerdo exacto | 100 % (255 de 255) |
| Acuerdo a un nivel | 100 % |
| Criterios con el mismo nivel en las 5 corridas | 100 % (51 de 51) |
| Casos calificados con la misma nota en las 5 corridas | 17 de 17 |
| Criterios aplicados y estado (AUTO) | Sin diferencias |

Frente a la versión `draft-2026-10-28` (`eval/results/evaluation-draft-2026-10-28.json`, 99,6 % de acuerdo exacto), el cambio está en `drying_slow_late_fix`: el jugador corrige el gas a los 80 s y antes el modelo puso 0 en vez de 1 en una de las 5 corridas, porque el nivel 1 no decía nada del tiempo. Ahora el texto aclara que la corrección cuenta aunque llegue después de 60 s y antes de terminar el secado, y las 5 corridas dieron 1. El caso nuevo `short_development_gas_lowered` descarga 25 s después del primer crack con el gas ya bajado, y el modelo le dio 3 en el gas después del crack en las 5 corridas. Hubo 1 intento con timeout de conexión que se recuperó solo con el reintento.

#### Justificaciones para el jugador (`draft-2026-10-30`)

En la web salían justificaciones como "No estuviste en la franja (inBandPercent = 0)…", que un caficultor no entiende. En la versión `draft-2026-10-30` cambié el prompt para que el modelo le hable al jugador en segunda persona y en español sencillo, sin nombres de los hechos, sin "=", sin hablar de niveles, requisitos ni franja, con temperaturas enteras y tiempos en minutos y segundos. También le pido que primero elija el nivel con los hechos y después escriba la justificación, y que solo cuente lo que está en los hechos.

Además, antes de guardar reviso cada justificación en el servicio (`app/evaluation/justification_guard.py`). Si trae algo interno, la limpio. Si no se puede limpiar, le pido al modelo una sola vez que la reescriba con el nivel fijo, y si sigue mal uso un texto de respaldo por criterio y nivel que está en `config/roast_rubric.json`. El nivel y la nota nunca cambian por esto. Las sesiones que ya estaban guardadas conservan su justificación.

Como esta vez solo cambió la redacción, corrí una sola vuelta de los 18 casos. La repetibilidad de 5 corridas es la que medí arriba con `draft-2026-10-29`. El script guarda el resultado después de cada caso y muestra el avance:

```bash
.venv/Scripts/python scripts/evaluation_validation.py --runs 1
```

Resultado de la primera corrida con esta versión:

| Medida | Valor |
|---|---|
| Niveles calificados | 51 |
| Acuerdo exacto | 100 % (51 de 51) |
| Justificaciones con nombres internos | 0 |
| De dónde salió cada justificación | 46 del modelo, 3 reescritas, 2 de respaldo |
| Tokens del modelo | 42.428 en 22 llamadas |

Tres justificaciones reales de esa corrida:

- Secado, nivel 3: "Durante todo el secado la temperatura subió a buen ritmo y no tuviste que mover el gas."
- Subida hasta el primer crack, nivel 1: "El primer crack llegó a los 14 min, fuera de la ventana de 8‑12 min, aunque la temperatura no se estancó."
- Gas después del primer crack, nivel 1: "Bajaste el gas 5 puntos, pero lo hiciste 1 min 50 s después del primer crack."

Después de esa corrida ajusté dos detalles de la redacción. En `gas_small_drop` una justificación decía "no fue suficiente para el nivel más alto", así que ahora también bloqueo "para el nivel", "el nivel más alto" y "el nivel más bajo". En el secado de `first_crack_very_late` otra mencionaba correcciones del gas que no hubo, así que agregué al prompt que solo cuente lo que está en los hechos. Comprobé esos dos casos con el mismo modelo: los niveles quedaron iguales (1 y 2), y las justificaciones ya no hablan de niveles ni inventan correcciones. Por ejemplo: "Bajaste el gas poco después del primer crack, aunque solo en 2 puntos, y evitaste que la temperatura alcanzara los 215 °C."

#### Validación con la física recalibrada

Recalibré el simulador con los tuestes del experto, así que reconstruí los casos que salen de la curva buena (primer crack a los 10 min 24 s y descarga a los 13 min 1 s). La franja de subida del secado bajó a 5–18 °C/min, igual que las alertas, y la reacción a las alertas ahora cuenta el aviso de tueste lento (`ROAST_RUNNING_SLOW`, se espera subir el gas), con el caso nuevo `slow_alert_reacted`. Corrí una vuelta de los 19 casos (`eval/results/evaluation-draft-2026-10-30.json`):

| Medida | Valor |
|---|---|
| Niveles calificados | 55 |
| Acuerdo exacto | 100 % (55 de 55) |
| Criterios aplicados y estado (AUTO) | Sin diferencias |
| Justificaciones con nombres internos | 0 |
| De dónde salió cada justificación | 50 del modelo, 2 reescritas, 3 de respaldo |
| Tokens del modelo | 47.942 en 25 llamadas, contando 2 de la prueba de la retroalimentación |

El caso del tueste lento quedó con 3 en el secado, 2 en la subida hasta el primer crack (12 min 30 s), 3 en el gas después del crack y 3 en la reacción a las alertas.

#### Prueba de los consejos con la guía nueva

Después probé con el mismo modelo que la retroalimentación y el asistente de voz aconsejen lo mismo que la guía de la web:

| Caso | Respuesta |
|---|---|
| Retroalimentación, tueste según la guía (206,6 °C, 13 min 2 s, desarrollo 20 %) | Felicita y sugiere repetir la misma carga y el mismo tiempo total |
| Retroalimentación, gas al 50 % después del crack y descarga tarde (216,3 °C, desarrollo 28 %) | Dice que la temperatura final se pasó del rango y que el desarrollo fue largo; sugiere volver a cerca del 20 % ajustando el calor después del crack |
| Voz a los 4 min, 126 °C, gas al 50 % y subida de 14 °C por minuto | "Mantén el gas al 50 %" |
| Voz a 185 °C con el gas al 50 % | "Baja el gas al 40 %. Mantén esa potencia hasta que suene el primer crack" |
| Voz justo después del primer crack | "Baja el gas al 20 %" |
| Voz 1 min después del crack con el gas todavía al 50 % | "Baja el gas al 20 %" |

En el borde de la regla, con la subida justo en 16 °C por minuto, el asistente pidió bajar a 40 %, aunque la guía lo pide solo si sube más de 16.

Los tests de `tests/test_evaluation_validation.py` revisan sin llamar al modelo que cada caso aplique exactamente los criterios que espera y que los casos cubran todos los niveles.

### ⚖️ Rúbrica con niveles por reglas (diciembre)

Con phi4-mini decidiendo el nivel, la rúbrica no servía en este equipo: en la prueba del 8 de diciembre dio 1 de 3 niveles exactos y tardó entre 37 y 56 s. Por eso separé las dos tareas:

| Tarea | Quién la hace |
|---|---|
| Medir los hechos en la traza | Código (`DecisionFactsExtractor`) |
| Decidir el nivel de 0 a 3 de cada criterio | **Reglas** (`levelRules` en `config/roast_rubric.json`, `LevelRules`) |
| Calcular la nota de la rúbrica | Código |
| Redactar la justificación que lee el jugador | **IA (phi4-mini)**, con el nivel ya decidido |
| Justificación si la IA no responde en 30 s o su texto no sirve | Texto de respaldo de la rúbrica |

Cada nivel de `levelRules` es una lista de alternativas; basta que se cumpla una, y cada alternativa exige todas sus condiciones. Una condición compara un hecho con un parámetro de la rúbrica (`{"fact": "reactedPercent", "op": "lt", "param": "alertReactedLow"}`), así que no hay ningún umbral en el código. Los niveles se revisan de peor a mejor y gana el primero que se cumple, siguiendo la regla de la rúbrica "si queda entre dos niveles, elige el más bajo". Escribí las reglas solo a partir de los textos de los niveles, sin mirar los niveles esperados de `cases.json`, con tres decisiones:

- Un solo movimiento del gas en la dirección equivocada en el secado da 0, como dice el texto del nivel 0.
- "La mayor parte del secado fuera de la franja" es menos del 60 % en la franja (`dryingInBandLow`).
- Si el jugador bajó el gas a tiempo después del primer crack pero el grano igual llegó a 215 °C, le corresponde 2.

La versión de la rúbrica pasó a `rules-2026-12-15`, para que el backend distinga estas calificaciones de las de octubre. El contrato con el backend y la nota combinada 70/30 no cambian.

Medí una sola vez, con los mismos 19 casos y 55 niveles, 3 corridas por caso, VS Code cerrado y phi4-mini ya cargado (`eval/results/evaluation-rules-2026-12-15.json`):

```bash
EVALUATION_PROVIDER=ollama .venv/Scripts/python scripts/evaluation_validation.py --runs 3 --output eval/results/evaluation-rules-2026-12-15.json
```

| Medida | Groq, octubre (la IA decide el nivel) | Reglas + phi4-mini, diciembre |
|---|---|---|
| Niveles calificados | 55 (1 corrida) | 165 (55 × 3 corridas) |
| Acuerdo exacto | 100 % | 96,4 % |
| Acuerdo a ±1 nivel | 100 % | 98,2 % |
| Criterios con el mismo nivel en todas las corridas | 100 % | 100 % |
| Gas en el secado (exacto) | 100 % | 88,9 % (48 de 54) |
| Subida hasta el primer crack (exacto) | 100 % | 100 % |
| Gas después del primer crack (exacto) | 100 % | 100 % |
| Reacción a las alertas (exacto) | 100 % | 100 % |
| Justificaciones con nombres internos | 0 | 0 |
| De dónde salió la justificación | 50 del modelo, 2 reescritas, 3 de respaldo | 78 de phi4-mini, 87 de respaldo |
| Tiempo por calificación (p50 / p95 / máximo) | — | 27,4 / 31,9 / 33,8 s |
| Calificaciones de más de 40 s (límite del backend) | — | 0 de 57 |

La estabilidad del nivel sale 100 % por construcción, porque las reglas siempre dan lo mismo para la misma traza. Lo que varía entre corridas es el texto y el tiempo.

Los dos desacuerdos son del gas en el secado y vienen del orden de peor a mejor:

| Caso | Hechos | Esperado | Reglas |
|---|---|---|---|
| `drying_fast_quick_fix` | Secado muy rápido todo el tiempo (0 % en la franja), corregido bajando el gas a los 10 s | 3 | 1 (las 3 corridas) |
| `drying_fast_slow_fix` | Igual, pero corregido a los 45 s | 2 | 1 (las 3 corridas) |

El texto del nivel 3 dice "en la franja al menos el 80 % del secado, **o** cada vez que se salió el jugador corrigió el gas en 20 s o menos", y el nivel 2 tiene un "o" parecido con correcciones de hasta 60 s. Con 0 % en la franja, las reglas se detienen antes en el nivel 1 ("menos del 60 % en la franja, pero hubo al menos una corrección"), sin llegar a la alternativa de la corrección rápida. Los textos de la rúbrica no dicen cuál de las dos condiciones pesa más; el modelo de octubre le dio prioridad a la corrección. No cambié las reglas después de medir.

Sobre el tiempo: las 54 calificaciones que llamaron al modelo tardaron entre 12,4 y 33,8 s, siempre por debajo de los 40 s que espera el backend (las otras 3 son del caso en modo automático, que no llama al modelo y tarda 0 s). En 87 de las 165 justificaciones (53 %) phi4-mini no alcanzó a responder dentro de los 30 s de `EVALUATION_OLLAMA_READ_TIMEOUT_MILLIS` y el jugador vio el texto de respaldo; el nivel y la nota fueron los mismos.

#### Segunda medición: corrección rápida en el secado (`rules-v2-2026-12-15`)

Los dos desacuerdos de la primera medición tenían la misma causa. Si el jugador estuvo casi todo el secado fuera de la franja, las reglas lo dejaban en 1 aunque hubiera corregido el gas rápido en todas las salidas. Pedagógicamente, corregir a tiempo todas las salidas debe pesar más que el porcentaje fuera de la franja.

El texto de la rúbrica ya lo dice:
- El nivel 3 admite "**o** cada vez que se salió el jugador corrigió el gas en 20 s o menos".
- El nivel 2 admite "**o** las correcciones llegaron entre 20 y 60 s".
- El nivel 1 describe al jugador que corrigió tarde ("aunque haya llegado después de 60 s").

Por eso el cambio mínimo es solo en el nivel 1 de `DRYING_GAS`. Ahora exige, además de "menos del 60 % en la franja", que haya alguna salida sin corregir o que la corrección más lenta pase de 60 s. Los niveles 0, 2 y 3, los demás criterios y los umbrales no cambian.

| Situación (menos del 60 % en la franja) | Primera medición | Segunda medición |
|---|---|---|
| Corrigió todas las salidas en 20 s o menos | 1 | 3 |
| Corrigió todas, la más lenta entre 20 y 60 s | 1 | 2 |
| Corrigió todas, pero alguna después de 60 s | 1 | 1 |
| Dejó alguna salida sin corregir | 1 | 1 |
| No corrigió ninguna, o movió el gas al revés | 0 | 0 |

La primera medición se queda como está (`eval/results/evaluation-rules-2026-12-15.json`). La segunda la corrí una sola vez con los mismos 19 casos, 3 corridas por caso, VS Code cerrado y phi4-mini cargado (`eval/results/evaluation-rules-v2-2026-12-15.json`):

```bash
EVALUATION_PROVIDER=ollama .venv/Scripts/python scripts/evaluation_validation.py --runs 3 --output eval/results/evaluation-rules-v2-2026-12-15.json
```

| Medida | Groq, octubre | Reglas, primera medición | Reglas, segunda medición |
|---|---|---|---|
| Niveles calificados | 55 (1 corrida) | 165 | 165 |
| Acuerdo exacto | 100 % | 96,4 % | 100 % |
| Acuerdo a ±1 nivel | 100 % | 98,2 % | 100 % |
| Mismo nivel en todas las corridas | 100 % | 100 % | 100 % |
| Gas en el secado (exacto) | 100 % | 88,9 % | 100 % |
| Los otros tres criterios (exacto) | 100 % | 100 % | 100 % |
| Desacuerdos | 0 | 2 casos | 0 |
| De dónde salió la justificación | 50 del modelo, 2 reescritas, 3 de respaldo | 78 de phi4-mini, 87 de respaldo | 67 de phi4-mini, 98 de respaldo |
| Tiempo por calificación (p50 / p95 / máximo) | — | 27,4 / 31,9 / 33,8 s | 30,3 / 31,2 / 32,2 s |
| Calificaciones de más de 40 s | — | 0 de 57 | 0 de 57 |

Los niveles ya coinciden con los esperados en todos los casos, igual que con Groq en octubre. Ahora los decide el código, así que dan lo mismo en cada corrida y no dependen del modelo. Las justificaciones de respaldo subieron de 87 a 98: con el nivel decidido, phi4-mini sigue sin alcanzar a redactar dentro de los 30 s en más de la mitad de los criterios.

## 🖥️ Servidor Ubuntu

`AI_SERVER_ADDRESS` define en qué interfaz escucha el servicio (por defecto `127.0.0.1`). En Docker Desktop (Windows) eso basta, porque `host.docker.internal` llega al localhost del host. En un servidor Linux no: el contenedor del backend llega al host por la IP del gateway de la red de Docker, y en Linux `host.docker.internal` no existe salvo que se declare en el compose. Ahí hago esto:

1. Busco la IP del gateway de la red del compose (`docker network inspect <red> --format '{{(index .IPAM.Config 0).Gateway}}'`, normalmente algo como `172.18.0.1`).
2. Levanto el servicio con `AI_SERVER_ADDRESS` en esa IP (o `0.0.0.0` si el firewall bloquea el puerto 8082 desde fuera).
3. En el `.env` de la raíz pongo `DOCKER_AI_SERVICE_BASE_URL=http://<esa IP>:8082`.

## 🧪 Tests

```bash
.venv/Scripts/python -m pytest -q
```

Corren sin base de datos, sin Ollama, sin faster-whisper y sin Piper (las llamadas y los modelos son simulados). En el CI los corre el job `ai-tests`. Los tests del prompt y de la consulta al RAG comparan byte a byte contra salidas grabadas en `tests/snapshots/` con el código original en Java, para asegurar que la migración no cambió lo que se le envía al modelo.

Los tests de `tests/integration/` usan un PostgreSQL real y solo corren si defino `AI_TEST_DB_URL` con una base desechable (el nombre debe terminar en `_test` o `_e2e`; se niegan a correr contra otra):

```bash
AI_TEST_DB_URL=jdbc:postgresql://localhost:5433/toasted_vr_ai_test .venv/Scripts/python -m pytest -q tests/integration
```

En Windows uso `127.0.0.1` en vez de `localhost` en `OLLAMA_BASE_URL` y en las URLs de la base cuando mido: con `localhost` cada embedding tardaba ~3 s en lugar de ~0,7 s (probablemente porque prueba IPv6 primero).