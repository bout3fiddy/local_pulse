import { useMemo, useState } from 'react';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { fetchSearchQuality } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatNumber, formatPercentRatio, formatPercentValue } from '@/utils/format';

export default function SearchQualityPage() {
  const [range, setRange] = useState(30);
  const sync = useAnalyticsSync();
  const qualityState = useAsyncResource(() => fetchSearchQuality(range), [range, sync.syncKey]);

  const qualityDaily = useMemo(
    () => qualityState.data?.quality_daily ?? [],
    [qualityState.data]
  );
  const satisfactionDaily = useMemo(
    () => qualityState.data?.satisfaction_daily ?? [],
    [qualityState.data]
  );
  const zeroRatePoints = useMemo(
    () =>
      qualityDaily.map((point) => ({
        label: formatDayLabel(point.day),
        value: (point.zero_result_rate ?? 0) * 100,
      })),
    [qualityDaily]
  );
  const searchPoints = useMemo(
    () =>
      qualityDaily.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.total_searches ?? 0,
      })),
    [qualityDaily]
  );
  const satisfactionPoints = useMemo(
    () =>
      satisfactionDaily.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.satisfaction_score ?? 0,
      })),
    [satisfactionDaily]
  );
  const conversionPoints = useMemo(
    () =>
      qualityDaily.map((point) => ({
        label: formatDayLabel(point.day),
        value: (point.search_to_view_conversion ?? 0) * 100,
      })),
    [qualityDaily]
  );
  const repeatPoints = useMemo(
    () =>
      qualityDaily.map((point) => ({
        label: formatDayLabel(point.day),
        value: (point.search_repeats_rate ?? 0) * 100,
      })),
    [qualityDaily]
  );

  const lastSevenAvg = useMemo(() => {
    if (!zeroRatePoints.length) return 0;
    const recent = zeroRatePoints.slice(-7);
    const sum = recent.reduce((acc, point) => acc + point.value, 0);
    return sum / recent.length;
  }, [zeroRatePoints]);

  const topQueries = useMemo(() => qualityState.data?.top_queries ?? [], [qualityState.data]);
  const topQueryMax = useMemo(() => {
    if (!topQueries.length) return 1;
    return Math.max(1, ...topQueries.map((row) => row.search_count));
  }, [topQueries]);

  const latestQualityPoint = qualityDaily.length ? qualityDaily[qualityDaily.length - 1] : null;
  const latestSatisfaction = satisfactionDaily.length
    ? satisfactionDaily[satisfactionDaily.length - 1]
    : null;
  const totalSearches = useMemo(
    () => qualityDaily.reduce((sum, row) => sum + (row.total_searches ?? 0), 0),
    [qualityDaily]
  );

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Search Quality"
        subtitle="Zero-result trends and the phrases users are searching for."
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

      {qualityState.loading ? (
        <LoadingBlock />
      ) : qualityState.error ? (
        <PanelMessage
          title="Search quality unavailable"
          message={formatError(qualityState.error)}
          tone="warn"
        />
      ) : !qualityState.data ? (
        <PanelMessage
          title="No search telemetry yet"
          message="Search quality metrics will appear after a few searches."
        />
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
            <MetricCard
              label="Zero-Result Rate"
              value={formatPercentValue(lastSevenAvg)}
              meta="7-day average"
              tone="red"
            />
            <MetricCard
              label="Total Searches"
              value={formatCompactNumber(totalSearches)}
              meta={`Total ${range} days`}
              tone="blue"
            />
            <MetricCard
              label="Latest Searches"
              value={formatCompactNumber(latestQualityPoint?.total_searches ?? 0)}
              meta="Most recent day"
              tone="primary"
            />
            <MetricCard
              label="Search Satisfaction"
              value={(latestSatisfaction?.satisfaction_score ?? 0).toFixed(2)}
              meta="Latest day"
              tone="green"
            />
            <MetricCard
              label="Search -> View"
              value={formatPercentRatio(latestQualityPoint?.search_to_view_conversion ?? 0)}
              meta="Latest day"
              tone="cyan"
            />
            <MetricCard
              label="Repeat Rate"
              value={formatPercentRatio(latestQualityPoint?.search_repeats_rate ?? 0)}
              meta="Latest day"
              tone="blue"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Zero-Result Rate</CardTitle>
                <CardDescription>Percent of searches with no results</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={zeroRatePoints} tone="red" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Search Volume</CardTitle>
                <CardDescription>Searches per day</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={searchPoints} tone="blue" />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Search Satisfaction</CardTitle>
                <CardDescription>Avg score per search</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={satisfactionPoints} tone="green" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Search -&gt; View Conversion</CardTitle>
                <CardDescription>Percent of searches leading to a view</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={conversionPoints} tone="cyan" />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Search Repeat Rate</CardTitle>
                <CardDescription>Repeated queries within 10 minutes</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={repeatPoints} tone="blue" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Time to First View (p50)</CardTitle>
                <CardDescription>Seconds from search to first view</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart
                  points={qualityDaily.map((point) => ({
                    label: formatDayLabel(point.day),
                    value: point.time_to_first_view_p50 ?? 0,
                  }))}
                  tone="primary"
                />
              </CardContent>
            </Card>
          </div>
        </>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Top Queries</CardTitle>
          <CardDescription>Ranked by volume</CardDescription>
        </CardHeader>
        <CardContent>
          {qualityState.loading ? (
            <LoadingBlock />
          ) : qualityState.error ? (
            <PanelMessage
              title="Queries unavailable"
              message={formatError(qualityState.error)}
              tone="warn"
            />
          ) : topQueries.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border">
                    <th className="text-left py-2 px-1 font-medium text-muted-foreground">Query</th>
                    <th className="text-right py-2 px-1 font-medium text-muted-foreground">Searches</th>
                    <th className="text-right py-2 px-1 font-medium text-muted-foreground">Unique</th>
                  </tr>
                </thead>
                <tbody>
                  {topQueries.map((row) => (
                    <tr key={`${row.query}-${row.day}`} className="border-b border-border last:border-0">
                      <td className="py-2 px-1">
                        <div className="relative">
                          <span className="text-foreground">{row.query}</span>
                          <div
                            className="absolute bottom-0 left-0 h-0.5 bg-primary/40 rounded"
                            style={{ width: `${(row.search_count / topQueryMax) * 100}%` }}
                          />
                        </div>
                      </td>
                      <td className="text-right py-2 px-1 font-mono text-foreground">{formatNumber(row.search_count)}</td>
                      <td className="text-right py-2 px-1 font-mono text-foreground">{formatNumber(row.unique_searchers)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <PanelMessage
              title="No top queries yet"
              message="This list will appear once searches are recorded."
            />
          )}
        </CardContent>
      </Card>
    </div>
  );
}
