import type { EventSummary } from '@/types/event';
import { buildEventShareUrl, createEventSlug } from '@/utils/event';
import { showError, showSuccess } from '@/stores/toast';

const SHARE_COPY_SUCCESS_MESSAGE = 'Link copied to clipboard';
const SHARE_UNAVAILABLE_MESSAGE = 'Sharing is not available on this device.';
const SHARE_FAILED_MESSAGE = 'Unable to share this event right now.';

export async function shareEventLink(event: EventSummary): Promise<void> {
  const slug = createEventSlug(event);
  const url = buildEventShareUrl(slug);

  if (navigator.share) {
    try {
      await navigator.share({ title: event.title, url });
      return;
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') {
        return;
      }
      showError(SHARE_FAILED_MESSAGE);
      return;
    }
  }

  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(url);
      showSuccess(SHARE_COPY_SUCCESS_MESSAGE);
    } catch {
      showError(SHARE_FAILED_MESSAGE);
    }
    return;
  }

  showError(SHARE_UNAVAILABLE_MESSAGE);
}
