import RoastSimulationEngine from './RoastSimulationEngine';
import RoastPacingProfile from './RoastPacingProfile';
import SimulationCommands, { SIMULATION_COMMANDS } from './SimulationCommands';

// ================================================================
// SimulationClock
// Responsabilidad única: llevar el estado del tueste y su reloj. Corre
// solo mientras el horno está encendido, al ritmo de cada fase
// (RoastPacingProfile), y avisa cada tick con onTick. Los temporizadores
// se reciben de afuera: los de la página o los de un Web Worker.
// ================================================================
export default class SimulationClock {
  constructor(initialState, onTick, timers) {
    this.state = initialState;
    this.onTick = onTick;
    this.timers = timers;
    this.intervalId = null;
    this.intervalMs = null;
    this.schedule();
  }

  dispatch(command) {
    this.state = SimulationCommands.apply(this.state, command);
    this.schedule();
    return this.state;
  }

  dispose() {
    this.stop();
  }

  tick() {
    this.onTick(this.dispatch({ type: SIMULATION_COMMANDS.TICK }));
  }

  schedule() {
    const intervalMs = RoastSimulationEngine.isRunning(this.state.phase)
      ? RoastPacingProfile.forPhase(this.state.phase).tickIntervalMs
      : null;
    if (intervalMs === this.intervalMs) return;
    this.stop();
    if (intervalMs !== null) {
      this.intervalMs = intervalMs;
      this.intervalId = this.timers.setInterval(() => this.tick(), intervalMs);
    }
  }

  stop() {
    if (this.intervalId !== null) this.timers.clearInterval(this.intervalId);
    this.intervalId = null;
    this.intervalMs = null;
  }
}
