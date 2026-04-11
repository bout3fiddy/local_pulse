import type { JSX } from "solid-js";
import type { EventEntityDraft } from "@/pages/publish/eventDraftTypes";
import { ACCENT_PALETTE, pickFromPalette } from "@/utils/event";
import { getInitials } from "@/utils/text";
import { safeUrl } from "@/utils/url";
import {
  BandcampIcon,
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

const SOCIAL_LINK_ORDER: EntityLinkType[] = [
  "instagram",
  "spotify",
  "soundcloud",
  "youtube",
  "bandcamp",
  "facebook",
  "website",
];

export function getEntityInitials(name: string): string {
  return getInitials(name);
}

export function entityAvatarColor(name: string): string {
  return pickFromPalette(name, ACCENT_PALETTE);
}

export function humanizeEntityRole(role: string): string {
  return role.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

export function normalizeEntityRole(value: string): string {
  return value.trim().toLowerCase().replace(/\s+/g, "_");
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

export function getEntitySocialLinks(
  entity: EventEntityDraft,
): Array<{ type: EntityLinkType; url: string }> {
  const sm = entity.social_media;
  if (!sm) return [];
  const out: Array<{ type: EntityLinkType; url: string }> = [];
  for (const type of SOCIAL_LINK_ORDER) {
    const url = safeUrl(sm[type]);
    if (url) out.push({ type, url });
  }
  return out;
}

export function entityLinkLabel(type: EntityLinkType): string {
  return ENTITY_LINK_META[type].label;
}

export function entityLinkIcon(type: EntityLinkType) {
  return ENTITY_LINK_META[type].icon();
}
