import { CHARTER_MD } from "@/content/devdocs/cliContent";

import { renderCharterMarkdown } from "./charterMarkdownRenderer";

// Pre-render once at module load — draft-quality.md is static.
const CHARTER_HTML = renderCharterMarkdown(CHARTER_MD);

/**
 * Renders the full editorial charter as the Charter tab on /dev. The sidebar
 * nav (CHARTER_NAV_ITEMS) anchors into the h2 slugs emitted by
 * `charterMarkdownRenderer` — no per-section Show gating.
 */
export const CharterSection = () => (
  <section id="charter-body">
    <article
      class="charter-body"
      // eslint-disable-next-line solid/no-innerhtml -- trusted first-party charter markdown
      innerHTML={CHARTER_HTML}
    />
  </section>
);
