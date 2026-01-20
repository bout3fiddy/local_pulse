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
        subtitle="How well does search help users find what they're looking for? These metrics reveal gaps in your content and search relevance."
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
          <InfoSection title="Search Health Indicators">
            <strong>Zero-Result Rate</strong> shows how often searches find nothing - high rates mean content gaps. <strong>Satisfaction</strong> measures if users found what they wanted (based on clicks and dwell time). <strong>Repeat Rate</strong> indicates frustration - users re-searching usually means the first results weren't helpful.
          </InfoSection>

          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
            <MetricCard
              label="Zero-Result Rate"
              value={formatPercentValue(lastSevenAvg)}
              meta="Searches with no results"
              tone="red"
            />
            <MetricCard
              label="Total Searches"
              value={formatCompactNumber(totalSearches)}
              meta={`Volume in ${range} days`}
              tone="blue"
            />
            <MetricCard
              label="Latest Searches"
              value={formatCompactNumber(latestQualityPoint?.total_searches ?? 0)}
              meta="Today's search volume"
              tone="primary"
            />
            <MetricCard
              label="Satisfaction"
              value={(latestSatisfaction?.satisfaction_score ?? 0).toFixed(2)}
              meta="Did users find it? (0-1)"
              tone="green"
            />
            <MetricCard
              label="Search -> View"
              value={formatPercentRatio(latestQualityPoint?.search_to_view_conversion ?? 0)}
              meta="Searches leading to clicks"
              tone="cyan"
            />
            <MetricCard
              label="Repeat Rate"
              value={formatPercentRatio(latestQualityPoint?.search_repeats_rate ?? 0)}
              meta="Same query within 10min"
              tone="blue"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Zero-Result Rate</CardTitle>
                <CardDescription>Percentage of searches returning nothing. Spikes may indicate new content needs or indexing issues.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={zeroRatePoints} tone="red" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Search Volume</CardTitle>
                <CardDescription>Total searches per day. High volume is good - it means users trust search to find content.</CardDescription>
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
                <CardDescription>Composite score (0-1) based on whether users clicked results and stayed on the page. Higher is better.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={satisfactionPoints} tone="green" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Search to View Conversion</CardTitle>
                <CardDescription>How often a search leads to viewing content. Low rates suggest results aren't compelling or relevant.</CardDescription>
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
                <CardDescription>Users re-searching within 10 minutes. High rates indicate frustration - the first results didn't help.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={repeatPoints} tone="blue" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Time to First View (p50)</CardTitle>
                <CardDescription>Median seconds until a user clicks a result. Faster is better - users shouldn't have to scan long.</CardDescription>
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
          <CardDescription>Most searched terms ranked by volume. Use this to understand user intent and identify content gaps. Queries with high volume but low satisfaction need attention.</CardDescription>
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
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Query</TableHead>
                  <TableHead className="text-right">Searches</TableHead>
                  <TableHead className="text-right">Unique</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {topQueries.map((row) => (
                  <TableRow key={`${row.query}-${row.day}`}>
                    <TableCell>
                      <div className="relative">
                        <span className="relative z-10">{row.query}</span>
                        <div
                          className="absolute left-0 top-1/2 -translate-y-1/2 h-6 bg-primary/10 rounded"
                          style={{ width: `${(row.search_count / topQueryMax) * 100}%` }}
                        />
                      </div>
                    </TableCell>
                    <TableCell className="text-right font-mono">{formatNumber(row.search_count)}</TableCell>
                    <TableCell className="text-right font-mono">{formatNumber(row.unique_searchers)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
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
