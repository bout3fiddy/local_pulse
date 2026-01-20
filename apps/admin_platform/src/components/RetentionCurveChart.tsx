import { useMemo } from 'react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  ChartLegend,
  ChartLegendContent,
  type ChartConfig,
} from '@/components/ui/chart';

interface CohortData {
  cohort_day: string;
  cohort_size: number;
  d1: number;
  d7: number;
  d30: number;
}

interface RetentionCurveChartProps {
  cohorts: CohortData[];
  height?: number;
}

const chartConfig = {
  d1: {
    label: 'Day 1',
    color: 'hsl(142 71% 45%)',
  },
  d7: {
    label: 'Day 7',
    color: 'hsl(217 91% 60%)',
  },
  d30: {
    label: 'Day 30',
    color: 'hsl(280 65% 60%)',
  },
} satisfies ChartConfig;

function formatDayLabel(day: string): string {
  const d = new Date(day);
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

export default function RetentionCurveChart({ cohorts }: RetentionCurveChartProps) {
  const chartData = useMemo(() => {
    return cohorts.map((cohort) => {
      const size = cohort.cohort_size || 1;
      return {
        name: formatDayLabel(cohort.cohort_day),
        fullDate: cohort.cohort_day,
        d1: Math.round((cohort.d1 / size) * 100 * 10) / 10,
        d7: Math.round((cohort.d7 / size) * 100 * 10) / 10,
        d30: Math.round((cohort.d30 / size) * 100 * 10) / 10,
        size: cohort.cohort_size,
      };
    });
  }, [cohorts]);

  if (chartData.length === 0) {
    return (
      <div className="flex h-[240px] items-center justify-center text-sm text-muted-foreground">
        No cohort data available
      </div>
    );
  }

  return (
    <ChartContainer config={chartConfig} className="h-[240px] w-full">
      <LineChart
        data={chartData}
        margin={{ top: 12, right: 12, left: 0, bottom: 0 }}
      >
        <defs>
          <linearGradient id="retentionD1" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="hsl(142 71% 45%)" stopOpacity={0.2} />
            <stop offset="100%" stopColor="hsl(142 71% 45%)" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="retentionD7" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="hsl(217 91% 60%)" stopOpacity={0.2} />
            <stop offset="100%" stopColor="hsl(217 91% 60%)" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="retentionD30" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="hsl(280 65% 60%)" stopOpacity={0.2} />
            <stop offset="100%" stopColor="hsl(280 65% 60%)" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid
          strokeDasharray="3 3"
          vertical={false}
          className="stroke-border/50"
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
          tickFormatter={(value) => `${value}%`}
          width={45}
          domain={[0, 100]}
        />
        <ChartTooltip
          cursor={{ stroke: 'currentColor', strokeWidth: 1, strokeDasharray: '4 4', className: 'stroke-muted-foreground/30' }}
          content={
            <ChartTooltipContent
              formatter={(value, name) => (
                <div className="flex items-center justify-between gap-8">
                  <span className="text-muted-foreground">
                    {name === 'd1' ? 'Day 1' : name === 'd7' ? 'Day 7' : 'Day 30'}
                  </span>
                  <span className="font-mono font-semibold tabular-nums">
                    {Number(value).toFixed(1)}%
                  </span>
                </div>
              )}
            />
          }
        />
        <ChartLegend content={<ChartLegendContent />} />
        <Line
          type="monotone"
          dataKey="d1"
          stroke="hsl(142 71% 45%)"
          strokeWidth={2.5}
          dot={false}
          activeDot={{
            r: 5,
            fill: 'hsl(142 71% 45%)',
            stroke: 'hsl(var(--background))',
            strokeWidth: 2,
          }}
        />
        <Line
          type="monotone"
          dataKey="d7"
          stroke="hsl(217 91% 60%)"
          strokeWidth={2.5}
          dot={false}
          activeDot={{
            r: 5,
            fill: 'hsl(217 91% 60%)',
            stroke: 'hsl(var(--background))',
            strokeWidth: 2,
          }}
        />
        <Line
          type="monotone"
          dataKey="d30"
          stroke="hsl(280 65% 60%)"
          strokeWidth={2.5}
          dot={false}
          activeDot={{
            r: 5,
            fill: 'hsl(280 65% 60%)',
            stroke: 'hsl(var(--background))',
            strokeWidth: 2,
          }}
        />
      </LineChart>
    </ChartContainer>
  );
}
