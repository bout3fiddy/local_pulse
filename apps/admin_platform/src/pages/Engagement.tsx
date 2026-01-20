import { useMemo } from 'react';
import DataBoundary from '@/components/DataBoundary';
import InfoSection from '@/components/InfoSection';
import BarChart from '@/components/BarChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { fetchEngagement } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useDashboardRange } from '@/lib/useDashboardRange';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { toDayLinePoints } from '@/utils/charts';
import { getLatest } from '@/utils/series';
import { formatCompactNumber } from '@/utils/format';
import { formatFullDate, formatHourLabel, formatWeekdayLabel } from '@/utils/date';

export default function EngagementPage() {
  const { range, setRange, rangeOptions } = useDashboardRange();
  const sync = useAnalyticsSync();
  const engagementState = useAsyncResource(() => fetchEngagement(range), [range, sync.syncKey]);
  const engagement = engagementState.data;

  const series = useMemo(() => engagement?.series ?? [], [engagement]);
  const wauSeries = useMemo(() => engagement?.wau_series ?? [], [engagement]);
  const sessionSeries = useMemo(
    () => engagement?.session_series ?? [],
    [engagement]
  );
  const engagementByWeekday = useMemo(
    () => engagement?.engagement_by_weekday ?? [],
    [engagement]
  );
  const engagementByHour = useMemo(
    () => engagement?.engagement_by_hour ?? [],
    [engagement]
  );

  const dauPoints = useMemo(
    () => toDayLinePoints(series, (point) => point.active_users ?? 0),
    [series]
  );
  const wauPoints = useMemo(
    () => toDayLinePoints(wauSeries, (point) => point.wau ?? 0),
    [wauSeries]
  );
  const searchPoints = useMemo(
    () => toDayLinePoints(series, (point) => point.searches ?? 0),
    [series]
  );
  const viewPoints = useMemo(
    () => toDayLinePoints(series, (point) => point.views ?? 0),
    [series]
  );
  const sessionPoints = useMemo(
    () => toDayLinePoints(sessionSeries, (point) => point.sessions ?? 0),
    [sessionSeries]
  );
  const actionsPerSessionPoints = useMemo(
    () => toDayLinePoints(sessionSeries, (point) => point.actions_per_session ?? 0),
    [sessionSeries]
  );
  const weekdayPoints = useMemo(
    () =>
      engagementByWeekday.map((point) => ({
        label: formatWeekdayLabel(point.weekday),
        value: point.active_users ?? 0,
      })),
    [engagementByWeekday]
  );
  const hourPoints = useMemo(
    () =>
      engagementByHour.map((point) => ({
        label: formatHourLabel(point.hour),
        value: point.active_users ?? 0,
      })),
    [engagementByHour]
  );

  const latestDau = useMemo(
    () => getLatest(series)?.active_users ?? 0,
    [series]
  );
  const latestWau = useMemo(
    () => getLatest(wauSeries)?.wau ?? 0,
    [wauSeries]
  );
  const mauLabel = useMemo(() => (range === 30 ? 'MAU' : 'Active Users'), [range]);
  const latestSessions = useMemo(
    () => getLatest(sessionSeries)?.sessions ?? 0,
    [sessionSeries]
  );
  const latestActionsPerSession = useMemo(
    () => getLatest(sessionSeries)?.actions_per_session ?? 0,
    [sessionSeries]
  );
  const totalSearches = useMemo(
    () => series.reduce((sum, row) => sum + (row.searches ?? 0), 0),
    [series]
  );
  const peakDate = useMemo(() => {
    if (!series.length) return null;
    return [...series].sort((a, b) => (b.active_users ?? 0) - (a.active_users ?? 0))[0];
  }, [series]);
  const peakWeekday = useMemo(() => {
    if (!engagementByWeekday.length) return null;
    return [...engagementByWeekday].sort((a, b) => b.active_users - a.active_users)[0];
  }, [engagementByWeekday]);
  const peakHour = useMemo(() => {
    if (!engagementByHour.length) return null;
    return [...engagementByHour].sort((a, b) => b.active_users - a.active_users)[0];
  }, [engagementByHour]);
  const topEngagementDates = useMemo(
    () =>
      [...series]
        .sort((a, b) => (b.active_users ?? 0) - (a.active_users ?? 0))
        .slice(0, 5),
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
            <RangeSelector value={range} options={rangeOptions} onChange={setRange} />
          </>
        }
      />

      <DataBoundary
        state={engagementState}
        errorTitle="Engagement unavailable"
        errorTone="warn"
        empty={!engagementState.data}
        emptyTitle="No engagement yet"
        emptyMessage="Once users search or view posters, engagement metrics will appear here."
      >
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
              value={formatCompactNumber(engagement?.mau)}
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

          <div className="grid gap-4 md:grid-cols-3">
            <MetricCard
              label="Peak Day"
              value={peakDate ? formatFullDate(peakDate.day) : '—'}
              meta={
                peakDate
                  ? `${formatCompactNumber(peakDate.active_users ?? 0)} active users`
                  : 'No engagement yet'
              }
              tone="primary"
            />
            <MetricCard
              label="Best Weekday"
              value={peakWeekday ? formatWeekdayLabel(peakWeekday.weekday) : '—'}
              meta={
                peakWeekday
                  ? `${formatCompactNumber(peakWeekday.active_users)} active users`
                  : 'No weekday signal yet'
              }
              tone="cyan"
            />
            <MetricCard
              label="Peak Hour (UTC)"
              value={peakHour ? formatHourLabel(peakHour.hour) : '—'}
              meta={
                peakHour
                  ? `${formatCompactNumber(peakHour.active_users)} active users`
                  : 'No hourly signal yet'
              }
              tone="blue"
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Engagement by Weekday</CardTitle>
                <CardDescription>Active users by day of week (UTC). Spot weekday vs weekend patterns.</CardDescription>
              </CardHeader>
              <CardContent>
                <BarChart points={weekdayPoints} tone="cyan" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Engagement by Hour</CardTitle>
                <CardDescription>Active users by hour (UTC). Use this to time announcements.</CardDescription>
              </CardHeader>
              <CardContent>
                <BarChart points={hourPoints} tone="blue" xLabels={6} />
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Peak Engagement Dates</CardTitle>
              <CardDescription>Top days ranked by daily active users.</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid gap-3 sm:grid-cols-2">
                {topEngagementDates.length ? (
                  topEngagementDates.map((row) => (
                    <div
                      key={row.day}
                      className="flex items-center justify-between gap-3 rounded-lg border border-border/60 bg-background px-3 py-2"
                    >
                      <div className="text-sm text-foreground">{formatFullDate(row.day)}</div>
                      <div className="font-mono text-sm">{formatCompactNumber(row.active_users ?? 0)}</div>
                    </div>
                  ))
                ) : (
                  <div className="text-sm text-muted-foreground">No engagement yet.</div>
                )}
              </div>
            </CardContent>
          </Card>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>DAU Trend</CardTitle>
                <CardDescription>Unique users who performed any action each day. Look for weekly patterns and growth trends.</CardDescription>
              </CardHeader>
              <CardContent>
                <BarChart points={dauPoints} tone="primary" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>WAU Trend</CardTitle>
                <CardDescription>Rolling 7-day unique users. Smoother than DAU, better for spotting real growth vs noise.</CardDescription>
              </CardHeader>
              <CardContent>
                <BarChart points={wauPoints} tone="cyan" />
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
                <BarChart points={searchPoints} tone="blue" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Poster Views</CardTitle>
                <CardDescription>Content consumption volume. Compare with searches to understand browse-to-view conversion.</CardDescription>
              </CardHeader>
              <CardContent>
                <BarChart points={viewPoints} tone="green" />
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
                <BarChart points={sessionPoints} tone="cyan" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Actions per Session</CardTitle>
                <CardDescription>Average interactions per visit. Higher values mean users are exploring more before leaving.</CardDescription>
              </CardHeader>
              <CardContent>
                <BarChart points={actionsPerSessionPoints} tone="blue" />
              </CardContent>
            </Card>
          </div>
        </>
      </DataBoundary>
    </div>
  );
}
