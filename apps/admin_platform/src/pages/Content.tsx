import { For, createMemo, createResource, Show } from 'solid-js';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { fetchContent } from '@/lib/analytics';
import { analyticsSyncState } from '@/stores/analyticsSync';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatNumber, formatPercentValue } from '@/utils/format';

export default function ContentPage() {
  const sync = analyticsSyncState();
  const [content] = createResource(() => sync.syncKey(), () => fetchContent());

  const topPosters = createMemo(() => content()?.top_posters ?? []);
  const rawMaxViews = createMemo(() => {
    const posters = topPosters();
    if (!posters.length) return 0;
    return Math.max(...posters.map((row) => row.views));
  });
  const maxViews = createMemo(() => Math.max(rawMaxViews(), 1));
  const maxViewsDisplay = createMemo(() => rawMaxViews());

  const totalViews = createMemo(() =>
    topPosters().reduce((sum, row) => sum + (row.views ?? 0), 0)
  );
  const totalLikes = createMemo(() =>
    topPosters().reduce((sum, row) => sum + (row.likes ?? 0), 0)
  );
  const likeRate = createMemo(() => {
    if (!totalViews()) return 0;
    return (totalLikes() / totalViews()) * 100;
  });

  return (
    <div class="admin-grid">
      <PageHeader
        title="Content Performance"
        subtitle="Which posters are getting attention and how they convert to likes."
        actions={<SyncStatus />}
      />

      <div class="admin-kpi-grid">
        <MetricCard
          label="Total Views"
          value={formatCompactNumber(totalViews())}
          meta="Top posters"
          tone="blue"
        />
        <MetricCard
          label="Total Likes"
          value={formatCompactNumber(totalLikes())}
          meta="Top posters"
          tone="red"
        />
        <MetricCard
          label="Like Rate"
          value={formatPercentValue(likeRate())}
          meta="Likes / views"
          tone="green"
        />
        <MetricCard
          label="Top Poster Views"
          value={formatCompactNumber(maxViewsDisplay())}
          meta="Highest single poster"
          tone="primary"
        />
      </div>

      <div class="table-card">
        <div class="panel-header">
          <h3 class="panel-title">Top Posters</h3>
          <span class="panel-meta">Weekly view ranking</span>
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
                  message="Once posters receive views and likes, they will appear here."
                />
              }
            >
              <table class="table">
                <thead>
                  <tr>
                    <th>Poster</th>
                    <th>Views</th>
                    <th>Likes</th>
                    <th>Like Rate</th>
                    <th>Unique Viewers</th>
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
                              style={{ width: `${(row.views / maxViews()) * 100}%` }}
                            />
                          </div>
                        </td>
                        <td>{formatNumber(row.views)}</td>
                        <td>{formatNumber(row.likes)}</td>
                        <td>
                          {formatPercentValue(row.views ? (row.likes / row.views) * 100 : 0)}
                        </td>
                        <td>{formatNumber(row.unique_viewers)}</td>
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
