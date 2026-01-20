import { useMemo, useState, useCallback } from 'react';
import InfoSection from '@/components/InfoSection';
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
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from '@/components/ui/accordion';
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip';
/* Table imports removed - now using Accordion for issues */
import {
  fetchReliability,
  fetchSentryIssueTrace,
  type SentryIssue,
  type SentryIssueLevel,
  type SentryIssueTraceResponse,
} from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel, formatFullDate, formatRelativeTime } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatNumber } from '@/utils/format';
import { cn } from '@/lib/utils';
import { ExternalLink, Users, AlertTriangle, AlertCircle, Info, XCircle, Loader2, ChevronDown, FileCode, Hash, Copy, Check } from 'lucide-react';

function isRecentIssue(lastSeen: string | null | undefined): boolean {
  if (!lastSeen) return false;
  const oneDay = 24 * 60 * 60 * 1000;
  const lastSeenDate = new Date(lastSeen);
  return Date.now() - lastSeenDate.getTime() < oneDay;
}

const LEVEL_CONFIG: Record<SentryIssueLevel, { label: string; className: string; icon: React.ElementType }> = {
  fatal: { label: 'Fatal', className: 'bg-red-600 text-white hover:bg-red-700', icon: XCircle },
  error: { label: 'Error', className: 'bg-orange-500 text-white hover:bg-orange-600', icon: AlertCircle },
  warning: { label: 'Warning', className: 'bg-yellow-500 text-black hover:bg-yellow-600', icon: AlertTriangle },
  info: { label: 'Info', className: 'bg-blue-500 text-white hover:bg-blue-600', icon: Info },
};

function LevelBadge({ level }: { level: SentryIssueLevel | null | undefined }) {
  if (!level || !LEVEL_CONFIG[level]) {
    return <Badge variant="secondary" className="text-[11px]">Unknown</Badge>;
  }
  const config = LEVEL_CONFIG[level];
  const Icon = config.icon;
  return (
    <Badge className={cn('text-[11px] gap-1', config.className)}>
      <Icon className="h-3 w-3" />
      {config.label}
    </Badge>
  );
}

function PlatformBadge({ platform }: { platform: string | null | undefined }) {
  if (!platform) return null;
  const platformLabels: Record<string, string> = {
    python: 'Python',
    javascript: 'JavaScript',
    node: 'Node.js',
    typescript: 'TypeScript',
    java: 'Java',
    go: 'Go',
    ruby: 'Ruby',
    php: 'PHP',
    csharp: 'C#',
    swift: 'Swift',
    kotlin: 'Kotlin',
  };
  return (
    <Badge variant="default" className="text-[10px] font-mono">
      {platformLabels[platform] || platform}
    </Badge>
  );
}

interface TraceCache {
  [issueId: string]: {
    loading: boolean;
    data?: SentryIssueTraceResponse;
    error?: string;
  };
}

