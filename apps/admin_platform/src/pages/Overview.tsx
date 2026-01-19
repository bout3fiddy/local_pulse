import { For, createMemo, createResource, createSignal, Show } from 'solid-js';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import {
  fetchContent,
  fetchCosts,
  fetchEngagement,
  fetchOverview,
  fetchReliability,
  fetchSearchQuality,
} from '@/lib/analytics';
import { analyticsSyncState } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel, formatFullDate } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatCurrency, formatNumber, formatPercentRatio } from '@/utils/format';

export default function OverviewPage() {
  const [range, setRange] = createSignal(30);
  const sync = analyticsSyncState();
  const [overview] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchOverview(days)
  );
  const [searchQuality] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchSearchQuality(days)
  );
  const [reliability] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchReliability(days)
  );
  const [costs] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchCosts(days)
  );
  const [engagement] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchEngagement(days)
  );
  const [content] = createResource(() => sync.syncKey(), () => fetchContent());

  const dauSeries = createMemo(() => overview()?.dau_series ?? []);
  const dauPoints = createMemo(() =>
    dauSeries().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.active_users ?? 0,
    }))
  );
  const latestDau = createMemo(() => {
    const series = dauSeries();
    return series.length ? series[series.length - 1].active_users : 0;
  });
  const latestDay = createMemo(() => {
    const series = dauSeries();
    return series.length ? formatFullDate(series[series.length - 1].day) : 'No data';
  });
  const mauLabel = createMemo(() => (range() === 30 ? 'MAU' : 'Active Users'));
  const mauMeta = createMemo(() => `Last ${range()} days`);

  const topQueries = createMemo(
    () => searchQuality()?.top_queries?.slice(0, 8) ?? []
  );
  const topQueryMax = createMemo(() => {
    const queries = topQueries();
    if (!queries.length) return 1;
    return Math.max(1, ...queries.map((row) => row.search_count));
  });

  const topPosters = createMemo(() => content()?.top_posters?.slice(0, 8) ?? []);
  const topPosterMax = createMemo(() => {
    const posters = topPosters();
    if (!posters.length) return 1;
    return Math.max(1, ...posters.map((row) => row.views));
  });

  const sessionSeries = createMemo(() => engagement()?.session_series ?? []);
  const latestSession = createMemo(() => {
    const series = sessionSeries();
    return series.length ? series[series.length - 1] : null;
  });
  const avgSessionMinutes = createMemo(() => {
    const value = latestSession()?.avg_session_length_sec ?? 0;
    return value ? value / 60 : 0;
  });
  const actionsPerSession = createMemo(
    () => latestSession()?.actions_per_session ?? 0
  );

  const satisfactionSeries = createMemo(
    () => searchQuality()?.satisfaction_daily ?? []
  );
  const latestSatisfaction = createMemo(() => {
    const series = satisfactionSeries();
    return series.length ? series[series.length - 1].satisfaction_score : 0;
  });

  const reliabilitySeries = createMemo(() => reliability()?.series ?? []);
  const latestErrors = createMemo(() => {
    const series = reliabilitySeries();
    return series.length ? series[series.length - 1].error_events_count : 0;
  });

  const costSeries = createMemo(() => costs()?.series ?? []);
  const latestCost = createMemo(() => {
    const series = costSeries();
    return series.length ? series[series.length - 1].cost_usd : 0;
  });
  const latestCostPerDau = createMemo(() => {
    const series = costSeries();
    return series.length ? series[series.length - 1].cost_per_dau : 0;
  });

  return (
    <div class="admin-grid">
      <PageHeader
        title="Overview"
        subtitle="Core health metrics and the freshest signals from user activity."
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

      <Show when={!overview.loading} fallback={<LoadingBlock />}>
        <Show
          when={!overview.error}
          fallback={
            <PanelMessage
              title="Overview unavailable"
              message={formatError(overview.error)}
              tone="warn"
            />
          }
        >
          <Show
            when={overview()}
            fallback={
              <PanelMessage
                title="No telemetry yet"
                message="Collect a few searches or views to populate the overview."
              />
            }
          >
            {(data) => (
              <>
                <div class="admin-kpi-grid">
                  <MetricCard
                    label="DAU"
                    value={formatCompactNumber(latestDau())}
                    meta={latestDay()}
                    tone="primary"
                  />
                  <MetricCard
                    label={mauLabel()}
                    value={formatCompactNumber(data().mau)}
                    meta={mauMeta()}
                    tone="blue"
                  />
                  <MetricCard
                    label="D7 Retention"
                    value={formatPercentRatio(data().retention_d7)}
                    meta="Cohort average"
                    tone="green"
                  />
                  <MetricCard
                    label="Churn (7D)"
                    value={formatCompactNumber(data().churned_users)}
                    meta="Users inactive this week"
                    tone="red"
                  />
                  <MetricCard
                    label="Search Satisfaction"
                    value={latestSatisfaction().toFixed(2)}
                    meta="Avg score (latest day)"
                    tone="cyan"
                  />
                  <MetricCard
                    label="Avg Session Length"
                    value={avgSessionMinutes().toFixed(1)}
                    meta="Minutes (latest day)"
                    tone="blue"
                  />
                  <MetricCard
                    label="Errors / Day"
                    value={formatCompactNumber(latestErrors())}
                    meta="Latest day"
                    tone="red"
                  />
                  <MetricCard
                    label="Cost / Day"
                    value={formatCurrency(latestCost())}
                    meta="Latest day"
                    tone="cyan"
                  />
                  <MetricCard
                    label="Cost / DAU"
                    value={formatCurrency(latestCostPerDau())}
                    meta="Latest day"
                    tone="blue"
                  />
                </div>

                <div class="admin-panel-grid">
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">Daily Active Users</h3>
                      <span class="panel-meta">Rolling {range()} days</span>
                    </div>
                    <LineChart points={dauPoints()} tone="primary" />
                  </div>
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">Search Volume</h3>
                      <span class="panel-meta">Searches per day</span>
                    </div>
                    <LineChart
                      points={dauSeries().map((point) => ({
                        label: formatDayLabel(point.day),
                        value: point.searches ?? 0,
                      }))}
                      tone="cyan"
                    />
                  </div>
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">Actions per Session</h3>
                      <span class="panel-meta">Session depth trend</span>
                    </div>
                    <LineChart
                      points={sessionSeries().map((point) => ({
                        label: formatDayLabel(point.day),
                        value: point.actions_per_session ?? 0,
                      }))}
                      tone="blue"
                    />
                  </div>
                  <div class="panel-card">
                    <div class="panel-header">
                      <h3 class="panel-title">Search Satisfaction</h3>
                      <span class="panel-meta">Avg score per search</span>
                    </div>
                    <LineChart
                      points={satisfactionSeries().map((point) => ({
                        label: formatDayLabel(point.day),
                        value: point.satisfaction_score ?? 0,
                      }))}
                      tone="green"
                    />
                  </div>
                </div>
              </>
            )}
          </Show>
        </Show>
      </Show>

      <div class="admin-panel-grid">
        <div class="table-card">
          <div class="panel-header">
            <h3 class="panel-title">Top Queries</h3>
            <span class="panel-meta">Most searched</span>
          </div>
          <Show when={!searchQuality.loading} fallback={<LoadingBlock />}>
            <Show
              when={!searchQuality.error}
              fallback={
                <PanelMessage
                  title="Queries unavailable"
                  message={formatError(searchQuality.error)}
                  tone="warn"
                />
              }
            >
              <Show
                when={topQueries().length}
                fallback={
                  <PanelMessage
                    title="No queries yet"
                    message="Search telemetry will surface once users start searching."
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

        <div class="table-card">
          <div class="panel-header">
            <h3 class="panel-title">Top Posters</h3>
            <span class="panel-meta">Weekly highlights</span>
          </div>
          <Show when={!content.loading} fallback={<LoadingBlock />}>
            <Show
              when={!content.error}
              fallback={
                <PanelMessage
                  title="Content unavailable"
                  message={formatError(content.error)}
                  tone="warn"
                />
              }
            >
              <Show
                when={topPosters().length}
                fallback={
                  <PanelMessage
                    title="No poster activity yet"
                    message="Poster views and likes will populate once traffic grows."
                  />
                }
              >
                <table class="table">
                  <thead>
                    <tr>
                      <th>Poster</th>
                      <th>Views</th>
                      <th>Likes</th>
                    </tr>
                  </thead>
                  <tbody>
                    <For each={topPosters()}>
                      {(row) => (
                        <tr>
                          <td>
                            <div class="table-query">
                              <span class="table-code">{row.poster_id}</span>
                              <div
                                class="table-bar table-bar--accent"
                                style={{ width: `${(row.views / topPosterMax()) * 100}%` }}
                              />
                            </div>
                          </td>
                          <td>{formatNumber(row.views)}</td>
                          <td>{formatNumber(row.likes)}</td>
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
    </div>
  );
}
