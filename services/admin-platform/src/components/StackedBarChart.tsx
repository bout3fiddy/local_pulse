import { useMemo } from 'react';
import {
  BarChart as RechartsBarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
} from 'recharts';
import {
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from '@/components/ui/chart';

interface StackedBarSeries {
  key: string;
  label: string;
  color: string;
}

interface StackedBarPoint {
  label: string;
  values: Record<string, number>;
}

interface StackedBarChartProps {
  points: StackedBarPoint[];
  series: StackedBarSeries[];
  height?: number;
  formatValue?: (value: number) => string;
  yTicks?: number;
  xLabels?: number;
}

const defaultFormat = (value: number) => {
  if (value >= 1000000) return `${(value / 1000000).toFixed(1)}M`;
  if (value >= 1000) return `${(value / 1000).toFixed(1)}K`;
  if (value === 0) return '0';
  if (Math.abs(value) < 1) return value.toFixed(2);
  if (Math.abs(value) < 10) return value.toFixed(1);
  return value.toFixed(0);
};

const MAX_BAR_SIZE = 24;
const MIN_BAR_SIZE = 6;

export default function StackedBarChart(props: StackedBarChartProps) {
  const formatValue = props.formatValue ?? defaultFormat;

  const chartData = useMemo(() => {
    return props.points.map((point) => ({
      name: point.label,
      ...point.values,
    }));
  }, [props.points]);

  const chartConfig = useMemo(() => {
    return props.series.reduce<ChartConfig>((acc, series) => {
      acc[series.key] = { label: series.label, color: series.color };
      return acc;
    }, {});
  }, [props.series]);

  const hasPoints = chartData.length > 0;
  const barRadius = chartData.length > 24 ? 2 : 4;
  const barSize = Math.max(MIN_BAR_SIZE, Math.round(MAX_BAR_SIZE - chartData.length / 2));

  if (!hasPoints) {
    return (
      <div className="relative h-[140px] sm:h-[180px] md:h-[192px] flex items-center justify-center text-muted-foreground text-sm">
        No data yet
      </div>
    );
  }

  const containerStyle = props.height ? { height: `${props.height}px` } : undefined;
  const containerClassName = props.height
    ? 'w-full'
    : 'h-[140px] sm:h-[180px] md:h-[192px] w-full';

  return (
    <ChartContainer config={chartConfig} className={containerClassName} style={containerStyle}>
      <RechartsBarChart
        data={chartData}
        margin={{ top: 12, right: 12, left: 4, bottom: 0 }}
      >
        <CartesianGrid vertical={false} />
        <XAxis
          dataKey="name"
          tickLine={false}
          axisLine={false}
          tickMargin={8}
          tick={{ fontSize: 11 }}
          interval={
            props.xLabels
              ? Math.max(0, Math.ceil(chartData.length / props.xLabels) - 1)
              : 'preserveStartEnd'
          }
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          tickMargin={4}
          tick={{ fontSize: 10 }}
          tickFormatter={formatValue}
          width={56}
          allowDecimals={true}
          tickCount={props.yTicks}
        />
        <ChartTooltip
          cursor={{ fill: 'hsl(var(--muted))', opacity: 0.4 }}
          content={
            <ChartTooltipContent
              hideIndicator={false}
              formatter={(value, name) => (
                <div className="flex w-full items-center justify-between gap-4">
                  <span className="text-muted-foreground">{name}</span>
                  <span className="font-mono font-semibold">{formatValue(Number(value))}</span>
                </div>
              )}
            />
          }
        />
        {props.series.map((series) => (
          <Bar
            key={series.key}
            dataKey={series.key}
            stackId="total"
            fill={`var(--color-${series.key})`}
            radius={[barRadius, barRadius, 0, 0]}
            maxBarSize={barSize}
            name={series.label}
          />
        ))}
        <ChartLegend content={<ChartLegendContent />} />
      </RechartsBarChart>
    </ChartContainer>
  );
}
