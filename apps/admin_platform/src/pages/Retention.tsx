import { For, createMemo, createResource, createSignal, Show } from 'solid-js';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { fetchChurn, fetchChurnBreakdown, fetchRetention } from '@/lib/analytics';
import { analyticsSyncState } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatPercentRatio, formatPercentValue } from '@/utils/format';

export default function RetentionPage() {
  const [range, setRange] = createSignal(30);
  const [churnWindow, setChurnWindow] = createSignal(7);
  const sync = analyticsSyncState();
  const [retention] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchRetention(days)
  );
  const [churn] = createResource(
    () => ({ window: churnWindow(), sync: sync.syncKey() }),
    ({ window }) => fetchChurn(window)
  );
  const [churnBreakdown] = createResource(
    () => ({ window: churnWindow(), sync: sync.syncKey() }),
    ({ window }) => fetchChurnBreakdown(window)
  );

  const cohorts = createMemo(() => retention()?.cohorts ?? []);
  const churnedUsers = createMemo(() => churn()?.churned_users ?? 0);
  const churnBreakdownRows = createMemo(() => churnBreakdown()?.breakdown ?? []);

  const churnWindowOptions = [
    { label: '7d', value: 7 },
    { label: '14d', value: 14 },
  ];

  const d7Series = createMemo(() =>
    cohorts().map((row) => {
      const size = row.cohort_size ?? 0;
      const retained = row.d7 ?? 0;
      const ratio = size ? (retained / size) * 100 : 0;
      return { label: formatDayLabel(row.cohort_day), value: ratio };
    })
  );

  const avgD7 = createMemo(() => {
    const series = d7Series();
    if (!series.length) return 0;
    const sum = series.reduce((acc, point) => acc + point.value, 0);
    return sum / series.length;
  });

  const avgD30 = createMemo(() => {
    const rows = cohorts();
    if (!rows.length) return 0;
    const sum = rows.reduce((acc, row) => {
      if (!row.cohort_size) return acc;
      return acc + (row.d30 ?? 0) / row.cohort_size;
    }, 0);
    return sum / rows.length;
  });

  return (
    <div class="admin-grid">
      <PageHeader
        title="Retention & Churn"
        subtitle="How cohorts return over time and how many users drop off."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
              label="Cohort window"
              value={range()}
              options={DASHBOARD_RANGE_OPTIONS}
              onChange={(value) => setRange(value)}
            />
            <RangeSelector
              label="Churn window"
              value={churnWindow()}
              options={churnWindowOptions}
              onChange={(value) => setChurnWindow(value)}
            />
          </>
        }
      />

      <div class="admin-kpi-grid">
        <MetricCard
          label="D7 Retention"
          value={formatPercentValue(avgD7())}
          meta="Average cohort"
          tone="green"
        />
        <MetricCard
          label="Churned Users"
          value={formatCompactNumber(churnedUsers())}
          meta={`Last ${churnWindow()} days`}
          tone="red"
        />
        <MetricCard
          label="Cohorts"
          value={formatCompactNumber(cohorts().length)}
          meta="Window size"
          tone="blue"
        />
        <MetricCard
          label="D30 Retention"
          value={formatPercentRatio(avgD30())}
          meta="Average cohort"
          tone="cyan"
        />
      </div>
      <Show when={churn.error}>
        <PanelMessage
          title="Churn unavailable"
          message={formatError(churn.error)}
          tone="warn"
        />
      </Show>
      <Show when={churnBreakdown.error}>
        <PanelMessage
          title="Churn breakdown unavailable"
          message={formatError(churnBreakdown.error)}
          tone="warn"
        />
      </Show>

      <Show when={!retention.loading} fallback={<LoadingBlock />}>
        <Show
          when={!retention.error}
          fallback={
            <PanelMessage
              title="Retention unavailable"
              message={formatError(retention.error)}
              tone="warn"
            />
          }
        >
        <Show
          when={cohorts().length}
          fallback={
            <PanelMessage
              title="No cohorts yet"
              message="Retention cohorts will appear once users have multiple days of activity."
            />
          }
        >
          <div class="admin-panel-grid">
            <div class="panel-card">
              <div class="panel-header">
                <h3 class="panel-title">D7 Retention Trend</h3>
                <span class="panel-meta">Percent returning after 7 days</span>
              </div>
              <LineChart points={d7Series()} tone="green" />
            </div>
            <div class="panel-card">
              <div class="panel-header">
                <h3 class="panel-title">Cohort Retention</h3>
                <span class="panel-meta">D1 / D7 / D30</span>
              </div>
              <table class="table">
                <thead>
                  <tr>
                    <th>Cohort</th>
                    <th>Size</th>
                    <th>D1</th>
                    <th>D7</th>
                    <th>D30</th>
                  </tr>
                </thead>
                <tbody>
                  <For each={cohorts()}>
                    {(row) => (
                      <tr>
                        <td class="table-code">{row.cohort_day}</td>
                        <td>{formatCompactNumber(row.cohort_size)}</td>
                        <td>
                          {formatPercentRatio(row.cohort_size ? row.d1 / row.cohort_size : 0)}
                        </td>
                        <td>
                          {formatPercentRatio(row.cohort_size ? row.d7 / row.cohort_size : 0)}
                        </td>
                        <td>
                          {formatPercentRatio(row.cohort_size ? row.d30 / row.cohort_size : 0)}
                        </td>
                      </tr>
                    )}
                  </For>
                </tbody>
              </table>
            </div>
          </div>

          <div class="table-card">
            <div class="panel-header">
              <h3 class="panel-title">Churn Hotspots</h3>
              <span class="panel-meta">Last event + route before churn</span>
            </div>
            <Show when={!churnBreakdown.loading} fallback={<LoadingBlock />}>
              <Show
                when={!churnBreakdown.error}
                fallback={
                  <PanelMessage
                    title="Churn breakdown unavailable"
                    message={formatError(churnBreakdown.error)}
                    tone="warn"
                  />
                }
              >
                <Show
                  when={churnBreakdownRows().length}
                  fallback={
                    <PanelMessage
                      title="No churn breakdown yet"
                      message="Churn hotspots will appear after a few days of activity."
                    />
                  }
                >
                  <table class="table">
                    <thead>
                      <tr>
                        <th>Last Event</th>
                        <th>Route</th>
                        <th>Users</th>
                      </tr>
                    </thead>
                    <tbody>
                      <For each={churnBreakdownRows()}>
                        {(row) => (
                          <tr>
                            <td class="table-code">{row.last_event_name}</td>
                            <td class="table-code">{row.last_route || '--'}</td>
                            <td>{formatCompactNumber(row.count_users)}</td>
                          </tr>
                        )}
                      </For>
                    </tbody>
                  </table>
                </Show>
              </Show>
            </Show>
          </div>
        </Show>
        </Show>
      </Show>
    </div>
  );
}
