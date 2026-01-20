import { useMemo } from 'react';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { fetchContent } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatNumber, formatPercentValue } from '@/utils/format';

export default function ContentPage() {
  const sync = useAnalyticsSync();
  const contentState = useAsyncResource(() => fetchContent(), [sync.syncKey]);

  const dailyPosters = useMemo(() => contentState.data?.daily ?? [], [contentState.data]);
  const rawMaxViews = useMemo(() => {
    if (!dailyPosters.length) return 0;
    return Math.max(...dailyPosters.map((row) => row.views));
  }, [dailyPosters]);
  const maxViews = useMemo(() => Math.max(rawMaxViews, 1), [rawMaxViews]);
  const maxViewsDisplay = rawMaxViews;

  const totalViews = useMemo(
    () => dailyPosters.reduce((sum, row) => sum + (row.views ?? 0), 0),
    [dailyPosters]
  );
  const totalLikes = useMemo(
    () => dailyPosters.reduce((sum, row) => sum + (row.likes ?? 0), 0),
    [dailyPosters]
  );
  const likeRate = useMemo(() => {
    if (!totalViews) return 0;
    return (totalLikes / totalViews) * 100;
  }, [totalLikes, totalViews]);
  const dayLabel = contentState.data?.day ?? 'Latest day';

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Content Performance"
        subtitle="Which posters are getting attention and how they convert to likes."
        actions={<SyncStatus />}
      />

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
        <MetricCard
          label="Total Views"
          value={formatCompactNumber(totalViews)}
          meta={dayLabel}
          tone="blue"
        />
        <MetricCard
          label="Total Likes"
          value={formatCompactNumber(totalLikes)}
          meta={dayLabel}
          tone="red"
        />
        <MetricCard
          label="Like Rate"
          value={formatPercentValue(likeRate)}
          meta="Likes / views"
          tone="green"
        />
        <MetricCard
          label="Top Poster Views"
          value={formatCompactNumber(maxViewsDisplay)}
          meta={dayLabel}
          tone="primary"
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Top Posters</CardTitle>
          <CardDescription>{dayLabel}</CardDescription>
        </CardHeader>
        <CardContent>
          {contentState.loading ? (
            <LoadingBlock />
          ) : contentState.error ? (
            <PanelMessage
              title="Content unavailable"
              message={formatError(contentState.error)}
              tone="warn"
            />
          ) : dailyPosters.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border">
                    <th className="text-left py-2 px-1 font-medium text-muted-foreground">Poster</th>
                    <th className="text-right py-2 px-1 font-medium text-muted-foreground">Views</th>
                    <th className="text-right py-2 px-1 font-medium text-muted-foreground">Likes</th>
                    <th className="text-right py-2 px-1 font-medium text-muted-foreground">Like Rate</th>
                    <th className="text-right py-2 px-1 font-medium text-muted-foreground">Unique Viewers</th>
                  </tr>
                </thead>
                <tbody>
                  {dailyPosters.map((row) => (
                    <tr key={`${row.poster_id}-${row.day}`} className="border-b border-border last:border-0">
                      <td className="py-2 px-1">
                        <div className="relative">
                          <span className="font-mono text-xs text-foreground">{row.poster_id}</span>
                          <div
                            className="absolute bottom-0 left-0 h-0.5 bg-accent rounded"
                            style={{ width: `${(row.views / maxViews) * 100}%` }}
                          />
                        </div>
                      </td>
                      <td className="text-right py-2 px-1 font-mono text-foreground">{formatNumber(row.views)}</td>
                      <td className="text-right py-2 px-1 font-mono text-foreground">{formatNumber(row.likes)}</td>
                      <td className="text-right py-2 px-1 font-mono text-foreground">
                        {formatPercentValue(row.views ? (row.likes / row.views) * 100 : 0)}
                      </td>
                      <td className="text-right py-2 px-1 font-mono text-foreground">{formatNumber(row.unique_viewers)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <PanelMessage
              title="No poster activity yet"
              message="Once posters receive views and likes, they will appear here."
            />
          )}
        </CardContent>
      </Card>
    </div>
  );
}
