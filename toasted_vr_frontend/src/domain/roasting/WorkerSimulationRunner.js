import { SIMULATION_COMMANDS } from './SimulationCommands';

// ================================================================
// WorkerSimulationRunner
// Responsabilidad única: hablar con el Web Worker que corre el reloj y la
// simulación fuera del hilo de la página. Cada orden viaja como mensaje;
// el worker responde con el estado nuevo y avisa también cada tick.
// ================================================================
export default class WorkerSimulationRunner {
  constructor(initialState, onState, worker) {
    this.onState = onState;
    this.worker = worker;
    this.nextRequestId = 1;
    this.pending = new Map();
    this.worker.onmessage = ({ data }) => this.receive(data);
    this.worker.onerror = (error) => console.error('Simulation worker failed:', error);
    // Sin requestId: la respuesta llega como un tick más y nadie la espera.
    this.worker.postMessage({ command: { type: SIMULATION_COMMANDS.LOAD, state: initialState } });
  }

  dispatch(command) {
    const requestId = this.nextRequestId++;
    return new Promise((resolve) => {
      this.pending.set(requestId, resolve);
      this.worker.postMessage({ requestId, command });
    });
  }

  receive({ state, requestId }) {
    this.onState(state);
    const resolve = this.pending.get(requestId);
    if (resolve) {
      this.pending.delete(requestId);
      resolve(state);
    }
  }

  dispose() {
    this.worker.terminate();
    this.pending.clear();
  }
}
