export interface ShareModalOptionContent {
  id: ShareModalOptionId;
  label: string;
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
  { id: 'whatsapp', label: 'WhatsApp' },
  { id: 'telegram', label: 'Telegram' },
  { id: 'twitter', label: 'X' },
  { id: 'facebook', label: 'Facebook' },
  { id: 'instagram', label: 'Instagram' },
  { id: 'tiktok', label: 'TikTok' },
  { id: 'snapchat', label: 'Snapchat' },
  { id: 'wechat', label: 'WeChat' },
  { id: 'email', label: 'Email' },
] as const;
