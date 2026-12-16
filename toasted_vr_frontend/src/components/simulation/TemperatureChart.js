import React from 'react';
import ChartGeometry, { CHART_VIEW_WIDTH, CHART_VIEW_HEIGHT, CHART_PADDING } from '../../domain/roasting/ChartGeometry';
import TemperatureUnitConverter from '../../domain/roasting/TemperatureUnitConverter';
import { CHART_VERTICAL_STEP_C } from '../../domain/roasting/RoastConstants';

// ================================================================
// TemperatureChart
// Responsabilidad única: dibujar la curva de temperatura en SVG con la
// geometría que calcula ChartGeometry: eje vertical de 6 números que se
// desplaza solo, un piso fijo de referencia y un techo en la Temp Ctrl
// que fijó el operador, sin etiquetas (esos valores ya están en el panel
// de control). Solo el texto de los números se convierte a la unidad.
// ================================================================
function TemperatureChart({
  data,
  targetTemperature,
  sensorCalibrationOffsetC = 0,
  temperatureUnit,
  chartStepC = CHART_VERTICAL_STEP_C,
  texts,
  // Vista de resultado final de un tueste largo: en vez de recortar el
  // proceso completo al tamaño normal, el viewBox crece en la misma
  // escala real (píxeles por segundo/grado de una sesión típica) para
  // que quepa completo — y es el propio SVG (preserveAspectRatio, ver
  // el estilo aspectRatio más abajo) el que encoge el dibujo entero
  // para que quepa en el mismo espacio en pantalla, sin recortar ni
  // deformar proporciones. La vista en vivo (fitToData=false, default)
  // no cambia: sigue con el tamaño fijo de siempre.
  fitToData = false,
}) {
  const geometry = ChartGeometry.compute({ data, targetTemperature, sensorCalibrationOffsetC, chartStepC, fitToData });
  if (!geometry) return null;
  const { ticks, floorY, targetY, pathD, plotW, plotH, viewBoxW, viewBoxH } = geometry;
  const formatTemp = (celsius) => Math.round(TemperatureUnitConverter.toDisplay(celsius, temperatureUnit));

  return (
    <div className="chart-wrapper">
      <svg
        viewBox={`0 0 ${viewBoxW} ${viewBoxH}`}
        width="100%"
        // Proporción fija en pantalla (la de siempre) sin importar qué tan
        // grande sea el viewBox interno — así preserveAspectRatio="xMidYMid
        // meet" (el default de SVG) encoge el contenido completo para que
        // quepa en el mismo espacio, en vez de que el elemento crezca de
        // alto al tener un viewBox más grande.
        style={{ aspectRatio: `${CHART_VIEW_WIDTH} / ${CHART_VIEW_HEIGHT}` }}
        className="temperature-chart"
        aria-label={texts.title}
      >
        <g transform={`translate(${CHART_PADDING.left},${CHART_PADDING.top})`}>
          {ticks.map(({ temp, y }) => (
            <g key={temp}>
              <line
                x1={0} y1={y} x2={plotW} y2={y}
                stroke="var(--color-border)" strokeDasharray="4 3" strokeWidth={1}
              />
              <text
                x={-8} y={y + 4}
                fontSize={11} fill="var(--color-ink-muted)" textAnchor="end"
              >
                {formatTemp(temp)}
              </text>
            </g>
          ))}

          {/* Línea de referencia: piso fijo, no depende de ningún slider */}
          <line
            x1={0} y1={floorY} x2={plotW} y2={floorY}
            stroke="var(--color-chart-charge-line)" strokeDasharray="6 3" strokeWidth={1.5}
          />

          {/* Línea de referencia: Temp Ctrl (el panel de arriba ya la identifica) */}
          <line
            x1={0} y1={targetY} x2={plotW} y2={targetY}
            stroke="var(--color-chart-target-line)" strokeDasharray="6 3" strokeWidth={1.5}
          />

          {/* Curva de temperatura del grano */}
          <path d={pathD} fill="none" stroke="var(--color-chart-temp-line)" strokeWidth={2.5} strokeLinejoin="round" />

          <line x1={0} y1={plotH} x2={plotW} y2={plotH} stroke="var(--color-border)" />

          <text
            transform={`translate(-32,${plotH / 2}) rotate(-90)`}
            fontSize={11} fill="var(--color-ink-muted)" textAnchor="middle"
          >
            {texts.tempLabel} ({TemperatureUnitConverter.unitSymbol(temperatureUnit)})
          </text>
        </g>
      </svg>
    </div>
  );
}

// Memorizado: no cambia con cada tick del tueste y así no se vuelve a dibujar.
export default React.memo(TemperatureChart);
