import { useMemo } from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  ResponsiveContainer,
} from 'recharts';
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from '@/components/ui/chart';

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
  // For small values, show appropriate decimal precision
  if (value === 0) return '0';
  if (Math.abs(value) < 1) return value.toFixed(2);
  if (Math.abs(value) < 10) return value.toFixed(1);
  return value.toFixed(0);
};

// Colors that work well in both light and dark modes
const toneColors = {
  primary: 'hsl(var(--chart-1))',
  blue: 'hsl(217 91% 60%)',    // Brighter blue
  cyan: 'hsl(192 91% 50%)',    // Brighter cyan
  green: 'hsl(142 71% 50%)',   // Brighter green
  red: 'hsl(0 84% 60%)',       // Already bright
} as const;

export default function LineChart(props: LineChartProps) {
  const formatValue = props.formatValue ?? defaultFormat;
  const tone = props.tone ?? 'primary';

  const chartData = useMemo(() => {
    return props.points.map((point) => ({
      name: point.label,
      value: point.value,
    }));
  }, [props.points]);

  const chartConfig = {
    value: {
      label: 'Value',
      color: toneColors[tone],
    },
  } satisfies ChartConfig;

  const hasPoints = chartData.length > 0;

  if (!hasPoints) {
    return (
      <div className="relative h-[140px] sm:h-[180px] md:h-[192px] flex items-center justify-center text-muted-foreground text-sm">
        No data yet
      </div>
    );
  }

  return (
    <ChartContainer config={chartConfig} className="h-[140px] sm:h-[180px] md:h-[192px] w-full">
      <AreaChart
        data={chartData}
        margin={{ top: 8, right: 12, left: 0, bottom: 0 }}
      >
        <defs>
          <linearGradient id={`fill-${tone}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor={toneColors[tone]} stopOpacity={0.15} />
            <stop offset="95%" stopColor={toneColors[tone]} stopOpacity={0.01} />
          </linearGradient>
        </defs>
        <CartesianGrid
          strokeDasharray="3 3"
          vertical={false}
        />
        <XAxis
          dataKey="name"
          tickLine={false}
          axisLine={false}
          tickMargin={8}
          tick={{ fontSize: 11 }}
          interval="preserveStartEnd"
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          tickMargin={8}
          tick={{ fontSize: 11 }}
          tickFormatter={formatValue}
          width={45}
          allowDecimals={true}
        />
        <ChartTooltip
          cursor={{ stroke: 'currentColor', strokeWidth: 1, strokeDasharray: '4 4', className: 'stroke-muted-foreground/30' }}
          content={
            <ChartTooltipContent
              hideIndicator
              formatter={(value) => (
                <span className="font-mono font-semibold">{formatValue(Number(value))}</span>
              )}
            />
          }
        />
        <Area
          type="monotone"
          dataKey="value"
          stroke={toneColors[tone]}
          strokeWidth={2}
          fill={`url(#fill-${tone})`}
          dot={false}
          activeDot={{
            r: 4,
            fill: toneColors[tone],
            stroke: 'hsl(var(--background))',
            strokeWidth: 2,
          }}
        />
      </AreaChart>
    </ChartContainer>
  );
}
