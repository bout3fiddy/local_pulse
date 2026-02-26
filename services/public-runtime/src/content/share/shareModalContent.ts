export interface ShareModalOptionContent {
  id: ShareModalOptionId;
  label: string;
  icon: string;
}

export type ShareModalOptionId =
  | 'whatsapp'
  | 'telegram'
  | 'twitter'
  | 'facebook'
  | 'instagram'
  | 'tiktok'
  | 'snapchat'
  | 'wechat'
  | 'email';

export const SHARE_MODAL_COPY = {
  title: 'Share Event',
  copyLinkLabel: 'Copy Link',
  copiedLabel: 'Copied!',
  copyLinkSuccessMessage: 'Link copied to clipboard',
  copyLinkErrorMessage: 'Failed to copy link',
  copyPlatformSuccessPrefix: 'Link copied! Paste it in ',
} as const;

export const SHARE_MODAL_OPTIONS: readonly ShareModalOptionContent[] = [
  {
    id: 'whatsapp',
    label: 'WhatsApp',
    icon: '/icons/social/whatsapp.svg',
  },
  {
    id: 'telegram',
    label: 'Telegram',
    icon: '/icons/social/telegram.svg',
  },
  {
    id: 'twitter',
    label: 'X',
    icon: '/icons/social/x-twitter.svg',
  },
  {
    id: 'facebook',
    label: 'Facebook',
    icon: '/icons/social/facebook.svg',
  },
  {
    id: 'instagram',
    label: 'Instagram',
    icon: '/icons/social/instagram.svg',
  },
  {
    id: 'tiktok',
    label: 'TikTok',
    icon: '/icons/social/tiktok.svg',
  },
  {
    id: 'snapchat',
    label: 'Snapchat',
    icon: '/icons/social/snapchat.svg',
  },
  {
    id: 'wechat',
    label: 'WeChat',
    icon: '/icons/social/wechat.svg',
  },
  {
    id: 'email',
    label: 'Email',
    icon: '/icons/social/email.svg',
  },
] as const;
