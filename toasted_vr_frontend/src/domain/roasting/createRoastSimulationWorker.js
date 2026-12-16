// Aparte para que Jest no tenga que leer import.meta: solo se carga cuando el navegador tiene Worker.
export default function createRoastSimulationWorker() {
  return new Worker(new URL('./roastSimulation.worker.js', import.meta.url));
}
