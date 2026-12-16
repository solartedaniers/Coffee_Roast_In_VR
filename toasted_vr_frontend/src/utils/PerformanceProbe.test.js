import PerformanceProbe from './PerformanceProbe';

function fakeScope() {
  const scope = { frames: [], observed: null };
  scope.requestAnimationFrame = (callback) => scope.frames.push(callback);
  scope.cancelAnimationFrame = jest.fn();
  scope.PerformanceObserver = class {
    static supportedEntryTypes = ['longtask'];
    constructor(callback) { scope.observed = callback; }
    observe() {}
    disconnect() {}
  };
  return scope;
}

function runFrame(scope, timestamp) {
  scope.frames.shift()(timestamp);
}

describe('PerformanceProbe', () => {
  it('does not observe or record anything when it is off', () => {
    const scope = fakeScope();
    const probe = new PerformanceProbe({ enabled: false, scope, now: () => 0 });

    probe.start();
    probe.recordTick();
    probe.recordTick();

    expect(scope.frames).toHaveLength(0);
    expect(scope.observed).toBeNull();
    expect(probe.summary().tickGapMs.ticks).toBe(0);
  });

  it('measures long tasks, frames per second and the gap between ticks', () => {
    const scope = fakeScope();
    let clock = 0;
    const probe = new PerformanceProbe({ enabled: true, scope, now: () => clock });

    probe.start();
    runFrame(scope, 0);
    runFrame(scope, 20);
    runFrame(scope, 70);
    scope.observed({ getEntries: () => [{ duration: 80 }, { duration: 120 }] });
    [0, 1000, 2300].forEach((at) => {
      clock = at;
      probe.recordTick();
    });

    const summary = probe.summary();
    expect(summary.longTasks).toEqual({ count: 2, totalMs: 200, maxMs: 120 });
    expect(summary.fps).toEqual({ frames: 2, p50: 20, p5: 20 });
    expect(summary.tickGapMs).toEqual({ ticks: 2, p50: 1000, p95: 1300, max: 1300 });
  });

  it('starts again from zero after a reset', () => {
    let clock = 0;
    const probe = new PerformanceProbe({ enabled: true, scope: fakeScope(), now: () => clock });
    probe.recordTick();
    clock = 1000;
    probe.recordTick();

    probe.reset();

    expect(probe.summary().tickGapMs.ticks).toBe(0);
  });
});
