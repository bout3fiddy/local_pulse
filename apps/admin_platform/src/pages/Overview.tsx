import { useMemo, useState } from 'react';
import CardLink from '@/components/CardLink';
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
import {
  fetchContent,
  fetchCosts,
  fetchEngagement,
  fetchOverview,
  fetchReliability,
  fetchSearchQuality,
} from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel, formatFullDate } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatCurrency, formatNumber, formatPercentRatio } from '@/utils/format';

export default function OverviewPage() {
  const [range, setRange] = useState(30);
  const sync = useAnalyticsSync();

  const overviewState = useAsyncResource(() => fetchOverview(range), [range, sync.syncKey]);
  const searchQualityState = useAsyncResource(
    () => fetchSearchQuality(range),
    [range, sync.syncKey]
  );
  const reliabilityState = useAsyncResource(
    () => fetchReliability(range),
    [range, sync.syncKey]
  );
  const costsState = useAsyncResource(() => fetchCosts(range), [range, sync.syncKey]);
  const engagementState = useAsyncResource(
    () => fetchEngagement(range),
    [range, sync.syncKey]
  );
  const contentState = useAsyncResource(() => fetchContent(), [sync.syncKey]);

  const dauSeries = useMemo(() => overviewState.data?.dau_series ?? [], [overviewState.data]);
  const dauPoints = useMemo(
    () =>
      dauSeries.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.active_users ?? 0,
      })),
    [dauSeries]
  );
  const latestDau = useMemo(() => {
    return dauSeries.length ? dauSeries[dauSeries.length - 1].active_users : 0;
  }, [dauSeries]);
  const latestDay = useMemo(() => {
    return dauSeries.length ? formatFullDate(dauSeries[dauSeries.length - 1].day) : 'No data';
  }, [dauSeries]);
  const mauLabel = useMemo(() => (range === 30 ? 'MAU' : 'Active Users'), [range]);
  const mauMeta = useMemo(() => `Last ${range} days`, [range]);

  const topQueries = useMemo(
    () => searchQualityState.data?.top_queries?.slice(0, 8) ?? [],
    [searchQualityState.data]
  );
  const topQueryMax = useMemo(() => {
    if (!topQueries.length) return 1;
    return Math.max(1, ...topQueries.map((row) => row.search_count));
  }, [topQueries]);

  const topPosters = useMemo(
    () => contentState.data?.top_posters?.slice(0, 8) ?? [],
    [contentState.data]
  );
  const topPosterMax = useMemo(() => {
    if (!topPosters.length) return 1;
    return Math.max(1, ...topPosters.map((row) => row.views));
  }, [topPosters]);

  const sessionSeries = useMemo(
    () => engagementState.data?.session_series ?? [],
    [engagementState.data]
  );
  const latestSession = useMemo(() => {
    return sessionSeries.length ? sessionSeries[sessionSeries.length - 1] : null;
  }, [sessionSeries]);
  const avgSessionMinutes = useMemo(() => {
    const value = latestSession?.avg_session_length_sec ?? 0;
    return value ? value / 60 : 0;
  }, [latestSession]);
  const actionsPerSession = useMemo(
    () => latestSession?.actions_per_session ?? 0,
    [latestSession]
  );

  const satisfactionSeries = useMemo(
    () => searchQualityState.data?.satisfaction_daily ?? [],
    [searchQualityState.data]
  );
  const latestSatisfaction = useMemo(() => {
    return satisfactionSeries.length
      ? satisfactionSeries[satisfactionSeries.length - 1].satisfaction_score
      : 0;
  }, [satisfactionSeries]);

  const reliabilitySeries = useMemo(
    () => reliabilityState.data?.series ?? [],
    [reliabilityState.data]
  );
  const latestErrors = useMemo(() => {
    return reliabilitySeries.length
      ? reliabilitySeries[reliabilitySeries.length - 1].error_events_count
      : 0;
  }, [reliabilitySeries]);

  const costSeries = useMemo(() => costsState.data?.series ?? [], [costsState.data]);
  const latestCost = useMemo(() => {
    return costSeries.length ? costSeries[costSeries.length - 1].cost_usd : 0;
  }, [costSeries]);
  const latestCostPerDau = useMemo(() => {
    return costSeries.length ? costSeries[costSeries.length - 1].cost_per_dau : 0;
  }, [costSeries]);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Overview"
        subtitle="A snapshot of your product's vital signs. These metrics give you a quick pulse check on user activity, search quality, reliability, and costs."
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

      {overviewState.loading ? (
        <LoadingBlock />
      ) : overviewState.error ? (
        <PanelMessage
          title="Overview unavailable"
          message={formatError(overviewState.error)}
          tone="warn"
        />
      ) : !overviewState.data ? (
        <PanelMessage
          title="No telemetry yet"
          message="Collect a few searches or views to populate the overview."
        />
      ) : (
        <>
          <InfoSection title="Key Metrics">
            These are your product's vital signs. <strong>DAU/MAU</strong> measure user activity. <strong>Retention</strong> shows how many users come back. <strong>Session metrics</strong> indicate engagement depth. <strong>Errors</strong> and <strong>costs</strong> track operational health. Click any card to dive deeper.
          </InfoSection>

          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
            <MetricCard
              label="DAU"
              value={formatCompactNumber(latestDau)}
              meta="Daily active users"
              tone="primary"
              linkTo="/engagement"
            />
            <MetricCard
              label={mauLabel}
              value={formatCompactNumber(overviewState.data.mau)}
              meta={`Unique users (${range}d)`}
              tone="blue"
              linkTo="/engagement"
            />
            <MetricCard
              label="D7 Retention"
              value={formatPercentRatio(overviewState.data.retention_d7)}
              meta="Users returning after 7 days"
              tone="green"
              linkTo="/retention"
            />
            <MetricCard
              label="Churn (7D)"
              value={formatCompactNumber(overviewState.data.churned_users)}
              meta="Users gone silent (7d)"
              tone="red"
              linkTo="/retention"
            />
            <MetricCard
              label="Search Satisfaction"
              value={latestSatisfaction.toFixed(2)}
              meta="How happy are searchers"
              tone="cyan"
              linkTo="/search-quality"
            />
            <MetricCard
              label="Avg Session"
              value={avgSessionMinutes.toFixed(1)}
              meta="Minutes per visit"
              tone="blue"
              linkTo="/engagement"
            />
            <MetricCard
              label="Actions / Session"
              value={actionsPerSession.toFixed(1)}
              meta="Clicks per visit"
              tone="primary"
              linkTo="/engagement"
            />
            <MetricCard
              label="Errors / Day"
              value={formatCompactNumber(latestErrors)}
              meta="Sentry error events"
              tone="red"
              linkTo="/reliability"
            />
            <MetricCard
              label="Cost / Day"
              value={formatCurrency(latestCost)}
              meta="Daily infrastructure spend"
              tone="cyan"
              linkTo="/costs"
            />
            <MetricCard
              label="Cost / DAU"
              value={formatCurrency(latestCostPerDau)}
              meta="Spend per active user"
              tone="blue"
              linkTo="/costs"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Daily Active Users</CardTitle>
                  <CardDescription>Unique users who performed any action each day. A rising trend indicates growing adoption.</CardDescription>
                </div>
                <CardLink to="/engagement" />
              </CardHeader>
              <CardContent>
                <LineChart points={dauPoints} tone="primary" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Search Volume</CardTitle>
                  <CardDescription>Total searches per day. High volume with low satisfaction may indicate content gaps.</CardDescription>
                </div>
                <CardLink to="/search-quality" />
              </CardHeader>
              <CardContent>
                <LineChart
                  points={dauSeries.map((point) => ({
                    label: formatDayLabel(point.day),
                    value: point.searches ?? 0,
                  }))}
                  tone="cyan"
                />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Actions per Session</CardTitle>
                  <CardDescription>Average clicks/interactions per visit. Higher values suggest users are exploring more content.</CardDescription>
                </div>
                <CardLink to="/engagement" />
              </CardHeader>
              <CardContent>
                <LineChart
                  points={sessionSeries.map((point) => ({
                    label: formatDayLabel(point.day),
                    value: point.actions_per_session ?? 0,
                  }))}
                  tone="blue"
                />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Search Satisfaction</CardTitle>
                  <CardDescription>How well search results meet user intent (0-1 scale). Based on click-through and dwell time signals.</CardDescription>
                </div>
                <CardLink to="/search-quality" />
              </CardHeader>
              <CardContent>
                <LineChart
                  points={satisfactionSeries.map((point) => ({
                    label: formatDayLabel(point.day),
                    value: point.satisfaction_score ?? 0,
                  }))}
                  tone="green"
                />
              </CardContent>
            </Card>
          </div>
        </>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Top Queries</CardTitle>
              <CardDescription>Most frequently searched terms. Use this to understand what users are looking for and identify content opportunities.</CardDescription>
            </div>
            <CardLink to="/search-quality" />
          </CardHeader>
          <CardContent>
            {searchQualityState.loading ? (
              <LoadingBlock />
            ) : searchQualityState.error ? (
              <PanelMessage
                title="Queries unavailable"
                message={formatError(searchQualityState.error)}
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
                title="No queries yet"
                message="Search telemetry will surface once users start searching."
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Top Posters</CardTitle>
              <CardDescription>Content ranked by views this week. High views with low likes may indicate clickbait or mismatched expectations.</CardDescription>
            </div>
            <CardLink to="/content" />
          </CardHeader>
          <CardContent>
            {contentState.loading ? (
              <LoadingBlock />
            ) : contentState.error ? (
              <PanelMessage
                title="Content unavailable"
                message={formatError(contentState.error)}
                tone="warn"
              />
            ) : topPosters.length ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Poster</TableHead>
                    <TableHead className="text-right">Views</TableHead>
                    <TableHead className="text-right">Likes</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {topPosters.map((row) => (
                    <TableRow key={`${row.poster_id}-${row.week_start}`}>
                      <TableCell>
                        <div className="relative">
                          <span className="relative z-10 font-mono text-xs">{row.poster_id}</span>
                          <div
                            className="absolute left-0 top-1/2 -translate-y-1/2 h-6 bg-cyan-500/10 rounded"
                            style={{ width: `${(row.views / topPosterMax) * 100}%` }}
                          />
                        </div>
                      </TableCell>
                      <TableCell className="text-right font-mono">{formatNumber(row.views)}</TableCell>
                      <TableCell className="text-right font-mono">{formatNumber(row.likes)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : (
              <PanelMessage
                title="No poster activity yet"
                message="Poster views and likes will populate once traffic grows."
              />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
