import { For } from 'solid-js';
import { A } from '@solidjs/router';

const FOOTER_SECTIONS = [
  {
    title: 'Company',
    links: [
      { label: 'About Us', href: 'https://www.fiddyresearch.com', external: true },
      { label: 'Contact', href: 'mailto:fiddyresearch@gmail.com', external: true },
    ],
  },
  {
    title: 'Developers',
    links: [
      { label: 'Connect via MCP', href: '/mcp-api' },
    ],
  },
  {
    title: 'Legal',
    links: [
      { label: 'Privacy', href: '/privacy' },
      { label: 'Terms', href: '/terms' },
    ],
  },
  {
    title: 'Social',
    links: [
      { label: 'Instagram', href: 'https://www.instagram.com/nanda.swadhin/', external: true },
      { label: 'X', href: 'https://x.com/fiddyresearch', external: true },
    ],
  },
] as const;

interface FooterProps {
  onPrivacySettings?: () => void;
}

/**
 * Application footer with multi-column Booking-style layout.
 */
function Footer(props: FooterProps) {
  return (
    <footer class="site-footer">
      <div class="site-footer-inner">
        <div class="site-footer-grid">
          <For each={FOOTER_SECTIONS}>
            {(section) => (
              <div class="site-footer-column">
                <h4 class="site-footer-title">{section.title}</h4>
                <ul class="site-footer-links">
                  <For each={section.links}>
                    {(link) => (
                      <li>
                        <FooterLink href={link.href} external={'external' in link && link.external}>{link.label}</FooterLink>
                      </li>
                    )}
                  </For>
                  {section.title === 'Legal' && props.onPrivacySettings ? (
                    <li>
                      <FooterAction onClick={props.onPrivacySettings}>
                        Privacy settings
                      </FooterAction>
                    </li>
                  ) : null}
                </ul>
              </div>
            )}
          </For>
        </div>
      </div>
    </footer>
  );
}

function FooterLink(props: { href: string; children: string; external?: boolean }) {
  if (props.external) {
    const isMailto = props.href.startsWith('mailto:');
    return (
      <a
        href={props.href}
        class="site-footer-link"
        target={isMailto ? undefined : '_blank'}
        rel={isMailto ? undefined : 'noopener noreferrer'}
      >
        {props.children}
      </a>
    );
  }
  return (
    <A
      href={props.href}
      class="site-footer-link"
    >
      {props.children}
    </A>
  );
}

function FooterAction(props: { onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      onClick={props.onClick}
      class="site-footer-link"
    >
      {props.children}
    </button>
  );
}

export default Footer;
