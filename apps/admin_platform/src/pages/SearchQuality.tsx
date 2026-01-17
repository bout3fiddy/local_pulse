import { For, createMemo, createResource, createSignal, Show } from 'solid-js';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { fetchSearchQuality } from '@/lib/analytics';
import { analyticsSyncState } from '@/stores/analyticsSync';
import { formatDayLabel } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatNumber, formatPercentValue } from '@/utils/format';

const RANGE_OPTIONS = [
  { label: '7D', value: 7 },
  { label: '30D', value: 30 },
];

export default function SearchQualityPage() {
  const [range, setRange] = createSignal(30);
  const sync = analyticsSyncState();
  const [quality] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchSearchQuality(days)
  );

  const daily = createMemo(() => quality()?.daily ?? []);
  const zeroRatePoints = createMemo(() =>
    daily().map((point) => {
      const total = point.total_searches ?? 0;
      const zero = point.zero_result_searches ?? 0;
      const rate = total ? (zero / total) * 100 : 0;
      return { label: formatDayLabel(point.day), value: rate };
    })
  );
  const searchPoints = createMemo(() =>
    daily().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.total_searches ?? 0,
    }))
  );

  const lastSevenAvg = createMemo(() => {
    const points = zeroRatePoints();
    if (!points.length) return 0;
    const recent = points.slice(-7);
    const sum = recent.reduce((acc, point) => acc + point.value, 0);
    return sum / recent.length;
  });

  const topQueries = createMemo(() => quality()?.top_queries ?? []);
  const topQueryMax = createMemo(() => {
    const queries = topQueries();
    if (!queries.length) return 1;
    return Math.max(1, ...queries.map((row) => row.search_count));
  });

  return (
    <div class="admin-grid">
      <PageHeader
        title="Search Quality"
        subtitle="Zero-result trends and the phrases users are searching for."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
              label="Window"
              value={range()}
              options={RANGE_OPTIONS}
              onChange={(value) => setRange(value)}
            />
          </>
        }
      />

      <Show when={!quality.loading} fallback={<LoadingBlock />}>
        <Show
          when={!quality.error}
          fallback={
            <PanelMessage
              title="Search quality unavailable"
              message={formatError(quality.error)}
              tone="warn"
            />
          }
        >
          <Show
            when={quality()}
            fallback={
              <PanelMessage
                title="No search telemetry yet"
                message="Search quality metrics will appear after a few searches."
              />
            }
          >
            <>
              <div class="admin-kpi-grid">
                <MetricCard
                  label="Zero-Result Rate"
                  value={formatPercentValue(lastSevenAvg())}
                  meta="7-day average"
                  tone="red"
                />
                <MetricCard
                  label="Total Searches"
                  value={formatCompactNumber(daily().reduce((sum, row) => sum + (row.total_searches ?? 0), 0))}
                  meta={`Total ${range()} days`}
                  tone="blue"
                />
                <MetricCard
                  label="Latest Searches"
                  value={formatCompactNumber(daily().length ? daily()[daily().length - 1].total_searches : 0)}
                  meta="Most recent day"
                  tone="primary"
                />
                <MetricCard
                  label="Zero Results"
                  value={formatCompactNumber(daily().reduce((sum, row) => sum + (row.zero_result_searches ?? 0), 0))}
                  meta={`Total ${range()} days`}
                  tone="cyan"
                />
              </div>

              <div class="admin-panel-grid">
                <div class="panel-card">
                  <div class="panel-header">
                    <h3 class="panel-title">Zero-Result Rate</h3>
                    <span class="panel-meta">Percent of searches with no results</span>
                  </div>
                  <LineChart points={zeroRatePoints()} tone="red" />
                </div>
                <div class="panel-card">
                  <div class="panel-header">
                    <h3 class="panel-title">Search Volume</h3>
                    <span class="panel-meta">Searches per day</span>
                  </div>
                  <LineChart points={searchPoints()} tone="blue" />
                </div>
              </div>
            </>
          </Show>
        </Show>
      </Show>

      <div class="table-card">
        <div class="panel-header">
          <h3 class="panel-title">Top Queries</h3>
          <span class="panel-meta">Ranked by volume</span>
        </div>
        <Show when={!quality.loading} fallback={<LoadingBlock />}>
          <Show
            when={!quality.error}
            fallback={
              <PanelMessage
                title="Queries unavailable"
                message={formatError(quality.error)}
                tone="warn"
              />
            }
          >
            <Show
              when={topQueries().length}
              fallback={
                <PanelMessage
                  title="No top queries yet"
                  message="This list will appear once searches are recorded."
                />
              }
            >
              <table class="table">
                <thead>
                  <tr>
                    <th>Query</th>
                    <th>Searches</th>
                    <th>Unique</th>
                  </tr>
                </thead>
                <tbody>
                  <For each={topQueries()}>
                    {(row) => (
                      <tr>
                        <td>
                          <div class="table-query">
                            <span>{row.query}</span>
                            <div
                              class="table-bar"
                              style={{ width: `${(row.search_count / topQueryMax()) * 100}%` }}
                            />
                          </div>
                        </td>
                        <td>{formatNumber(row.search_count)}</td>
                        <td>{formatNumber(row.unique_searchers)}</td>
                      </tr>
                    )}
                  </For>
                </tbody>
              </table>
            </Show>
          </Show>
        </Show>
      </div>
    </div>
  );
}
