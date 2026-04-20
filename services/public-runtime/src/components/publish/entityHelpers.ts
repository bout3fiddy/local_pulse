import type { JSX } from "solid-js";
import type { EntityLink, EventEntityDraft } from "@localpulse/api-contracts";
import { normalizeEntity } from "@localpulse/api-contracts";
import { ACCENT_PALETTE, pickFromPalette } from "@/utils/event";
import { getInitials } from "@/utils/text";
import { safeUrl } from "@/utils/url";
import {
  BandcampIcon,
  ExternalLinkIcon,
  FacebookIcon,
  GlobeIcon,
  InstagramIcon,
  LocationIcon,
  SoundCloudIcon,
  SpotifyIcon,
  YouTubeIcon,
} from "./entityIcons";

export type EntityLinkType =
  | "instagram"
  | "spotify"
  | "soundcloud"
  | "youtube"
  | "bandcamp"
  | "facebook"
  | "website"
  | "maps";

interface LinkMeta {
  label: string;
  icon: (props?: { class?: string }) => JSX.Element;
}

const ENTITY_LINK_META: Record<EntityLinkType, LinkMeta> = {
  instagram: { label: "Instagram", icon: InstagramIcon },
  spotify: { label: "Spotify", icon: SpotifyIcon },
  soundcloud: { label: "SoundCloud", icon: SoundCloudIcon },
  youtube: { label: "YouTube", icon: YouTubeIcon },
  bandcamp: { label: "Bandcamp", icon: BandcampIcon },
  facebook: { label: "Facebook", icon: FacebookIcon },
  website: { label: "Website", icon: GlobeIcon },
  maps: { label: "Directions", icon: LocationIcon },
};

const FALLBACK_LINK_META: LinkMeta = {
  label: "Link",
  icon: ExternalLinkIcon,
};

export const SOCIAL_LINK_ORDER: EntityLinkType[] = [
  "instagram",
  "spotify",
  "soundcloud",
  "youtube",
  "bandcamp",
  "facebook",
  "website",
];

const LINK_TYPE_RANK: Record<string, number> = Object.fromEntries(
  SOCIAL_LINK_ORDER.map((type, idx) => [type, idx]),
);
const UNKNOWN_LINK_RANK = Number.MAX_SAFE_INTEGER;

function isKnownLinkType(type: string): type is EntityLinkType {
  return type in ENTITY_LINK_META;
}

function getLinkMeta(type: string): LinkMeta {
  return isKnownLinkType(type) ? ENTITY_LINK_META[type] : FALLBACK_LINK_META;
}

function humanizeType(type: string): string {
  if (!type) return "Link";
  return type
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function getEntityInitials(name: string): string {
  return getInitials(name);
}

export function entityAvatarColor(name: string): string {
  return pickFromPalette(name, ACCENT_PALETTE);
}

export function humanizeEntityRole(role: string): string {
  return role.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

export interface BuildEntityDraftInput {
  name: string;
  entityType: string;
  eventRole: string;
  description: string;
  links: EntityLink[];
}

export function buildEntityDraft(input: BuildEntityDraftInput): EventEntityDraft {
  // Delegates to the shared `normalizeEntity` so the webapp form, the CLI
  // drafts PATCH path, and the CLI `edit --set entities=[...]` bulk-replace
  // all produce identical normalized shapes. The UI carries `entityType`
  // and `eventRole` in camelCase; the schema uses snake_case.
  return normalizeEntity({
    name: input.name,
    entity_type: input.entityType,
    event_role: input.eventRole,
    description: input.description,
    links: input.links,
  });
}

const VENUE_TYPE_KEYWORDS = [
  "venue",
  "location",
  "place",
  "club",
  "bar",
  "museum",
  "gallery",
  "theater",
  "theatre",
];

export function isVenueEntity(entity: EventEntityDraft): boolean {
  const t = (entity.entity_type || "").toLowerCase();
  if (!t) return false;
  return VENUE_TYPE_KEYWORDS.some((k) => t.includes(k));
}

export function getEntityTypeLabel(entity: EventEntityDraft): string {
  return humanizeEntityRole(entity.event_role || entity.entity_type || "");
}

export function getEntitySubtitle(entity: EventEntityDraft): string | null {
  const desc = entity.description?.trim();
  if (desc) return desc;
  if (entity.event_role) return humanizeEntityRole(entity.event_role);
  return null;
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
    if (!raw || typeof raw.type !== "string" || typeof raw.url !== "string") continue;
    const type = raw.type.trim();
    if (!type) continue;
    const url = safeUrl(raw.url);
    if (!url) continue;
    const known = isKnownLinkType(type);
    resolved.push({
      type,
      url,
      label: known ? ENTITY_LINK_META[type].label : humanizeType(type),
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
  if (isKnownLinkType(type)) return ENTITY_LINK_META[type].label;
  return humanizeType(type);
}

export function entityLinkIcon(type: string) {
  return getLinkMeta(type).icon();
}
