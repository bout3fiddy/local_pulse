import { createMemo, createResource, createSignal, Show } from 'solid-js';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { fetchEngagement } from '@/lib/analytics';
import { analyticsSyncState } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber } from '@/utils/format';

export default function EngagementPage() {
  const [range, setRange] = createSignal(30);
  const sync = analyticsSyncState();
  const [engagement] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchEngagement(days)
  );

  const series = createMemo(() => engagement()?.series ?? []);
  const wauSeries = createMemo(() => engagement()?.wau_series ?? []);
  const sessionSeries = createMemo(() => engagement()?.session_series ?? []);

  const dauPoints = createMemo(() =>
    series().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.active_users ?? 0,
    }))
  );
  const wauPoints = createMemo(() =>
    wauSeries().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.wau ?? 0,
    }))
  );
  const searchPoints = createMemo(() =>
    series().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.searches ?? 0,
    }))
  );
  const viewPoints = createMemo(() =>
    series().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.views ?? 0,
    }))
  );
  const sessionPoints = createMemo(() =>
    sessionSeries().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.sessions ?? 0,
    }))
  );
  const actionsPerSessionPoints = createMemo(() =>
    sessionSeries().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.actions_per_session ?? 0,
    }))
  );

  const latestDau = createMemo(() => {
    const list = series();
    return list.length ? list[list.length - 1].active_users : 0;
  });
  const latestWau = createMemo(() => {
    const list = wauSeries();
    return list.length ? list[list.length - 1].wau : 0;
  });
  const mauLabel = createMemo(() => (range() === 30 ? 'MAU' : 'Active Users'));
  const mauMeta = createMemo(() => `Rolling ${range()} days`);
  const latestSessions = createMemo(() => {
    const list = sessionSeries();
    return list.length ? list[list.length - 1].sessions : 0;
  });
  const latestActionsPerSession = createMemo(() => {
    const list = sessionSeries();
    return list.length ? list[list.length - 1].actions_per_session : 0;
  });

  return (
    <div class="admin-grid">
      <PageHeader
        title="Engagement"
        subtitle="Track daily and weekly active users alongside core engagement actions."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
              label="Window"
              value={range()}
              options={DASHBOARD_RANGE_OPTIONS}
              onChange={(value) => setRange(value)}
            />
          </>
        }
      />

      <Show when={!engagement.loading} fallback={<LoadingBlock />}>
        <Show
          when={!engagement.error}
          fallback={
            <PanelMessage
              title="Engagement unavailable"
              message={formatError(engagement.error)}
              tone="warn"
            />
          }
        >
          <Show
            when={engagement()}
            fallback={
              <PanelMessage
                title="No engagement yet"
                message="Once users search or view posters, engagement metrics will appear here."
              />
            }
          >
            {(data) => (
              <>
                <div class="admin-kpi-grid">
                  <MetricCard
                    label="DAU"
                    value={formatCompactNumber(latestDau())}
                    meta="Latest day"
                    tone="primary"
                  />
                  <MetricCard
                    label="WAU"
                    value={formatCompactNumber(latestWau())}
                    meta="Rolling 7 days"
                    tone="cyan"
                  />
                  <MetricCard
                    label={mauLabel()}
                    value={formatCompactNumber(data().mau)}
                    meta={mauMeta()}
                    tone="blue"
                  />
                  <MetricCard
                    label="Searches"
                    value={formatCompactNumber(series().reduce((sum, row) => sum + (row.searches ?? 0), 0))}
                    meta={`Total ${range()} days`}
                    tone="green"
                  />
                  <MetricCard
                    label="Sessions"
                    value={formatCompactNumber(latestSessions())}
                    meta="Latest day"
                    tone="cyan"
                  />
                  <MetricCard
                    label="Actions / Session"
                    value={latestActionsPerSession().toFixed(1)}
                    meta="Latest day"
                    tone="blue"
                  />
                </div>

                <div class="admin-panel-grid">
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">DAU Trend</h3>
                      <span class="panel-meta">Daily active users</span>
                    </div>
                    <LineChart points={dauPoints()} tone="primary" />
                  </div>
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">WAU Trend</h3>
                      <span class="panel-meta">7-day rolling</span>
                    </div>
                    <LineChart points={wauPoints()} tone="cyan" />
                  </div>
                </div>

                <div class="admin-panel-grid">
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">Search Activity</h3>
                      <span class="panel-meta">Searches per day</span>
                    </div>
                    <LineChart points={searchPoints()} tone="blue" />
                  </div>
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">Poster Views</h3>
                      <span class="panel-meta">View volume</span>
                    </div>
                    <LineChart points={viewPoints()} tone="green" />
                  </div>
                </div>

                <div class="admin-panel-grid">
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">Sessions per Day</h3>
                      <span class="panel-meta">Daily sessions</span>
                    </div>
                    <LineChart points={sessionPoints()} tone="cyan" />
                  </div>
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">Actions per Session</h3>
                      <span class="panel-meta">Session depth</span>
                    </div>
                    <LineChart points={actionsPerSessionPoints()} tone="blue" />
                  </div>
                </div>
              </>
            )}
          </Show>
        </Show>
      </Show>
    </div>
  );
}
