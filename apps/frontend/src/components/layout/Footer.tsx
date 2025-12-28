import { A } from '@solidjs/router';

/**
 * Application footer with links and copyright.
 */
function Footer() {
  const currentYear = new Date().getFullYear();
  
  return (
    <footer class="bg-bg-secondary border-t border-border">
      <div class="max-w-7xl mx-auto px-4 py-8">
        <div class="flex flex-col md:flex-row justify-between items-center gap-4">
          {/* Brand */}
          <div class="flex items-center gap-2">
            <span class="text-fg-tertiary font-mono text-sm">
              &copy; {currentYear} Local Pulse
            </span>
          </div>
          
          {/* Links */}
          <nav class="flex items-center gap-6">
            <FooterLink href="/about">About</FooterLink>
            <FooterLink href="/timeline">Timeline</FooterLink>
          </nav>
          
          {/* Tech credits */}
          <div class="text-fg-tertiary text-xs font-mono">
            Built with Solid.js + Tailwind
          </div>
        </div>
      </div>
    </footer>
  );
}

function FooterLink(props: { href: string; children: string }) {
  return (
    <A
      href={props.href}
      class="text-fg-tertiary hover:text-fg-primary transition-colors text-sm font-mono"
    >
      {props.children}
    </A>
  );
}

export default Footer;
