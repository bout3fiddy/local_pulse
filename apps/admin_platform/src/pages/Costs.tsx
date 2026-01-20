import { useMemo, useState } from 'react';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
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
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Vendor</TableHead>
                      <TableHead>Service</TableHead>
                      <TableHead className="text-right">Cost</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {breakdown.map((row, index) => (
                      <TableRow key={`${row.vendor}-${row.service}-${index}`}>
                        <TableCell className="font-mono text-xs">{row.vendor}</TableCell>
                        <TableCell>{row.service}</TableCell>
                        <TableCell className="text-right font-mono">{formatCurrency(row.cost_usd)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>OpenRouter Usage</CardTitle>
                <CardDescription>Latest day</CardDescription>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Model</TableHead>
                      <TableHead className="text-right">Requests</TableHead>
                      <TableHead className="text-right">Tokens</TableHead>
                      <TableHead className="text-right">Cost</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {openrouter.map((row, index) => (
                      <TableRow key={`${row.model}-${row.day}-${index}`}>
                        <TableCell className="font-mono text-xs">{row.model}</TableCell>
                        <TableCell className="text-right font-mono">{formatCompactNumber(row.requests)}</TableCell>
                        <TableCell className="text-right font-mono">{formatCompactNumber(row.total_tokens)}</TableCell>
                        <TableCell className="text-right font-mono">{formatCurrency(row.cost_usd)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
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
