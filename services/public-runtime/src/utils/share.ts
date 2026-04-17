import type { EventSummary } from '@localpulse/api-contracts';
import { buildEventShareUrl } from '@/utils/event';
import { copyWithToast } from '@/lib/clipboard/copyWithToast';
import { showError, showSuccess } from '@/lib/toast/runtime';

const SHARE_COPY_SUCCESS_MESSAGE = 'Link copied to clipboard';
const SHARE_UNAVAILABLE_MESSAGE = 'Sharing is not available on this device.';
const SHARE_FAILED_MESSAGE = 'Unable to share this event right now.';

export async function shareEventLink(event: EventSummary): Promise<void> {
  const url = buildEventShareUrl(event);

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

  await copyWithToast({
    value: url,
    successMessage: SHARE_COPY_SUCCESS_MESSAGE,
    errorMessage: SHARE_FAILED_MESSAGE,
    unavailableMessage: SHARE_UNAVAILABLE_MESSAGE,
    onSuccess: showSuccess,
    onError: showError,
  });
}
