import type { EventSummary } from '@localpulse/api-contracts';
import { buildEventShareUrl } from '@/utils/event';
import { copyWithToast } from '@/lib/clipboard/copyWithToast';
import { showError, showSuccess } from '@/lib/toast/runtime';

const SHARE_COPY_SUCCESS_MESSAGE = 'Link copied to clipboard';
const SHARE_UNAVAILABLE_MESSAGE = 'Sharing is not available on this device.';
const SHARE_FAILED_MESSAGE = 'Unable to share this event right now.';

export type ShareResult = 'shared' | 'copied' | 'cancelled' | 'failed';

export async function shareEventLink(event: EventSummary): Promise<ShareResult> {
  const url = buildEventShareUrl(event);

  if (navigator.share) {
    try {
      await navigator.share({ title: event.title, url });
      return 'shared';
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') {
        return 'cancelled';
      }
      showError(SHARE_FAILED_MESSAGE);
      return 'failed';
    }
  }

  let copied = false;
  await copyWithToast({
    value: url,
    successMessage: SHARE_COPY_SUCCESS_MESSAGE,
    errorMessage: SHARE_FAILED_MESSAGE,
    unavailableMessage: SHARE_UNAVAILABLE_MESSAGE,
    onSuccess: (message) => {
      copied = true;
      showSuccess(message);
    },
    onError: showError,
  });

  return copied ? 'copied' : 'failed';
}