function StacktraceFrame({
  frame,
  isErrorOrigin,
  frameNumber,
}: {
  frame: SentryIssueTraceResponse['exceptions'][0]['frames'][0];
  isErrorOrigin: boolean;
  frameNumber: number;
}) {
  const [showContext, setShowContext] = useState(isErrorOrigin);
  const hasContext = frame.context_line || frame.pre_context.length > 0 || frame.post_context.length > 0;

  // Extract just the filename from path
  const shortFilename = frame.filename.split('/').pop() || frame.filename;

  return (
    <div
      className={cn(
        'group',
        isErrorOrigin && 'bg-red-500/5 dark:bg-red-500/10'
      )}
    >
      {/* Frame header */}
      <button
        onClick={() => hasContext && setShowContext(!showContext)}
        disabled={!hasContext}
        className={cn(
          'w-full flex items-start gap-2 sm:gap-3 px-2 sm:px-3 py-2 sm:py-2.5 text-left transition-colors',
          hasContext && 'hover:bg-muted/50 cursor-pointer',
          !hasContext && 'cursor-default'
        )}
      >
        {/* Frame number */}
        <span className="shrink-0 w-4 sm:w-5 text-[9px] sm:text-[10px] font-mono text-muted-foreground/50 pt-0.5">
          {frameNumber}
        </span>

        {/* Frame content */}
        <div className="flex-1 min-w-0 space-y-0.5">
          {/* Function name */}
          <div className="flex items-center gap-1.5 sm:gap-2 flex-wrap">
            <span className={cn(
              'font-mono text-[12px] sm:text-[13px] font-medium break-all',
              isErrorOrigin ? 'text-red-600 dark:text-red-400' : 'text-foreground'
            )}>
              {frame.function}
            </span>
            {isErrorOrigin && (
              <span className="text-[8px] sm:text-[9px] uppercase tracking-wider font-semibold text-red-600 dark:text-red-400 bg-red-500/10 px-1 sm:px-1.5 py-0.5 rounded">
                Error
              </span>
            )}
          </div>

          {/* File location */}
          <div className="flex items-center gap-1 sm:gap-1.5 text-[10px] sm:text-[11px] text-muted-foreground font-mono">
            <FileCode className="h-2.5 w-2.5 sm:h-3 sm:w-3 shrink-0 opacity-50" />
            <span className="truncate opacity-70">{shortFilename}</span>
            {frame.lineno && (
              <>
                <span className="opacity-30">:</span>
                <span className="text-foreground/70">{frame.lineno}</span>
              </>
            )}
          </div>
        </div>

        {/* Expand indicator */}
        {hasContext && (
          <ChevronDown className={cn(
            'h-3.5 w-3.5 sm:h-4 sm:w-4 text-muted-foreground/40 transition-transform shrink-0',
            showContext && 'rotate-180'
          )} />
        )}
      </button>

      {/* Code context */}
      {showContext && hasContext && (
        <div className="mx-2 sm:mx-3 mb-2 sm:mb-3 rounded-md overflow-hidden border bg-zinc-950 dark:bg-zinc-900">
          <div className="overflow-x-auto">
            <table className="w-full text-[10px] sm:text-[11px] font-mono">
              <tbody>
                {/* Pre-context lines */}
                {frame.pre_context.map((line, i) => {
                  const lineNum = (frame.lineno || 0) - frame.pre_context.length + i;
                  return (
                    <tr key={`pre-${i}`} className="text-zinc-500">
                      <td className="w-8 sm:w-12 px-2 sm:px-3 py-0.5 text-right text-zinc-600 select-none border-r border-zinc-800">
                        {lineNum}
                      </td>
                      <td className="px-2 sm:px-3 py-0.5 whitespace-pre">{line}</td>
                    </tr>
                  );
                })}

                {/* Error line */}
                {frame.context_line && (
                  <tr className="bg-red-500/20 text-red-200">
                    <td className="w-8 sm:w-12 px-2 sm:px-3 py-0.5 text-right text-red-400 select-none border-r border-red-500/30 font-medium">
                      {frame.lineno}
                    </td>
                    <td className="px-2 sm:px-3 py-0.5 whitespace-pre">{frame.context_line}</td>
                  </tr>
                )}

                {/* Post-context lines */}
                {frame.post_context.map((line, i) => {
                  const lineNum = (frame.lineno || 0) + 1 + i;
                  return (
                    <tr key={`post-${i}`} className="text-zinc-500">
                      <td className="w-8 sm:w-12 px-2 sm:px-3 py-0.5 text-right text-zinc-600 select-none border-r border-zinc-800">
                        {lineNum}
                      </td>
                      <td className="px-2 sm:px-3 py-0.5 whitespace-pre">{line}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

function StacktraceDisplay({ trace }: { trace: SentryIssueTraceResponse }) {
  const [showLibraryFrames, setShowLibraryFrames] = useState(false);
  const [copied, setCopied] = useState(false);

  if (!trace.exceptions.length) {
    return (
      <div className="text-xs sm:text-sm text-muted-foreground py-6 text-center">
        No stacktrace available for this issue
      </div>
    );
  }

  const copyStacktrace = () => {
    const text = trace.exceptions.map(exc => {
      const frames = exc.frames
        .map(f => `  at ${f.function} (${f.filename}:${f.lineno || '?'})`)
        .join('\n');
      return `${exc.type}: ${exc.value}\n${frames}`;
    }).join('\n\n');

    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-3 sm:space-y-4">
      {trace.exceptions.map((exc, excIndex) => {
        const inAppFrames = exc.frames.filter(f => f.in_app);
        const libraryFrames = exc.frames.filter(f => !f.in_app);
        const displayFrames = [...inAppFrames].reverse(); // Most recent first

        return (
          <div key={excIndex} className="space-y-2 sm:space-y-3">
            {/* Exception header */}
            <div className="flex items-start justify-between gap-2 sm:gap-4">
              <div className="space-y-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-semibold text-[13px] sm:text-[15px] text-red-600 dark:text-red-400">
                    {exc.type}
                  </span>
                </div>
                {exc.value && (
                  <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed line-clamp-3 sm:line-clamp-none">
                    {exc.value}
                  </p>
                )}
              </div>

              {/* Copy button */}
              <button
                onClick={copyStacktrace}
                className="shrink-0 p-1.5 sm:p-2 rounded-md hover:bg-muted transition-colors text-muted-foreground hover:text-foreground"
                title="Copy stacktrace"
              >
                {copied ? (
                  <Check className="h-3.5 w-3.5 sm:h-4 sm:w-4 text-green-500" />
                ) : (
                  <Copy className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
                )}
              </button>
            </div>

            {/* Stack frames */}
            {displayFrames.length > 0 && (
              <div className="rounded-lg border overflow-hidden bg-background">
                {/* Header */}
                <div className="px-2 sm:px-3 py-1.5 sm:py-2 bg-muted/50 border-b flex items-center justify-between">
                  <span className="text-[10px] sm:text-xs font-medium text-muted-foreground">
                    Application Stack ({inAppFrames.length} frames)
                  </span>
                </div>

                {/* Frames */}
                <div className="divide-y divide-border">
                  {displayFrames.slice(0, 8).map((frame, j) => (
                    <StacktraceFrame
                      key={j}
                      frame={frame}
                      isErrorOrigin={j === 0}
                      frameNumber={j + 1}
                    />
                  ))}
                </div>

                {displayFrames.length > 8 && (
                  <div className="px-2 sm:px-3 py-1.5 sm:py-2 text-[10px] sm:text-xs text-muted-foreground bg-muted/30 border-t">
                    + {displayFrames.length - 8} more application frames
                  </div>
                )}
              </div>
            )}

            {/* Library frames toggle */}
            {libraryFrames.length > 0 && (
              <button
                onClick={() => setShowLibraryFrames(!showLibraryFrames)}
                className="flex items-center gap-1.5 sm:gap-2 text-[10px] sm:text-xs text-muted-foreground hover:text-foreground transition-colors"
              >
                <ChevronDown className={cn(
                  'h-2.5 w-2.5 sm:h-3 sm:w-3 transition-transform',
                  showLibraryFrames && 'rotate-180'
                )} />
                {showLibraryFrames ? 'Hide' : 'Show'} {libraryFrames.length} library frames
              </button>
            )}

            {/* Library frames (collapsed by default) */}
            {showLibraryFrames && libraryFrames.length > 0 && (
              <div className="rounded-lg border overflow-hidden bg-muted/20">
                <div className="px-2 sm:px-3 py-1.5 sm:py-2 bg-muted/30 border-b">
                  <span className="text-[10px] sm:text-xs font-medium text-muted-foreground">
                    Library Frames ({libraryFrames.length})
                  </span>
                </div>
                <div className="divide-y divide-border/50 max-h-48 sm:max-h-64 overflow-y-auto">
                  {[...libraryFrames].reverse().map((frame, j) => (
                    <div key={j} className="px-2 sm:px-3 py-1.5 sm:py-2 text-[10px] sm:text-xs font-mono text-muted-foreground">
                      <span className="text-foreground/60 break-all">{frame.function}</span>
                      <span className="mx-1 sm:mx-2 opacity-30">in</span>
                      <span className="opacity-50">{frame.filename.split('/').pop()}</span>
                      {frame.lineno && <span className="opacity-30">:{frame.lineno}</span>}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        );
      })}

      {/* Tags */}
      {Object.keys(trace.tags).length > 0 && (
        <div className="pt-2 sm:pt-3 border-t space-y-1.5 sm:space-y-2">
          <span className="text-[10px] sm:text-xs font-medium text-muted-foreground">Context</span>
          <div className="flex flex-wrap gap-1.5 sm:gap-2">
            {Object.entries(trace.tags).slice(0, 8).map(([key, value]) => (
              <div
                key={key}
                className="inline-flex items-center gap-1 sm:gap-1.5 text-[9px] sm:text-[11px] font-mono bg-muted/50 border rounded-md px-1.5 sm:px-2 py-0.5 sm:py-1"
              >
                <span className="text-muted-foreground">{key}</span>
                <span className="text-foreground truncate max-w-[100px] sm:max-w-none">{value}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function IssueAccordionItem({
  issue,
  traceState,
  onLoadTrace,
  onOpenInSentry,
}: {
  issue: SentryIssue;
  traceState?: TraceCache[string];
  onLoadTrace: (issueId: string) => void;
  onOpenInSentry: (e: React.MouseEvent, issue: SentryIssue) => void;
}) {
  const isRecent = isRecentIssue(issue.last_seen);
  const hasLink = !!issue.permalink;

  return (
    <AccordionItem
      value={issue.issue_id}
      className="border-b last:border-b-0"
    >
      <AccordionTrigger
        className={cn(
          'hover:no-underline px-3 sm:px-4 py-3 gap-2 sm:gap-3 hover:bg-muted/30 transition-colors',
          isRecent && 'border-l-2 border-l-red-500'
        )}
        onClick={() => {
          if (!traceState?.data && !traceState?.loading) {
            onLoadTrace(issue.issue_id);
          }
        }}
      >
        <div className="flex flex-1 flex-col sm:flex-row sm:items-center gap-2 sm:gap-4 text-left min-w-0">
          {/* Issue info */}
          <div className="flex-1 min-w-0 space-y-1">
            <div className="flex items-center gap-1.5 sm:gap-2 flex-wrap">
              {issue.short_id && (
                <span className="text-[10px] sm:text-[11px] font-mono text-muted-foreground bg-muted px-1 sm:px-1.5 py-0.5 rounded">
                  {issue.short_id}
                </span>
              )}
              <LevelBadge level={issue.level as SentryIssueLevel | null} />
              <PlatformBadge platform={issue.platform} />
              {isRecent && (
                <span className="text-[9px] uppercase tracking-wider font-semibold text-red-600 dark:text-red-400">
                  Active
                </span>
              )}
            </div>
            <div
              className="font-mono text-[12px] sm:text-[13px] line-clamp-2 sm:truncate sm:max-w-[600px] text-foreground"
              title={issue.title}
            >
              {issue.title}
            </div>
            {issue.culprit && (
              <div
                className="hidden sm:block text-[11px] text-muted-foreground font-mono truncate max-w-[600px]"
                title={issue.culprit}
              >
                {issue.culprit}
              </div>
            )}
          </div>

          {/* Stats - responsive layout */}
          <div className="flex items-center gap-3 sm:gap-4 shrink-0 text-sm flex-wrap sm:flex-nowrap">
            <div className={cn(
              'text-[11px] sm:text-[12px] font-mono tabular-nums',
              isRecent ? 'text-red-600 dark:text-red-400' : 'text-muted-foreground'
            )}>
              {issue.last_seen ? formatRelativeTime(issue.last_seen) : '--'}
            </div>
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <div className="flex items-center gap-1 text-muted-foreground">
                    <Users className="h-3 w-3" />
                    <span className="font-mono text-[11px] sm:text-[12px] tabular-nums">
                      {formatCompactNumber(issue.user_count || 0)}
                    </span>
                  </div>
                </TooltipTrigger>
                <TooltipContent>
                  <p>{formatNumber(issue.user_count || 0)} affected users</p>
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>
            <span className="hidden sm:inline font-mono text-[12px] tabular-nums text-muted-foreground">
              {formatCompactNumber(issue.count)}
            </span>
            <Badge
              variant={issue.is_unresolved ? 'destructive' : 'secondary'}
              className="text-[9px] sm:text-[10px]"
            >
              {issue.is_unresolved ? 'Open' : 'Resolved'}
            </Badge>
            {hasLink && (
              <button
                onClick={(e) => onOpenInSentry(e, issue)}
                className="p-1 sm:p-1.5 hover:bg-muted rounded-md transition-colors"
                title="Open in Sentry"
              >
                <ExternalLink className="h-3 w-3 sm:h-3.5 sm:w-3.5 text-muted-foreground hover:text-foreground" />
              </button>
            )}
          </div>
        </div>
      </AccordionTrigger>
      <AccordionContent className="px-3 sm:px-4 pb-3 sm:pb-4">
        {traceState?.loading ? (
          <div className="flex items-center gap-2 text-sm text-muted-foreground py-4">
            <Loader2 className="h-4 w-4 animate-spin" />
            Loading stacktrace...
          </div>
        ) : traceState?.error ? (
          <div className="py-4 space-y-2">
            <div className="text-xs sm:text-sm text-red-600 dark:text-red-400">
              {traceState.error.includes('401')
                ? 'Sentry API token lacks event:read permission'
                : traceState.error}
            </div>
            {hasLink && (
              <button
                onClick={(e) => onOpenInSentry(e, issue)}
                className="inline-flex items-center gap-1.5 text-xs sm:text-sm text-muted-foreground hover:text-foreground transition-colors"
              >
                <ExternalLink className="h-3 w-3 sm:h-3.5 sm:w-3.5" />
                View full trace in Sentry
              </button>
            )}
          </div>
        ) : traceState?.data ? (
          <StacktraceDisplay trace={traceState.data} />
        ) : (
          <div className="text-xs sm:text-sm text-muted-foreground py-4">
            Click to load stacktrace
          </div>
        )}
      </AccordionContent>
    </AccordionItem>
  );
}

export default function ReliabilityPage() {
  const [range, setRange] = useState(30);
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

  const handleOpenInSentry = useCallback((e: React.MouseEvent, issue: SentryIssue) => {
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
      ) : (
        <PanelMessage
          title="No Sentry data yet"
          message="Run sync to populate reliability metrics."
        />
      )}
    </div>
  );
}
