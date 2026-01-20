import { useMemo } from 'react';
import InfoSection from '@/components/InfoSection';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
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
        subtitle="Which content is resonating with users? Track views, likes, and engagement to understand what works."
        actions={<SyncStatus />}
      />

      <InfoSection title="Content Metrics">
        <strong>Views</strong> count how many times content is seen. <strong>Likes</strong> measure explicit positive feedback. The <strong>Like Rate</strong> (likes/views) indicates content quality - high views with low likes may suggest clickbait or mismatched expectations.
      </InfoSection>

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
        <MetricCard
          label="Total Views"
          value={formatCompactNumber(totalViews)}
          meta="Content impressions"
          tone="blue"
        />
        <MetricCard
          label="Total Likes"
          value={formatCompactNumber(totalLikes)}
          meta="Positive signals"
          tone="red"
        />
        <MetricCard
          label="Like Rate"
          value={formatPercentValue(likeRate)}
          meta="Quality indicator"
          tone="green"
        />
        <MetricCard
          label="Top Poster Views"
          value={formatCompactNumber(maxViewsDisplay)}
          meta="Most viewed content"
          tone="primary"
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Top Posters</CardTitle>
          <CardDescription>Content ranked by views. Compare like rates across posters to identify what resonates with your audience.</CardDescription>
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
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Poster</TableHead>
                  <TableHead className="text-right">Views</TableHead>
                  <TableHead className="text-right">Likes</TableHead>
                  <TableHead className="text-right">Like Rate</TableHead>
                  <TableHead className="text-right">Unique Viewers</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {dailyPosters.map((row) => (
                  <TableRow key={`${row.poster_id}-${row.day}`}>
                    <TableCell>
                      <div className="relative">
                        <span className="relative z-10 font-mono text-xs">{row.poster_id}</span>
                        <div
                          className="absolute left-0 top-1/2 -translate-y-1/2 h-6 bg-accent/20 rounded"
                          style={{ width: `${(row.views / maxViews) * 100}%` }}
                        />
                      </div>
                    </TableCell>
                    <TableCell className="text-right font-mono">{formatNumber(row.views)}</TableCell>
                    <TableCell className="text-right font-mono">{formatNumber(row.likes)}</TableCell>
                    <TableCell className="text-right font-mono">
                      {formatPercentValue(row.views ? (row.likes / row.views) * 100 : 0)}
                    </TableCell>
                    <TableCell className="text-right font-mono">{formatNumber(row.unique_viewers)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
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
