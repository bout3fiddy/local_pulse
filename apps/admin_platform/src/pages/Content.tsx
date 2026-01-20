import { useMemo } from 'react';
import BarChart from '@/components/BarChart';
import ContentEventCard from '@/components/ContentEventCard';
import DataBoundary from '@/components/DataBoundary';
import InfoSection from '@/components/InfoSection';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { fetchContent } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { formatCompactNumber, formatNumber, formatPercentValue } from '@/utils/format';
import { formatFullDate } from '@/utils/date';

const TOP_CONTENT_LIMIT = 6;
const CHART_LIMIT = 8;
const LABEL_LIMIT = 14;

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
  const totalUniqueViewers = useMemo(
    () => dailyPosters.reduce((sum, row) => sum + (row.unique_viewers ?? 0), 0),
    [dailyPosters]
  );
  const activePosters = dailyPosters.length;
  const avgViewsPerPoster = useMemo(
    () => (activePosters ? totalViews / activePosters : 0),
    [activePosters, totalViews]
  );
  const avgLikesPerPoster = useMemo(
    () => (activePosters ? totalLikes / activePosters : 0),
    [activePosters, totalLikes]
  );
  const avgUniqueViewers = useMemo(
    () => (activePosters ? totalUniqueViewers / activePosters : 0),
    [activePosters, totalUniqueViewers]
  );
  const likeRate = useMemo(() => {
    if (!totalViews) return 0;
    return (totalLikes / totalViews) * 100;
  }, [totalLikes, totalViews]);
  const topContent = useMemo(
    () => dailyPosters.slice(0, TOP_CONTENT_LIMIT),
    [dailyPosters]
  );
  const viewsChartPoints = useMemo(() => {
    return dailyPosters.slice(0, CHART_LIMIT).map((row) => {
      const label = row.title?.trim() || row.poster_id.slice(0, LABEL_LIMIT);
      return {
        label: label.length > LABEL_LIMIT ? `${label.slice(0, LABEL_LIMIT)}…` : label,
        value: row.views ?? 0,
      };
    });
  }, [dailyPosters]);
  const likeRateChartPoints = useMemo(() => {
    return dailyPosters.slice(0, CHART_LIMIT).map((row) => {
      const label = row.title?.trim() || row.poster_id.slice(0, LABEL_LIMIT);
      return {
        label: label.length > LABEL_LIMIT ? `${label.slice(0, LABEL_LIMIT)}…` : label,
        value: row.views ? (row.likes / row.views) * 100 : 0,
      };
    });
  }, [dailyPosters]);
  const dayLabel = contentState.data?.day ? formatFullDate(contentState.data.day) : 'Latest day';

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Content Performance"
        subtitle="Which content is resonating with users? Track views, likes, and engagement to understand what works."
        actions={<SyncStatus />}
      />

      <InfoSection title="Content Metrics">
        <strong>Views</strong> count how many times content is seen. <strong>Likes</strong> measure explicit positive feedback. The <strong>Like Rate</strong> (likes/views) indicates content quality. Use the previews below to connect performance back to specific events and links.
      </InfoSection>

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-6 gap-4">
        <MetricCard
          label="Active Posters"
          value={formatCompactNumber(activePosters)}
          meta="Unique posters seen"
          tone="cyan"
        />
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
          label="Avg Views"
          value={formatCompactNumber(avgViewsPerPoster)}
          meta="Per poster"
          tone="blue"
        />
        <MetricCard
          label="Avg Likes"
          value={formatCompactNumber(avgLikesPerPoster)}
          meta="Per poster"
          tone="red"
        />
        <MetricCard
          label="Avg Unique Viewers"
          value={formatCompactNumber(avgUniqueViewers)}
          meta="Per poster"
          tone="cyan"
        />
        <MetricCard
          label="Top Poster Views"
          value={formatCompactNumber(maxViewsDisplay)}
          meta="Most viewed content"
          tone="primary"
        />
      </div>

      <DataBoundary
        state={contentState}
        loading={<LoadingBlock />}
        errorTitle="Content unavailable"
        errorTone="warn"
        empty={!dailyPosters.length}
        emptyTitle="No poster activity yet"
        emptyMessage="Once posters receive views and likes, they will appear here."
      >
        <>
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <Card>
              <CardHeader>
                <CardTitle>Event Previews</CardTitle>
                <CardDescription>Richer context for the top content from {dayLabel}. Open links to verify metadata or ticketing.</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid gap-4 md:grid-cols-2">
                  {topContent.map((item) => (
                    <ContentEventCard key={`${item.poster_id}-${item.day}`} item={item} />
                  ))}
                </div>
              </CardContent>
            </Card>

            <div className="grid gap-4">
              <Card>
                <CardHeader>
                  <CardTitle>Top Content by Views</CardTitle>
                  <CardDescription>Highest performers for the day. Use this to spot breakout events.</CardDescription>
                </CardHeader>
                <CardContent>
                  <BarChart points={viewsChartPoints} tone="blue" xLabels={4} />
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Like Rate by Event</CardTitle>
                  <CardDescription>Percentage of viewers who liked each event.</CardDescription>
                </CardHeader>
                <CardContent>
                  <BarChart points={likeRateChartPoints} tone="green" xLabels={4} formatValue={formatPercentValue} />
                </CardContent>
              </Card>
            </div>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Top Posters</CardTitle>
              <CardDescription>Content ranked by views. Compare like rates across posters to identify what resonates with your audience.</CardDescription>
            </CardHeader>
            <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Event</TableHead>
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
                      <div className="space-y-2">
                        <div className="text-sm font-medium text-foreground">
                          {row.title?.trim() || 'Untitled event'}
                        </div>
                        <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
                          <span className="font-mono">{row.poster_id}</span>
                          {row.location ? <span>• {row.location}</span> : null}
                        </div>
                        <div className="h-1 w-full rounded-full bg-muted">
                          <div
                            className="h-1 rounded-full bg-primary/60"
                            style={{ width: `${(row.views / maxViews) * 100}%` }}
                          />
                        </div>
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
            </CardContent>
          </Card>
        </>
      </DataBoundary>
    </div>
  );
}
