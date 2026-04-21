import { Show } from "solid-js";

import { DEFAULT_IFRAME_ALLOW } from "@localpulse/api-contracts";

import { resolveEmbed } from "@/lib/embeds";

/** Lightweight embed iframe for any registered embed provider. */
export default function EmbedIframe(props: { url: string }) {
  const resolved = () => resolveEmbed(props.url);

  return (
    <Show when={resolved()} keyed>
      {(r) => (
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
      )}
    </Show>
  );
}
