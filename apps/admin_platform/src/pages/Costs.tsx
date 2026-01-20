import { useMemo, useState } from 'react';
import InfoSection from '@/components/InfoSection';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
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
  const gcpExportPreview = useMemo(
    () => costsState.data?.gcp_export_preview ?? [],
    [costsState.data]
  );
  const gcpPreviewDay = useMemo(() => gcpExportPreview[0]?.day ?? null, [gcpExportPreview]);
  const gcpPreviewDayLabel = useMemo(
    () => (gcpPreviewDay ? formatFullDate(gcpPreviewDay) : null),
    [gcpPreviewDay]
  );
  const gcpPreviewRows = useMemo(() => {
    return gcpExportPreview.map((row) => {
      const start = new Date(`${row.day}T00:00:00Z`);
      const end = new Date(start);
      end.setUTCDate(start.getUTCDate() + 1);
      return {
        usage_start_time: start.toISOString(),
        usage_end_time: end.toISOString(),
        service_description: row.gcp_service,
        sku_description: row.sku,
        project_id: row.project_id,
        cost_usd: row.cost_usd,
        credits_usd: row.credits_usd,
        currency: row.currency,
      };
    });
  }, [gcpExportPreview]);
  const breakdownRows = useMemo(() => {
    const rows = [...breakdown];
    const hasGcp = rows.some((row) => row.vendor === 'gcp');
    if (!hasGcp && gcpExportPreview.length) {
      rows.push(
        ...gcpExportPreview.map((row) => ({
          day: row.day,
          vendor: 'gcp',
          service: row.gcp_service,
          cost_usd: row.cost_usd,
          currency: row.currency,
          metadata: { sku: row.sku, project_id: row.project_id },
        }))
      );
    }
    return rows;
  }, [breakdown, gcpExportPreview]);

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
  const formatUsdAxis = useMemo(() => {
    return (value: number) => {
      if (!Number.isFinite(value)) return '--';
      const absValue = Math.abs(value);
      if (absValue >= 1000) {
        return `$${(value / 1000).toFixed(1)}K`;
      }
      if (absValue === 0) {
        return '$0.00';
      }
      if (absValue < 0.01) {
        return `$${value.toFixed(5)}`;
      }
      if (absValue < 1) {
        return `$${value.toFixed(4)}`;
      }
      if (absValue < 10) {
        return `$${value.toFixed(3)}`;
      }
      return `$${value.toFixed(2)}`;
    };
  }, []);
  const formatCurrencyDetailed = useMemo(() => {
    return (value?: number | null) => {
      if (value === null || value === undefined || Number.isNaN(value)) {
        return '--';
      }
      const absValue = Math.abs(value);
      const fractionDigits =
        absValue > 0 && absValue < 0.01 ? 5 : absValue > 0 && absValue < 1 ? 4 : 2;
      return new Intl.NumberFormat('en-US', {
        style: 'currency',
        currency: 'USD',
        minimumFractionDigits:
          absValue > 0 && absValue < 0.01 ? 5 : absValue > 0 && absValue < 1 ? 4 : 2,
        maximumFractionDigits: fractionDigits,
      }).format(value);
    };
  }, []);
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
  const hasOpenRouterCalls = openrouterCalls.length > 0;
  const showBillingPreview = gcpPreviewRows.length > 0;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Costs"
        subtitle="Track infrastructure spending and unit economics. Understanding cost per user helps you scale sustainably."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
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
          <InfoSection title="Cost Management">
            <strong>Daily Burn</strong> is your total infrastructure spend per day. <strong>Cost/DAU</strong> shows unit economics - how much each active user costs you. Watch this ratio as you scale. OpenRouter costs track AI/LLM usage specifically.
          </InfoSection>

          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
            <MetricCard
              label="Daily Burn"
              value={formatCurrencyDetailed(latest?.cost_usd ?? 0)}
              meta="Total spend today"
              tone="red"
            />
            <MetricCard
              label="Cost / DAU"
              value={formatCurrencyDetailed(latest?.cost_per_dau ?? 0)}
              meta="Unit economics"
              tone="blue"
            />
            <MetricCard
              label="Total Spend"
              value={formatCurrencyDetailed(totalCost)}
              meta={`Sum over ${range} days`}
              tone="cyan"
            />
            <MetricCard
              label="DAU"
              value={formatCompactNumber(latest?.dau ?? 0)}
              meta="Users driving costs"
              tone="primary"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Daily Burn</CardTitle>
                <CardDescription>Total infrastructure spend per day. Sudden spikes may indicate runaway processes or unexpected traffic.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={costPoints} tone="red" formatValue={formatUsdAxis} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Cost per DAU</CardTitle>
                <CardDescription>Spend divided by active users. This should decrease as you scale (economies of scale) or stay flat (linear scaling).</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={costPerDauPoints} tone="blue" formatValue={formatUsdAxis} />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Cost by Service</CardTitle>
                <CardDescription>
                  Breakdown by vendor and service. Identify which services drive the most
                  cost and where optimization is possible.
                  {gcpPreviewDayLabel ? ` (Latest GCP export: ${gcpPreviewDayLabel})` : ''}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="max-h-64 overflow-y-auto pr-2">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Vendor</TableHead>
                        <TableHead>Service</TableHead>
                        <TableHead className="text-right">Cost</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {breakdownRows.map((row, index) => (
                        <TableRow key={`${row.vendor}-${row.service}-${index}`}>
                          <TableCell className="font-mono text-xs">{row.vendor}</TableCell>
                          <TableCell>
                            <div>{row.service}</div>
                            {row.vendor === 'gcp' && row.metadata?.sku ? (
                              <div className="text-xs text-muted-foreground">{row.metadata.sku}</div>
                            ) : null}
                          </TableCell>
                          <TableCell className="text-right font-mono">
                            {formatCurrencyDetailed(row.cost_usd)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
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
                        <TableCell className="text-right font-mono">
                          {formatCurrencyDetailed(row.cost_usd)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          </div>

          <Card>
            <Tabs defaultValue="openrouter" className="w-full">
              <CardHeader>
                <CardTitle>Provider Detail</CardTitle>
                <CardDescription>
                  Inspect source-level billing exports alongside OpenRouter activity.
                </CardDescription>
                <TabsList className="mt-3">
                  <TabsTrigger value="openrouter">OpenRouter Activity</TabsTrigger>
                  <TabsTrigger value="bigquery">BigQuery Billing Export</TabsTrigger>
                </TabsList>
              </CardHeader>
              <CardContent>
                <TabsContent value="openrouter" className="mt-0">
                  {hasOpenRouterCalls ? (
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
                            {formatCurrencyDetailed(openrouterTotals.cost)}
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
                                  {formatCurrencyDetailed(row.cost_usd ?? 0)}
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
                </TabsContent>
                <TabsContent value="bigquery" className="mt-0">
                  {showBillingPreview ? (
                    <div className="space-y-3">
                      <PanelMessage
                        title="BigQuery billing export (latest day)"
                        message="Pulled from the daily Cloud Billing export rollup (finance_gcp_costs_daily)."
                      />
                      <div className="overflow-x-auto">
                        <Table>
                          <TableHeader>
                            <TableRow>
                              <TableHead>Usage Window</TableHead>
                              <TableHead>Service</TableHead>
                              <TableHead>SKU</TableHead>
                              <TableHead>Project ID</TableHead>
                              <TableHead className="text-right">Cost</TableHead>
                              <TableHead className="text-right">Credits</TableHead>
                              <TableHead className="text-right">Currency</TableHead>
                            </TableRow>
                          </TableHeader>
                          <TableBody>
                            {gcpPreviewRows.map((row, index) => (
                              <TableRow
                                key={`${row.project_id}-${row.service_description}-${index}`}
                              >
                                <TableCell>
                                  {formatDateTime(row.usage_start_time)} →{' '}
                                  {formatDateTime(row.usage_end_time)}
                                </TableCell>
                                <TableCell>{row.service_description}</TableCell>
                                <TableCell>{row.sku_description}</TableCell>
                                <TableCell className="font-mono text-xs">
                                  {row.project_id}
                                </TableCell>
                                <TableCell className="text-right font-mono">
                                  {formatCurrencyDetailed(row.cost_usd)}
                                </TableCell>
                                <TableCell className="text-right font-mono">
                                  {row.credits_usd
                                    ? `-${formatCurrencyDetailed(row.credits_usd)}`
                                    : '—'}
                                </TableCell>
                                <TableCell className="text-right font-mono">
                                  {row.currency}
                                </TableCell>
                              </TableRow>
                            ))}
                          </TableBody>
                        </Table>
                      </div>
                    </div>
                  ) : (
                    <PanelMessage
                      title="No billing export rows"
                      message="No GCP billing rollups are available yet for the latest day."
                    />
                  )}
                </TabsContent>
              </CardContent>
            </Tabs>
          </Card>
        </>
      ) : (
        <PanelMessage title="No cost data yet" message="Run sync to populate FinOps metrics." />
      )}
    </div>
  );
}
