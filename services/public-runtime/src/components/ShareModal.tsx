import { createSignal, createMemo, For, Show, type JSX } from 'solid-js';
import {
  MODAL_SURFACE_MD,
  ModalHeader,
  ModalShell,
} from '@/components/ui';
import {
  SHARE_MODAL_COPY,
  SHARE_MODAL_OPTIONS,
  type ShareModalOptionContent,
  type ShareModalOptionId,
} from '@/content/share/shareModalContent';
import type { EventSummary } from '@/types/event';
import { buildEventShareUrl } from '@/utils/event';
import { copyWithToast } from '@/lib/clipboard/copyWithToast';
import { showSuccess, showError } from '@/lib/toast/runtime';

// ---- Monochrome share platform icons (Simple Icons paths, MIT license) ----

const SHARE_ICON_PATHS: Record<Exclude<ShareModalOptionId, 'email'>, string> = {
  whatsapp:
    'M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51a3.782 3.782 0 00-.57-.01c-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z',
  telegram:
    'M11.944 0A12 12 0 000 12a12 12 0 0012 12 12 12 0 0012-12A12 12 0 0012.056 0h-.056zm4.962 7.224c.1-.002.321.023.465.14a.506.506 0 01.171.325c.016.093.036.306.02.472-.18 1.898-.962 6.502-1.36 8.627-.168.9-.499 1.201-.82 1.23-.696.065-1.225-.46-1.9-.902-1.056-.693-1.653-1.124-2.678-1.8-1.185-.78-.417-1.21.258-1.91.177-.184 3.247-2.977 3.307-3.23.007-.032.014-.15-.056-.212s-.174-.041-.249-.024c-.106.024-1.793 1.14-5.061 3.345-.479.33-.913.49-1.302.48-.428-.008-1.252-.241-1.865-.44-.752-.245-1.349-.374-1.297-.789.027-.216.325-.437.893-.663 3.498-1.524 5.83-2.529 6.998-3.014 3.332-1.386 4.025-1.627 4.476-1.635z',
  twitter:
    'M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z',
  facebook:
    'M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 1.09.05 1.592.149v3.327a9.28 9.28 0 00-1.109-.03c-1.543 0-2.14.586-2.14 2.11v1.977h3.065l-.525 3.667h-2.54v8.005C18.96 22.78 24 17.884 24 12c0-6.627-5.373-12-12-12S0 5.373 0 12c0 5.628 3.875 10.35 9.101 11.691Z',
  instagram:
    'M12 0C8.74 0 8.333.015 7.053.072 5.775.132 4.905.333 4.14.63c-.789.306-1.459.717-2.126 1.384S.935 3.35.63 4.14C.333 4.905.131 5.775.072 7.053.012 8.333 0 8.74 0 12s.015 3.667.072 4.947c.06 1.277.261 2.148.558 2.913.306.788.717 1.459 1.384 2.126.667.666 1.336 1.079 2.126 1.384.766.296 1.636.499 2.913.558C8.333 23.988 8.74 24 12 24s3.667-.015 4.947-.072c1.277-.06 2.148-.262 2.913-.558.788-.306 1.459-.718 2.126-1.384.666-.667 1.079-1.335 1.384-2.126.296-.765.499-1.636.558-2.913.06-1.28.072-1.687.072-4.947s-.015-3.667-.072-4.947c-.06-1.277-.262-2.149-.558-2.913-.306-.789-.718-1.459-1.384-2.126C21.319 1.347 20.651.935 19.86.63c-.765-.297-1.636-.499-2.913-.558C15.667.012 15.26 0 12 0zm0 2.16c3.203 0 3.585.016 4.85.071 1.17.055 1.805.249 2.227.415.562.217.96.477 1.382.896.419.42.679.819.896 1.381.164.422.36 1.057.413 2.227.057 1.266.07 1.646.07 4.85s-.015 3.585-.074 4.85c-.061 1.17-.256 1.805-.421 2.227-.224.562-.479.96-.899 1.382-.419.419-.824.679-1.38.896-.42.164-1.065.36-2.235.413-1.274.057-1.649.07-4.859.07-3.211 0-3.586-.015-4.859-.074-1.171-.061-1.816-.256-2.236-.421-.569-.224-.96-.479-1.379-.899-.421-.419-.69-.824-.9-1.38-.165-.42-.359-1.065-.42-2.235-.045-1.26-.061-1.649-.061-4.844 0-3.196.016-3.586.061-4.861.061-1.17.255-1.814.42-2.234.21-.57.479-.96.9-1.381.419-.419.81-.689 1.379-.898.42-.166 1.051-.361 2.221-.421 1.275-.045 1.65-.06 4.859-.06l.045.03zm0 3.678a6.162 6.162 0 100 12.324 6.162 6.162 0 100-12.324zM12 16c-2.21 0-4-1.79-4-4s1.79-4 4-4 4 1.79 4 4-1.79 4-4 4zm7.846-10.405a1.441 1.441 0 11-2.882 0 1.441 1.441 0 012.882 0z',
  tiktok:
    'M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z',
  snapchat:
    'M12.017.062a6.681 6.681 0 00-3.375.887 6.685 6.685 0 00-2.726 3.16c-.1.205-.184.422-.262.68a9.505 9.505 0 00-.23 1.39c-.033.394-.011.863-.005 1.285.003.245.006.48.003.677-.005.274-.033.438-.1.615a1.255 1.255 0 01-.476.52 2.057 2.057 0 01-.653.263c-.195.05-.398.072-.597.1-.25.038-.503.065-.71.138-.434.155-.704.445-.782.838-.085.424.064.873.4 1.204.34.335.838.57 1.35.736.107.035.216.066.308.096.268.084.5.157.65.287.198.17.252.438.3.7.015.084.04.17.069.254a2.59 2.59 0 001.27 1.466c.68.384 1.506.567 2.352.71.114.02.223.048.322.096.2.096.37.24.543.387.37.316.795.68 1.585.68h.036c.79 0 1.215-.364 1.585-.68.173-.147.343-.29.543-.387.099-.048.208-.076.322-.096.846-.143 1.672-.326 2.352-.71a2.59 2.59 0 001.27-1.466c.029-.084.054-.17.069-.254.048-.262.102-.53.3-.7.15-.13.382-.203.65-.287.092-.03.201-.061.308-.096.512-.167 1.01-.401 1.35-.736.336-.33.485-.78.4-1.204-.078-.393-.348-.683-.782-.838-.207-.073-.46-.1-.71-.138a3.364 3.364 0 01-.597-.1 2.057 2.057 0 01-.653-.263 1.255 1.255 0 01-.476-.52c-.067-.177-.095-.341-.1-.615-.003-.197 0-.432.003-.677.006-.422.028-.891-.005-1.285a9.505 9.505 0 00-.23-1.39 8.637 8.637 0 00-.262-.68 6.685 6.685 0 00-2.726-3.16 6.681 6.681 0 00-3.375-.887h-.036z',
  wechat:
    'M8.691 2.188C3.891 2.188 0 5.476 0 9.53c0 2.212 1.17 4.203 3.002 5.55a.59.59 0 01.213.665l-.39 1.48c-.019.07-.048.141-.048.213 0 .163.13.295.29.295a.326.326 0 00.167-.054l1.903-1.114a.864.864 0 01.717-.098 10.16 10.16 0 002.837.403c.276 0 .543-.027.811-.05-.857-2.578.157-4.972 1.932-6.446 1.703-1.415 3.882-1.98 5.853-1.838-.576-3.583-4.196-6.348-8.596-6.348zM5.785 5.991c.642 0 1.162.529 1.162 1.18a1.17 1.17 0 01-1.162 1.178A1.17 1.17 0 014.623 7.17c0-.651.52-1.18 1.162-1.18zm5.813 0c.642 0 1.162.529 1.162 1.18a1.17 1.17 0 01-1.162 1.178 1.17 1.17 0 01-1.162-1.178c0-.651.52-1.18 1.162-1.18zm3.204 4.39c-4.166 0-7.534 2.855-7.534 6.373 0 3.519 3.368 6.374 7.534 6.374.843 0 1.664-.113 2.436-.339a.703.703 0 01.591.075l1.563.918a.282.282 0 00.137.044c.131 0 .239-.108.239-.243 0-.059-.024-.117-.04-.175l-.318-1.208a.484.484 0 01.175-.544c1.529-1.103 2.51-2.782 2.51-4.648 0-3.518-3.37-6.373-7.536-6.373zm-2.68 2.567c.529 0 .957.436.957.971a.964.964 0 01-.957.972.964.964 0 01-.957-.972c0-.535.428-.971.957-.971zm5.359 0c.529 0 .958.436.958.971a.964.964 0 01-.958.972.964.964 0 01-.957-.972c0-.535.428-.971.957-.971z',
};

