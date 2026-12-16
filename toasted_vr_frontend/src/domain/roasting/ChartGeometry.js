import ChartAxisScale from './ChartAxisScale';
import {
  CHART_VERTICAL_TICK_COUNT,
  CHART_FLOOR_REFERENCE_TEMP_C,
  CHART_TIME_WINDOW_SECONDS,
} from './RoastConstants';

export const CHART_VIEW_WIDTH = 820;
export const CHART_VIEW_HEIGHT = 230;
// Sin números ni título en el eje horizontal: el tiempo total ya se ve en la casilla "Tiempo Tueste".
export const CHART_PADDING = Object.freeze({ top: 15, right: 20, bottom: 12, left: 46 });
// Margen vacío después del último punto (y antes del primero en el resultado final) para que la
// curva no se vea cortada en el borde. Es un desplazamiento fijo: un punto ya dibujado no se mueve.
const EDGE_PADDING_PX = 40;

// ================================================================
// ChartGeometry
// Responsabilidad única: calcular dónde cae cada cosa en la gráfica de
// temperatura (escalas, líneas de referencia y el trazo de la curva).
// No dibuja: devuelve solo datos, así se puede probar y memorizar.
//
// La geometría se calcula siempre en Celsius para que el eje y la curva
// nunca se desalineen; la unidad elegida solo cambia el texto.
// El eje horizontal avanza a velocidad fija (píxeles por segundo sobre la
// ventana móvil), así un punto ya dibujado nunca se vuelve a mover.
// En el resultado final de un tueste largo (fitToData) el área crece en la
// misma escala para que quepa completo, y el SVG lo encoge al mostrarlo.
// ================================================================
export default class ChartGeometry {
  static compute({ data, targetTemperature, sensorCalibrationOffsetC = 0, chartStepC, fitToData = false }) {
    if (!data || data.length < 2) return null;

    const basePlotW = CHART_VIEW_WIDTH - CHART_PADDING.left - CHART_PADDING.right;
    const basePlotH = CHART_VIEW_HEIGHT - CHART_PADDING.top - CHART_PADDING.bottom;
    const points = data.map((point) => ({ time: point.time, temp: point.temp + sensorCalibrationOffsetC }));

    const temps = points.map((point) => point.temp);
    const verticalTicks = ChartAxisScale.computeVerticalTicks(
      Math.min(CHART_FLOOR_REFERENCE_TEMP_C, ...temps),
      Math.max(targetTemperature, ...temps),
      chartStepC
    );
    const minTick = verticalTicks[0];
    const maxTick = verticalTicks[verticalTicks.length - 1];

    const minTime = points[0].time;
    const pxPerSecond = basePlotW / CHART_TIME_WINDOW_SECONDS;
    const pxPerDegreeReference = basePlotH / ((CHART_VERTICAL_TICK_COUNT - 1) * chartStepC);
    const durationSeconds = points[points.length - 1].time - minTime;
    const dataPlotW = fitToData ? Math.max(basePlotW, durationSeconds * pxPerSecond) : basePlotW;
    const startPaddingPx = fitToData ? EDGE_PADDING_PX : 0;
    const plotW = dataPlotW + startPaddingPx + EDGE_PADDING_PX;
    const plotH = fitToData ? Math.max(basePlotH, (maxTick - minTick) * pxPerDegreeReference) : basePlotH;

    const xOf = (timeSeconds) => startPaddingPx + Math.min(dataPlotW, (timeSeconds - minTime) * pxPerSecond);
    const yOf = (temp) => plotH - ((temp - minTick) / (maxTick - minTick)) * plotH;

    const pathD = points.reduce(
      (acc, point, index) => acc + `${index === 0 ? 'M' : 'L'}${xOf(point.time).toFixed(1)},${yOf(point.temp).toFixed(1)} `,
      ''
    );

    return {
      ticks: verticalTicks.map((temp) => ({ temp, y: yOf(temp) })),
      floorY: yOf(CHART_FLOOR_REFERENCE_TEMP_C),
      targetY: yOf(targetTemperature),
      pathD,
      plotW,
      plotH,
      viewBoxW: plotW + CHART_PADDING.left + CHART_PADDING.right,
      viewBoxH: plotH + CHART_PADDING.top + CHART_PADDING.bottom,
    };
  }
}
