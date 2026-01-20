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
import { formatDayLabel, formatDateTime, formatFullDate } from '@/utils/date';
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
  const openrouterCalls = useMemo(
    () => costsState.data?.openrouter_calls ?? [],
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
  const openrouterTotals = useMemo(() => {
    return openrouterCalls.reduce(
      (acc, row) => {
        const inputTokens = row.tokens_input ?? 0;
        const outputTokens = row.tokens_output ?? 0;
        const totalTokens = inputTokens + outputTokens;
        acc.requests += 1;
        acc.tokens += totalTokens;
        acc.cost += row.cost_usd ?? 0;
        if (row.duration_ms && row.duration_ms > 0 && totalTokens > 0) {
          acc.tps += totalTokens / (row.duration_ms / 1000);
          acc.tpsCount += 1;
        }
        return acc;
      },
      { requests: 0, tokens: 0, cost: 0, tps: 0, tpsCount: 0 }
    );
  }, [openrouterCalls]);
  const avgTps = useMemo(() => {
    if (!openrouterTotals.tpsCount) return null;
    return openrouterTotals.tps / openrouterTotals.tpsCount;
  }, [openrouterTotals]);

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

          <Card>
            <CardHeader>
              <CardTitle>OpenRouter Activity</CardTitle>
              <CardDescription>
                {openrouterCalls.length
                  ? `Latest ${openrouterCalls.length} calls in selected window`
                  : 'No OpenRouter calls recorded in this window.'}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {openrouterCalls.length ? (
                <div className="space-y-4">
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <div className="rounded-lg border border-border/60 bg-muted/20 p-3">
                      <div className="text-xs uppercase text-muted-foreground">Requests</div>
                      <div className="text-lg font-semibold text-foreground">
                        {formatCompactNumber(openrouterTotals.requests)}
                      </div>
                    </div>
                    <div className="rounded-lg border border-border/60 bg-muted/20 p-3">
                      <div className="text-xs uppercase text-muted-foreground">Tokens</div>
                      <div className="text-lg font-semibold text-foreground">
                        {formatCompactNumber(openrouterTotals.tokens)}
                      </div>
                    </div>
                    <div className="rounded-lg border border-border/60 bg-muted/20 p-3">
                      <div className="text-xs uppercase text-muted-foreground">Spend</div>
                      <div className="text-lg font-semibold text-foreground">
                        {formatCurrency(openrouterTotals.cost)}
                      </div>
                    </div>
                    <div className="rounded-lg border border-border/60 bg-muted/20 p-3">
                      <div className="text-xs uppercase text-muted-foreground">Avg speed</div>
                      <div className="text-lg font-semibold text-foreground">
                        {avgTps ? `${avgTps.toFixed(1)} tps` : '—'}
                      </div>
                    </div>
                  </div>

                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Timestamp</TableHead>
                        <TableHead>Model</TableHead>
                        <TableHead>App</TableHead>
                        <TableHead className="text-right">Tokens</TableHead>
                        <TableHead className="text-right">Cost</TableHead>
                        <TableHead className="text-right">Speed</TableHead>
                        <TableHead className="text-right">Status</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {openrouterCalls.map((row, index) => {
                        const inputTokens = row.tokens_input ?? 0;
                        const outputTokens = row.tokens_output ?? 0;
                        const totalTokens = inputTokens + outputTokens;
                        const speed =
                          row.duration_ms && row.duration_ms > 0 && totalTokens > 0
                            ? totalTokens / (row.duration_ms / 1000)
                            : null;
                        return (
                          <TableRow key={`${row.created_at}-${row.model ?? 'unknown'}-${index}`}>
                            <TableCell>{formatDateTime(row.created_at)}</TableCell>
                            <TableCell className="font-mono text-xs">
                              {row.model ?? 'unknown'}
                            </TableCell>
                            <TableCell>{row.operation ?? row.stage ?? 'unknown'}</TableCell>
                            <TableCell className="text-right font-mono">
                              {formatCompactNumber(inputTokens)} →{' '}
                              {formatCompactNumber(outputTokens)}
                            </TableCell>
                            <TableCell className="text-right font-mono">
                              {formatCurrency(row.cost_usd ?? 0)}
                            </TableCell>
                            <TableCell className="text-right font-mono">
                              {speed ? `${speed.toFixed(1)} tps` : '—'}
                            </TableCell>
                            <TableCell
                              className={`text-right font-mono ${
                                row.success ? 'text-emerald-400' : 'text-red-400'
                              }`}
                            >
                              {row.success ? 'success' : 'error'}
                            </TableCell>
                          </TableRow>
                        );
                      })}
                    </TableBody>
                  </Table>
                </div>
              ) : (
                <PanelMessage
                  title="No OpenRouter call logs"
                  message="We only have aggregated activity for this window. Trigger more runs to capture per-call detail."
                />
              )}
            </CardContent>
          </Card>
        </>
      ) : (
        <PanelMessage title="No cost data yet" message="Run sync to populate FinOps metrics." />
      )}
    </div>
  );
}
