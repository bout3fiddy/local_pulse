import { useMemo, type MouseEvent } from 'react';
import { ExternalLink, Users, Loader2 } from 'lucide-react';
import { Badge } from '@/components/ui/badge';
import {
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
import { cn } from '@/lib/utils';
import type { SentryIssue, SentryIssueLevel } from '@/lib/analytics';
import { formatRelativeTime } from '@/utils/date';
import { formatCompactNumber, formatNumber } from '@/utils/format';
import { LevelBadge, PlatformBadge } from './IssueBadges';
import StacktraceDisplay from './StacktraceDisplay';
import type { TraceState } from '../types';

function isRecentIssue(lastSeen: string | null | undefined): boolean {
  if (!lastSeen) return false;
  const oneDay = 24 * 60 * 60 * 1000;
  const lastSeenDate = new Date(lastSeen);
  return Date.now() - lastSeenDate.getTime() < oneDay;
}

export default function IssueAccordionItem({
  issue,
  traceState,
  onLoadTrace,
  onOpenInSentry,
}: {
  issue: SentryIssue;
  traceState?: TraceState;
  onLoadTrace: (issueId: string) => void;
  onOpenInSentry: (e: MouseEvent, issue: SentryIssue) => void;
}) {
  const isRecent = useMemo(() => isRecentIssue(issue.last_seen), [issue.last_seen]);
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
