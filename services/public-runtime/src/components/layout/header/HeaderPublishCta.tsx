import { Show } from 'solid-js';
import AuthPopover from '@/components/AuthPopover';
import type { ReadyDraftsResult } from '@/hooks/useReadyDrafts';

interface HeaderPublishCtaProps {
  readonly readyDrafts: ReadyDraftsResult;
  /** True when the publish button should fire `onClick` on press. False
   * = unauthed-desktop, which wraps the button in an `AuthPopover`
   * instead. */
  readonly useDirectClick: boolean;
  readonly onClick: () => void;
  readonly onAuthPopoverChange: (open: boolean) => void;
}

interface PublishButtonShellProps {
  readonly readyDrafts: ReadyDraftsResult;
  readonly onClick?: () => void;
}

const buttonClassList = (drafts: ReadyDraftsResult) => ({
  'header-publish-btn--review': drafts.hasReadyDrafts(),
  'header-publish-btn--processing': !drafts.hasReadyDrafts() && drafts.processingCount() > 0,
});

const buttonLabel = (drafts: ReadyDraftsResult): string => {
  if (!drafts.hasReadyDrafts()) return 'Publish';
  return drafts.readyCount() > 1 ? 'Review Drafts' : 'Review Draft';
};

function PublishButtonShell(props: PublishButtonShellProps) {
  const showProcessing = () =>
    !props.readyDrafts.hasReadyDrafts() && props.readyDrafts.processingCount() > 0;

  return (
    <button
      type="button"
      class="header-publish-btn"
      classList={buttonClassList(props.readyDrafts)}
      onClick={props.onClick}
      aria-busy={showProcessing()}
    >
      <Show when={showProcessing()} fallback={buttonLabel(props.readyDrafts)}>
        <span class="header-publish-processing-text">Processing</span>
        <span class="header-publish-spinner" aria-hidden="true" />
      </Show>
    </button>
  );
}

function HeaderPublishCta(props: HeaderPublishCtaProps) {
  return (
    <Show
      when={props.useDirectClick}
      fallback={(
        <AuthPopover
          trigger={<PublishButtonShell readyDrafts={props.readyDrafts} />}
          onOpenChange={props.onAuthPopoverChange}
        />
      )}
    >
      <PublishButtonShell readyDrafts={props.readyDrafts} onClick={props.onClick} />
    </Show>
  );
}

export default HeaderPublishCta;
