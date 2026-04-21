import { Show } from "solid-js";

import { DEFAULT_IFRAME_ALLOW } from "@localpulse/api-contracts";

import { resolveEmbed } from "@/lib/embeds";

/** Lightweight embed iframe for any registered embed provider. */
export default function EmbedIframe(props: { url: string }) {
  const resolved = () => resolveEmbed(props.url);

  return (
    <Show when={resolved()} keyed>
      {(r) => (
        <Show
          when={r.provider.embed.iframe.responsiveWrapper}
          keyed
          fallback={
            <div class="event-page-embed">
              <iframe
                src={r.src}
                width="100%"
                height={String(r.provider.embed.iframe.height)}
                allow={r.provider.embed.iframe.allow ?? DEFAULT_IFRAME_ALLOW}
                loading="lazy"
                style="border-radius: 12px; border: 0;"
              />
            </div>
          }
        >
          {(wrapper) => (
            <div
              class="event-page-embed"
              style={
                wrapper.maxWidthPx ? `max-width: ${wrapper.maxWidthPx}px;` : undefined
              }
            >
              <div
                style={`position: relative; width: 100%; height: 0; padding-bottom: ${wrapper.aspectPaddingBottom}; padding-top: ${wrapper.paddingTopPx}px;`}
              >
                <iframe
                  src={r.src}
                  allow={r.provider.embed.iframe.allow ?? DEFAULT_IFRAME_ALLOW}
                  loading="lazy"
                  scrolling="no"
                  style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; border: 0; border-radius: 12px;"
                />
              </div>
            </div>
          )}
        </Show>
      )}
    </Show>
  );
}
