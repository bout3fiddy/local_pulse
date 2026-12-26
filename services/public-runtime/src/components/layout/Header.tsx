import { Show } from 'solid-js';
import { A } from '@solidjs/router';
import { LogoMark } from '@/design-system';
import { theme, toggleTheme } from '@/lib/theme';

interface HeaderProps {
  onLogoClick?: () => void;
  /** Float over the page and stay hidden until `revealed` (or keyboard focus). */
  emergent?: boolean;
  revealed?: boolean;
}

function SunIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.75"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2" />
      <path d="M12 20v2" />
      <path d="m4.93 4.93 1.41 1.41" />
      <path d="m17.66 17.66 1.41 1.41" />
      <path d="M2 12h2" />
      <path d="M20 12h2" />
      <path d="m6.34 17.66-1.41 1.41" />
      <path d="m19.07 4.93-1.41 1.41" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.75"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
    >
      <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
    </svg>
  );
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
            <Show when={isDark()} fallback={<MoonIcon />}>
              <SunIcon />
            </Show>
            <span class="header-theme-toggle-label">{isDark() ? 'Light' : 'Dark'}</span>
          </button>
        </nav>
      </div>
    </header>
  );
}

export default Header;
