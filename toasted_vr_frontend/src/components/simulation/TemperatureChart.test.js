import { render } from '@testing-library/react';
import TemperatureChart from './TemperatureChart';
import ChartGeometry from '../../domain/roasting/ChartGeometry';
import { TEMPERATURE_UNITS } from '../../domain/roasting/RoastConstants';
import es from '../../locals/es.json';

const DATA = [
  { time: 0, temp: 100 },
  { time: 60, temp: 150 },
];

describe('TemperatureChart', () => {
  it('draws nothing until there are two points', () => {
    const { container } = render(<TemperatureChart data={[DATA[0]]} targetTemperature={210} texts={es.simulation.chart} />);
    expect(container.querySelector('svg')).toBeNull();
  });

  it('draws the curve from ChartGeometry and shows the axis in the chosen unit', () => {
    const { container } = render(
      <TemperatureChart data={DATA} targetTemperature={210} temperatureUnit={TEMPERATURE_UNITS.FAHRENHEIT}
        chartStepC={33} texts={es.simulation.chart} />,
    );
    const geometry = ChartGeometry.compute({ data: DATA, targetTemperature: 210, chartStepC: 33 });

    expect(container.querySelector('path').getAttribute('d')).toBe(geometry.pathD);
    expect(container.querySelector('text').textContent).toBe(String(Math.round(geometry.ticks[0].temp * 9 / 5 + 32)));
  });
});
