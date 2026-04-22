import { ApiError } from '@/lib/api/client';

export type PublishErrorResult =
  | {
      kind: 'safety_rejected';
      field?: string;
      reason: string;
      explanation?: string;
    }
  | {
      kind: 'duplicate_event';
      posterId: string;
    }
  | { kind: 'generic' };

const MISSING_POSTER_ID = 'unknown';
const MISSING_REASON = 'unsafe';
const MISSING_EXPLANATION_TOAST = 'unsafe content';

const asString = (value: unknown): string | undefined =>
  typeof value === 'string' ? value : undefined;

/**
 * Peel `{ detail: { error, details } }` out of an ApiError body without
 * depending on ApiErrorBody's narrower compile-time shape (the server
 * sends `detail.error`, the client type only declares `detail.code`).
 */
function readApiErrorDetail(err: unknown): Record<string, unknown> | undefined {
  if (!(err instanceof ApiError)) return undefined;
  const body = err.body;
  if (!body || typeof body !== 'object') return undefined;
  const detail = (body as { detail?: unknown }).detail;
  return detail && typeof detail === 'object' ? (detail as Record<string, unknown>) : undefined;
}

export function classifyPublishError(err: unknown): PublishErrorResult {
  const detail = readApiErrorDetail(err);
  const errorCode = detail ? asString(detail.error) : undefined;
  const details = detail && typeof detail.details === 'object' && detail.details !== null
    ? (detail.details as Record<string, unknown>)
    : undefined;

  if (errorCode === 'safety_rejected' && details) {
    return {
      kind: 'safety_rejected',
      field: asString(details.field),
      reason: asString(details.reason) ?? MISSING_REASON,
      explanation: asString(details.explanation),
    };
  }

  if (errorCode === 'duplicate_event' && details) {
    return {
      kind: 'duplicate_event',
      posterId: asString(details.poster_id) ?? MISSING_POSTER_ID,
    };
  }

  return { kind: 'generic' };
}

export function toPublishToast(result: PublishErrorResult): string {
  switch (result.kind) {
    case 'safety_rejected':
      return `Rejected: ${result.reason || MISSING_EXPLANATION_TOAST}`;
    case 'duplicate_event':
      return `Duplicate of an existing event (poster ${result.posterId}).`;
    case 'generic':
      return 'Publish failed';
  }
}
