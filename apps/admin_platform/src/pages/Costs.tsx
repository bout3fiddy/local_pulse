import { useEffect, useMemo, useState } from 'react';
import DataBoundary from '@/components/DataBoundary';
import InfoSection from '@/components/InfoSection';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import StackedBarChart from '@/components/StackedBarChart';
import SyncStatus from '@/components/SyncStatus';
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { fetchCosts } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useDashboardRange } from '@/lib/useDashboardRange';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { formatDateTime, formatDayLabel, formatFullDate } from '@/utils/date';
import { getLatest } from '@/utils/series';
import { formatCompactNumber, formatCurrency } from '@/utils/format';

export default function CostsPage() {
  const { range, setRange, rangeOptions } = useDashboardRange();
  const sync = useAnalyticsSync();
  const [gcpPreviewRange, setGcpPreviewRange] = useState(1);
  const [gcpPreviewDay, setGcpPreviewDay] = useState('latest');
  const [openrouterPreviewRange, setOpenrouterPreviewRange] = useState(1);
  const [openrouterPreviewDay, setOpenrouterPreviewDay] = useState('latest');

  const gcpPreviewRangeOptions = useMemo(
    () => [
      { label: 'Latest', value: 1 },
      { label: '7D', value: 7 },
      { label: '30D', value: 30 },
      { label: '90D', value: 90 },
    ],
    []
  );

  const costsState = useAsyncResource(
    () =>
      fetchCosts(range, 50, {
        gcpPreviewDays: gcpPreviewRange,
        openrouterPreviewDays: openrouterPreviewRange,
      }),
    [range, sync.syncKey, gcpPreviewRange, openrouterPreviewRange]
  );

  const series = useMemo(() => costsState.data?.series ?? [], [costsState.data]);
  const seriesByType = useMemo(
    () => costsState.data?.series_by_type ?? [],
    [costsState.data]
  );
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
  const gcpPreviewGroups = useMemo(() => {
    const byDay = new Map<
      string,
      {
        day: string;
        totalCost: number;
        services: Map<string, { service: string; cost: number; skus: Set<string> }>;
      }
    >();

    gcpExportPreview.forEach((row) => {
      const day = row.day;
      if (!byDay.has(day)) {
        byDay.set(day, {
          day,
          totalCost: 0,
          services: new Map(),
        });
      }
      const entry = byDay.get(day);
      if (!entry) return;
      entry.totalCost += row.cost_usd ?? 0;

      const serviceKey = row.gcp_service || 'unknown';
      if (!entry.services.has(serviceKey)) {
        entry.services.set(serviceKey, {
          service: serviceKey,
          cost: 0,
          skus: new Set(),
        });
      }
      const serviceEntry = entry.services.get(serviceKey);
      if (!serviceEntry) return;
      serviceEntry.cost += row.cost_usd ?? 0;
      if (row.sku) {
        serviceEntry.skus.add(row.sku);
      }
    });

    return Array.from(byDay.values())
      .map((entry) => {
        const services = Array.from(entry.services.values()).map((service) => ({
          service: service.service,
          cost: service.cost,
          skus: Array.from(service.skus.values()),
        }));
        services.sort((a, b) => b.cost - a.cost);
        return {
          day: entry.day,
          totalCost: entry.totalCost,
          services,
        };
      })
      .sort((a, b) => b.day.localeCompare(a.day));
  }, [gcpExportPreview]);
  const gcpLatestPreviewDay = useMemo(
    () => gcpPreviewGroups[0]?.day ?? null,
    [gcpPreviewGroups]
  );
  const gcpLatestPreviewDayLabel = useMemo(
    () => (gcpLatestPreviewDay ? formatFullDate(gcpLatestPreviewDay) : null),
    [gcpLatestPreviewDay]
  );

  const gcpPreviewDayOptions = useMemo(
    () => gcpPreviewGroups.map((group) => group.day),
    [gcpPreviewGroups]
  );

  useEffect(() => {
    if (!gcpPreviewDayOptions.length) return;
    if (gcpPreviewDay === 'latest' || !gcpPreviewDayOptions.includes(gcpPreviewDay)) {
      setGcpPreviewDay(gcpPreviewDayOptions[0]);
    }
  }, [gcpPreviewDay, gcpPreviewDayOptions]);

  const filteredGcpPreviewGroups = useMemo(() => {
    if (gcpPreviewDay === 'all') {
      return gcpPreviewGroups;
    }
    if (!gcpPreviewDay || gcpPreviewDay === 'latest') {
      return gcpPreviewGroups;
    }
    return gcpPreviewGroups.filter((group) => group.day === gcpPreviewDay);
  }, [gcpPreviewDay, gcpPreviewGroups]);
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

  const costTypeSeries = useMemo(
    () => [
      { key: 'dev', label: 'Dev (OpenAI, Cursor)', color: 'hsl(217 91% 60%)' },
      { key: 'infra', label: 'Infra (Supabase, OpenRouter, GCP)', color: 'hsl(24 94% 56%)' },
      { key: 'other', label: 'Other', color: 'hsl(142 71% 45%)' },
    ],
    []
  );
  const costTypePoints = useMemo(() => {
    return seriesByType.map((point) => ({
      label: formatDayLabel(point.day),
      values: {
        dev: point.dev_cost_usd ?? 0,
        infra: point.infra_cost_usd ?? 0,
        other: point.other_cost_usd ?? 0,
      },
    }));
  }, [seriesByType]);
  const costTypePerDauPoints = useMemo(() => {
    return seriesByType.map((point) => {
      const dau = point.dau ?? 0;
      return {
        label: formatDayLabel(point.day),
        values: {
          dev: dau ? (point.dev_cost_usd ?? 0) / dau : 0,
          infra: dau ? (point.infra_cost_usd ?? 0) / dau : 0,
          other: dau ? (point.other_cost_usd ?? 0) / dau : 0,
        },
      };
    });
  }, [seriesByType]);

  const latest = useMemo(() => getLatest(series), [series]);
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
  const openrouterUsageGroups = useMemo(() => {
    const byDay = new Map<
      string,
      {
        day: string;
        totalCost: number;
        models: {
          model: string;
          requests: number;
          totalTokens: number;
          cost: number;
        }[];
      }
    >();

    openrouter.forEach((row) => {
      const day = row.day;
      if (!day) return;
      if (!byDay.has(day)) {
        byDay.set(day, { day, totalCost: 0, models: [] });
      }
      const entry = byDay.get(day);
      if (!entry) return;
      entry.totalCost += row.cost_usd ?? 0;
      entry.models.push({
        model: row.model,
        requests: row.requests ?? 0,
        totalTokens: row.total_tokens ?? 0,
        cost: row.cost_usd ?? 0,
      });
    });

    return Array.from(byDay.values())
      .map((entry) => ({
        ...entry,
        models: entry.models.sort((a, b) => b.cost - a.cost),
      }))
      .sort((a, b) => b.day.localeCompare(a.day));
  }, [openrouter]);

  const openrouterDayOptions = useMemo(() => {
    const uniqueDays = new Set<string>();
    openrouterCalls.forEach((row) => {
      if (!row.created_at) return;
      const day = new Date(row.created_at).toISOString().slice(0, 10);
      uniqueDays.add(day);
    });
    openrouterUsageGroups.forEach((group) => uniqueDays.add(group.day));
    return Array.from(uniqueDays.values()).sort((a, b) => b.localeCompare(a));
  }, [openrouterCalls, openrouterUsageGroups]);

  useEffect(() => {
    if (!openrouterDayOptions.length) return;
    if (
      openrouterPreviewDay === 'latest' ||
      !openrouterDayOptions.includes(openrouterPreviewDay)
    ) {
      setOpenrouterPreviewDay(openrouterDayOptions[0]);
    }
  }, [openrouterDayOptions, openrouterPreviewDay]);

  const filteredOpenrouterCalls = useMemo(() => {
    if (openrouterPreviewDay === 'all') {
      return openrouterCalls;
    }
    if (!openrouterPreviewDay || openrouterPreviewDay === 'latest') {
      return openrouterCalls;
    }
    return openrouterCalls.filter((row) => {
      if (!row.created_at) return false;
      const day = new Date(row.created_at).toISOString().slice(0, 10);
      return day === openrouterPreviewDay;
    });
  }, [openrouterCalls, openrouterPreviewDay]);

  const filteredOpenrouterUsageGroups = useMemo(() => {
    if (openrouterPreviewDay === 'all') {
      return openrouterUsageGroups;
    }
    if (!openrouterPreviewDay || openrouterPreviewDay === 'latest') {
      return openrouterUsageGroups;
    }
    return openrouterUsageGroups.filter((group) => group.day === openrouterPreviewDay);
  }, [openrouterPreviewDay, openrouterUsageGroups]);

  const openrouterTotals = useMemo(() => {
    return filteredOpenrouterCalls.reduce(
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
  }, [filteredOpenrouterCalls]);
  const avgTps = useMemo(() => {
    if (!openrouterTotals.tpsCount) return null;
    return openrouterTotals.tps / openrouterTotals.tpsCount;
  }, [openrouterTotals]);
  const hasOpenRouterCalls = filteredOpenrouterCalls.length > 0;
  const hasOpenRouterUsage = filteredOpenrouterUsageGroups.length > 0;
  const showOpenrouterControls = hasOpenRouterCalls || hasOpenRouterUsage;
  const showBillingPreview = filteredGcpPreviewGroups.length > 0;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Costs"
        subtitle="Track infrastructure spending and unit economics. Understanding cost per user helps you scale sustainably."
        actions={
          <>
            <SyncStatus />
            <RangeSelector value={range} options={rangeOptions} onChange={setRange} />
          </>
        }
      />

      <DataBoundary
        state={costsState}
        errorTitle="Costs unavailable"
        errorTone="warn"
        empty={!series.length}
        emptyTitle="No cost data yet"
        emptyMessage="Run sync to populate FinOps metrics."
      >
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
                <CardTitle>Daily Burn by Cost Type</CardTitle>
                <CardDescription>Breakdown of daily spend across dev tools vs infrastructure.</CardDescription>
              </CardHeader>
              <CardContent>
                <StackedBarChart
                  points={costTypePoints}
                  series={costTypeSeries}
                  formatValue={formatUsdAxis}
                />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Cost per DAU by Cost Type</CardTitle>
                <CardDescription>Unit economics by cost category. Track whether dev costs or infra costs dominate.</CardDescription>
              </CardHeader>
              <CardContent>
                <StackedBarChart
                  points={costTypePerDauPoints}
                  series={costTypeSeries}
                  formatValue={formatUsdAxis}
                />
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
                  {gcpLatestPreviewDayLabel
                    ? ` (Latest GCP export: ${gcpLatestPreviewDayLabel})`
                    : ''}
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
                    {breakdownRows.map((row, index) => {
                      const sku = typeof row.metadata?.sku === 'string' ? row.metadata.sku : null;
                      return (
                        <TableRow key={`${row.vendor}-${row.service}-${index}`}>
                          <TableCell className="font-mono text-xs">{row.vendor}</TableCell>
                          <TableCell>
                            <div>{row.service}</div>
                            {row.vendor === 'gcp' && sku ? (
                              <div className="text-xs text-muted-foreground">{sku}</div>
                            ) : null}
                          </TableCell>
                          <TableCell className="text-right font-mono">
                            {formatCurrencyDetailed(row.cost_usd)}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                    </TableBody>
                  </Table>
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>OpenRouter Usage</CardTitle>
                <CardDescription>
                  {openrouterUsageGroups.length > 1 ? 'Preview range' : 'Latest day'}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      {openrouterUsageGroups.length > 1 ? (
                        <TableHead>Day</TableHead>
                      ) : null}
                      <TableHead>Model</TableHead>
                      <TableHead className="text-right">Requests</TableHead>
                      <TableHead className="text-right">Tokens</TableHead>
                      <TableHead className="text-right">Cost</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {openrouter.map((row, index) => (
                      <TableRow key={`${row.model}-${row.day}-${index}`}>
                        {openrouterUsageGroups.length > 1 ? (
                          <TableCell className="text-xs text-muted-foreground">
                            {formatFullDate(row.day)}
                          </TableCell>
                        ) : null}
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
                  {showOpenrouterControls ? (
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <RangeSelector
                        label="Preview range"
                        value={openrouterPreviewRange}
                        options={gcpPreviewRangeOptions}
                        onChange={setOpenrouterPreviewRange}
                      />
                      <label className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
                        Day
                        <select
                          className="h-8 rounded-md border border-border/60 bg-muted/30 px-2 text-xs text-foreground"
                          value={openrouterPreviewDay}
                          onChange={(event) => setOpenrouterPreviewDay(event.target.value)}
                        >
                          <option value="all">All days</option>
                          {openrouterDayOptions.map((day) => (
                            <option key={day} value={day}>
                              {formatFullDate(day)}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>
                  ) : null}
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
                          {filteredOpenrouterCalls.map((row, index) => {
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
                  ) : hasOpenRouterUsage ? (
                    <div className="space-y-3">
                      <PanelMessage
                        title="OpenRouter usage (aggregated)"
                        message="Per-call logs are not available for this window. Showing aggregated activity instead."
                      />
                      <Accordion
                        type="single"
                        collapsible
                        defaultValue={filteredOpenrouterUsageGroups[0]?.day}
                        className="space-y-2"
                      >
                        {filteredOpenrouterUsageGroups.map((group) => (
                          <AccordionItem key={group.day} value={group.day}>
                            <AccordionTrigger className="rounded-md border border-border/60 bg-muted/20 px-4 py-3 text-left">
                              <div className="flex w-full flex-col gap-2 text-left sm:flex-row sm:items-center sm:justify-between">
                                <div>
                                  <div className="text-sm font-semibold text-foreground">
                                    {formatFullDate(group.day)}
                                  </div>
                                  <div className="text-xs text-muted-foreground">
                                    {group.models.length} models
                                  </div>
                                </div>
                                <div className="text-sm font-mono text-foreground">
                                  {formatCurrencyDetailed(group.totalCost)}
                                </div>
                              </div>
                            </AccordionTrigger>
                            <AccordionContent className="pt-3">
                              <div className="overflow-x-auto">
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
                                    {group.models.map((model) => (
                                      <TableRow key={`${group.day}-${model.model}`}>
                                        <TableCell className="font-mono text-xs">
                                          {model.model}
                                        </TableCell>
                                        <TableCell className="text-right font-mono">
                                          {formatCompactNumber(model.requests)}
                                        </TableCell>
                                        <TableCell className="text-right font-mono">
                                          {formatCompactNumber(model.totalTokens)}
                                        </TableCell>
                                        <TableCell className="text-right font-mono">
                                          {formatCurrencyDetailed(model.cost)}
                                        </TableCell>
                                      </TableRow>
                                    ))}
                                  </TableBody>
                                </Table>
                              </div>
                            </AccordionContent>
                          </AccordionItem>
                        ))}
                      </Accordion>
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
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <RangeSelector
                          label="Preview range"
                          value={gcpPreviewRange}
                          options={gcpPreviewRangeOptions}
                          onChange={setGcpPreviewRange}
                        />
                        <label className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
                          Day
                          <select
                            className="h-8 rounded-md border border-border/60 bg-muted/30 px-2 text-xs text-foreground"
                            value={gcpPreviewDay}
                            onChange={(event) => setGcpPreviewDay(event.target.value)}
                          >
                            <option value="all">All days</option>
                            {gcpPreviewDayOptions.map((day) => (
                              <option key={day} value={day}>
                                {formatFullDate(day)}
                              </option>
                            ))}
                          </select>
                        </label>
                      </div>
                      <PanelMessage
                        title="BigQuery billing export"
                        message={`Pulled from the daily Cloud Billing export rollup (finance_gcp_costs_daily).${
                          gcpLatestPreviewDayLabel
                            ? ` Latest day: ${gcpLatestPreviewDayLabel}.`
                            : ''
                        }`}
                      />
                      <Accordion
                        type="single"
                        collapsible
                        defaultValue={filteredGcpPreviewGroups[0]?.day}
                        className="space-y-2"
                      >
                        {filteredGcpPreviewGroups.map((group) => (
                          <AccordionItem key={group.day} value={group.day}>
                            <AccordionTrigger className="rounded-md border border-border/60 bg-muted/20 px-4 py-3 text-left">
                              <div className="flex w-full flex-col gap-2 text-left sm:flex-row sm:items-center sm:justify-between">
                                <div>
                                  <div className="text-sm font-semibold text-foreground">
                                    {formatFullDate(group.day)}
                                  </div>
                                  <div className="text-xs text-muted-foreground">
                                    {group.services.length} services
                                  </div>
                                </div>
                                <div className="text-sm font-mono text-foreground">
                                  {formatCurrencyDetailed(group.totalCost)}
                                </div>
                              </div>
                            </AccordionTrigger>
                            <AccordionContent className="pt-3">
                              <div className="overflow-x-auto">
                                <Table>
                                  <TableHeader>
                                    <TableRow>
                                      <TableHead>Service</TableHead>
                                      <TableHead>SKUs</TableHead>
                                      <TableHead className="text-right">Cost</TableHead>
                                    </TableRow>
                                  </TableHeader>
                                  <TableBody>
                                    {group.services.map((service, index) => {
                                      const skuPreview = service.skus.length
                                        ? service.skus.slice(0, 3).join(', ')
                                        : '—';
                                      const skuOverflow =
                                        service.skus.length > 3
                                          ? ` +${service.skus.length - 3} more`
                                          : '';
                                      return (
                                        <TableRow key={`${group.day}-${service.service}-${index}`}>
                                          <TableCell>{service.service}</TableCell>
                                          <TableCell className="text-xs text-muted-foreground">
                                            {skuPreview}
                                            {skuOverflow}
                                          </TableCell>
                                          <TableCell className="text-right font-mono">
                                            {formatCurrencyDetailed(service.cost)}
                                          </TableCell>
                                        </TableRow>
                                      );
                                    })}
                                  </TableBody>
                                </Table>
                              </div>
                            </AccordionContent>
                          </AccordionItem>
                        ))}
                      </Accordion>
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
      </DataBoundary>
    </div>
  );
}
