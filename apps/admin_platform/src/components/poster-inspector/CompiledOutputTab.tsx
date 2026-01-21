/**
 * Tab content displaying compiled pulse script and enrichment data.
 */

import type { PosterCompiledOutput } from '@/lib/poster-inspector';
import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';
import { CollapsibleJsonBlock } from './CollapsibleJsonBlock';
import { CollapsibleTextBlock } from './CollapsibleTextBlock';
import { formatDateTime } from '@/utils/date';

interface CompiledOutputTabProps {
  data: PosterCompiledOutput | null;
}

export function CompiledOutputTab({ data }: CompiledOutputTabProps) {
  if (!data) {
    return (
      <div className="text-center py-12 text-muted-foreground">
        <p className="text-sm">No compiled output data available</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Compilation metadata */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div>
          <p className="text-xs text-muted-foreground mb-1">Compiled At</p>
          <p className="text-sm font-medium">
            {data.compiled_at ? formatDateTime(data.compiled_at) : '\u2014'}
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground mb-1">OCR Confidence</p>
          <p className="text-sm font-medium tabular-nums">
            {data.ocr_confidence !== null
              ? `${(data.ocr_confidence * 100).toFixed(0)}%`
              : '\u2014'}
          </p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground mb-1">Word Count</p>
          <p className="text-sm font-medium tabular-nums">{data.word_count ?? '\u2014'}</p>
        </div>
      </div>

      <Separator />

      {/* Enrichment providers status */}
      <div>
        <p className="text-xs font-medium text-muted-foreground mb-2">Enrichment Sources</p>
        {data.enrichment_providers && data.enrichment_providers.length > 0 ? (
          <div className="flex flex-wrap gap-1.5">
            {data.enrichment_providers.map((provider) => (
              <Badge key={provider} variant="success" className="text-[10px]">
                <CheckIcon className="h-3 w-3 mr-1" />
                {provider}
              </Badge>
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">No enrichment data</p>
        )}
      </div>

      {/* JSON data blocks */}
      <CollapsibleJsonBlock label="Venue Data" data={data.venue_data} />
      <CollapsibleJsonBlock label="Cost Summary" data={data.cost_summary} />

      {/* Compiled pulse script - primary output */}
      <CollapsibleTextBlock
        label="Compiled Pulse Script"
        value={data.compiled_pulse_script}
        highlighted
      />

      {/* Search blob */}
      <CollapsibleJsonBlock label="Search Blob" data={data.search_blob} />

      {/* Raw extracted text */}
      <CollapsibleTextBlock label="Raw Extracted Text" value={data.extracted_text} />
    </div>
  );
}

function CheckIcon({ className }: { className?: string }) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      aria-hidden="true"
    >
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}
