import { useMemo, useState } from 'react';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { fetchReliability } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel, formatDateTime, formatFullDate, formatRelativeTime } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatNumber } from '@/utils/format';
import { cn } from '@/lib/utils';

function isRecentIssue(lastSeen: string | null | undefined): boolean {
  if (!lastSeen) return false;
  const oneDay = 24 * 60 * 60 * 1000;
  const lastSeenDate = new Date(lastSeen);
  return Date.now() - lastSeenDate.getTime() < oneDay;
}

export default function ReliabilityPage() {
  const [range, setRange] = useState(30);
  const sync = useAnalyticsSync();
  const reliabilityState = useAsyncResource(
    () => fetchReliability(range),
    [range, sync.syncKey]
  );

  const series = useMemo(() => reliabilityState.data?.series ?? [], [reliabilityState.data]);
  const topIssues = useMemo(() => {
    const issues = reliabilityState.data?.top_issues ?? [];
    // Sort by last_seen descending (most recent first)
    return [...issues].sort((a, b) => {
      if (!a.last_seen && !b.last_seen) return 0;
      if (!a.last_seen) return 1;
      if (!b.last_seen) return -1;
      return new Date(b.last_seen).getTime() - new Date(a.last_seen).getTime();
    });
  }, [reliabilityState.data]);

  const errorPoints = useMemo(
    () =>
      series.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.error_events_count ?? 0,
      })),
    [series]
  );
  const latestErrors = useMemo(() => {
    return series.length ? series[series.length - 1].error_events_count : 0;
  }, [series]);
  const latestTransactions = useMemo(() => {
    return series.length ? series[series.length - 1].transaction_events_count : 0;
  }, [series]);
  const latestDay = useMemo(() => {
    return series.length ? formatFullDate(series[series.length - 1].day) : 'No data';
  }, [series]);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Reliability"
        subtitle="Daily error volume and the most frequent issues from Sentry."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
              label="Window"
              value={range}
              options={DASHBOARD_RANGE_OPTIONS}
              onChange={setRange}
            />
          </>
        }
      />

      {reliabilityState.loading ? (
        <LoadingBlock />
      ) : reliabilityState.error ? (
        <PanelMessage
          title="Reliability unavailable"
          message={formatError(reliabilityState.error)}
          tone="warn"
        />
      ) : series.length ? (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
            <MetricCard
              label="Errors"
              value={formatCompactNumber(latestErrors)}
              meta={latestDay}
              tone="red"
            />
            <MetricCard
              label="Transactions"
              value={formatCompactNumber(latestTransactions)}
              meta="Latest day"
              tone="blue"
            />
            <MetricCard
              label="Top Issues"
              value={formatCompactNumber(topIssues.length)}
              meta="Latest day"
              tone="cyan"
            />
            <MetricCard label="Window" value={`${range}d`} meta="Daily rollups" tone="primary" />
          </div>

          {/* Top Issues Table - Full Width */}
          <Card>
            <CardHeader>
              <CardTitle>Top Issues</CardTitle>
              <CardDescription>
                {topIssues.some(i => isRecentIssue(i.last_seen))
                  ? 'Some issues active in the last 24 hours'
                  : 'Sorted by most recent'}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {topIssues.length > 0 ? (
                <div className="overflow-x-auto -mx-6 px-6">
                  <Table>
                    <TableHeader>
                      <TableRow className="hover:bg-transparent">
                        <TableHead>Issue</TableHead>
                        <TableHead>Last Seen</TableHead>
                        <TableHead className="text-right">Events</TableHead>
                        <TableHead className="text-right">Status</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {topIssues.slice(0, 10).map((issue) => {
                        const isRecent = isRecentIssue(issue.last_seen);

                        return (
                          <TableRow
                            key={`${issue.issue_id}-${issue.project_slug}`}
                            className={cn(
                              isRecent && 'bg-red-500/5 dark:bg-red-500/10'
                            )}
                          >
                            <TableCell>
                              <div className="min-w-0">
                                <div
                                  className="font-mono text-[13px] truncate max-w-[300px]"
                                  title={issue.title}
                                >
                                  {issue.title}
                                </div>
                                <div className="text-[11px] text-muted-foreground mt-0.5">
                                  {issue.project_slug}
                                </div>
                              </div>
                            </TableCell>
                            <TableCell>
                              <span className={cn(
                                'text-[13px]',
                                isRecent ? 'text-red-600 dark:text-red-400' : 'text-muted-foreground'
                              )}>
                                {issue.last_seen ? formatRelativeTime(issue.last_seen) : '--'}
                              </span>
                            </TableCell>
                            <TableCell className="text-right font-mono text-[13px] tabular-nums">
                              {formatNumber(issue.count)}
                            </TableCell>
                            <TableCell className="text-right">
                              <Badge
                                variant={issue.is_unresolved ? 'destructive' : 'secondary'}
                                className="text-[11px]"
                              >
                                {issue.is_unresolved ? 'Open' : 'Resolved'}
                              </Badge>
                            </TableCell>
                          </TableRow>
                        );
                      })}
                    </TableBody>
                  </Table>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground text-center py-6">
                  No issues recorded
                </p>
              )}
            </CardContent>
          </Card>

          {/* Errors Chart - Half Width Below */}
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Errors per Day</CardTitle>
                <CardDescription>Rolling {range} days</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart
                  points={errorPoints}
                  tone="red"
                  formatValue={(v) => formatNumber(v)}
                />
              </CardContent>
            </Card>
          </div>
        </>
      ) : (
        <PanelMessage
          title="No Sentry data yet"
          message="Run sync to populate reliability metrics."
        />
      )}
    </div>
  );
}
