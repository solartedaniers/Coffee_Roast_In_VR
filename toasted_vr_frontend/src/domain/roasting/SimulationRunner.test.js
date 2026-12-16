import RoastSimulationEngine from './RoastSimulationEngine';
import SimulationClock from './SimulationClock';
import SimulationCommands, { SIMULATION_COMMANDS } from './SimulationCommands';
import InlineSimulationRunner from './InlineSimulationRunner';
import WorkerSimulationRunner from './WorkerSimulationRunner';
import SimulationRunnerFactory, { SIMULATION_RUNNER_MODES } from './SimulationRunnerFactory';
import {
  OPERATION_MODES,
  PHASES,
  PREHEAT_TICK_INTERVAL_MS,
  ROASTING_TICK_INTERVAL_MS,
} from './RoastConstants';

const SETTINGS = { chargeTemperature: 190, targetTemperature: 210, operationMode: OPERATION_MODES.MANUAL };

function fakeTimers() {
  const timers = { active: new Map(), nextId: 1 };
  timers.setInterval = (callback, ms) => {
    const id = timers.nextId++;
    timers.active.set(id, { callback, ms });
    return id;
  };
  timers.clearInterval = (id) => timers.active.delete(id);
  timers.only = () => [...timers.active.values()][0];
  timers.fire = (times = 1) => {
    for (let i = 0; i < times; i++) timers.only().callback();
  };
  return timers;
}

describe('SimulationCommands', () => {
  it('applies each command with the same engine functions the page used before', () => {
    const preheat = RoastSimulationEngine.startPreheat(SETTINGS);

    expect(SimulationCommands.apply(preheat, { type: SIMULATION_COMMANDS.TICK }))
      .toEqual(RoastSimulationEngine.tick(preheat));
    expect(SimulationCommands.apply(preheat, { type: SIMULATION_COMMANDS.SET_FLAME_POWER, value: 40 }).flamePowerPercent)
      .toBe(40);
    expect(SimulationCommands.apply(preheat, { type: SIMULATION_COMMANDS.SET_TARGET_TEMPERATURE, value: 205 })
      .targetTemperature).toBe(205);
    expect(SimulationCommands.apply(preheat, { type: SIMULATION_COMMANDS.SET_OPERATION_MODE, mode: OPERATION_MODES.AUTO })
      .operationMode).toBe(OPERATION_MODES.AUTO);
    expect(SimulationCommands.apply(preheat, { type: SIMULATION_COMMANDS.DISCHARGE }).phase).toBe(PHASES.FINISHED);
  });

  it('rejects an unknown command', () => {
    expect(() => SimulationCommands.apply({}, { type: 'NOPE' })).toThrow('NOPE');
  });
});

describe('SimulationClock', () => {
  it('runs only while the oven is on, at the pace of each phase', () => {
    const timers = fakeTimers();
    const ticks = [];
    const clock = new SimulationClock(RoastSimulationEngine.createInitialState(SETTINGS), (s) => ticks.push(s), timers);
    expect(timers.active.size).toBe(0);

    clock.dispatch({ type: SIMULATION_COMMANDS.LOAD, state: RoastSimulationEngine.startPreheat(SETTINGS) });
    expect(timers.only().ms).toBe(PREHEAT_TICK_INTERVAL_MS);
    timers.fire(3);
    expect(ticks).toHaveLength(3);

    clock.dispatch({ type: SIMULATION_COMMANDS.CHARGE });
    expect(timers.active.size).toBe(1);
    expect(timers.only().ms).toBe(ROASTING_TICK_INTERVAL_MS);

    clock.dispatch({ type: SIMULATION_COMMANDS.DISCHARGE });
    expect(timers.active.size).toBe(0);
  });

  it('gives the same states as calling the engine directly', () => {
    const timers = fakeTimers();
    const preheat = RoastSimulationEngine.startPreheat(SETTINGS);
    const clock = new SimulationClock(preheat, () => {}, timers);
    let expected = preheat;

    timers.fire(40);
    for (let i = 0; i < 40; i++) expected = RoastSimulationEngine.tick(expected);

    expect(clock.state).toEqual(expected);
  });
});

describe('InlineSimulationRunner', () => {
  it('reports every change and answers each command with the new state', async () => {
    const timers = fakeTimers();
    const states = [];
    const runner = new InlineSimulationRunner(RoastSimulationEngine.createInitialState(SETTINGS), (s) => states.push(s), timers);

    const preheat = await runner.dispatch({ type: SIMULATION_COMMANDS.LOAD, state: RoastSimulationEngine.startPreheat(SETTINGS) });
    timers.fire(2);
    runner.dispose();

    expect(preheat.phase).toBe(PHASES.PREHEAT);
    expect(states).toHaveLength(3);
    expect(timers.active.size).toBe(0);
  });
});

describe('WorkerSimulationRunner', () => {
  function fakeWorker() {
    return { posted: [], postMessage(message) { this.posted.push(message); }, terminate: jest.fn() };
  }

  it('sends the initial state, then resolves each command with the reply that carries its id', async () => {
    const worker = fakeWorker();
    const states = [];
    const initial = RoastSimulationEngine.createInitialState(SETTINGS);
    const runner = new WorkerSimulationRunner(initial, (s) => states.push(s), worker);
    expect(worker.posted[0].command).toEqual({ type: SIMULATION_COMMANDS.LOAD, state: initial });

    const reply = runner.dispatch({ type: SIMULATION_COMMANDS.DISCHARGE });
    const { requestId } = worker.posted[1];
    worker.onmessage({ data: { state: { phase: PHASES.ROASTING } } });
    worker.onmessage({ data: { requestId, state: { phase: PHASES.FINISHED } } });

    await expect(reply).resolves.toEqual({ phase: PHASES.FINISHED });
    expect(states.map((s) => s.phase)).toEqual([PHASES.ROASTING, PHASES.FINISHED]);
    runner.dispose();
    expect(worker.terminate).toHaveBeenCalled();
  });
});

describe('SimulationRunnerFactory', () => {
  const initialState = RoastSimulationEngine.createInitialState(SETTINGS);
  const workerScope = { Worker: function Worker() {}, setInterval: jest.fn(), clearInterval: jest.fn() };

  it('uses the Web Worker by default and for unknown values', () => {
    const worker = { postMessage: jest.fn(), terminate: jest.fn() };
    const create = (mode) => SimulationRunnerFactory.create({
      mode, initialState, onState: () => {}, scope: workerScope, workerFactory: () => () => worker,
    });

    expect(create(SIMULATION_RUNNER_MODES.WORKER)).toBeInstanceOf(WorkerSimulationRunner);
    expect(create('anything')).toBeInstanceOf(WorkerSimulationRunner);
  });

  it('runs on the page with "inline", without Worker, or when the worker cannot start', () => {
    const create = (mode, scope, workerFactory) =>
      SimulationRunnerFactory.create({ mode, initialState, onState: () => {}, scope, workerFactory });
    const failing = () => () => { throw new Error('blocked'); };
    jest.spyOn(console, 'warn').mockImplementation(() => {});

    expect(create(SIMULATION_RUNNER_MODES.INLINE, workerScope)).toBeInstanceOf(InlineSimulationRunner);
    expect(create(SIMULATION_RUNNER_MODES.WORKER, { setInterval: jest.fn(), clearInterval: jest.fn() }))
      .toBeInstanceOf(InlineSimulationRunner);
    expect(create(SIMULATION_RUNNER_MODES.WORKER, workerScope, failing)).toBeInstanceOf(InlineSimulationRunner);
    console.warn.mockRestore();
  });
});
