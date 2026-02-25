/**
 * Tab content displaying vision analysis and context document.
 */

import type { PosterContextDocument } from '@/lib/poster-inspector';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent } from '@/components/ui/card';
import { Separator } from '@/components/ui/separator';
import { DataBlock } from './DataBlock';
import { CollapsibleJsonBlock } from './CollapsibleJsonBlock';
import { CollapsibleTextBlock } from './CollapsibleTextBlock';

interface ContextDocumentTabProps {
  data: PosterContextDocument | null;
}

export function ContextDocumentTab({ data }: ContextDocumentTabProps) {
  if (!data) {
    return (
      <div className="text-center py-12 text-muted-foreground">
        <p className="text-sm">No context document data available</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Vision metadata */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div>
          <p className="text-xs text-muted-foreground mb-1">Vision Model</p>
          <p className="font-mono text-xs">{data.vision_model || 'Unknown'}</p>
        </div>
        <div>
          <p className="text-xs text-muted-foreground mb-1">Content Safety</p>
          {data.is_safe === true ? (
            <Badge variant="success">Safe</Badge>
          ) : data.is_safe === false ? (
            <Badge variant="destructive">
              Rejected: {data.rejection_reason || 'Unknown reason'}
            </Badge>
          ) : (
            <Badge variant="default">Unknown</Badge>
          )}
        </div>
      </div>

      <Separator />

      {/* Analysis summary card */}
      <Card className="bg-muted/30 border-border/50">
        <CardContent className="pt-4">
          <p className="text-xs font-medium text-muted-foreground mb-3">Analysis Summary</p>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
            <dt className="text-xs text-muted-foreground">Theme</dt>
            <dd className="text-sm">{data.overall_theme || '\u2014'}</dd>
            <dt className="text-xs text-muted-foreground">Style</dt>
            <dd className="text-sm">{data.visual_style || '\u2014'}</dd>
            <dt className="text-xs text-muted-foreground">Audience</dt>
            <dd className="text-sm">{data.target_audience || '\u2014'}</dd>
            <dt className="text-xs text-muted-foreground">Atmosphere</dt>
            <dd className="text-sm">{data.atmosphere || '\u2014'}</dd>
            <dt className="text-xs text-muted-foreground">Event Type</dt>
            <dd className="text-sm">{data.event_type || '\u2014'}</dd>
          </dl>
        </CardContent>
      </Card>

      {/* Tags display */}
      {((data.atmosphere_tags && data.atmosphere_tags.length > 0) ||
        (data.audience_tags && data.audience_tags.length > 0)) && (
        <div>
          <p className="text-xs font-medium text-muted-foreground mb-2">Tags</p>
          <div className="flex flex-wrap gap-1.5">
            {data.atmosphere_tags?.map((tag) => (
              <Badge key={`atm-${tag}`} variant="default" className="text-[10px]">
                {tag}
              </Badge>
            ))}
            {data.audience_tags?.map((tag) => (
              <Badge key={`aud-${tag}`} variant="secondary" className="text-[10px]">
                {tag}
              </Badge>
            ))}
          </div>
        </div>
      )}

      {/* Notable clues */}
      {data.notable_clues && data.notable_clues.length > 0 && (
        <DataBlock
          label="Notable Clues"
          value={data.notable_clues.map((c) => `\u2022 ${c}`).join('\n')}
        />
      )}

      {/* Extracted text */}
      <CollapsibleTextBlock label="Extracted Text (OCR)" value={data.poster_text} />

      {/* Context document - primary output */}
      <CollapsibleTextBlock
        label="Context Document"
        value={data.context_document_text}
        highlighted
      />

      {/* Raw JSON */}
      <CollapsibleJsonBlock label="Raw Vision Result" data={data.vision_result_raw} />

      {/* Extracted events and entities */}
      {data.extracted_events && data.extracted_events.length > 0 && (
        <CollapsibleJsonBlock
          label="Extracted Events"
          data={{ events: data.extracted_events }}
        />
      )}
      {data.extracted_entities && data.extracted_entities.length > 0 && (
        <CollapsibleJsonBlock
          label="Extracted Entities"
          data={{ entities: data.extracted_entities }}
        />
      )}
    </div>
  );
}
