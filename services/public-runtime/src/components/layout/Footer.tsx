import { For } from "solid-js";
import { A } from "@solidjs/router";
import { LogoMark } from "@/design-system";

const FOOTER_LINKS = [
  { label: "About", href: "/about" },
  { label: "Privacy", href: "/privacy" },
  { label: "Terms", href: "/terms" },
  { label: "Developers", href: "/dev" },
  {
    label: "Instagram",
    href: "https://www.instagram.com/nanda.swadhin/",
    external: true,
  },
  { label: "X", href: "https://x.com/fiddyresearch", external: true },
] as const;

interface FooterProps {
  /** True while the user is in "Show More" infinite-scroll mode — sets up
   *  sticky positioning and the hidden translateY offset so the sticky-toggle
   *  can animate on mobile. */
  paginating?: boolean;
  /** True when the sticky footer should be visible at the viewport bottom
   *  (only meaningful while `paginating` is also true). */
  sticky?: boolean;
}

/**
 * Application footer with inline brand + link row.
 */
function Footer(props: FooterProps = {}) {
  return (
    <footer
      class="site-footer"
      classList={{
        "site-footer--paginating": props.paginating,
        "site-footer--sticky": props.sticky,
      }}
    >
      <div class="site-footer-inner">
        <div class="site-footer-brand">
          <A href="/" class="site-footer-logo" aria-label="Local Pulse">
            <LogoMark size={28} class="site-footer-logo-mark" />
            <span class="site-footer-logo-wordmark" aria-hidden="true">
              <span class="site-footer-logo-wordmark-primary">local</span>
              <span class="site-footer-logo-wordmark-accent">Pulse</span>
            </span>
          </A>
        </div>
        <div class="site-footer-links">
          <For each={FOOTER_LINKS}>
            {(link) => (
              <FooterLink
                href={link.href}
                external={"external" in link && link.external}
              >
                {link.label}
              </FooterLink>
            )}
          </For>
        </div>
      </div>
    </footer>
  );
}

function FooterLink(props: {
  href: string;
  children: string;
  external?: boolean;
}) {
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
    <A href={props.href} class="site-footer-link">
      {props.children}
    </A>
  );
}

export default Footer;
