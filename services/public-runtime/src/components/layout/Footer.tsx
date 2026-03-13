import { For } from 'solid-js';
import { A } from '@solidjs/router';

const FOOTER_LINKS = [
  { label: 'About', href: '/about' },
  { label: 'Privacy', href: '/privacy' },
  { label: 'Terms', href: '/terms' },
  { label: 'MCP', href: '/mcp-api' },
  { label: 'Instagram', href: 'https://www.instagram.com/nanda.swadhin/', external: true },
  { label: 'X', href: 'https://x.com/fiddyresearch', external: true },
] as const;

interface FooterProps {
  onPrivacySettings?: () => void;
}

/**
 * Application footer with inline brand + link row.
 */
function Footer(props: FooterProps) {
  return (
    <footer class="site-footer">
      <div class="site-footer-inner">
        <div class="site-footer-brand">
          <A href="/" class="site-footer-logo">
            <span class="site-footer-logo-primary">local</span>
            <span class="site-footer-logo-accent">Pulse</span>
          </A>
        </div>
        <div class="site-footer-links">
          <For each={FOOTER_LINKS}>
            {(link) => (
              <FooterLink href={link.href} external={'external' in link && link.external}>
                {link.label}
              </FooterLink>
            )}
          </For>
          {props.onPrivacySettings ? (
            <FooterAction onClick={props.onPrivacySettings}>
              Privacy settings
            </FooterAction>
          ) : null}
        </div>
      </div>
    </footer>
  );
}

function FooterLink(props: { href: string; children: string; external?: boolean }) {
  if (props.external) {
    return (
      <a
        href={props.href}
        class="site-footer-link"
        target="_blank"
        rel="noopener noreferrer"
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
