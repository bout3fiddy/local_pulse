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
import { fetchEngagement } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber } from '@/utils/format';

export default function EngagementPage() {
  const [range, setRange] = useState(30);
  const sync = useAnalyticsSync();
  const engagementState = useAsyncResource(() => fetchEngagement(range), [range, sync.syncKey]);

  const series = useMemo(() => engagementState.data?.series ?? [], [engagementState.data]);
  const wauSeries = useMemo(() => engagementState.data?.wau_series ?? [], [engagementState.data]);
  const sessionSeries = useMemo(
    () => engagementState.data?.session_series ?? [],
    [engagementState.data]
  );

  const dauPoints = useMemo(
    () =>
      series.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.active_users ?? 0,
      })),
    [series]
  );
  const wauPoints = useMemo(
    () =>
      wauSeries.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.wau ?? 0,
      })),
    [wauSeries]
  );
  const searchPoints = useMemo(
    () =>
      series.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.searches ?? 0,
      })),
    [series]
  );
  const viewPoints = useMemo(
    () =>
      series.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.views ?? 0,
      })),
    [series]
  );
  const sessionPoints = useMemo(
    () =>
      sessionSeries.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.sessions ?? 0,
      })),
    [sessionSeries]
  );
  const actionsPerSessionPoints = useMemo(
    () =>
      sessionSeries.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.actions_per_session ?? 0,
      })),
    [sessionSeries]
  );

  const latestDau = useMemo(() => {
    return series.length ? series[series.length - 1].active_users : 0;
  }, [series]);
  const latestWau = useMemo(() => {
    return wauSeries.length ? wauSeries[wauSeries.length - 1].wau : 0;
  }, [wauSeries]);
  const mauLabel = useMemo(() => (range === 30 ? 'MAU' : 'Active Users'), [range]);
  const mauMeta = useMemo(() => `Rolling ${range} days`, [range]);
  const latestSessions = useMemo(() => {
    return sessionSeries.length ? sessionSeries[sessionSeries.length - 1].sessions : 0;
  }, [sessionSeries]);
  const latestActionsPerSession = useMemo(() => {
    return sessionSeries.length ? sessionSeries[sessionSeries.length - 1].actions_per_session : 0;
  }, [sessionSeries]);
  const totalSearches = useMemo(
    () => series.reduce((sum, row) => sum + (row.searches ?? 0), 0),
    [series]
  );

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Engagement"
        subtitle="Understand how actively users interact with your product. These metrics reveal whether users find value and keep coming back."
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

      {engagementState.loading ? (
        <LoadingBlock />
      ) : engagementState.error ? (
        <PanelMessage
          title="Engagement unavailable"
          message={formatError(engagementState.error)}
          tone="warn"
        />
      ) : !engagementState.data ? (
        <PanelMessage
          title="No engagement yet"
          message="Once users search or view posters, engagement metrics will appear here."
        />
      ) : (
        <>
          <InfoSection title="Understanding Engagement">
            <strong>DAU</strong> (Daily Active Users) counts unique users per day. <strong>WAU/MAU</strong> expand this to weekly and monthly windows. <strong>Sessions</strong> count distinct visits, while <strong>Actions/Session</strong> measures how deeply users engage during each visit. Higher values generally indicate a stickier product.
          </InfoSection>

          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-4">
            <MetricCard
              label="DAU"
              value={formatCompactNumber(latestDau)}
              meta="Daily active users"
              tone="primary"
            />
            <MetricCard
              label="WAU"
              value={formatCompactNumber(latestWau)}
              meta="Weekly active users"
              tone="cyan"
            />
            <MetricCard
              label={mauLabel}
              value={formatCompactNumber(engagementState.data.mau)}
              meta="Monthly active users"
              tone="blue"
            />
            <MetricCard
              label="Searches"
              value={formatCompactNumber(totalSearches)}
              meta={`Total in ${range} days`}
              tone="green"
            />
            <MetricCard
              label="Sessions"
              value={formatCompactNumber(latestSessions)}
              meta="Visits today"
              tone="cyan"
            />
            <MetricCard
              label="Actions / Session"
              value={latestActionsPerSession.toFixed(1)}
              meta="Avg clicks per visit"
              tone="blue"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>DAU Trend</CardTitle>
                <CardDescription>Unique users who performed any action each day. Look for weekly patterns and growth trends.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={dauPoints} tone="primary" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>WAU Trend</CardTitle>
                <CardDescription>Rolling 7-day unique users. Smoother than DAU, better for spotting real growth vs noise.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={wauPoints} tone="cyan" />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Search Activity</CardTitle>
                <CardDescription>Total searches per day. A core engagement signal - users search when they have intent.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={searchPoints} tone="blue" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Poster Views</CardTitle>
                <CardDescription>Content consumption volume. Compare with searches to understand browse-to-view conversion.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={viewPoints} tone="green" />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Sessions per Day</CardTitle>
                <CardDescription>Total visits (a user can have multiple sessions per day). Indicates overall traffic volume.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={sessionPoints} tone="cyan" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Actions per Session</CardTitle>
                <CardDescription>Average interactions per visit. Higher values mean users are exploring more before leaving.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={actionsPerSessionPoints} tone="blue" />
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
