import SimulationClock from './SimulationClock';

// Web Worker de la simulación: el reloj y RoastSimulationEngine corren aquí, fuera del hilo de la
// página. Responde cada orden con su requestId y manda cada tick sin requestId.
// eslint-disable-next-line no-restricted-globals
const scope = self;
let clock = null;

scope.onmessage = ({ data }) => {
  const { requestId, command } = data;
  if (!clock) {
    clock = new SimulationClock(command.state, (state) => scope.postMessage({ state }), scope);
  }
  scope.postMessage({ requestId, state: clock.dispatch(command) });
};
