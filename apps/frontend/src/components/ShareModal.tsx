import { createSignal, createMemo, For, Show } from 'solid-js';
import { BaseModal } from '@/components/ui';
import type { EventSummary } from '@/types/event';
import { createEventSlug } from '@/utils/event';
import { showSuccess, showError } from '@/stores/toast';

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
    const slug = createEventSlug(props.event);
    return `${window.location.origin}/#${slug}`;
  });

  const handleCopyLink = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl());
      setCopied(true);
      showSuccess('Link copied to clipboard');
      setTimeout(() => setCopied(false), 2000);
    } catch {
      showError('Failed to copy link');
    }
  };

  const copyAndNotify = async (url: string, platform: string) => {
    try {
      await navigator.clipboard.writeText(url);
      showSuccess(`Link copied! Paste it in ${platform}`);
    } catch {
      showError('Failed to copy link');
    }
  };

  const shareOptions: ShareOption[] = [
    {
      id: 'whatsapp',
      label: 'WhatsApp',
      icon: '/icons/social/whatsapp.svg',
      action: (url, title) => {
        window.open(`https://wa.me/?text=${encodeURIComponent(`${title}\n${url}`)}`, '_blank');
      },
    },
    {
      id: 'telegram',
      label: 'Telegram',
      icon: '/icons/social/telegram.svg',
      action: (url, title) => {
        window.open(`https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(title)}`, '_blank');
      },
    },
    {
      id: 'twitter',
      label: 'X',
      icon: '/icons/social/x-twitter.svg',
      action: (url, title) => {
        window.open(`https://twitter.com/intent/tweet?text=${encodeURIComponent(title)}&url=${encodeURIComponent(url)}`, '_blank');
      },
    },
    {
      id: 'facebook',
      label: 'Facebook',
      icon: '/icons/social/facebook.svg',
      action: (url) => {
        window.open(`https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(url)}`, '_blank');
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
    option.action(shareUrl(), props.event.title);
  };

  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Share Event"
      size="md"
    >
      <div class="flex flex-col gap-6">
        <div class="flex items-center justify-center gap-4 flex-wrap py-2">
          <For each={shareOptions}>
            {(option) => (
              <button
                type="button"
                onClick={() => handleShare(option)}
                class="flex flex-col items-center gap-2 group transition-all duration-300 hover:-translate-y-1"
              >
                <img 
                  src={option.icon} 
                  alt={option.label} 
                  width="40" 
                  height="40"
                  class="transition-transform duration-300"
                />
                <span class="font-mono text-xs text-fg-secondary group-hover:text-fg-primary transition-colors">
                  {option.label}
                </span>
              </button>
            )}
          </For>
        </div>

        <button
          type="button"
          onClick={handleCopyLink}
          class="flex items-center justify-center gap-2 w-full p-3 bg-bg-secondary border border-border rounded
                 hover:border-fg-secondary hover:bg-bg-tertiary
                 transition-all duration-200"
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
