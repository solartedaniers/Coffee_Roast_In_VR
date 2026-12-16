import RoastSimulationEngine from './RoastSimulationEngine';

export const SIMULATION_COMMANDS = Object.freeze({
  LOAD: 'LOAD',
  TICK: 'TICK',
  CHARGE: 'CHARGE',
  SET_FLAME_POWER: 'SET_FLAME_POWER',
  SET_TARGET_TEMPERATURE: 'SET_TARGET_TEMPERATURE',
  SET_OPERATION_MODE: 'SET_OPERATION_MODE',
  RESET_CHART_VIEW: 'RESET_CHART_VIEW',
  DISCHARGE: 'DISCHARGE',
});

// ================================================================
// SimulationCommands
// Responsabilidad única: aplicar a un estado del tueste lo que pide la
// pantalla o el reloj. Son datos simples para que puedan viajar a un Web
// Worker; la física sigue toda en RoastSimulationEngine.
// ================================================================
export default class SimulationCommands {
  static apply(state, command) {
    switch (command.type) {
      case SIMULATION_COMMANDS.LOAD:
        return command.state;
      case SIMULATION_COMMANDS.TICK:
        return RoastSimulationEngine.tick(state);
      case SIMULATION_COMMANDS.CHARGE:
        return RoastSimulationEngine.charge(state);
      case SIMULATION_COMMANDS.SET_FLAME_POWER:
        return RoastSimulationEngine.setFlamePower(state, command.value);
      case SIMULATION_COMMANDS.SET_TARGET_TEMPERATURE:
        return { ...state, targetTemperature: command.value };
      case SIMULATION_COMMANDS.SET_OPERATION_MODE:
        return { ...state, operationMode: command.mode };
      case SIMULATION_COMMANDS.RESET_CHART_VIEW:
        return { ...state, chartViewResetAtSeconds: state.elapsedSeconds };
      case SIMULATION_COMMANDS.DISCHARGE:
        return RoastSimulationEngine.discharge(state);
      default:
        throw new Error(`Unknown simulation command: ${command.type}`);
    }
  }
}
