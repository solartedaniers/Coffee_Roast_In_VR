import RoastSimulationEngine from './RoastSimulationEngine';
import { SIMULATION_COMMANDS } from './SimulationCommands';
import { OPERATION_MODES } from './RoastConstants';

const SETTINGS = { chargeTemperature: 190, targetTemperature: 210, operationMode: OPERATION_MODES.MANUAL };

describe('roastSimulation.worker', () => {
  it('loads the state, answers each order with its requestId and stops its clock with the page timers', () => {
    jest.useFakeTimers();
    const posted = jest.spyOn(window, 'postMessage').mockImplementation(() => {});
    require('./roastSimulation.worker');
    const initial = RoastSimulationEngine.startPreheat(SETTINGS);

    window.onmessage({ data: { command: { type: SIMULATION_COMMANDS.LOAD, state: initial } } });
    window.onmessage({ data: { requestId: 7, command: { type: SIMULATION_COMMANDS.SET_FLAME_POWER, value: 40 } } });

    expect(posted.mock.calls[0][0]).toEqual({ requestId: undefined, state: initial });
    expect(posted.mock.calls[1][0].requestId).toBe(7);
    jest.advanceTimersByTime(1000);
    expect(posted.mock.calls.length).toBeGreaterThan(2);
    expect(posted.mock.calls[2][0].requestId).toBeUndefined();

    window.onmessage({ data: { requestId: 8, command: { type: SIMULATION_COMMANDS.DISCHARGE } } });
    window.onmessage = null;
    posted.mockRestore();
    jest.useRealTimers();
  });
});
