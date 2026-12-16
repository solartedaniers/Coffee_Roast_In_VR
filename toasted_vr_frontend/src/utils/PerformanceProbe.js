// ================================================================
// PerformanceProbe
// Responsabilidad única: medir si la página se traba. Cuenta las tareas
// largas del hilo principal, los cuadros por segundo y cada cuánto llega
// de verdad el tick de la simulación. Apagada no observa nada.
// ================================================================
const MS_PER_SECOND = 1000;

function percentile(values, fraction) {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const index = Math.min(sorted.length - 1, Math.max(0, Math.ceil(fraction * sorted.length) - 1));
  return Math.round(sorted[index] * 10) / 10;
}

export default class PerformanceProbe {
  constructor({ enabled, scope = window, now = () => window.performance.now() }) {
    this.enabled = enabled;
    this.scope = scope;
    this.now = now;
    this.observer = null;
    this.frameRequest = null;
    this.reset();
  }

  start() {
    if (!this.enabled || this.observer || this.frameRequest) return;
    const Observer = this.scope.PerformanceObserver;
    if (Observer?.supportedEntryTypes?.includes('longtask')) {
      this.observer = new Observer((list) => {
        list.getEntries().forEach((entry) => this.longTaskMs.push(entry.duration));
      });
      this.observer.observe({ type: 'longtask', buffered: false });
    }
    if (this.scope.requestAnimationFrame) {
      const onFrame = (timestamp) => {
        if (this.lastFrameAt !== null) this.frameMs.push(timestamp - this.lastFrameAt);
        this.lastFrameAt = timestamp;
        this.frameRequest = this.scope.requestAnimationFrame(onFrame);
      };
      this.frameRequest = this.scope.requestAnimationFrame(onFrame);
    }
  }

  stop() {
    this.observer?.disconnect();
    this.observer = null;
    if (this.frameRequest !== null) this.scope.cancelAnimationFrame?.(this.frameRequest);
    this.frameRequest = null;
  }

  reset() {
    this.longTaskMs = [];
    this.frameMs = [];
    this.tickGapsMs = [];
    this.lastFrameAt = null;
    this.lastTickAt = null;
  }

  // Se llama cuando la pantalla recibe un tick del tueste; el primero solo marca el punto de partida.
  recordTick() {
    if (!this.enabled) return;
    const at = this.now();
    if (this.lastTickAt !== null) this.tickGapsMs.push(at - this.lastTickAt);
    this.lastTickAt = at;
  }

  summary() {
    const fps = this.frameMs.filter((ms) => ms > 0).map((ms) => MS_PER_SECOND / ms);
    return {
      longTasks: {
        count: this.longTaskMs.length,
        totalMs: Math.round(this.longTaskMs.reduce((sum, ms) => sum + ms, 0)),
        maxMs: this.longTaskMs.length ? Math.round(Math.max(...this.longTaskMs)) : 0,
      },
      fps: { frames: fps.length, p50: percentile(fps, 0.5), p5: percentile(fps, 0.05) },
      tickGapMs: { ticks: this.tickGapsMs.length, p50: percentile(this.tickGapsMs, 0.5),
        p95: percentile(this.tickGapsMs, 0.95), max: percentile(this.tickGapsMs, 1) },
    };
  }
}
