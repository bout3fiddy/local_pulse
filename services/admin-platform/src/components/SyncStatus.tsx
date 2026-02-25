import { useMemo } from 'react';
import { triggerAnalyticsSync, useAnalyticsSync } from '@/stores/analyticsSync';
import { formatRelativeTime } from '@/utils/date';
import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';

type StatusTone = 'error' | 'syncing' | 'success' | 'idle';

const badgeVariantMap: Record<StatusTone, 'destructive' | 'info' | 'success' | 'default'> = {
  error: 'destructive',
  syncing: 'info',
  success: 'success',
  idle: 'default',
};

export default function SyncStatus() {
  const sync = useAnalyticsSync();

  const syncStatus = sync.status;
  const lastSuccess = syncStatus?.last_success_at ?? syncStatus?.finished_at ?? null;
  const externalSyncing = sync.externalSyncing;
  const externalError = sync.externalError;
  const isSyncing = sync.syncing || externalSyncing;

  const statusLabel = useMemo(() => {
    if (sync.error || externalError) return 'Sync failed';
    if (isSyncing) return 'Syncing…';
    const status = syncStatus?.status;
    if (status === 'failed') return 'Sync failed';
    if (status === 'success' && lastSuccess) return `Synced ${formatRelativeTime(lastSuccess)}`;
    return 'Not synced';
  }, [externalError, isSyncing, lastSuccess, sync.error, syncStatus]);

  const statusTone = useMemo((): StatusTone => {
    if (sync.error || externalError || syncStatus?.status === 'failed') return 'error';
    if (isSyncing) return 'syncing';
    if (syncStatus?.status === 'success') return 'success';
    return 'idle';
  }, [externalError, isSyncing, sync.error, syncStatus]);

  return (
    <div className="flex items-center gap-2">
      <Badge variant={badgeVariantMap[statusTone]} className="gap-1.5">
        <span
          className={cn(
            'size-1.5 rounded-full',
            statusTone === 'error' && 'bg-red-500',
            statusTone === 'syncing' && 'bg-blue-500 animate-pulse',
            statusTone === 'success' && 'bg-green-500',
            statusTone === 'idle' && 'bg-muted-foreground'
          )}
        />
        {statusLabel}
      </Badge>
      <button
        className={cn(
          'p-1.5 rounded-md transition-colors',
          'text-muted-foreground hover:text-foreground hover:bg-muted',
          'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
          'disabled:opacity-50 disabled:cursor-not-allowed'
        )}
        type="button"
        disabled={isSyncing}
        onClick={() => void triggerAnalyticsSync()}
        title="Run sync"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
          strokeWidth={1.5}
          stroke="currentColor"
          className={cn('size-4', isSyncing && 'animate-spin')}
          aria-hidden="true"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0 3.181 3.183a8.25 8.25 0 0 0 13.803-3.7M4.031 9.865a8.25 8.25 0 0 1 13.803-3.7l3.181 3.182m0-4.991v4.99"
          />
        </svg>
      </button>
    </div>
  );
}
