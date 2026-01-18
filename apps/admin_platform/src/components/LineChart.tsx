import { createMemo, createSignal, For, Show } from 'solid-js';

interface LineChartPoint {
  label: string;
  value: number;
}

interface LineChartProps {
  points: LineChartPoint[];
  height?: number;
  tone?: 'primary' | 'blue' | 'cyan' | 'green' | 'red';
  /** Format function for Y-axis values */
  formatValue?: (value: number) => string;
  /** Number of Y-axis ticks */
  yTicks?: number;
  /** Number of X-axis labels to show */
  xLabels?: number;
}

const defaultFormat = (value: number) => {
  if (value >= 1000000) return `${(value / 1000000).toFixed(1)}M`;
  if (value >= 1000) return `${(value / 1000).toFixed(1)}K`;
  return value.toFixed(0);
};

export default function LineChart(props: LineChartProps) {
  const [hoveredIndex, setHoveredIndex] = createSignal<number | null>(null);
  const [mouseX, setMouseX] = createSignal<number>(0);

  const height = props.height ?? 180;
  const width = 600;
  const margin = { top: 12, right: 12, bottom: 32, left: 48 };
  const chartWidth = width - margin.left - margin.right;
  const chartHeight = height - margin.top - margin.bottom;
  const yTickCount = props.yTicks ?? 4;
  const xLabelCount = props.xLabels ?? 6;

  const formatValue = props.formatValue ?? defaultFormat;

  const dataRange = createMemo(() => {
    if (!props.points.length) return { min: 0, max: 1, range: 1 };
    const values = props.points.map((p) => p.value);
    const dataMin = Math.min(...values);
    const dataMax = Math.max(...values);
    // Add some padding to the range
    const padding = (dataMax - dataMin) * 0.1 || 1;
    const min = Math.max(0, dataMin - padding);
    const max = dataMax + padding;
    return { min, max, range: max - min || 1 };
  });

  const scaledPoints = createMemo(() => {
    if (!props.points.length) return [];
    const { min, range } = dataRange();
    const step = chartWidth / Math.max(props.points.length - 1, 1);

    return props.points.map((point, index) => {
      const x = margin.left + step * index;
      const y = margin.top + chartHeight - ((point.value - min) / range) * chartHeight;
      return { x, y, value: point.value, label: point.label, index };
    });
  });

  const yAxisTicks = createMemo(() => {
    const { min, max } = dataRange();
    const ticks: { value: number; y: number }[] = [];
    for (let i = 0; i <= yTickCount; i++) {
      const value = min + ((max - min) * i) / yTickCount;
      const y = margin.top + chartHeight - (i / yTickCount) * chartHeight;
      ticks.push({ value, y });
    }
    return ticks;
  });

  const xAxisLabels = createMemo(() => {
    const points = props.points;
    if (!points.length) return [];

    const labels: { label: string; x: number }[] = [];
    const step = Math.max(1, Math.floor(points.length / xLabelCount));
    const scaled = scaledPoints();

    for (let i = 0; i < points.length; i += step) {
      if (scaled[i]) {
        labels.push({ label: points[i].label, x: scaled[i].x });
      }
    }
    // Always include the last point
    if (labels.length && labels[labels.length - 1].label !== points[points.length - 1].label) {
      const lastScaled = scaled[scaled.length - 1];
      if (lastScaled) {
        labels.push({ label: points[points.length - 1].label, x: lastScaled.x });
      }
    }
    return labels;
  });

  const path = createMemo(() => {
    const points = scaledPoints();
    if (!points.length) return '';
    return points
      .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`)
      .join(' ');
  });

  const areaPath = createMemo(() => {
    const points = scaledPoints();
    if (!points.length) return '';
    const linePath = points
      .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x} ${point.y}`)
      .join(' ');
    const last = points[points.length - 1];
    const first = points[0];
    const bottom = margin.top + chartHeight;
    return `${linePath} L ${last.x} ${bottom} L ${first.x} ${bottom} Z`;
  });

  const hoveredPoint = createMemo(() => {
    const idx = hoveredIndex();
    if (idx === null) return null;
    const points = scaledPoints();
    return points[idx] ?? null;
  });

  const handleMouseMove = (e: MouseEvent) => {
    const svg = e.currentTarget as SVGSVGElement;
    const rect = svg.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * width;
    setMouseX(x);

    // Find closest point
    const points = scaledPoints();
    if (!points.length) return;

    let closestIndex = 0;
    let closestDistance = Infinity;
    for (let i = 0; i < points.length; i++) {
      const distance = Math.abs(points[i].x - x);
      if (distance < closestDistance) {
        closestDistance = distance;
        closestIndex = i;
      }
    }
    setHoveredIndex(closestIndex);
  };

  const handleMouseLeave = () => {
    setHoveredIndex(null);
  };

  return (
    <div class="line-chart" data-tone={props.tone ?? 'primary'}>
      <Show
        when={scaledPoints().length}
        fallback={<div class="chart-empty">No data yet</div>}
      >
        <svg
          viewBox={`0 0 ${width} ${height}`}
          class="h-full w-full"
          onMouseMove={handleMouseMove}
          onMouseLeave={handleMouseLeave}
        >
          {/* Grid lines */}
          <For each={yAxisTicks()}>
            {(tick) => (
              <line
                x1={margin.left}
                y1={tick.y}
                x2={width - margin.right}
                y2={tick.y}
                class="line-chart__grid"
              />
            )}
          </For>

          {/* Y-axis labels */}
          <For each={yAxisTicks()}>
            {(tick) => (
              <text
                x={margin.left - 8}
                y={tick.y}
                class="line-chart__axis-label"
                text-anchor="end"
                dominant-baseline="middle"
              >
                {formatValue(tick.value)}
              </text>
            )}
          </For>

          {/* X-axis labels */}
          <For each={xAxisLabels()}>
            {(label) => (
              <text
                x={label.x}
                y={height - 8}
                class="line-chart__axis-label"
                text-anchor="middle"
              >
                {label.label}
              </text>
            )}
          </For>

          {/* Area fill */}
          <path d={areaPath()} class="line-chart__fill" />

          {/* Line */}
          <path d={path()} class="line-chart__line" />

          {/* Hover vertical line */}
          <Show when={hoveredPoint()}>
            {(point) => (
              <>
                <line
                  x1={point().x}
                  y1={margin.top}
                  x2={point().x}
                  y2={margin.top + chartHeight}
                  class="line-chart__hover-line"
                />
                <circle
                  cx={point().x}
                  cy={point().y}
                  r="5"
                  class="line-chart__dot line-chart__dot--hover"
                />
              </>
            )}
          </Show>

          {/* Interactive overlay - invisible rect to capture mouse events */}
          <rect
            x={margin.left}
            y={margin.top}
            width={chartWidth}
            height={chartHeight}
            fill="transparent"
            class="cursor-crosshair"
          />
        </svg>

        {/* Tooltip */}
        <Show when={hoveredPoint()}>
          {(point) => (
            <div
              class="line-chart__tooltip"
              style={{
                left: `${(point().x / width) * 100}%`,
                top: `${(point().y / height) * 100 - 12}%`,
              }}
            >
              <div class="line-chart__tooltip-value">{formatValue(point().value)}</div>
              <div class="line-chart__tooltip-label">{point().label}</div>
            </div>
          )}
        </Show>
      </Show>
    </div>
  );
}
