import type { EventEntityDraft } from '@localpulse/api-contracts';
import { safeUrl } from '@/utils/url';

export type EntityLinkType =
  | 'instagram'
  | 'spotify'
  | 'soundcloud'
  | 'youtube'
  | 'bandcamp'
  | 'facebook'
  | 'website'
  | 'maps';

const ENTITY_LINK_LABELS: Record<EntityLinkType, string> = {
  instagram: 'Instagram',
  spotify: 'Spotify',
  soundcloud: 'SoundCloud',
  youtube: 'YouTube',
  bandcamp: 'Bandcamp',
  facebook: 'Facebook',
  website: 'Website',
  maps: 'Directions',
};

export const SOCIAL_LINK_ORDER: EntityLinkType[] = [
  'instagram',
  'spotify',
  'soundcloud',
  'youtube',
  'bandcamp',
  'facebook',
  'website',
];

const LINK_TYPE_RANK: Record<string, number> = Object.fromEntries(
  SOCIAL_LINK_ORDER.map((type, idx) => [type, idx]),
);
const UNKNOWN_LINK_RANK = Number.MAX_SAFE_INTEGER;

function isKnownLinkType(type: string): type is EntityLinkType {
  return type in ENTITY_LINK_LABELS;
}

function humanizeType(type: string): string {
  if (!type) return 'Link';
  return type
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function humanizeEntityRole(role: string): string {
  const cleaned = role.replace(/_/g, ' ').trim();
  if (!cleaned) return '';
  if (cleaned === cleaned.toUpperCase() && cleaned.length > 2) {
    return cleaned.charAt(0) + cleaned.slice(1).toLowerCase();
  }
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1);
}

export function getEntityTypeLabel(entity: EventEntityDraft): string {
  return humanizeEntityRole(entity.event_role || entity.entity_type || '');
}

export interface ResolvedEntityLink {
  type: string;
  url: string;
  label: string;
  known: boolean;
}

export function getEntityLinks(entity: EventEntityDraft): ResolvedEntityLink[] {
  const src = entity.links ?? [];
  const resolved: ResolvedEntityLink[] = [];
  for (const raw of src) {
    if (!raw || typeof raw.type !== 'string' || typeof raw.url !== 'string') continue;
    const type = raw.type.trim();
    if (!type) continue;
    const url = safeUrl(raw.url);
    if (!url) continue;
    const known = isKnownLinkType(type);
    resolved.push({
      type,
      url,
      label: known ? ENTITY_LINK_LABELS[type] : humanizeType(type),
      known,
    });
  }
  resolved.sort(
    (a, b) =>
      (LINK_TYPE_RANK[a.type] ?? UNKNOWN_LINK_RANK) -
      (LINK_TYPE_RANK[b.type] ?? UNKNOWN_LINK_RANK),
  );
  return resolved;
}

export function entityLinkLabel(type: string): string {
  if (isKnownLinkType(type)) return ENTITY_LINK_LABELS[type];
  return humanizeType(type);
}
