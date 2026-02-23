import { createSignal, createMemo, For, Show } from 'solid-js';
import { BaseModal } from '@/components/ui';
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

interface ShareOption {
  id: string;
  label: string;
  icon: string;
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
      successMessage: 'Link copied to clipboard',
      errorMessage: 'Failed to copy link',
      onSuccess: showSuccess,
      onError: showError,
    });

    if (copied) {
      setCopied(true);
      void submitCopyLinkTelemetry(props.event.poster_id);
      setTimeout(() => setCopied(false), 2000);
    }
  };

  const copyAndNotify = async (url: string, platform: string) => {
    await copyWithToast({
      value: url,
      successMessage: `Link copied! Paste it in ${platform}`,
      errorMessage: 'Failed to copy link',
      onSuccess: showSuccess,
      onError: showError,
    });
  };

  const shareOptions: ShareOption[] = [
    {
      id: 'whatsapp',
      label: 'WhatsApp',
      icon: '/icons/social/whatsapp.svg',
      action: (url, title) => {
        openExternal(`https://wa.me/?text=${encodeURIComponent(`${title}\n${url}`)}`);
      },
    },
    {
      id: 'telegram',
      label: 'Telegram',
      icon: '/icons/social/telegram.svg',
      action: (url, title) => {
        openExternal(
          `https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(title)}`
        );
      },
    },
    {
      id: 'twitter',
      label: 'X',
      icon: '/icons/social/x-twitter.svg',
      action: (url, title) => {
        openExternal(
          `https://twitter.com/intent/tweet?text=${encodeURIComponent(title)}&url=${encodeURIComponent(url)}`
        );
      },
    },
    {
      id: 'facebook',
      label: 'Facebook',
      icon: '/icons/social/facebook.svg',
      action: (url) => {
        openExternal(`https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(url)}`);
      },
    },
    {
      id: 'instagram',
      label: 'Instagram',
      icon: '/icons/social/instagram.svg',
      action: (url) => {
        void copyAndNotify(url, 'Instagram');
      },
    },
    {
      id: 'tiktok',
      label: 'TikTok',
      icon: '/icons/social/tiktok.svg',
      action: (url) => {
        void copyAndNotify(url, 'TikTok');
      },
    },
    {
      id: 'snapchat',
      label: 'Snapchat',
      icon: '/icons/social/snapchat.svg',
      action: (url) => {
        void copyAndNotify(url, 'Snapchat');
      },
    },
    {
      id: 'wechat',
      label: 'WeChat',
      icon: '/icons/social/wechat.svg',
      action: (url) => {
        void copyAndNotify(url, 'WeChat');
      },
    },
    {
      id: 'email',
      label: 'Email',
      icon: '/icons/social/email.svg',
      action: (url, title) => {
        window.location.href = `mailto:?subject=${encodeURIComponent(title)}&body=${encodeURIComponent(url)}`;
      },
    },
  ];

  const handleShare = (option: ShareOption) => {
    void submitShareClickedTelemetry(props.event.poster_id, option.id);
    option.action(shareUrl(), props.event.title);
  };

  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Share Event"
      size="md"
      mobileSheet
    >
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
            <Show when={copied()} fallback="Copy Link">
              Copied!
            </Show>
          </span>
        </button>
      </div>
    </BaseModal>
  );
}

export default ShareModal;
