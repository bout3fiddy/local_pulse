/**
 * Individual poster item in the list panel.
 */

import type { PosterListItem as PosterListItemType } from '@/lib/poster-inspector';
import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';
import { formatRelativeTime } from '@/utils/date';

interface PosterListItemProps {
  poster: PosterListItemType;
  isSelected: boolean;
  onClick: () => void;
}

const STATUS_CONFIG: Record<string, { variant: 'default' | 'secondary' | 'destructive' | 'warning' | 'success' | 'info'; label: string }> = {
  pending_enrichment: { variant: 'warning', label: 'Pending' },
  enriched: { variant: 'info', label: 'Enriched' },
  compiled: { variant: 'success', label: 'Compiled' },
  failed: { variant: 'destructive', label: 'Failed' },
};

export function PosterListItem({ poster, isSelected, onClick }: PosterListItemProps) {
  const statusConfig = STATUS_CONFIG[poster.status || ''] || {
    variant: 'default' as const,
    label: poster.status || 'Unknown',
  };

  return (
    <button
      type="button"
      role="option"
      aria-selected={isSelected}
      title={poster.poster_id}
      className={cn(
        'w-full text-left p-2.5 rounded-md border transition-colors',
        'hover:bg-muted/50',
        'focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1',
        isSelected
          ? 'border-primary bg-primary/5'
          : 'border-transparent hover:border-border'
      )}
      onClick={onClick}
    >
      <div className="flex items-center gap-2">
        <div className="flex-1 min-w-0">
          <p className="font-mono text-[11px] text-muted-foreground truncate">
            {poster.poster_id.slice(0, 8)}...
          </p>
          <p className="text-xs truncate">
            {poster.user_email || 'Unknown user'}
          </p>
          <p className="text-[11px] text-muted-foreground">
            {poster.created_at ? formatRelativeTime(poster.created_at) : 'Unknown'}
          </p>
        </div>
        <Badge variant={statusConfig.variant} className="shrink-0 text-[10px] px-1.5 py-0">
          {statusConfig.label}
        </Badge>
      </div>
    </button>
  );
}
