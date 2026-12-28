import { Show, createSignal, onCleanup } from 'solid-js';
import { A } from '@solidjs/router';
import FooterCanalEdge from './FooterCanalEdge';

interface FooterProps {
  cityName?: string;
  citySlug?: string;
  timezoneNote?: string;
}

const MCP_ENDPOINT_URL = 'https://localpulse.nl/mcp';

function Footer(props: FooterProps = {}) {
  const cityName = () => props.cityName?.trim() || '';
  const citySlug = () => props.citySlug?.trim() || '';
  const hasCity = () => Boolean(citySlug() && cityName());
  const timezoneNote = () => props.timezoneNote || 'Times are local to each city';

  const [mcpCopied, setMcpCopied] = createSignal(false);
  let copyTimer: ReturnType<typeof setTimeout> | undefined;
  onCleanup(() => {
    if (copyTimer !== undefined) clearTimeout(copyTimer);
  });

  const handleCopyMcp = async () => {
    try {
      await navigator.clipboard.writeText(MCP_ENDPOINT_URL);
      setMcpCopied(true);
      if (copyTimer !== undefined) clearTimeout(copyTimer);
      copyTimer = setTimeout(() => setMcpCopied(false), 2000);
    } catch {
      // Fallback: open /dev docs if clipboard is unavailable
      window.location.assign('/dev');
    }
  };

  return (
    <footer class="site-footer">
      <FooterCanalEdge />
      <div class="site-footer-inner">
        <div class="site-footer-feeds-band">
          <div class="site-footer-feeds-intro">
            <h2 class="site-footer-feeds-heading">Feeds &amp; MCP</h2>
            <p class="site-footer-feeds-copy">
              Every city publishes a calendar feed and JSON file. Setup details live in{' '}
              <A href="/dev" class="site-footer-inline-link">
                CLI &amp; MCP docs
              </A>
              .
            </p>
          </div>

          <div class="site-footer-feeds-list">
            <Show
              when={hasCity()}
              fallback={
                <>
                  <div class="site-footer-feed-row">
                    <a
                      href="/catalog.json"
                      rel="external noopener noreferrer"
                      target="_blank"
                      class="site-footer-feed-url"
                    >
                      localpulse.nl/catalog.json
                    </a>
                    <p class="site-footer-feed-desc">All cities and counts as JSON</p>
                  </div>
                  <div class="site-footer-feed-row">
                    <a
                      href="/amsterdam.ics"
                      rel="external noopener noreferrer"
                      target="_blank"
                      class="site-footer-feed-url"
                    >
                      localpulse.nl/amsterdam.ics
                    </a>
                    <p class="site-footer-feed-desc">Calendar feed for Amsterdam</p>
                  </div>
                </>
              }
            >
              <div class="site-footer-feed-row">
                <a
                  href={`/${citySlug()}.ics`}
                  rel="external noopener noreferrer"
                  target="_blank"
                  class="site-footer-feed-url"
                >
                  localpulse.nl/{citySlug()}.ics
                </a>
                <p class="site-footer-feed-desc">Calendar feed for {cityName()}</p>
              </div>
              <div class="site-footer-feed-row">
                <a
                  href={`/${citySlug()}.json`}
                  rel="external noopener noreferrer"
                  target="_blank"
                  class="site-footer-feed-url"
                >
                  localpulse.nl/{citySlug()}.json
                </a>
                <p class="site-footer-feed-desc">{cityName()} events as JSON</p>
              </div>
            </Show>

            <div class="site-footer-feed-row">
              <button
                type="button"
                class="site-footer-feed-url site-footer-feed-copy"
                onClick={() => void handleCopyMcp()}
                aria-label="Copy MCP endpoint URL"
              >
                {mcpCopied() ? 'Copied https://localpulse.nl/mcp' : 'localpulse.nl/mcp'}
              </button>
              <p class="site-footer-feed-desc">MCP server for all cities</p>
            </div>
          </div>
        </div>

        <div class="site-footer-bottom-band">
          <div class="site-footer-links">
            <A href="/about" class="site-footer-link">
              About
            </A>
            <A href="/dev" class="site-footer-link">
              CLI &amp; MCP
            </A>
            <a
              href="/llms.txt"
              rel="external noopener noreferrer"
              target="_blank"
              class="site-footer-link"
            >
              llms.txt
            </a>
            <A href="/privacy" class="site-footer-link">
              Privacy
            </A>
            <A href="/terms" class="site-footer-link">
              Terms
            </A>
          </div>
          <p class="site-footer-tz">{timezoneNote()}</p>
        </div>
      </div>
    </footer>
  );
}

export default Footer;
