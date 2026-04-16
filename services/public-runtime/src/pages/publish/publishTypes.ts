import type { Draft } from '@/lib/api/drafts';
import type { UserPoster } from '@/lib/api/events';
import { formatShortDate } from '@/utils/date';
import { decodeHtmlEntities } from '@/utils/event';

export type PublishFilter = 'all' | 'drafts' | 'processing' | 'published' | 'failed';

export type PublishItemStatus = 'draft' | 'processing' | 'failed' | 'published';

export interface PublishItemDraft {
  kind: 'draft';
  id: string;
  status: PublishItemStatus;
  title: string | null;
  statusText: string | null;
  timeText: string;
  posterUrl: string | null;
  posterId: string | null;
  draft: Draft;
}

export interface PublishItemPublished {
  kind: 'published';
  id: string;
  status: 'published';
  title: string | null;
  statusText: string | null;
  timeText: string;
  posterUrl: string | null;
  poster: UserPoster;
}

export type PublishItem = PublishItemDraft | PublishItemPublished;

export function draftToStatus(draft: Draft): PublishItemStatus {
  switch (draft.status) {
    case 'processing':
      return 'processing';
    case 'failed':
      return 'failed';
    case 'uploading':
    case 'ready':
    default:
      return 'draft';
  }
}

function formatRelativeTime(dateStr: string): string {
  const now = Date.now();
  const date = new Date(dateStr).getTime();
  const diffMs = now - date;
  const diffMin = Math.floor(diffMs / 60_000);

  if (diffMin < 1) return 'just now';
  if (diffMin < 60) return `${diffMin} min ago`;

  const diffHrs = Math.floor(diffMin / 60);
  if (diffHrs < 24) return `${diffHrs} hour${diffHrs === 1 ? '' : 's'} ago`;

  const diffDays = Math.floor(diffHrs / 24);
  if (diffDays === 1) return 'yesterday';
  if (diffDays < 7) return `${diffDays} days ago`;

  return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

const PROCESSING_MESSAGES = [
  'Scanning snapshots...',
  'Mining metadata...',
  'Parsing posters...',
  'Extracting events...',
  'Validating venues...',
];

function draftStatusText(draft: Draft): string | null {
  if (draft.status === 'failed') return draft.error_message ?? 'Enrichment failed';
  if (draft.status === 'processing') {
    // Pick a deterministic message based on draft id to avoid all cards showing the same text
    const hash = draft.id.split('').reduce((acc, c) => acc + c.charCodeAt(0), 0);
    return PROCESSING_MESSAGES[hash % PROCESSING_MESSAGES.length];
  }
  return null;
}

function draftTimeText(draft: Draft): string {
  const status = draftToStatus(draft);
  const prefix = status === 'processing' ? 'Uploaded' : 'Saved';
  return `${prefix} ${formatRelativeTime(draft.updated_at)}`;
}

export function draftToPublishItem(draft: Draft): PublishItemDraft {
  const metadata = draft.metadata as Record<string, unknown> | null | undefined;
  const rawTitle = (metadata?.title as string) ?? (metadata?.event_title as string) ?? null;
  const title = rawTitle ? decodeHtmlEntities(rawTitle) : null;
  // Dashboard cards use the small WebP preview; fall back through the full-res
  // primary URL, then legacy metadata.poster_url so older drafts still render.
  const posterUrl =
    draft.primary_media_preview_url
    ?? draft.primary_media_url
    ?? (metadata?.poster_url as string)
    ?? null;
  const posterId = (metadata?.poster_id as string) ?? null;

  return {
    kind: 'draft',
    id: draft.id,
    status: draftToStatus(draft),
    title,
    statusText: draftStatusText(draft),
    timeText: draftTimeText(draft),
    posterUrl,
    posterId,
    draft,
  };
}

export function posterToPublishItem(poster: UserPoster): PublishItemPublished {
  const parts: string[] = [];
  if (poster.venue_name) parts.push(decodeHtmlEntities(poster.venue_name));
  if (poster.event_date) {
    const formatted = formatShortDate(poster.event_date);
    if (formatted) parts.push(formatted);
  }

  return {
    kind: 'published',
    id: poster.poster_id,
    status: 'published',
    title: poster.title ? decodeHtmlEntities(poster.title) : null,
    statusText: parts.length > 0 ? parts.join(' \u00b7 ') : null,
    timeText: '',
    posterUrl: poster.poster_url,
    poster,
  };
}
