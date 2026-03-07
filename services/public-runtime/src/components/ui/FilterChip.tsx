import { splitProps, type JSX } from 'solid-js';
import { cn } from '../../lib/solidui-utils';

interface FilterChipBaseProps {
  active?: boolean;
  activeClass?: string;
}

type FilterChipButtonProps = JSX.ButtonHTMLAttributes<HTMLButtonElement> & FilterChipBaseProps;
type FilterChipLinkProps = JSX.AnchorHTMLAttributes<HTMLAnchorElement> & FilterChipBaseProps;

/** @deprecated Use `cn` from `@/lib/solidui-utils` directly. */
export const joinClassNames = cn;

export function FilterChipButton(props: FilterChipButtonProps): JSX.Element {
  const [local, rest] = splitProps(props, ['active', 'activeClass', 'class']);

  return (
    <button
      {...rest}
      class={cn(
        'event-filter-tab',
        local.class,
        local.active && local.activeClass
      )}
    />
  );
}

export function FilterChipLink(props: FilterChipLinkProps): JSX.Element {
  const [local, rest] = splitProps(props, ['active', 'activeClass', 'class']);

  return (
    <a
      {...rest}
      class={cn(
        'event-filter-tab',
        local.class,
        local.active && local.activeClass
      )}
    />
  );
}
