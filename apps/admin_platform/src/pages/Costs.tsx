import { useMemo, useState } from 'react';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { fetchCosts } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel, formatFullDate } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatCurrency } from '@/utils/format';

export default function CostsPage() {
  const [range, setRange] = useState(30);
  const sync = useAnalyticsSync();
  const costsState = useAsyncResource(() => fetchCosts(range), [range, sync.syncKey]);

  const series = useMemo(() => costsState.data?.series ?? [], [costsState.data]);
  const breakdown = useMemo(() => costsState.data?.breakdown ?? [], [costsState.data]);
  const openrouter = useMemo(
    () => costsState.data?.openrouter_usage ?? [],
    [costsState.data]
  );

  const costPoints = useMemo(
    () =>
      series.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.cost_usd ?? 0,
      })),
    [series]
  );
  const costPerDauPoints = useMemo(
    () =>
      series.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.cost_per_dau ?? 0,
      })),
    [series]
  );

  const latest = useMemo(() => {
    return series.length ? series[series.length - 1] : null;
  }, [series]);
  const latestDay = useMemo(() => {
    return series.length ? formatFullDate(series[series.length - 1].day) : 'No data';
  }, [series]);
  const totalCost = useMemo(
    () => series.reduce((sum, row) => sum + (row.cost_usd ?? 0), 0),
    [series]
  );

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Costs"
        subtitle="Monitor daily burn, cost per active user, and spend by service/model."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
              label="Window"
              value={range}
              options={DASHBOARD_RANGE_OPTIONS}
              onChange={setRange}
            />
          </>
        }
      />

      {costsState.loading ? (
        <LoadingBlock />
      ) : costsState.error ? (
        <PanelMessage
          title="Costs unavailable"
          message={formatError(costsState.error)}
          tone="warn"
        />
      ) : series.length ? (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
            <MetricCard
              label="Daily Burn"
              value={formatCurrency(latest?.cost_usd ?? 0)}
              meta={latestDay}
              tone="red"
            />
            <MetricCard
              label="Cost / DAU"
              value={formatCurrency(latest?.cost_per_dau ?? 0)}
              meta="Latest day"
              tone="blue"
            />
            <MetricCard
              label="Total Spend"
              value={formatCurrency(totalCost)}
              meta={`Last ${range} days`}
              tone="cyan"
            />
            <MetricCard
              label="DAU"
              value={formatCompactNumber(latest?.dau ?? 0)}
              meta="Latest day"
              tone="primary"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Daily Burn</CardTitle>
                <CardDescription>Total USD per day</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={costPoints} tone="red" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Cost per DAU</CardTitle>
                <CardDescription>USD per active user</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={costPerDauPoints} tone="blue" />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Cost by Service</CardTitle>
                <CardDescription>Latest day</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-border">
                        <th className="text-left py-2 px-1 font-medium text-muted-foreground">Vendor</th>
                        <th className="text-left py-2 px-1 font-medium text-muted-foreground">Service</th>
                        <th className="text-right py-2 px-1 font-medium text-muted-foreground">Cost</th>
                      </tr>
                    </thead>
                    <tbody>
                      {breakdown.map((row, index) => (
                        <tr key={`${row.vendor}-${row.service}-${index}`} className="border-b border-border last:border-0">
                          <td className="py-2 px-1 font-mono text-xs text-foreground">{row.vendor}</td>
                          <td className="py-2 px-1 text-foreground">{row.service}</td>
                          <td className="text-right py-2 px-1 font-mono text-foreground">{formatCurrency(row.cost_usd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>OpenRouter Usage</CardTitle>
                <CardDescription>Latest day</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-border">
                        <th className="text-left py-2 px-1 font-medium text-muted-foreground">Model</th>
                        <th className="text-right py-2 px-1 font-medium text-muted-foreground">Requests</th>
                        <th className="text-right py-2 px-1 font-medium text-muted-foreground">Tokens</th>
                        <th className="text-right py-2 px-1 font-medium text-muted-foreground">Cost</th>
                      </tr>
                    </thead>
                    <tbody>
                      {openrouter.map((row, index) => (
                        <tr key={`${row.model}-${row.day}-${index}`} className="border-b border-border last:border-0">
                          <td className="py-2 px-1 font-mono text-xs text-foreground">{row.model}</td>
                          <td className="text-right py-2 px-1 font-mono text-foreground">{formatCompactNumber(row.requests)}</td>
                          <td className="text-right py-2 px-1 font-mono text-foreground">{formatCompactNumber(row.total_tokens)}</td>
                          <td className="text-right py-2 px-1 font-mono text-foreground">{formatCurrency(row.cost_usd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          </div>
        </>
      ) : (
        <PanelMessage title="No cost data yet" message="Run sync to populate FinOps metrics." />
      )}
    </div>
  );
}
