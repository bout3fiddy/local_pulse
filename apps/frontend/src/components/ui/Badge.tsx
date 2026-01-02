import type { JSX } from 'solid-js';

type BadgeColor = 'red' | 'amber' | 'purple' | 'cyan' | 'green' | 'gray';

interface BadgeProps {
  color?: BadgeColor;
  children: JSX.Element;
  class?: string;
}

const colorClasses: Record<BadgeColor, string> = {
  red: 'bg-accent-red/10 text-accent-red border-accent-red/20',
  amber: 'bg-accent-amber/10 text-accent-amber border-accent-amber/20',
  purple: 'bg-accent-teal/10 text-accent-teal border-accent-teal/20',
  cyan: 'bg-accent-blue-green/10 text-accent-blue-green border-accent-blue-green/20',
  green: 'bg-accent-green/10 text-accent-green border-accent-green/20',
  gray: 'bg-fg-tertiary/10 text-fg-tertiary border-fg-tertiary/20',
};

const BASE_CLASSES = 'px-2 py-1 text-xs font-bold uppercase border rounded-sm';

function Badge(props: BadgeProps): JSX.Element {
  const colorClass = () => props.color ? colorClasses[props.color] : '';

  return (
    <span class={`${BASE_CLASSES} ${colorClass()} ${props.class ?? ''}`}>
      {props.children}
    </span>
  );
}

export default Badge;
