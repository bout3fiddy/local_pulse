import { For, createMemo, createResource, createSignal, Show } from 'solid-js';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { fetchReliability } from '@/lib/analytics';
import { analyticsSyncState } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel, formatDateTime, formatFullDate } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber } from '@/utils/format';

export default function ReliabilityPage() {
  const [range, setRange] = createSignal(30);
  const sync = analyticsSyncState();
  const [reliability] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchReliability(days)
  );

  const series = createMemo(() => reliability()?.series ?? []);
  const topIssues = createMemo(() => reliability()?.top_issues ?? []);

  const errorPoints = createMemo(() =>
    series().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.error_events_count ?? 0,
    }))
  );
  const latestErrors = createMemo(() => {
    const list = series();
    return list.length ? list[list.length - 1].error_events_count : 0;
  });
  const latestTransactions = createMemo(() => {
    const list = series();
    return list.length ? list[list.length - 1].transaction_events_count : 0;
  });
  const latestDay = createMemo(() => {
    const list = series();
    return list.length ? formatFullDate(list[list.length - 1].day) : 'No data';
  });

  return (
    <div class="admin-grid">
      <PageHeader
        title="Reliability"
        subtitle="Daily error volume and the most frequent issues from Sentry."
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

      <Show when={!reliability.loading} fallback={<LoadingBlock />}>
        <Show
          when={!reliability.error}
          fallback={
            <PanelMessage
              title="Reliability unavailable"
              message={formatError(reliability.error)}
              tone="warn"
            />
          }
        >
          <Show
            when={series().length}
            fallback={
              <PanelMessage
                title="No Sentry data yet"
                message="Run the external ingest to populate reliability metrics."
              />
            }
          >
            <div class="admin-kpi-grid">
              <MetricCard
                label="Errors"
                value={formatCompactNumber(latestErrors())}
                meta={latestDay()}
                tone="red"
              />
              <MetricCard
                label="Transactions"
                value={formatCompactNumber(latestTransactions())}
                meta="Latest day"
                tone="blue"
              />
              <MetricCard
                label="Top Issues"
                value={formatCompactNumber(topIssues().length)}
                meta="Latest day"
                tone="cyan"
              />
              <MetricCard
                label="Window"
                value={`${range()}d`}
                meta="Daily rollups"
                tone="primary"
              />
            </div>

            <div class="admin-panel-grid">
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">Errors per Day</h3>
                  <span class="panel-meta">Rolling {range()} days</span>
                </div>
                <LineChart points={errorPoints()} tone="red" />
              </div>
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">Top Issues (Latest Day)</h3>
                  <span class="panel-meta">Ordered by frequency</span>
                </div>
                <table class="table">
                  <thead>
                    <tr>
                      <th>Issue</th>
                      <th>Count</th>
                      <th>Status</th>
                      <th>Last Seen</th>
                    </tr>
                  </thead>
                  <tbody>
                    <For each={topIssues()}>
                      {(issue) => (
                        <tr>
                          <td class="table-code">{issue.title}</td>
                          <td>{formatCompactNumber(issue.count)}</td>
                          <td>{issue.is_unresolved ? 'Unresolved' : 'Resolved'}</td>
                          <td>{issue.last_seen ? formatDateTime(issue.last_seen) : '--'}</td>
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
