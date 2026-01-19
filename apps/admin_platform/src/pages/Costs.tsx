import { For, createMemo, createResource, createSignal, Show } from 'solid-js';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { fetchCosts } from '@/lib/analytics';
import { analyticsSyncState } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel, formatFullDate } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatCurrency } from '@/utils/format';

export default function CostsPage() {
  const [range, setRange] = createSignal(30);
  const sync = analyticsSyncState();
  const [costs] = createResource(
    () => ({ days: range(), sync: sync.syncKey() }),
    ({ days }) => fetchCosts(days)
  );

  const series = createMemo(() => costs()?.series ?? []);
  const breakdown = createMemo(() => costs()?.breakdown ?? []);
  const openrouter = createMemo(() => costs()?.openrouter_usage ?? []);

  const costPoints = createMemo(() =>
    series().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.cost_usd ?? 0,
    }))
  );
  const costPerDauPoints = createMemo(() =>
    series().map((point) => ({
      label: formatDayLabel(point.day),
      value: point.cost_per_dau ?? 0,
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
  const totalCost = createMemo(() =>
    series().reduce((sum, row) => sum + (row.cost_usd ?? 0), 0)
  );

  return (
    <div class="admin-grid">
      <PageHeader
        title="Costs"
        subtitle="Monitor daily burn, cost per active user, and spend by service/model."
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

      <Show when={!costs.loading} fallback={<LoadingBlock />}>
        <Show
          when={!costs.error}
          fallback={
            <PanelMessage
              title="Costs unavailable"
              message={formatError(costs.error)}
              tone="warn"
            />
          }
        >
          <Show
            when={series().length}
            fallback={
              <PanelMessage
                title="No cost data yet"
                message="Run the external ingest to populate FinOps metrics."
              />
            }
          >
            <div class="admin-kpi-grid">
              <MetricCard
                label="Daily Burn"
                value={formatCurrency(latest()?.cost_usd ?? 0)}
                meta={latestDay()}
                tone="red"
              />
              <MetricCard
                label="Cost / DAU"
                value={formatCurrency(latest()?.cost_per_dau ?? 0)}
                meta="Latest day"
                tone="blue"
              />
              <MetricCard
                label="Total Spend"
                value={formatCurrency(totalCost())}
                meta={`Last ${range()} days`}
                tone="cyan"
              />
              <MetricCard
                label="DAU"
                value={formatCompactNumber(latest()?.dau ?? 0)}
                meta="Latest day"
                tone="primary"
              />
            </div>

            <div class="admin-panel-grid">
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">Daily Burn</h3>
                  <span class="panel-meta">Total USD per day</span>
                </div>
                <LineChart points={costPoints()} tone="red" />
              </div>
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">Cost per DAU</h3>
                  <span class="panel-meta">USD per active user</span>
                </div>
                <LineChart points={costPerDauPoints()} tone="blue" />
              </div>
            </div>

            <div class="admin-panel-grid">
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">Cost by Service</h3>
                  <span class="panel-meta">Latest day</span>
                </div>
                <table class="table">
                  <thead>
                    <tr>
                      <th>Vendor</th>
                      <th>Service</th>
                      <th>Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    <For each={breakdown()}>
                      {(row) => (
                        <tr>
                          <td class="table-code">{row.vendor}</td>
                          <td>{row.service}</td>
                          <td>{formatCurrency(row.cost_usd)}</td>
                        </tr>
                      )}
                    </For>
                  </tbody>
                </table>
              </div>
              <div class="panel-card">
                <div class="panel-header">
                  <h3 class="panel-title">OpenRouter Usage</h3>
                  <span class="panel-meta">Latest day</span>
                </div>
                <table class="table">
                  <thead>
                    <tr>
                      <th>Model</th>
                      <th>Requests</th>
                      <th>Tokens</th>
                      <th>Cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    <For each={openrouter()}>
                      {(row) => (
                        <tr>
                          <td class="table-code">{row.model}</td>
                          <td>{formatCompactNumber(row.requests)}</td>
                          <td>{formatCompactNumber(row.total_tokens)}</td>
                          <td>{formatCurrency(row.cost_usd)}</td>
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
