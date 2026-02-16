import { splitProps, type JSX } from 'solid-js';

interface FilterChipBaseProps {
  active?: boolean;
  activeClass?: string;
}

type FilterChipButtonProps = JSX.ButtonHTMLAttributes<HTMLButtonElement> & FilterChipBaseProps;
type FilterChipLinkProps = JSX.AnchorHTMLAttributes<HTMLAnchorElement> & FilterChipBaseProps;

export function joinClassNames(...classNames: Array<string | undefined | false>): string {
  return classNames.filter(Boolean).join(' ');
}

export function FilterChipButton(props: FilterChipButtonProps): JSX.Element {
  const [local, rest] = splitProps(props, ['active', 'activeClass', 'class']);

  return (
    <button
      {...rest}
      class={joinClassNames(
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
      class={joinClassNames(
        'event-filter-tab',
        local.class,
        local.active && local.activeClass
      )}
    />
  );
}
