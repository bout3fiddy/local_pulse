import { useMemo, useState, useCallback, type MouseEvent } from 'react';
import DataBoundary from '@/components/DataBoundary';
import InfoSection from '@/components/InfoSection';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Accordion } from '@/components/ui/accordion';
import { fetchReliability, fetchSentryIssueTrace, type SentryIssue } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useDashboardRange } from '@/lib/useDashboardRange';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { toDayLinePoints } from '@/utils/charts';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatNumber } from '@/utils/format';
import { getLatest } from '@/utils/series';
import { cn } from '@/lib/utils';
import IssueAccordionItem from '@/pages/reliability/components/IssueAccordionItem';
import { LEVEL_CONFIG } from '@/pages/reliability/components/IssueBadges';
import type { TraceState } from '@/pages/reliability/types';

type TraceCache = Record<string, TraceState>;

function isRecentIssue(lastSeen: string | null | undefined): boolean {
  if (!lastSeen) return false;
  const oneDay = 24 * 60 * 60 * 1000;
  const lastSeenDate = new Date(lastSeen);
  return Date.now() - lastSeenDate.getTime() < oneDay;
}

export default function ReliabilityPage() {
  const { range, setRange, rangeOptions } = useDashboardRange();
  const [traceCache, setTraceCache] = useState<TraceCache>({});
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
    () => toDayLinePoints(series, (point) => point.error_events_count ?? 0),
    [series]
  );
  const latestErrors = useMemo(
    () => getLatest(series)?.error_events_count ?? 0,
    [series]
  );
  const latestTransactions = useMemo(
    () => getLatest(series)?.transaction_events_count ?? 0,
    [series]
  );

  // Compute summary stats
  const stats = useMemo(() => {
    const unresolvedCount = topIssues.filter(i => i.is_unresolved).length;
    const fatalCount = topIssues.filter(i => i.level === 'fatal').length;
    const recentCount = topIssues.filter(i => isRecentIssue(i.last_seen)).length;
    const totalAffectedUsers = topIssues.reduce((sum, i) => sum + (i.user_count || 0), 0);
    return { unresolvedCount, fatalCount, recentCount, totalAffectedUsers };
  }, [topIssues]);

  const loadTrace = useCallback(async (issueId: string) => {
    if (traceCache[issueId]?.data || traceCache[issueId]?.loading) return;

    setTraceCache(prev => ({
      ...prev,
      [issueId]: { loading: true },
    }));

    try {
      const trace = await fetchSentryIssueTrace(issueId);
      setTraceCache(prev => ({
        ...prev,
        [issueId]: { loading: false, data: trace },
      }));
    } catch (err) {
      setTraceCache(prev => ({
        ...prev,
        [issueId]: { loading: false, error: formatError(err) },
      }));
    }
  }, [traceCache]);

  const handleOpenInSentry = useCallback((e: MouseEvent, issue: SentryIssue) => {
    e.stopPropagation();
    if (issue.permalink) {
      window.open(issue.permalink, '_blank', 'noopener,noreferrer');
    }
  }, []);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Reliability"
        subtitle="Monitor application health through error tracking. Sentry captures exceptions and errors so you can fix issues before users complain."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
              value={range}
              options={rangeOptions}
              onChange={setRange}
            />
          </>
        }
      />

      <DataBoundary
        state={reliabilityState}
        errorTitle="Reliability unavailable"
        errorTone="warn"
        empty={!series.length}
        emptyTitle="No Sentry data yet"
        emptyMessage="Run sync to populate reliability metrics."
      >
        <>
          <InfoSection title="Error Tracking">
            <strong>Errors</strong> are exceptions captured by Sentry. <strong>Transactions</strong> are successful operations (for comparison). <strong>Fatal</strong> issues crash the app. <strong>Active (24h)</strong> shows errors seen recently. Click any issue row to open it in Sentry.
          </InfoSection>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
            <MetricCard
              label="Errors"
              value={formatCompactNumber(latestErrors)}
              meta="Exceptions caught today"
              tone="red"
            />
            <MetricCard
              label="Transactions"
              value={formatCompactNumber(latestTransactions)}
              meta="Successful operations"
              tone="blue"
            />
            <MetricCard
              label="Open Issues"
              value={formatCompactNumber(stats.unresolvedCount)}
              meta="Unresolved in Sentry"
              tone="red"
            />
            <MetricCard
              label="Fatal Issues"
              value={formatCompactNumber(stats.fatalCount)}
              meta="App crashes"
              tone={stats.fatalCount > 0 ? 'red' : 'green'}
            />
            <MetricCard
              label="Active (24h)"
              value={formatCompactNumber(stats.recentCount)}
              meta="Errors seen today"
              tone={stats.recentCount > 0 ? 'red' : 'green'}
            />
            <MetricCard
              label="Users Affected"
              value={formatCompactNumber(stats.totalAffectedUsers)}
              meta="People hitting errors"
              tone="cyan"
            />
          </div>

          {/* Top Issues Accordion - Full Width */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                Top Issues
                {stats.recentCount > 0 && (
                  <Badge variant="destructive" className="text-[11px]">
                    {stats.recentCount} active
                  </Badge>
                )}
              </CardTitle>
              <CardDescription>
                Click any issue to view the stacktrace. Use the external link icon to open in Sentry.
              </CardDescription>
            </CardHeader>
            <CardContent className="p-0">
              {topIssues.length > 0 ? (
                <Accordion type="single" collapsible className="w-full">
                  {topIssues.slice(0, 15).map((issue) => (
                    <IssueAccordionItem
                      key={`${issue.issue_id}-${issue.project_slug}`}
                      issue={issue}
                      traceState={traceCache[issue.issue_id]}
                      onLoadTrace={loadTrace}
                      onOpenInSentry={handleOpenInSentry}
                    />
                  ))}
                </Accordion>
              ) : (
                <p className="text-sm text-muted-foreground text-center py-6">
                  No issues recorded
                </p>
              )}
            </CardContent>
          </Card>

          {/* Charts Row */}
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

            {/* Level Distribution */}
            <Card>
              <CardHeader>
                <CardTitle>Issue Severity Distribution</CardTitle>
                <CardDescription>Current top issues by level</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {(['fatal', 'error', 'warning', 'info'] as const).map((level) => {
                    const count = topIssues.filter(i => i.level === level).length;
                    const percentage = topIssues.length > 0 ? (count / topIssues.length) * 100 : 0;
                    const config = LEVEL_CONFIG[level];
                    return (
                      <div key={level} className="space-y-1">
                        <div className="flex items-center justify-between text-sm">
                          <span className="flex items-center gap-2">
                            <config.icon className="h-4 w-4" />
                            {config.label}
                          </span>
                          <span className="font-mono text-muted-foreground">
                            {count} ({percentage.toFixed(0)}%)
                          </span>
                        </div>
                        <div className="h-2 bg-muted rounded-full overflow-hidden">
                          <div
                            className={cn('h-full rounded-full transition-all', config.className)}
                            style={{ width: `${percentage}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          </div>
        </>
      </DataBoundary>
    </div>
  );
}