function shareIcon(id: ShareModalOptionId): JSX.Element {
  if (id === 'email') {
    return (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
        <rect x="2" y="4" width="20" height="16" rx="2" />
        <path d="m22 7-8.97 5.7a1.94 1.94 0 01-2.06 0L2 7" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" fill="currentColor">
      <path d={SHARE_ICON_PATHS[id]} />
    </svg>
  );
}

// ---- Component ----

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
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" class="w-5 h-5" style={{ 'flex-shrink': '0' }}>
      <path d="M13.19 8.688a4.5 4.5 0 011.242 7.244l-4.5 4.5a4.5 4.5 0 01-6.364-6.364l1.757-1.757m13.35-.622 1.757-1.757a4.5 4.5 0 00-6.364-6.364l-4.5 4.5a4.5 4.5 0 001.242 7.244" />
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
      successMessage: SHARE_MODAL_COPY.copyLinkSuccessMessage,
      errorMessage: SHARE_MODAL_COPY.copyLinkErrorMessage,
      onSuccess: showSuccess,
      onError: showError,
    });

    if (copied) {
      setCopied(true);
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
    option.action(shareUrl(), props.event.title);
  };

  return (
    <ModalShell open={props.open} onOpenChange={props.onOpenChange} contentClass={MODAL_SURFACE_MD}>
      <div class="modal-sheet-handle" aria-hidden="true" />
      <ModalHeader
        title={SHARE_MODAL_COPY.title}
        onClose={() => props.onOpenChange(false)}
      />
      <div class="flex flex-col gap-6">
        <div class="flex flex-wrap justify-center gap-x-5 gap-y-5 py-2">
          <For each={shareOptions}>
            {(option) => (
              <button
                type="button"
                onClick={() => handleShare(option)}
                class="group flex flex-col items-center gap-2"
              >
                <div
                  class="flex items-center justify-center w-11 h-11 rounded-full transition-colors duration-150 text-[#5A524A] group-hover:text-[#262626] group-hover:bg-[rgba(31,24,20,0.04)] [&>svg]:w-5 [&>svg]:h-5"
                  style={{ 'box-shadow': 'inset 0 0 0 1px rgba(31, 24, 20, 0.1)' }}
                >
                  {shareIcon(option.id)}
                </div>
                <span
                  class="font-mono font-semibold uppercase text-[#8A7E74] transition-colors duration-150 group-hover:text-[#5A524A]"
                  style={{ 'font-size': '10px', 'letter-spacing': '0.05em' }}
                >
                  {option.label}
                </span>
              </button>
            )}
          </For>
        </div>

        <button
          type="button"
          onClick={handleCopyLink}
          class="flex w-full items-center justify-center gap-2 h-11 rounded-full font-mono font-medium uppercase text-[#1F1814] transition-colors duration-150 bg-[rgba(31,24,20,0.03)] hover:bg-[rgba(31,24,20,0.07)]"
          style={{ 'font-size': '12px', 'letter-spacing': '0.06em', 'box-shadow': 'inset 0 0 0 1px rgba(31, 24, 20, 0.14)' }}
        >
          <LinkIcon />
          <span>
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
