/**
 * Detail panel showing all poster data in a single scrollable view.
 */

import type { PosterDetailResponse } from '@/lib/poster-inspector';
import { Card, CardHeader } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import { DetailSkeleton } from './DetailSkeleton';
import { formatDateTime } from '@/utils/date';
import { cn } from '@/lib/utils';

interface PosterDetailPanelProps {
  poster: PosterDetailResponse | null;
  isLoading: boolean;
  isInDrawer?: boolean;
}

export function PosterDetailPanel({ poster, isLoading, isInDrawer = false }: PosterDetailPanelProps) {
  const containerClasses = cn(
    'flex flex-col',
    isInDrawer ? 'h-full border-0 shadow-none' : 'h-[600px] lg:h-[calc(100vh-280px)]'
  );

  if (isLoading) {
    return <Card className={containerClasses}><DetailSkeleton /></Card>;
  }

  if (!poster) {
    return (
      <Card className={cn(containerClasses, 'items-center justify-center')}>
        <div className="text-center p-8">
          <div className="mx-auto mb-3 w-12 h-12 rounded-full bg-muted flex items-center justify-center">
            <ImageIcon className="h-5 w-5 text-muted-foreground" />
          </div>
          <p className="text-sm font-medium text-muted-foreground">Select a poster to view details</p>
        </div>
      </Card>
    );
  }

  const { user_inputs, context_document, compiled_output } = poster;

  // Collect missing data fields
  const missingFields: string[] = [];

  // Check user inputs
  if (!user_inputs?.location_hint) missingFields.push('Location Hint');
  if (!user_inputs?.extra_context) missingFields.push('Extra Context');
  if (!user_inputs?.urls?.length) missingFields.push('URLs');
  if (!user_inputs?.ticket_url) missingFields.push('Ticket URL');

  // Check context document
  if (!context_document?.overall_theme) missingFields.push('Theme');
  if (!context_document?.visual_style) missingFields.push('Style');
  if (!context_document?.target_audience) missingFields.push('Audience');
  if (!context_document?.atmosphere) missingFields.push('Atmosphere');
  if (!context_document?.poster_text) missingFields.push('OCR Text');
  if (!context_document?.context_document_text) missingFields.push('Context Document');

  // Check compiled output
  if (!compiled_output?.compiled_pulse_script) missingFields.push('Pulse Script');
  if (!compiled_output?.enrichment_providers?.length) missingFields.push('Enrichment Data');
  if (compiled_output?.ocr_confidence === null) missingFields.push('OCR Confidence');

  return (
    <Card className={containerClasses}>
      {/* Header */}
      <CardHeader className="py-3 px-4 border-b shrink-0">
        <div className="flex gap-3">
          <div className="w-14 h-14 rounded-md bg-muted overflow-hidden shrink-0 border">
            {poster.image_url ? (
              <img src={poster.image_url} alt="" className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-full flex items-center justify-center">
                <ImageIcon className="h-5 w-5 text-muted-foreground" />
              </div>
            )}
          </div>
          <div className="min-w-0 flex-1">
            <p className="font-mono text-xs text-muted-foreground truncate">{poster.poster_id}</p>
            <p className="text-xs text-muted-foreground">{poster.created_at ? formatDateTime(poster.created_at) : 'Unknown'}</p>
            <div className="flex flex-wrap gap-1 mt-1">
              <Badge variant={poster.status === 'compiled' ? 'success' : poster.status === 'failed' ? 'destructive' : 'warning'}>
                {poster.status || 'unknown'}
              </Badge>
              <Badge variant="secondary">{poster.vision_status || 'unknown'}</Badge>
            </div>
          </div>
        </div>
      </CardHeader>

      {/* Scrollable content */}
      <ScrollArea className="flex-1">
        <div className="p-4 space-y-6">

          {/* User Inputs Section */}
          <Section title="User Inputs">
            <div className="grid grid-cols-2 gap-3 text-sm">
              <Field label="Uploader" value={user_inputs?.user_email} />
              <Field label="Uploaded" value={user_inputs?.uploaded_at ? formatDateTime(user_inputs.uploaded_at) : null} />
              <Field label="Draft Status">
                {user_inputs?.draft_status && (
                  <Badge variant={user_inputs.draft_status === 'processed' ? 'success' : 'default'}>
                    {user_inputs.draft_status}
                  </Badge>
                )}
              </Field>
            </div>

            {user_inputs?.location_hint && (
              <div className="mt-3">
                <Label>Location Hint</Label>
                <TextBlock>{user_inputs.location_hint}</TextBlock>
              </div>
            )}

            {user_inputs?.extra_context && (
              <div className="mt-3">
                <Label>Extra Context</Label>
                <TextBlock>{user_inputs.extra_context}</TextBlock>
              </div>
            )}

            {user_inputs?.urls && user_inputs.urls.length > 0 && (
              <div className="mt-3">
                <Label>URLs</Label>
                <div className="space-y-1">
                  {user_inputs.urls.map((url, i) => (
                    <a key={i} href={url} target="_blank" rel="noopener noreferrer"
                       className="block text-xs text-blue-600 hover:underline truncate">
                      {url}
                    </a>
                  ))}
                </div>
              </div>
            )}
          </Section>

          {/* Vision Analysis Section */}
          <Section title="Vision Analysis">
            <div className="grid grid-cols-2 gap-3 text-sm">
              <Field label="Vision Model" value={context_document?.vision_model} mono />
              <Field label="Content Safety">
                {context_document?.is_safe !== undefined && (
                  <Badge variant={context_document.is_safe ? 'success' : 'destructive'}>
                    {context_document.is_safe ? 'Safe' : context_document.rejection_reason || 'Rejected'}
                  </Badge>
                )}
              </Field>
              <Field label="Event Type" value={context_document?.event_type} />
              <Field label="Theme" value={context_document?.overall_theme} />
              <Field label="Style" value={context_document?.visual_style} />
              <Field label="Audience" value={context_document?.target_audience} />
            </div>

            {context_document?.notable_clues && context_document.notable_clues.length > 0 && (
              <div className="mt-3">
                <Label>Notable Clues</Label>
                <ul className="text-sm space-y-0.5">
                  {context_document.notable_clues.map((clue, i) => (
                    <li key={i} className="text-muted-foreground">• {clue}</li>
                  ))}
                </ul>
              </div>
            )}

            {context_document?.poster_text && (
              <div className="mt-3">
                <Label>Extracted Text (OCR)</Label>
                <TextBlock mono>{context_document.poster_text}</TextBlock>
              </div>
            )}

            {context_document?.context_document_text && (
              <div className="mt-3">
                <Label>Context Document</Label>
                <TextBlock highlight>{context_document.context_document_text}</TextBlock>
              </div>
            )}
          </Section>

          {/* Compiled Output Section */}
          <Section title="Compiled Output">
            <div className="grid grid-cols-3 gap-3 text-sm">
              <Field label="Compiled At" value={compiled_output?.compiled_at ? formatDateTime(compiled_output.compiled_at) : null} />
              <Field label="OCR Confidence" value={compiled_output?.ocr_confidence !== null ? `${(compiled_output.ocr_confidence * 100).toFixed(0)}%` : null} />
              <Field label="Word Count" value={compiled_output?.word_count?.toString()} />
            </div>

            {compiled_output?.enrichment_providers && compiled_output.enrichment_providers.length > 0 && (
              <div className="mt-3">
                <Label>Enrichment Sources</Label>
                <div className="flex flex-wrap gap-1">
                  {compiled_output.enrichment_providers.map((p) => (
                    <Badge key={p} variant="success">{p}</Badge>
                  ))}
                </div>
              </div>
            )}

            {compiled_output?.compiled_pulse_script && (
              <div className="mt-3">
                <Label>Compiled Pulse Script</Label>
                <TextBlock highlight mono>{compiled_output.compiled_pulse_script}</TextBlock>
              </div>
            )}

            {compiled_output?.extracted_text && (
              <div className="mt-3">
                <Label>Raw Extracted Text</Label>
                <TextBlock mono>{compiled_output.extracted_text}</TextBlock>
              </div>
            )}
          </Section>

          {/* Missing Data Summary */}
          {missingFields.length > 0 && (
            <Section title="Missing Data">
              <p className="text-sm text-muted-foreground">
                <span className="text-amber-600 font-medium">No data:</span>{' '}
                {missingFields.join(', ')}
              </p>
            </Section>
          )}
        </div>
      </ScrollArea>
    </Card>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-2">{title}</h3>
      <div className="bg-muted/30 rounded-lg p-3 border border-border/50">{children}</div>
    </div>
  );
}

function Label({ children }: { children: React.ReactNode }) {
  return <p className="text-xs font-medium text-muted-foreground mb-1">{children}</p>;
}

function Field({ label, value, mono, children }: { label: string; value?: string | null; mono?: boolean; children?: React.ReactNode }) {
  return (
    <div>
      <p className="text-xs text-muted-foreground">{label}</p>
      {children || (
        <p className={cn('text-sm', mono && 'font-mono text-xs', !value && 'text-muted-foreground')}>
          {value || '—'}
        </p>
      )}
    </div>
  );
}

function TextBlock({ children, highlight, mono }: { children: React.ReactNode; highlight?: boolean; mono?: boolean }) {
  return (
    <div className={cn(
      'bg-background rounded p-2 border text-sm max-h-64 overflow-auto',
      highlight && 'border-l-2 border-l-primary',
      mono && 'font-mono text-xs'
    )}>
      <pre className="whitespace-pre-wrap break-words">{children}</pre>
    </div>
  );
}

function ImageIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
      <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
      <circle cx="8.5" cy="8.5" r="1.5" />
      <polyline points="21 15 16 10 5 21" />
    </svg>
  );
}
