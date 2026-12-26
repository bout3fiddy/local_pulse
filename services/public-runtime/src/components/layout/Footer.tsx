import { A } from '@solidjs/router';

interface FooterProps {
  cityName?: string;
  citySlug?: string;
  timezoneNote?: string;
}

const DEFAULT_CITY_NAME = 'Utrecht';
const DEFAULT_CITY_SLUG = 'utrecht';

function Footer(props: FooterProps = {}) {
  const cityName = () => props.cityName?.trim() || DEFAULT_CITY_NAME;
  const citySlug = () => props.citySlug?.trim() || DEFAULT_CITY_SLUG;
  const timezoneNote = () => props.timezoneNote || 'Times are local to each city';

  return (
    <footer class="site-footer">
      <div class="site-footer-inner">
        <div class="site-footer-feeds-band">
          <div class="site-footer-feeds-intro">
            <h2 class="site-footer-feeds-heading">Feeds and MCP</h2>
            <p class="site-footer-feeds-copy">
              Each city has a calendar feed and a JSON file. Details are in the{' '}
              <A href="/dev" class="site-footer-inline-link">
                CLI &amp; MCP docs
              </A>
              .
            </p>
          </div>

          <div class="site-footer-feeds-list">
            <div class="site-footer-feed-row">
              <a href={`/${citySlug()}.ics`} class="site-footer-feed-url">
                localpulse.nl/{citySlug()}.ics
              </a>
              <p class="site-footer-feed-desc">Calendar feed for {cityName()}</p>
            </div>
            <div class="site-footer-feed-row">
              <a href={`/${citySlug()}.json`} class="site-footer-feed-url">
                localpulse.nl/{citySlug()}.json
              </a>
              <p class="site-footer-feed-desc">{cityName()} events as JSON</p>
            </div>
            <div class="site-footer-feed-row">
              <a href="/mcp" class="site-footer-feed-url">
                localpulse.nl/mcp
              </a>
              <p class="site-footer-feed-desc">Read-only MCP server for all cities</p>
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
