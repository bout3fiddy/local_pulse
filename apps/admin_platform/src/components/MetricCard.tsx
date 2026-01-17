import type { JSX } from 'solid-js';

interface MetricCardProps {
  label: string;
  value: string | number;
  meta?: string;
  badge?: { label: string; tone: 'success' | 'warn' | 'info' };
  children?: JSX.Element;
}

export default function MetricCard(props: MetricCardProps) {
  return (
    <div class="metric-card">
      <div class="flex items-center justify-between">
        <span class="metric-label">{props.label}</span>
        {props.badge && (
          <span class={`badge badge--${props.badge.tone}`}>{props.badge.label}</span>
        )}
      </div>
      <div class="metric-value">{props.value}</div>
      {props.meta && <div class="text-fg-tertiary text-xs mt-1">{props.meta}</div>}
      {props.children}
    </div>
  );
}
