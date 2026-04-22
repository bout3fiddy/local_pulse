import { Show } from 'solid-js';
import CityPickerPopover from '@/components/CityPickerPopover';
import type { CityContextOption } from '@/utils/cityContext';

interface HeaderCityControlProps {
  readonly options: CityContextOption[];
  readonly activeCitySlug: string | null;
  readonly activeCityLabel: string;
  readonly isMobile: boolean;
  readonly onSelectCity: (slug: string | null) => void;
  /** Fallback action on mobile — the desktop popover becomes a button
   * that opens the mobile slide-out panel, so the parent needs to
   * drive the `showMobileMenu` signal. */
  readonly onMobileOpenMenu: () => void;
}

const CityPinIcon = () => (
  <svg class="header-city-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
    <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0118 0z" />
    <circle cx="12" cy="10" r="3" />
  </svg>
);

function HeaderCityControl(props: HeaderCityControlProps) {
  const mutedClass = () => ({ 'header-city-btn--muted': !props.activeCitySlug });

  return (
    <Show
      when={!props.isMobile}
      fallback={(
        <button
          type="button"
          class="header-city-btn"
          classList={mutedClass()}
          onClick={props.onMobileOpenMenu}
        >
          <CityPinIcon />
          <span>{props.activeCityLabel}</span>
        </button>
      )}
    >
      <CityPickerPopover
        trigger={(
          <button type="button" class="header-city-btn" classList={mutedClass()}>
            <CityPinIcon />
            <span>{props.activeCityLabel}</span>
          </button>
        )}
        options={props.options}
        activeCitySlug={props.activeCitySlug}
        onSelectCity={props.onSelectCity}
      />
    </Show>
  );
}

export default HeaderCityControl;
