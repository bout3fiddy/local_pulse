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
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatNumber, formatPercentRatio, formatPercentValue } from '@/utils/format';

export default function SearchQualityPage() {
  const [range, setRange] = createSignal(30);
  const sync = analyticsSyncState();
  const [quality] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchSearchQuality(days)
  );

  const qualityDaily = createMemo(() => quality()?.quality_daily ?? []);
  const satisfactionDaily = createMemo(() => quality()?.satisfaction_daily ?? []);
  const zeroRatePoints = createMemo(() =>
    qualityDaily().map((point) => ({
      label: formatDayLabel(point.day),
      value: (point.zero_result_rate ?? 0) * 100,
    }))
  );
  const searchPoints = createMemo(() =>
    qualityDaily().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.total_searches ?? 0,
    }))
  );
  const satisfactionPoints = createMemo(() =>
    satisfactionDaily().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.satisfaction_score ?? 0,
    }))
  );
  const conversionPoints = createMemo(() =>
    qualityDaily().map((point) => ({
      label: formatDayLabel(point.day),
      value: (point.search_to_view_conversion ?? 0) * 100,
    }))
  );
  const repeatPoints = createMemo(() =>
    qualityDaily().map((point) => ({
      label: formatDayLabel(point.day),
      value: (point.search_repeats_rate ?? 0) * 100,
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
              options={DASHBOARD_RANGE_OPTIONS}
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
                  value={formatCompactNumber(qualityDaily().reduce((sum, row) => sum + (row.total_searches ?? 0), 0))}
                  meta={`Total ${range()} days`}
                  tone="blue"
                />
                <MetricCard
                  label="Latest Searches"
                  value={formatCompactNumber(qualityDaily().length ? qualityDaily()[qualityDaily().length - 1].total_searches : 0)}
                  meta="Most recent day"
                  tone="primary"
                />
                <MetricCard
                  label="Search Satisfaction"
                  value={(satisfactionDaily().length ? satisfactionDaily()[satisfactionDaily().length - 1].satisfaction_score : 0).toFixed(2)}
                  meta="Latest day"
                  tone="green"
                />
                <MetricCard
                  label="Search → View"
                  value={formatPercentRatio(qualityDaily().length ? qualityDaily()[qualityDaily().length - 1].search_to_view_conversion : 0)}
                  meta="Latest day"
                  tone="cyan"
                />
                <MetricCard
                  label="Repeat Rate"
                  value={formatPercentRatio(qualityDaily().length ? qualityDaily()[qualityDaily().length - 1].search_repeats_rate : 0)}
                  meta="Latest day"
                  tone="blue"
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

              <div class="admin-panel-grid">
                <div class="panel-card">
                  <div class="panel-header">
                    <h3 class="panel-title">Search Satisfaction</h3>
                    <span class="panel-meta">Avg score per search</span>
                  </div>
                  <LineChart points={satisfactionPoints()} tone="green" />
                </div>
                <div class="panel-card">
                  <div class="panel-header">
                    <h3 class="panel-title">Search → View Conversion</h3>
                    <span class="panel-meta">Percent of searches leading to a view</span>
                  </div>
                  <LineChart points={conversionPoints()} tone="cyan" />
                </div>
              </div>

              <div class="admin-panel-grid">
                <div class="panel-card">
                  <div class="panel-header">
                    <h3 class="panel-title">Search Repeat Rate</h3>
                    <span class="panel-meta">Repeated queries within 10 minutes</span>
                  </div>
                  <LineChart points={repeatPoints()} tone="blue" />
                </div>
                <div class="panel-card">
                  <div class="panel-header">
                    <h3 class="panel-title">Time to First View (p50)</h3>
                    <span class="panel-meta">Seconds from search to first view</span>
                  </div>
                  <LineChart
                    points={qualityDaily().map((point) => ({
                      label: formatDayLabel(point.day),
                      value: point.time_to_first_view_p50 ?? 0,
                    }))}
                    tone="primary"
                  />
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
