import { For, Show, createMemo, type JSX } from 'solid-js';
import { cn } from '@/design-system/lib/cn';
import { FilterChipButton, FilterChipLink } from '@/design-system/primitives/FilterChip';
import { useSlidingIndicator } from './useSlidingIndicator';

export type ChipVariant = 'event-filter' | 'city-context' | 'search-intent';

export interface FilterChipTrackItem {
  key: string;
  label: JSX.Element;
  active: boolean;
  /** When false, excluded from the sliding indicator and base active class. Defaults to true. */
  indicatorGroup?: boolean;
  disabled?: boolean;
  href?: string;
  onClick?: (event: MouseEvent) => void;
  ariaCurrent?: JSX.AriaAttributes['aria-current'];
  role?: JSX.HTMLAttributes<HTMLElement>['role'];
  ariaSelected?: boolean;
  class?: string;
  activeClass?: string;
}

interface FilterChipTrackProps {
  items: FilterChipTrackItem[];
  variant: ChipVariant;
  showIndicator?: boolean;
  activeFillStrategy?: 'indicator' | 'filled';
  trackTestId?: string;
  layoutDependency?: () => unknown;
  role?: JSX.HTMLAttributes<HTMLElement>['role'];
  ariaLabel?: string;
  prefixLabel?: string;
}

const VARIANT_TRACK_CLASS: Record<ChipVariant, string> = {
  'event-filter': 'event-filter-tabs',
  'city-context': 'city-context-track',
  'search-intent': 'search-intent-chips',
};

const VARIANT_CHIP_CLASS: Record<ChipVariant, string> = {
  'event-filter': '',
  'city-context': 'city-context-chip',
  'search-intent': 'search-intent-chip',
};

const VARIANT_ACTIVE_CLASS: Record<ChipVariant, string> = {
  'event-filter': '',
  'city-context': 'city-context-chip--active',
  'search-intent': 'search-intent-chip--active',
};

function FilterChipTrack(props: FilterChipTrackProps): JSX.Element {
  const activeKey = createMemo(
    () => props.items.find((item) => item.active && item.indicatorGroup !== false)?.key
      ?? props.items.find((item) => item.indicatorGroup !== false)?.key
      ?? '__none__'
  );
  const activeFillStrategy = () => props.activeFillStrategy ?? 'indicator';
  const showIndicator = () => activeFillStrategy() === 'indicator' && (props.showIndicator ?? true);
  const fallbackLayoutDependency = createMemo(() =>
    props.items.map((item) => `${item.key}:${item.active ? '1' : '0'}`).join('|')
  );
  const resolvedLayoutDependency = createMemo<() => unknown>(() =>
    props.layoutDependency ?? fallbackLayoutDependency
  );
  const orderedKeys = createMemo(() =>
    props.items.filter(i => i.indicatorGroup !== false).map(i => i.key)
  );
  const { indicatorPos, isReady, isAnimating, coveredKeys, setContainerRef, setIndicatorRef, setItemRef } = useSlidingIndicator<string>({
    activeKey,
    orderedKeys,
    layoutDependency: () => resolvedLayoutDependency()(),
  });

  const activeClass = createMemo(() =>
    cn(
      'event-filter-tab--active',
      VARIANT_ACTIVE_CLASS[props.variant]
    )
  );

  return (
    <div
      class={cn(
        'filter-chip-track',
        `filter-chip-track--${props.variant}`,
        VARIANT_TRACK_CLASS[props.variant]
      )}
      classList={{
        'filter-chip-track--with-indicator': showIndicator(),
        'filter-chip-track--indicator-ready': showIndicator() && isReady(),
        'filter-chip-track--indicator-pending': showIndicator() && !isReady(),
        'filter-chip-track--fill-indicator': activeFillStrategy() === 'indicator',
        'filter-chip-track--fill-static': activeFillStrategy() === 'filled',
      }}
      data-testid={props.trackTestId}
      role={props.role}
      aria-label={props.ariaLabel}
    >
      <Show when={props.prefixLabel}>
        <span class="filter-chip-track-count" role="presentation" aria-live="polite">{props.prefixLabel}</span>
      </Show>

      <div ref={setContainerRef} class="filter-chip-indicator-scope">
        <Show when={showIndicator() && props.items.length > 0}>
          <div
            ref={setIndicatorRef}
            class="event-filter-indicator"
            classList={{
              'event-filter-indicator--ready': isReady(),
            }}
            style={{
              transform: `translateX(${indicatorPos().left}px)`,
              width: `${indicatorPos().width}px`,
            }}
          />
        </Show>

        <For each={props.items}>
          {(item) =>
            item.href ? (
              <FilterChipLink
                ref={setItemRef(item.key)}
                href={item.href}
                class={cn(
                  VARIANT_CHIP_CLASS[props.variant],
                  item.class,
                  coveredKeys().has(item.key) && 'event-filter-tab--covered',
                )}
                active={item.active}
                activeClass={cn(
                  !isAnimating() && item.indicatorGroup !== false && activeClass(),
                  item.activeClass,
                )}
                onClick={item.onClick}
                aria-current={item.ariaCurrent}
                role={item.role}
                aria-selected={item.ariaSelected}
              >
                {item.label}
              </FilterChipLink>
            ) : (
              <FilterChipButton
                ref={setItemRef(item.key)}
                type="button"
                class={cn(
                  VARIANT_CHIP_CLASS[props.variant],
                  item.class,
                  coveredKeys().has(item.key) && 'event-filter-tab--covered',
                )}
                active={item.active}
                activeClass={cn(
                  !isAnimating() && item.indicatorGroup !== false && activeClass(),
                  item.activeClass,
                )}
                onClick={item.onClick}
                disabled={item.disabled}
                role={item.role}
                aria-selected={item.ariaSelected}
              >
                {item.label}
              </FilterChipButton>
            )
          }
        </For>
      </div>
    </div>
  );
}

export default FilterChipTrack;
