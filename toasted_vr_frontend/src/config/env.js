const defaultApiBaseUrl = 'http://localhost:8081/api/v1';

export const apiBaseUrl = process.env.REACT_APP_API_BASE_URL || defaultApiBaseUrl;

// Cada cuánto se vuelve a pedir una sesión cuya calificación de la IA está pendiente, y cuántas
// veces antes de avisar que está tardando.
export const evaluationPollIntervalMs = Number(process.env.REACT_APP_EVALUATION_POLL_INTERVAL_MS) || 5000;
export const evaluationPollMaxAttempts = Number(process.env.REACT_APP_EVALUATION_POLL_MAX_ATTEMPTS) || 24;

// Sonda para medir si la página se traba (tareas largas, cuadros por segundo y ritmo del tick).
// Solo para mediciones: deja el resumen en window.__roastPerf.
export const performanceProbeEnabled = process.env.REACT_APP_PERF_PROBE === 'true';

// Dónde corre el reloj de la simulación: "worker" (Web Worker, por defecto) o "inline" (el setInterval de
// siempre en el hilo de la página). Cualquier otro valor usa el worker.
export const simulationRunnerMode = process.env.REACT_APP_SIMULATION_RUNNER || 'worker';
