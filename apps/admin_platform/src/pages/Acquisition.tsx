import { For, createMemo, createResource, createSignal, Show } from 'solid-js';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { fetchAcquisition } from '@/lib/analytics';
import { analyticsSyncState } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel, formatFullDate } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatPercentRatio } from '@/utils/format';

export default function AcquisitionPage() {
  const [range, setRange] = createSignal(30);
  const sync = analyticsSyncState();
  const [acquisition] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchAcquisition(days)
  );

  const series = createMemo(() => acquisition()?.series ?? []);
  const topChannels = createMemo(() => acquisition()?.top_channels ?? []);
  const geoDevice = createMemo(() => acquisition()?.geo_device ?? []);

  const sessionPoints = createMemo(() =>
    series().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.sessions ?? 0,
    }))
  );
  const engagementPoints = createMemo(() =>
    series().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.sessions ? (point.engaged_sessions ?? 0) / point.sessions : 0,
    }))
  );

  const latest = createMemo(() => {
    const list = series();
    return list.length ? list[list.length - 1] : null;
  });
  const latestDay = createMemo(() => {
    const list = series();
    return list.length ? formatFullDate(list[list.length - 1].day) : 'No data';
  });
  const latestEngagementRate = createMemo(() => {
    const row = latest();
    if (!row || !row.sessions) return 0;
    return (row.engaged_sessions ?? 0) / row.sessions;
  });
  const avgSessionMinutes = createMemo(() => {
    const row = latest();
    const duration = row?.avg_session_duration ?? 0;
    return duration / 60;
  });

  return (
    <div class="admin-grid">
      <PageHeader
        title="Acquisition"
        subtitle="Track channel performance and engagement quality from GA4."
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

      <Show when={!acquisition.loading} fallback={<LoadingBlock />}>
        <Show
          when={!acquisition.error}
          fallback={
            <PanelMessage
              title="Acquisition unavailable"
              message={formatError(acquisition.error)}
              tone="warn"
            />
          }
        >
          <Show
            when={series().length}
            fallback={
              <PanelMessage
                title="No GA4 data yet"
                message="Run the external ingest to populate acquisition metrics."
              />
            }
          >
            <div class="admin-kpi-grid">
              <MetricCard
                label="Sessions"
                value={formatCompactNumber(latest()?.sessions ?? 0)}
                meta={latestDay()}
                tone="blue"
              />
              <MetricCard
                label="Active Users"
                value={formatCompactNumber(latest()?.active_users ?? 0)}
                meta="Latest day"
                tone="primary"
              />
              <MetricCard
                label="New Users"
                value={formatCompactNumber(latest()?.new_users ?? 0)}
                meta="Latest day"
                tone="green"
              />
              <MetricCard
                label="Engagement Rate"
                value={formatPercentRatio(latestEngagementRate())}
                meta="Latest day"
                tone="cyan"
              />
              <MetricCard
                label="Avg Session"
                value={`${avgSessionMinutes().toFixed(1)} min`}
                meta="Latest day"
                tone="blue"
              />
            </div>

            <div class="admin-panel-grid">
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">Sessions by Day</h3>
                  <span class="panel-meta">Rolling {range()} days</span>
                </div>
                <LineChart points={sessionPoints()} tone="blue" />
              </div>
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">Engagement Rate</h3>
                  <span class="panel-meta">Engaged sessions / sessions</span>
                </div>
                <LineChart points={engagementPoints()} tone="green" />
              </div>
            </div>

            <div class="admin-panel-grid">
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">Top Channels</h3>
                  <span class="panel-meta">Latest day</span>
                </div>
                <table class="table">
                  <thead>
                    <tr>
                      <th>Source</th>
                      <th>Medium</th>
                      <th>Campaign</th>
                      <th>Sessions</th>
                      <th>Engagement</th>
                    </tr>
                  </thead>
                  <tbody>
                    <For each={topChannels()}>
                      {(row) => (
                        <tr>
                          <td class="table-code">{row.source}</td>
                          <td>{row.medium}</td>
                          <td>{row.campaign}</td>
                          <td>{formatCompactNumber(row.sessions)}</td>
                          <td>
                            {formatPercentRatio(
                              row.sessions ? row.engaged_sessions / row.sessions : 0
                            )}
                          </td>
                        </tr>
                      )}
                    </For>
                  </tbody>
                </table>
              </div>
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">Geo + Device</h3>
                  <span class="panel-meta">Latest day</span>
                </div>
                <table class="table">
                  <thead>
                    <tr>
                      <th>Country</th>
                      <th>Region</th>
                      <th>Device</th>
                      <th>Sessions</th>
                    </tr>
                  </thead>
                  <tbody>
                    <For each={geoDevice()}>
                      {(row) => (
                        <tr>
                          <td class="table-code">{row.country}</td>
                          <td>{row.region}</td>
                          <td>{row.device_category}</td>
                          <td>{formatCompactNumber(row.sessions)}</td>
                        </tr>
                      )}
                    </For>
                  </tbody>
                </table>
              </div>
            </div>
          </Show>
        </Show>
      </Show>
    </div>
  );
}
