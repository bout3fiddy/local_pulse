import { A } from '@solidjs/router';
import { LogoMark } from '@/design-system';

interface HeaderProps {
  onLogoClick?: () => void;
}

function Header(props: HeaderProps) {
  return (
    <header class="site-header">
      <div class="header-inner">
        <A
          href="/"
          class="header-brand"
          aria-label="Local Pulse"
          onClick={() => props.onLogoClick?.()}
        >
          <LogoMark size={30} class="header-logo-mark" />
          <span class="header-wordmark" aria-hidden="true">
            local<span class="header-wordmark-bold">Pulse</span>
          </span>
        </A>

        <nav class="header-nav" aria-label="Site navigation">
          <A href="/about" class="header-nav-link">
            About
          </A>
          <A href="/dev" class="header-nav-link">
            CLI &amp; MCP
          </A>
        </nav>
      </div>
    </header>
  );
}

export default Header;
