import SimulationClock from './SimulationClock';

// ================================================================
// InlineSimulationRunner
// Responsabilidad única: correr la simulación en el hilo de la página,
// con el setInterval de siempre. Es el modo "inline" del interruptor y el
// respaldo cuando el navegador no tiene Web Workers (y en los tests).
// ================================================================
export default class InlineSimulationRunner {
  constructor(initialState, onState, timers = window) {
    this.onState = onState;
    this.clock = new SimulationClock(initialState, onState, timers);
  }

  dispatch(command) {
    const state = this.clock.dispatch(command);
    this.onState(state);
    return Promise.resolve(state);
  }

  dispose() {
    this.clock.dispose();
  }
}
