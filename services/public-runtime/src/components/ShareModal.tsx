import { createSignal, createMemo, For, Show } from 'solid-js';
import { ModalShell } from '@/components/ui';
import { buildModalSurfaceClass } from '@/components/ui/modalPrimitives';
import {
  SHARE_MODAL_COPY,
  SHARE_MODAL_OPTIONS,
  type ShareModalOptionContent,
  type ShareModalOptionId,
} from '@/content/share/shareModalContent';
import type { EventSummary } from '@/types/event';
import { buildEventShareUrl } from '@/utils/event';
import { copyWithToast } from '@/lib/clipboard/copyWithToast';
import { showSuccess, showError } from '@/stores/toast';
import { submitCopyLinkTelemetry, submitShareClickedTelemetry } from '@/lib/telemetry';

interface ShareModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  event: EventSummary;
}

interface ShareOption extends ShareModalOptionContent {
  action: (url: string, title: string) => void;
}

function LinkIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke-width={1.5} stroke="currentColor" class="size-5">
      <path stroke-linecap="round" stroke-linejoin="round" d="M13.19 8.688a4.5 4.5 0 0 1 1.242 7.244l-4.5 4.5a4.5 4.5 0 0 1-6.364-6.364l1.757-1.757m13.35-.622 1.757-1.757a4.5 4.5 0 0 0-6.364-6.364l-4.5 4.5a4.5 4.5 0 0 0 1.242 7.244" />
    </svg>
  );
}

function ShareModal(props: ShareModalProps) {
  const [copied, setCopied] = createSignal(false);
  const contentClass = () =>
    buildModalSurfaceClass({
      size: 'md',
      mobileSheet: true,
      scrollable: false,
    });

  const shareUrl = createMemo(() => {
    return buildEventShareUrl(props.event);
  });

  const openExternal = (url: string) => {
    const opened = window.open(url, '_blank');
    if (opened === null) {
      window.location.href = url;
    }
  };

  const handleCopyLink = async () => {
    const copied = await copyWithToast({
      value: shareUrl(),
      successMessage: SHARE_MODAL_COPY.copyLinkSuccessMessage,
      errorMessage: SHARE_MODAL_COPY.copyLinkErrorMessage,
      onSuccess: showSuccess,
      onError: showError,
    });

    if (copied) {
      setCopied(true);
      void submitCopyLinkTelemetry(props.event.poster_id);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const copyAndNotify = async (url: string, platformLabel: string) => {
    await copyWithToast({
      value: url,
      successMessage: `${SHARE_MODAL_COPY.copyPlatformSuccessPrefix}${platformLabel}`,
      errorMessage: SHARE_MODAL_COPY.copyLinkErrorMessage,
      onSuccess: showSuccess,
      onError: showError,
    });
  };

  const buildExternalShareUrl = (
    optionId: ShareModalOptionId,
    url: string,
    title: string
  ): string | null => {
    switch (optionId) {
      case 'whatsapp':
        return `https://wa.me/?text=${encodeURIComponent(`${title}\n${url}`)}`;
      case 'telegram':
        return `https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(title)}`;
      case 'twitter':
        return `https://twitter.com/intent/tweet?text=${encodeURIComponent(title)}&url=${encodeURIComponent(url)}`;
      case 'facebook':
        return `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(url)}`;
      default:
        return null;
    }
  };

  const shareOptions: ShareOption[] = SHARE_MODAL_OPTIONS.map((option) => ({
    ...option,
    action: (url, title) => {
      if (option.id === 'instagram' || option.id === 'tiktok' || option.id === 'snapchat' || option.id === 'wechat') {
        void copyAndNotify(url, option.label);
        return;
      }

      if (option.id === 'email') {
        window.location.href = `mailto:?subject=${encodeURIComponent(title)}&body=${encodeURIComponent(url)}`;
        return;
      }

      const shareTarget = buildExternalShareUrl(option.id, url, title);
      if (shareTarget) {
        openExternal(shareTarget);
      }
    },
  }));

  const handleShare = (option: ShareOption) => {
    void submitShareClickedTelemetry(props.event.poster_id, option.id);
    option.action(shareUrl(), props.event.title);
  };

  return (
    <ModalShell open={props.open} onOpenChange={props.onOpenChange} contentClass={contentClass()}>
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="flex items-center justify-between mb-4">
        <h2 class="font-mono text-sm font-bold uppercase tracking-wider text-accent-blue">
          {SHARE_MODAL_COPY.title}
        </h2>
        <button
          type="button"
          onClick={() => props.onOpenChange(false)}
          class="close-btn"
          aria-label="Close"
        />
      </div>
      <div class="flex flex-col gap-6">
        <div class="flex flex-wrap items-center justify-center gap-4 py-2">
          <For each={shareOptions}>
            {(option) => (
              <button
                type="button"
                onClick={() => handleShare(option)}
                class="group flex flex-col items-center gap-2 transition-transform duration-300 hover:-translate-y-1"
              >
                <img
                  src={option.icon}
                  alt={option.label}
                  width="40"
                  height="40"
                />
                <span class="font-mono text-xs text-fg-secondary transition-colors duration-300 group-hover:text-fg-primary">
                  {option.label}
                </span>
              </button>
            )}
          </For>
        </div>

        <button
          type="button"
          onClick={handleCopyLink}
          class="flex w-full items-center justify-center gap-2 rounded border border-border bg-bg-secondary p-3 transition-colors duration-150 hover:border-fg-secondary hover:bg-bg-tertiary"
        >
          <LinkIcon />
          <span class="font-mono text-sm font-medium">
            <Show when={copied()} fallback={SHARE_MODAL_COPY.copyLinkLabel}>
              {SHARE_MODAL_COPY.copiedLabel}
            </Show>
          </span>
        </button>
      </div>
    </ModalShell>
  );
}

export default ShareModal;
