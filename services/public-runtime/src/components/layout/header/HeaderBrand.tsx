import { Show } from 'solid-js';
import { A } from '@solidjs/router';
import { LogoMark } from '@/design-system';

interface HeaderBrandProps {
  readonly onLogoClick?: () => void;
  readonly backLabel?: string;
  readonly onBack?: () => void;
}

function HeaderBrand(props: HeaderBrandProps) {
  return (
    <div class="header-brand">
      <A
        href="/"
        class="header-logo"
        aria-label="Local Pulse"
        onClick={() => props.onLogoClick?.()}
      >
        <LogoMark size={32} class="header-logo-mark" />
      </A>
      <Show when={props.backLabel}>
        <button
          type="button"
          class="event-page-back-btn"
          onClick={() => props.onBack?.()}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <polyline points="15 18 9 12 15 6" />
          </svg>
          {props.backLabel}
        </button>
      </Show>
    </div>
  );
}

export default HeaderBrand;
