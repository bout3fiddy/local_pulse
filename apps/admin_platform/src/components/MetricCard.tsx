import type { JSX } from 'solid-js';
import FlowText from './FlowText';

interface MetricCardProps {
  label: string;
  value: string | number;
  meta?: string;
  badge?: { label: string; tone: 'success' | 'warn' | 'info' };
  tone?: 'primary' | 'blue' | 'cyan' | 'green' | 'red';
  children?: JSX.Element;
}

/** Check if text contains arrow notation */
const hasArrow = (text: string) => text.includes('->');

export default function MetricCard(props: MetricCardProps) {
  return (
    <div class={`metric-card${props.tone ? ` metric-card--${props.tone}` : ''}`}>
      <div class="flex items-center justify-between">
        <span class="metric-label">
          {hasArrow(props.label) ? (
            <FlowText text={props.label} arrowClass="size-3 text-fg-tertiary" />
          ) : (
            props.label
          )}
        </span>
        {props.badge && (
          <span class={`badge badge--${props.badge.tone}`}>{props.badge.label}</span>
        )}
      </div>
      <div class="metric-value">{props.value}</div>
      {props.meta && (
        <div class="text-fg-tertiary text-xs mt-1">
          {hasArrow(props.meta) ? (
            <FlowText text={props.meta} arrowClass="size-2.5 text-fg-disabled" />
          ) : (
            props.meta
          )}
        </div>
      )}
      {props.children}
    </div>
  );
}
