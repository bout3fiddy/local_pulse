import { createMemo, createUniqueId, Show } from 'solid-js';

interface LineChartPoint {
  label: string;
  value: number;
}

interface LineChartProps {
  points: LineChartPoint[];
  height?: number;
}

export default function LineChart(props: LineChartProps) {
  const height = props.height ?? 180;
  const width = 600;
  const gradientId = createUniqueId();

  const scaledPoints = createMemo(() => {
    if (!props.points.length) return [];
    const values = props.points.map((point) => point.value);
    const max = Math.max(...values, 1);
    const min = Math.min(...values, 0);
    const range = max - min || 1;
    const step = width / Math.max(props.points.length - 1, 1);

    return props.points.map((point, index) => {
      const x = step * index;
      const y = height - ((point.value - min) / range) * height;
      return { x, y, value: point.value, label: point.label };
    });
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
    return `${linePath} L ${last.x} ${height} L ${first.x} ${height} Z`;
  });

  const latest = createMemo(() => {
    const points = scaledPoints();
    if (!points.length) return null;
    return points[points.length - 1];
  });

  return (
    <div class="line-chart">
      <Show
        when={scaledPoints().length}
        fallback={<div class="chart-empty">No data yet</div>}
      >
        <svg viewBox={`0 0 ${width} ${height}`} class="h-full w-full">
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="var(--color-accent-blue)" stop-opacity="0.35" />
              <stop offset="100%" stop-color="var(--color-accent-blue)" stop-opacity="0" />
            </linearGradient>
          </defs>
          <path d={areaPath()} fill={`url(#${gradientId})`} class="line-chart__fill" />
          <path d={path()} class="line-chart__line" />
          <Show when={latest()}>
            {(point) => (
              <circle
                cx={point().x}
                cy={point().y}
                r="4"
                class="line-chart__dot"
              />
            )}
          </Show>
        </svg>
      </Show>
    </div>
  );
}
