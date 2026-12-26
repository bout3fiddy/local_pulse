import { A } from '@solidjs/router';
import InkIcon from '@/components/ui/InkIcon';
import { LogoMark } from '@/design-system';
import { theme, toggleTheme } from '@/lib/theme';

interface HeaderProps {
  onLogoClick?: () => void;
  /** Float over the page and stay hidden until `revealed` (or keyboard focus). */
  emergent?: boolean;
  revealed?: boolean;
}

function Header(props: HeaderProps) {
  const isDark = () => theme() === 'dark';

  return (
    <header
      class="site-header ink-rule ink-rule--bottom"
      classList={{
        'site-header--emergent': props.emergent,
        'site-header--revealed': props.emergent && props.revealed,
      }}
    >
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
          <button
            type="button"
            class="header-theme-toggle"
            aria-label={isDark() ? 'Switch to light theme' : 'Switch to dark theme'}
            onClick={toggleTheme}
          >
            <InkIcon name={isDark() ? 'sun' : 'moon'} class="header-theme-icon" />
            <span class="header-theme-toggle-label">{isDark() ? 'Light' : 'Dark'}</span>
          </button>
        </nav>
      </div>
    </header>
  );
}

export default Header;
