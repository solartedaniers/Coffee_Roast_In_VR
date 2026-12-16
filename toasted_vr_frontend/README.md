# 🖥️☕ Frontend de Toasted VR

Es la aplicación web del simulador, hecha en React con Create React App. Tiene el registro y el inicio de sesión, el simulador de tueste que corre la física en el navegador, el historial de sesiones, el ranking y la retroalimentación de la IA. Solo habla con el backend (`Toasted_VR`), nunca directo con el servicio IA ni con el simulador para Unity.

## 🗂️ Estructura

| Carpeta | Qué tiene |
|---|---|
| 🧩 `src/components` | Componentes de la interfaz. |
| 🪝 `src/hooks` | Hooks propios. |
| 🔌 `src/services` | Llamadas a la API del backend. |
| ⚙️ `src/config` | Lectura de las variables de entorno. |
| 🌐 `src/locals/es.json` | Todos los textos visibles. |
| 🔥 `src/domain/roasting` | La física del tueste y la nota. El simulador para Unity (`roast-simulator/`) importa esta misma carpeta, así que los dos usan exactamente la misma física. |

## 📋 Requisitos

Node 20 o más nuevo (el CI y la imagen de Docker usan Node 20) y npm.

## 💻 Cómo lo corro en el host

```bash
cd toasted_vr_frontend
npm install
npm start
```

🌐 Queda en `http://localhost:3000` y por defecto llama al backend en `http://localhost:8081/api/v1`.

📦 Para generar el build de producción en `build/`:

```bash
npm run build
```

## 🔑 Variables de entorno

Copio `.env.example` a `.env` si quiero cambiar algún valor al correr `npm start`; el `.env` real nunca se sube. En Docker, `REACT_APP_API_BASE_URL` sale del `.env` de la raíz.

| Variable | Qué es |
|---|---|
| 🔗 `REACT_APP_API_BASE_URL` | URL base de la API del backend. |
| ⏱️ `REACT_APP_EVALUATION_POLL_INTERVAL_MS` | Cada cuánto consulto si la calificación de la sesión ya está lista. |
| 🔁 `REACT_APP_EVALUATION_POLL_MAX_ATTEMPTS` | Cuántas veces la consulto antes de dejar de esperar. |
| ⏲️ `REACT_APP_SIMULATION_RUNNER` | Dónde corre el reloj del tueste: `worker` (por defecto) o `inline`. |
| 📈 `REACT_APP_PERF_PROBE` | Con `true` enciendo la sonda que mide si la página se traba. Apagada no hace nada. |

## ⏲️ Reloj del tueste en un Web Worker

Con `worker`, el reloj y la simulación corren en un Web Worker (`roastSimulation.worker.js`) y la página solo recibe el estado de cada tick. El reloj ya no compite con React, y el navegador no lo frena cuando el jugador cambia de pestaña. Con `inline`, la página funciona como antes de la fase 3: el temporizador corre en la página. Los dos modos usan el mismo `SimulationClock` y los mismos comandos, y si el navegador no tiene `Worker` o no lo puede crear, paso solo a `inline`.

Si algo falla en un equipo, lo apago cambiando una línea, sin tocar código:

- Con `npm start` o `npm run build`: `REACT_APP_SIMULATION_RUNNER=inline` en `toasted_vr_frontend/.env`.
- En Docker: `REACT_APP_SIMULATION_RUNNER=inline` en el `.env` de la raíz y `docker compose up -d --build frontend`, porque el valor queda fijo en la imagen.

Probé a mano un tueste completo en cada modo: se guardó, salió la nota con los criterios de la rúbrica y la gráfica final quedó completa. En los dos, el reloj siguió al día al cambiar de pestaña unos minutos.

### 📈 Medición

Con la sonda encendida, un script con Playwright inicia sesión, carga los granos y deja correr el tueste; al final leo `window.__roastPerf.summary()`. Mido tareas largas del hilo principal, FPS y el tiempo real entre ticks (lo ideal es 1000 ms). Equipo de 6 núcleos y 8 GB de RAM, navegador sin pantalla, 5 minutos por escenario. Mido una vez y lo dejo tal cual salió.

| | A: equipo tranquilo, antes | A: equipo tranquilo, con worker | B: Ollama redactando, antes |
|---|---|---|---|
| Tareas largas | 1 (54 ms) | 0 | 119 (31 s en total, la peor de 1966 ms) |
| FPS p50 / p5 | 30 / 29,9 | 15 / 15 | 59,9 / 6 |
| Tick p50 / p95 | 999 / 1011 ms | 999 / 1012 ms | 999 / 1472 ms |
| Tick más lento | 11 243 ms | 1018 ms | 2728 ms |

Con el equipo tranquilo, el worker quitó el salto de 11 s del reloj, pero los FPS bajaron de 30 a 15. No alcancé a saber si esa baja es del navegador sin pantalla o del worker: este equipo se quedó sin RAM al repetir la prueba con pantalla. La medición con Ollama redactando (B), la misma con `OLLAMA_NUM_THREAD=4` y la revisión de los FPS las hago en el PC del salón.

### ⚠️ 401 conocido en la consola

Al volver a la pestaña después de más de 10 minutos sin pedir nada, la consola muestra en rojo un `401` de `GET /api/v1/roasting/ranking/changes`. No es de la fase 3: el aviso de la corona consulta apenas la pestaña se vuelve a ver, el access token ya venció, `apiClient.js` lo renueva con el refresh token y repite la consulta. La sesión sigue normal; el navegador solo deja registrada la primera respuesta.

## 🐳 Docker

El servicio `frontend` del `docker-compose.yml` de la raíz construye la aplicación con Node 20 y la sirve con nginx en el puerto `3000` del host. Lo levanto junto con los demás servicios desde la raíz del repositorio, en PowerShell:

```powershell
docker compose up -d --build
```

💡 `REACT_APP_API_BASE_URL` no queda fija en la imagen: el build lleva un marcador y `entrypoint.sh` lo reemplaza por el valor real cada vez que arranca el contenedor. Así la misma imagen sirve para cualquier URL del backend; para cambiarla defino la variable y recreo solo el contenedor del frontend, sin reconstruir (los comandos están en `Toasted_VR/README.md`).

## 🧪 Tests

```bash
CI=true npm test -- --watchAll=false
```

⚠️ Sin `CI=true`, `npm test` se queda en modo interactivo esperando cambios. En el CI el job `frontend-tests` corre `npm ci`, los tests y `npm run build`.