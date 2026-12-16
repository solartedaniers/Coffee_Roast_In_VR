import InlineSimulationRunner from './InlineSimulationRunner';
import WorkerSimulationRunner from './WorkerSimulationRunner';

export const SIMULATION_RUNNER_MODES = Object.freeze({ WORKER: 'worker', INLINE: 'inline' });

function loadWorkerFactory() {
  // Carga perezosa: ese módulo usa import.meta, que Jest no entiende, y en los tests no hay Worker.
  // eslint-disable-next-line global-require
  return require('./createRoastSimulationWorker').default;
}

// ================================================================
// SimulationRunnerFactory
// Responsabilidad única: elegir dónde corre la simulación según el
// interruptor REACT_APP_SIMULATION_RUNNER. Con "inline", o si el
// navegador no puede crear el Web Worker, queda en el hilo de la página.
// ================================================================
export default class SimulationRunnerFactory {
  static create({ mode, initialState, onState, scope = window, workerFactory = loadWorkerFactory }) {
    if (mode !== SIMULATION_RUNNER_MODES.INLINE && typeof scope.Worker === 'function') {
      try {
        return new WorkerSimulationRunner(initialState, onState, workerFactory()());
      } catch (error) {
        console.warn('Simulation worker unavailable, running on the page:', error);
      }
    }
    return new InlineSimulationRunner(initialState, onState, scope);
  }
}
