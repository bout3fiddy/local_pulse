import type { JSX } from 'solid-js';
import Badge from './Badge';

type StatusColor = 'red' | 'amber' | 'purple' | 'cyan' | 'green';

interface StatusBadgeProps {
  label: string;
  color: StatusColor;
}

function StatusBadge(props: StatusBadgeProps): JSX.Element {
  return (
    <Badge color={props.color}>
      {props.label}
    </Badge>
  );
}

export default StatusBadge;
