import ChartGeometry, { CHART_PADDING } from './ChartGeometry';
import { CHART_FLOOR_REFERENCE_TEMP_C, CHART_TIME_WINDOW_SECONDS } from './RoastConstants';

const DATA = [
  { time: 0, temp: 100 },
  { time: 60, temp: 150 },
  { time: 120, temp: 180 },
];

describe('ChartGeometry', () => {
  it('needs at least two points', () => {
    expect(ChartGeometry.compute({ data: [DATA[0]], targetTemperature: 210, chartStepC: 33 })).toBeNull();
  });

  it('draws the curve at a fixed pace and keeps the reference lines inside the axis', () => {
    const geometry = ChartGeometry.compute({ data: DATA, targetTemperature: 210, chartStepC: 33 });
    const pxPerSecond = 754 / CHART_TIME_WINDOW_SECONDS;
    const minTick = geometry.ticks[0].temp;
    const maxTick = geometry.ticks[geometry.ticks.length - 1].temp;
    const yOf = (temp) => geometry.plotH - ((temp - minTick) / (maxTick - minTick)) * geometry.plotH;
    const expectedPath = DATA.map((point, i) =>
      `${i === 0 ? 'M' : 'L'}${(point.time * pxPerSecond).toFixed(1)},${yOf(point.temp).toFixed(1)} `).join('');

    expect(minTick).toBeLessThanOrEqual(CHART_FLOOR_REFERENCE_TEMP_C);
    expect(maxTick).toBeGreaterThanOrEqual(210);
    expect(geometry.pathD).toBe(expectedPath);
    expect(geometry.floorY).toBeCloseTo(yOf(CHART_FLOOR_REFERENCE_TEMP_C));
    expect(geometry.targetY).toBeCloseTo(yOf(210));
    expect(geometry.viewBoxW).toBe(geometry.plotW + CHART_PADDING.left + CHART_PADDING.right);
  });

  it('applies the sensor calibration to the curve only', () => {
    const plain = ChartGeometry.compute({ data: DATA, targetTemperature: 210, chartStepC: 33 });
    const shifted = ChartGeometry.compute({ data: DATA, targetTemperature: 210, chartStepC: 33, sensorCalibrationOffsetC: 5 });

    expect(shifted.pathD).not.toBe(plain.pathD);
    expect(shifted.targetY).toBe(plain.targetY);
  });

  it('grows the drawing to fit a long finished roast', () => {
    const longRoast = [{ time: 0, temp: 100 }, { time: CHART_TIME_WINDOW_SECONDS * 2, temp: 200 }];
    const live = ChartGeometry.compute({ data: longRoast, targetTemperature: 210, chartStepC: 33 });
    const fitted = ChartGeometry.compute({ data: longRoast, targetTemperature: 210, chartStepC: 33, fitToData: true });

    expect(fitted.plotW).toBeGreaterThan(live.plotW);
  });
});
