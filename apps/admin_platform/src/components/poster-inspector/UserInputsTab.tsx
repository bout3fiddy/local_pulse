/**
 * Tab content displaying user-provided inputs.
 */

import type { PosterUserInputs } from '@/lib/poster-inspector';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';
import { DataBlock } from './DataBlock';
import { CollapsibleJsonBlock } from './CollapsibleJsonBlock';
import { formatDateTime } from '@/utils/date';

interface UserInputsTabProps {
  data: PosterUserInputs | null;
}

export function UserInputsTab({ data }: UserInputsTabProps) {
  if (!data) {
    return (
      <div className="text-center py-12 text-muted-foreground">
        <p className="text-sm">No user input data available</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Uploader info */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <DataField label="Uploader" value={data.user_email || 'Unknown'} />
        <DataField
          label="Uploaded"
          value={data.uploaded_at ? formatDateTime(data.uploaded_at) : 'Unknown'}
        />
        <div>
          <p className="text-xs text-muted-foreground mb-1">Draft Status</p>
          <Badge variant={getStatusVariant(data.draft_status)}>
            {data.draft_status || 'Unknown'}
          </Badge>
        </div>
        {data.error_message && (
          <div className="sm:col-span-2">
            <p className="text-xs text-muted-foreground mb-1">Error</p>
            <p className="text-sm text-destructive">{data.error_message}</p>
          </div>
        )}
      </div>

      <Separator />

      {/* User-provided text fields */}
      <DataBlock label="Location Hint" value={data.location_hint} />
      <DataBlock label="Extra Context" value={data.extra_context} />

      {/* URLs list */}
      <div>
        <p className="text-xs font-medium text-muted-foreground mb-2">URLs Provided</p>
        {data.urls && data.urls.length > 0 ? (
          <ul className="space-y-1.5">
            {data.urls.map((url, i) => (
              <li key={i}>
                <a
                  href={url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sm text-primary hover:underline truncate block focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 rounded"
                >
                  {url}
                </a>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">None provided</p>
        )}
      </div>

      {/* Ticket URL */}
      {data.ticket_url && (
        <div>
          <p className="text-xs font-medium text-muted-foreground mb-2">Ticket URL</p>
          <a
            href={data.ticket_url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-sm text-primary hover:underline truncate block focus:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 rounded"
          >
            {data.ticket_url}
          </a>
        </div>
      )}

      {/* JSON metadata */}
      <CollapsibleJsonBlock label="Metadata" data={data.metadata} />
    </div>
  );
}

function DataField({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-muted-foreground mb-1">{label}</p>
      <p className="text-sm font-medium">{value}</p>
    </div>
  );
}

function getStatusVariant(status: string | null): 'default' | 'secondary' | 'destructive' | 'success' | 'warning' | 'info' {
  switch (status) {
    case 'ready':
    case 'processed':
      return 'success';
    case 'processing':
    case 'uploading':
      return 'info';
    case 'failed':
      return 'destructive';
    default:
      return 'default';
  }
}
