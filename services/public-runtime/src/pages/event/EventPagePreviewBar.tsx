import { publishDraftByPosterId } from '@/lib/api/drafts';
import { showError, showSuccess } from '@/lib/toast/runtime';

/**
 * Sticky bottom bar shown when `EventPage` renders in poster-preview mode
 * (route: `/publish/preview/:posterId`). Lets the user publish the draft
 * behind the poster or jump back to the drafts dashboard.
 *
 * The publish path uses `publishDraftByPosterId` in `lib/api/drafts` — the
 * API call lives there so this component stays pure presentation.
 */

interface EventPagePreviewBarProps {
  posterId: string;
  /** Called after a successful publish — typically navigates to `/publish`. */
  onPublishComplete: () => void;
  /** Called when the user clicks the "Back to drafts" action. */
  onBack: () => void;
}

export default function EventPagePreviewBar(props: EventPagePreviewBarProps) {
  const handlePublish = async () => {
    try {
      await publishDraftByPosterId(props.posterId);
      showSuccess('Published!');
      props.onPublishComplete();
    } catch (err) {
      showError(err instanceof Error ? err.message : 'Failed to publish');
    }
  };

  return (
    <div class="fixed bottom-0 left-0 right-0 z-50 bg-white border-t border-[#1F181414] px-6 py-3 flex items-center justify-between">
      <button
        type="button"
        class="font-mono text-[13px] font-semibold uppercase tracking-[0.04em] text-[#857A70] hover:text-[#5A524A]"
        onClick={props.onBack}
      >
        Back to drafts
      </button>
      <button
        type="button"
        class="font-mono text-[13px] font-semibold uppercase tracking-[0.04em] px-5 py-2 rounded bg-[var(--color-action-primary)] text-white hover:bg-[var(--color-action-primary-hover)]"
        onClick={() => void handlePublish()}
      >
        Publish
      </button>
    </div>
  );
}
