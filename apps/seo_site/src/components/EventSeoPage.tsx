import { Link, Meta, Title } from "@solidjs/meta";
import { For, Show, createMemo } from "solid-js";
import { DEFAULT_EVENT_DESCRIPTION, DEFAULT_IMAGE_ALT, SITE_NAME } from "~/lib/constants";
import { renderCompiledPulseScript } from "~/lib/pulseScript";
import type { SeoEntity, SeoEventPayload } from "~/lib/seoApi";

interface EventSeoPageProps {
  payload: SeoEventPayload;
}

function normalizedText(value: string | null | undefined, fallback: string): string {
  if (!value) return fallback;
  const trimmed = value.trim();
  return trimmed || fallback;
}

export function resolveVenueAddressLine(venueAddress: string, venueName: string): string | null {
  const normalizedAddress = venueAddress.trim();
  if (!normalizedAddress) {
    return null;
  }
  if (normalizedAddress === venueName.trim()) {
    return null;
  }
  return normalizedAddress;
}

function escapeJsonLdForScriptTag(value: string): string {
  return value
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}

function getVenueMapsUrl(venue: SeoEntity | null): string | null {
  if (!venue?.google_places || typeof venue.google_places !== "object") {
    return null;
  }
  const googleMapsUri = (venue.google_places as Record<string, unknown>).google_maps_uri;
  if (typeof googleMapsUri !== "string") {
    return null;
  }
  const trimmed = googleMapsUri.trim();
  return trimmed || null;
}

export default function EventSeoPage(props: EventSeoPageProps) {
  const metadata = createMemo(() => props.payload.metadata);
  const eventDetail = createMemo(() => props.payload.event_detail);
  const event = createMemo(() => eventDetail().event);
  const poster = createMemo(() => eventDetail().poster);

  const eventTitle = createMemo(() =>
    normalizedText(metadata().title || event().title, "Event"),
  );
  const pageTitle = createMemo(() => `${eventTitle()} | ${SITE_NAME}`);
  const description = createMemo(() =>
    normalizedText(metadata().description || event().description, DEFAULT_EVENT_DESCRIPTION),
  );
  const canonicalUrl = createMemo(() => metadata().canonical_url);
  const openInAppPath = createMemo(() => metadata().canonical_path || "/");
  const imageUrl = createMemo(() => metadata().image_url || eventDetail().poster_url);
  const imageAlt = createMemo(() => normalizedText(metadata().image_alt, DEFAULT_IMAGE_ALT));
  const venueName = createMemo(() =>
    normalizedText(metadata().venue_name || event().location, ""),
  );
  const venueAddress = createMemo(() =>
    normalizedText(metadata().venue_address || event().location, ""),
  );
  const ticketUrl = createMemo(() => metadata().ticket_url || poster().ticketing_url || event().event_page_url);
  const venueMapsUrl = createMemo(() => getVenueMapsUrl(eventDetail().venue));
  const jsonLd = createMemo(() => {
    const rawJsonLd = metadata().json_ld;
    if (typeof rawJsonLd === "string" && rawJsonLd) {
      return escapeJsonLdForScriptTag(rawJsonLd);
    }
    return "";
  });
  const pulseHtml = createMemo(() =>
    renderCompiledPulseScript(poster().compiled_pulse_script, eventDetail()),
  );
  const performers = createMemo(() => (metadata().performers || event().performers || []).filter(Boolean));
  const eventDateTime = createMemo(() => metadata().event_datetime_display || "");
  const venueAddressLine = createMemo(() => resolveVenueAddressLine(venueAddress(), venueName()));

  return (
    <>
      <Title>{pageTitle()}</Title>
      <Meta name="description" content={description()} />
      <Link rel="canonical" href={canonicalUrl()} />

      <Meta property="og:type" content="event" />
      <Meta property="og:title" content={eventTitle()} />
      <Meta property="og:description" content={description()} />
      <Meta property="og:url" content={canonicalUrl()} />
      <Show when={imageUrl()}>
        {(value) => (
          <>
            <Meta property="og:image" content={value()} />
            <Meta property="og:image:alt" content={imageAlt()} />
          </>
        )}
      </Show>

      <Meta name="twitter:card" content={imageUrl() ? "summary_large_image" : "summary"} />
      <Meta name="twitter:title" content={eventTitle()} />
      <Meta name="twitter:description" content={description()} />
      <Show when={imageUrl()}>
        {(value) => (
          <>
            <Meta name="twitter:image" content={value()} />
            <Meta name="twitter:image:alt" content={imageAlt()} />
          </>
        )}
      </Show>

      <Show when={jsonLd()}>
        {(value) => <script type="application/ld+json" innerHTML={value()} />}
      </Show>

      <main class="seo-shell">
        <header class="seo-topbar">
          <a class="seo-brand" href="/">
            <span class="seo-brand-primary">local</span>
            <span class="seo-brand-accent">Pulse</span>
          </a>
          <a class="seo-open-app-link" href={openInAppPath()}>
            Open in App
          </a>
        </header>
        <article class="seo-card">
          <header class="seo-header">
            <h1>{eventTitle()}</h1>
            <Show when={eventDateTime()}>
              <p class="seo-meta">
                <strong>When:</strong> <time datetime={metadata().event_datetime_iso || undefined}>
                  {eventDateTime()}
                </time>
              </p>
            </Show>
            <Show when={venueName()}>
              {(value) => (
                <p class="seo-meta">
                  <strong>Where:</strong> {value()}
                </p>
              )}
            </Show>
            <Show when={venueAddressLine()}>
              {(value) => <p class="seo-meta">{value()}</p>}
            </Show>
            <div class="seo-actions">
              <Show when={ticketUrl()}>
                {(value) => (
                  <a class="seo-btn seo-btn-primary" href={value()} target="_blank" rel="noopener noreferrer">
                    Get Tickets
                  </a>
                )}
              </Show>
              <Show when={venueMapsUrl()}>
                {(value) => (
                  <a class="seo-btn seo-btn-secondary" href={value()} target="_blank" rel="noopener noreferrer">
                    View Map
                  </a>
                )}
              </Show>
            </div>
          </header>

          <Show when={imageUrl()}>
            {(value) => (
              <figure class="seo-poster-wrap">
                <img src={value()} alt={imageAlt()} loading="eager" decoding="async" />
              </figure>
            )}
          </Show>

          <section class="seo-body">
            <p class="seo-description">{description()}</p>

            <Show when={performers().length > 0}>
              <section class="seo-performers">
                <h2>Performers</h2>
                <ul>
                  <For each={performers()}>{(performer) => <li>{performer}</li>}</For>
                </ul>
              </section>
            </Show>

            <Show when={pulseHtml()}>
              {(value) => (
                <section class="pulse-script-rendered" innerHTML={value()} />
              )}
            </Show>

            <Show when={!pulseHtml() && poster().poster_text}>
              {(value) => <pre class="seo-poster-text">{value()}</pre>}
            </Show>
          </section>
        </article>
      </main>
    </>
  );
}
