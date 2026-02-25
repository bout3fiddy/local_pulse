import { renderDocument, type RenderOptions } from "../../../public-runtime/src/lib/pulse-script/interpreter";
import type { GooglePlacesData } from "../../../public-runtime/src/types/event";
import type { SeoEventDetail } from "./seoApi";

function buildVenueOverride(eventDetail: SeoEventDetail): RenderOptions["venueOverride"] {
  const venue = eventDetail.venue;
  if (!venue) return undefined;

  const venueName = venue.name?.trim();
  const googlePlaces = venue.google_places;

  if (!venueName && (!googlePlaces || typeof googlePlaces !== "object")) {
    return undefined;
  }

  return {
    name: venueName || undefined,
    googlePlaces: (googlePlaces as GooglePlacesData | null) || null,
  };
}

export function renderCompiledPulseScript(
  markdown: string | null | undefined,
  eventDetail: SeoEventDetail,
): string {
  if (!markdown || !markdown.trim()) {
    return "";
  }

  const options: RenderOptions = {
    venueOverride: buildVenueOverride(eventDetail),
  };
  return renderDocument(markdown, options);
}
