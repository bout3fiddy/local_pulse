import { For } from 'solid-js';
import { A } from '@solidjs/router';

const FOOTER_SECTIONS = [
  {
    title: 'Company',
    links: [
      { label: 'About Us', href: '/about' },
      { label: 'Contact', href: '/contact' },
    ],
  },
  {
    title: 'Support',
    links: [
      { label: 'Help Center', href: '/help' },
      { label: 'Safety', href: '/safety' },
      { label: 'Accessibility', href: '/accessibility' },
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
      { label: 'Instagram', href: '/instagram' },
      { label: 'X', href: '/x' },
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
                        <FooterLink href={link.href}>{link.label}</FooterLink>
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

function FooterLink(props: { href: string; children: string }) {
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
