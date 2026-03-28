import { splitProps, type JSX } from 'solid-js';
import { cn } from '../../lib/solidui-utils';

interface FilterChipBaseProps {
  active?: boolean;
  activeClass?: string;
}

type FilterChipButtonProps = JSX.ButtonHTMLAttributes<HTMLButtonElement> & FilterChipBaseProps;
type FilterChipLinkProps = JSX.AnchorHTMLAttributes<HTMLAnchorElement> & FilterChipBaseProps;

function joinClassNames(...classNames: Array<string | undefined | false>): string {
  return classNames.filter(Boolean).join(' ');
}

export function FilterChipButton(props: FilterChipButtonProps): JSX.Element {
  const [local, rest] = splitProps(props, ['active', 'activeClass', 'class', 'children']);

  return (
    <button
      {...rest}
      class={cn(
        'event-filter-tab',
        local.class,
        local.active && local.activeClass
      )}
    >
      <span class="pill-text">{local.children}</span>
    </button>
  );
}

export function FilterChipLink(props: FilterChipLinkProps): JSX.Element {
  const [local, rest] = splitProps(props, ['active', 'activeClass', 'class', 'children']);

  return (
    <a
      {...rest}
      class={cn(
        'event-filter-tab',
        local.class,
        local.active && local.activeClass
      )}
    >
      <span class="pill-text">{local.children}</span>
    </a>
  );
}
